"""Offline release verification. No credentials, network or user cache needed."""
from pathlib import Path
import base64,math,tempfile,os,unittest
from unittest.mock import patch
from datetime import datetime
from PIL import Image
scratch=tempfile.TemporaryDirectory()
os.environ.update(JALRAKSHAK_CACHE=scratch.name,JALRAKSHAK_OFFLINE='1')
from observatory import service as s
from observatory.space import surface
from observatory.parsers import numeric,observations
from fastapi import HTTPException

class Release(unittest.TestCase):
    def test_reference_values(self):
        # These columns were extracted independently using pdftotext -layout
        # (CWC 24 Dec 2026) and the Tamil Nadu HTML table (25 Dec 2026).
        refs=s.load('reference.json')
        self.assertEqual(len(refs['weekly']),178)
        self.assertEqual(len(refs['tn']),19)
        for k,(day,level,bcm) in refs['weekly'].items():
            matches=[r for r in s.samples[k] if r['source']=='weekly' and r['issue']=='2026-12-24']
            self.assertEqual(len(matches),1,k)
            record=matches[0]
            self.assertEqual(record['date'],datetime.strptime(day,'%d.%m.%Y').date().isoformat())
            self.assertEqual(record['level'],level,k)
            self.assertAlmostEqual(record['storage'],1000*bcm,6,k)
        for k,values in refs['tn'].items():
            record=next(r for r in s.samples[k] if r['source']=='tn' and r['date']=='2026-12-25')
            for i,(metric,value) in enumerate(zip(('level','storage','inflow','outflow'),values,strict=True)):
                if value is None:self.assertIsNone(record[metric])
                else:self.assertAlmostEqual(record[metric],value*(0.3048**3 if i else 1),6,k)
        print('Matched 356 CWC and 76 Tamil Nadu reference fields.')
    def test_registry_and_locations(self):
        self.assertEqual(len(s.registry),6814)
        self.assertTrue(s.mapped<=set(s.registry))
        self.assertEqual(len(s.mapped),5956)
        for key,d in s.registry.items():
            v=s.observations_for(key,False)
            self.assertEqual(v['id'],key)
            self.assertEqual(v['coords'],(d['lat'],d['lon']))
            if key not in s.samples:self.assertFalse(v['metrics'])
            self.assertFalse(any(check['status']=='checking' for check in v['checks']))
        for k in s.feeds:s.point(k)
        for k in s.geo['points']:self.assertIsNotNone(s.point(k))
        with self.assertRaises(HTTPException):s.point('not-a-dam')
        self.assertEqual(s.point('p-24.57000-93.82000'),(24.57,93.82))
        with self.assertRaises(HTTPException):s.point('p-70.00000-94.00000')
        self.assertEqual(len(s.jobs),0)
    def test_no_cross_assignments(self):
        for k,rs in s.samples.items():
            for r in rs:
                self.assertTrue(r['url'].startswith('https://'))
                self.assertTrue(s.valid(r),(k,r))
                if r['source']=='ffs':
                    self.assertEqual(s.catalog['stations'][k]['code'],r['name'])
                else:
                    label=s.normal(r['name'])+(':'+s.normal(r['state']) if r['source']=='weekly' else '')
                    self.assertEqual(s.catalog['targets'][r['source']][label],k)
        row=dict(id=dict(stationCode='first',datatypeCode='HHS',dataTime='2026-01-02T00:00:00'),dataValue=0)
        with self.assertRaises(ValueError):list(observations([row],'second','HHS'))
        with self.assertRaises(ValueError):list(observations([row],'first','FIN'))
        self.assertEqual(list(observations([row],'first','HHS'))[0]['level'],0)
    def test_age_history_and_units(self):
        for bad in ('—','-','NaN','Infinity',-1,True,None,'1,2'):self.assertIsNone(numeric(bad))
        self.assertEqual(numeric('0'),0)
        base=dict(name='A',url='https://example.org',source='ffs',date='2025-06-08T10:00',level=23,river=0)
        newer=dict(base,date='2025-06-09T10:00',level=22)
        v=s.latest([base,newer,dict(newer,date='2999-08-01T00:00',level=110)])
        self.assertEqual(v['level']['value'],22)
        self.assertEqual(v['level']['status'],'Older')
        self.assertNotIn('outflow',v)
        self.assertEqual(v['river']['value'],0)
        self.assertNotIn('storage',v)
        self.assertEqual(v['level']['history'],[('2025-06-08T10:00',23),('2025-06-09T10:00',22)])
        self.assertEqual(s.latest([dict(base,source='tn',unit='ft'),newer])['level']['history'],[('2025-06-09T10:00',22)])
    def test_satellite(self):
        for key,scene in s.scenes.items():
            grid=base64.b64decode(scene['grid'],validate=True)
            self.assertEqual(len(grid),40000)
            self.assertLessEqual(max(grid),11)
            usable=sum(grid.count(i) for i in (4,5,6))
            self.assertEqual(scene['coverage'],round(usable/400,2))
            if usable>=36000:self.assertAlmostEqual(scene['water'],grid.count(6)*.0004)
            else:self.assertIsNone(scene['water'])
            if scene.get('extent'):
                self.assertIn(key,s.mapped)
                if scene['extent']['coverage']<90:self.assertIsNone(scene['extent']['water'])
        # 20 x 20 pixel synthetic classification patch to verify area and quality gates.
        geometry=dict(km2=.16,polygons=[[[[0,0],[380,0],[380,-380],[0,-380],[0,0]]]])
        synthetic=Image.new('L',(20,20),6)
        project=lambda x,y:(x,y)
        self.assertAlmostEqual(surface(synthetic,geometry,project,0,0)['water'],.16)
        self.assertIsNone(surface(synthetic,geometry,project,20,0))
        synthetic.paste(9,(0,0,6,20))
        self.assertIsNone(surface(synthetic,geometry,project,0,0)['water'])
    def test_failed_refresh_preserves_previous(self):
        prior={'TN12HH0005':[s.samples['TN12HH0005'][0]]}
        with patch.object(s,'report',side_effect=OSError('simulated outage')):
            s.work('test-source','tn','TN12HH0005',None,prior)
        self.assertEqual(s.read('test-source')[1:],('unavailable',prior))
    def test_metrics(self):
        covered={k:v for k,v in s.coverage().items() if k in s.registry}
        def count(*fields):return sum(all(f in r['values'] for f in fields) for r in covered.values())
        print('Dams linked to a feed',len(covered),'with any reading',sum(bool(r['values']) for r in covered.values()))
        print('Field counts',[(f,count(f)) for f in s.metrics])
        print('All four including reported outflow',count('level','storage','inflow','outflow'))
        print('Level, storage, inflow and at least one release',sum({'level','storage','inflow'}<=r['values'].keys() and bool({'outflow','river','spill','canal'}&r['values'].keys()) for r in covered.values()))
        self.assertGreaterEqual(count('level','storage'),178)
if __name__=='__main__':unittest.main(verbosity=2)
