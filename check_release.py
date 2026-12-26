"""Reproducible checks for the hosted app. All network data is isolated or simulated."""
import csv,io,os,time,unittest,tempfile,json,sqlite3
from contextlib import closing
from datetime import timedelta
from email.utils import format_datetime
from pathlib import Path
from unittest.mock import patch
import pymupdf
from fastapi.testclient import TestClient
scratch=tempfile.TemporaryDirectory()
os.environ.update(JALRAKSHAK_OFFLINE='1',JALRAKSHAK_CACHE=scratch.name)
with closing(sqlite3.connect(Path(scratch.name)/'water-v3.sqlite')) as old:
    old.execute('CREATE TABLE cache (id TEXT PRIMARY KEY, checked REAL, status TEXT, data TEXT)')
    old.execute("INSERT INTO cache VALUES ('old-record',1,'checked','{}')")
    old.commit()
import day15
from observatory import schedule as sch,service as s,news,reports

class Edition(unittest.TestCase):
    def setUp(self):
        self.client=TestClient(day15.app)
        self.key='TN12HH0005'
    def tearDown(self):
        self.client.close()
    def test_legacy_and_coverage(self):
        self.assertEqual(s.read('old-record'),(1,'checked',{}))
        self.assertTrue((Path(scratch.name)/'water-v3.sqlite').exists())
        self.assertEqual(self.client.get('/health').json()['dams'],6814)
        state=self.client.get('/api/updates').json()
        self.assertFalse(state['running'])
        self.assertEqual((len(state['sources']),state['stations'],state['archive_groups']),(8,680,26))
        self.assertEqual(self.client.get('/api/observations/no-such-key').status_code,404)
    def test_delivery(self):
        for path in ('/data/dams.json','/api/water-index','/api/coverage','/experience.js','/polish.css'):
            compressed=self.client.get(path,headers={'Accept-Encoding':'gzip'})
            plain=self.client.get(path,headers={'Accept-Encoding':'identity'})
            self.assertEqual(compressed.status_code,200,path)
            self.assertEqual(compressed.content,plain.content)
            self.assertEqual(compressed.headers.get('content-encoding'),'gzip')
            self.assertLess(int(compressed.headers['content-length']),len(plain.content))
            self.assertEqual(plain.headers.get('x-content-type-options'),'nosniff')
        path='/data/dams.json';etag=self.client.get(path).headers['etag']
        self.assertEqual(self.client.get(path,headers={'if-none-match':etag}).status_code,304)
        self.assertEqual(self.client.get('/observatory/catalog.json').status_code,404)
    def test_schedule(self):
        stamp=time.time()
        with patch.object(s,'fetch') as fetch,patch.dict(os.environ,JALRAKSHAK_ARCHIVES='1'):
            clocks={};sch.tick(clocks,stamp)
            self.assertEqual({a.args[0] for a in fetch.call_args_list},set(sch.regional)|{'ffs','gauge'})
            fetch.reset_mock();sch.tick(clocks,stamp+20);fetch.assert_not_called()
            fresh={key:(stamp,'checked') for key in sch.regional}
            with patch.object(sch,'cache_times',return_value=fresh):
                sch.tick(clocks,stamp+62)
                self.assertEqual([a.args[0] for a in fetch.call_args_list],['ffs'])
        stamps={};seen=set()
        for n in range(len(s.catalog['stations'])):
            k=sch.next_station(stamps,stamp+n*56,set())
            self.assertNotIn(k,seen);seen.add(k)
            stamps['ffs:'+k]=(stamp+n*56,'unavailable' if n==0 else 'checked')
        self.assertEqual(seen,set(s.catalog['stations']))
        self.assertIsNotNone(sch.next_station(stamps,stamp+86400,set()))
    def test_news_expiry_and_outage(self):
        now=s.now()
        def story(age,title,k='TN12HH0005',domain='a.example'):
            return dict(pic=k,publisher=domain,domain=domain,headline=title,url='https://news.google.com/rss/articles/'+title,
                        published=(now-timedelta(hours=age)).isoformat())
        stories=[story(1,'newer'),story(2,'newer'),story(4,'secondary'),story(5,'third','UA34VH0012'),
                 story(200,'expired','RA11HH0039'),story(-10,'future','GJ04VH0630')]
        result=news.ranking(stories,now)
        self.assertEqual([(r['pic'],r['count']) for r in result],[(self.key,2),('UA34VH0012',1)])
        self.assertEqual(news.ranking(stories,now+timedelta(days=10)),[])
        rss=f'<rss><channel><item><title>Mettur dam water level updated - News</title><source url="https://news.example">News</source><link>https://news.google.com/rss/articles/abcdefgh01</link><pubDate>{format_datetime(now)}</pubDate></item></channel></rss>'
        self.assertEqual(list(news.parse(rss.encode(),now))[0]['pic'],self.key)
        self.assertFalse(list(news.parse(rss.replace('news.google.com','other.example').encode(),now)))
        self.assertIsNone(news.identify('Mettur and Srisailam dam water levels'))
        self.assertIsNone(news.identify('Singur school announces summer holidays'))
        old=news.snapshot()
        with patch.object(news,'get_feed',side_effect=OSError()):
            news.refresh()
        result=self.client.get('/api/trending').json()
        self.assertTrue(result['delayed'])
        self.assertEqual(news.snapshot()['success'],old['success'])
        self.assertLessEqual(len(result['items']),3)
    def verify_directory(self,keys):
        result=self.client.post('/api/reports/selection.pdf',json={'keys':keys})
        self.assertEqual(result.status_code,200)
        expected=list(dict.fromkeys(keys))
        pages=(len(expected)+11)//12
        self.assertEqual(int(result.headers['X-Dam-Count']),len(expected))
        self.assertEqual(int(result.headers['X-Page-Count']),pages)
        with pymupdf.open(stream=result.content,filetype='pdf') as pdf:
            self.assertEqual(len(pdf),pages)
            saved=0
            for i,page in enumerate(pdf):
                rows=expected[i*12:(i+1)*12]
                words=page.get_text('words')
                text=page.get_text()
                self.assertIn(f'Page {i+1} of {pages}',text)
                self.assertIn(f'Dams {i*12+1:,}–{i*12+len(rows):,} of {len(expected):,}',text)
                self.assertEqual([w[4] for w in words if w[4] in s.registry],rows)
                self.assertFalse(any('…' in w[4] for w in words if w[0]<225),text)
                saved+=len(rows)-text.count('No saved readings')
            print('Verified',len(expected),'dam IDs in order on',pages,'pages')
            return saved
    def test_directory_page_boundaries(self):
        empty=[k for k in s.registry if k not in s.samples]
        saved=[k for k in s.registry if k in s.samples]
        for n in (1,11,12,13,24,25):
            self.assertEqual(self.verify_directory(empty[:n]),0)
        mixed=empty[:288]+saved[:12]
        self.assertEqual(self.verify_directory(mixed[::-1]),12)
        self.assertEqual(self.verify_directory([saved[0],empty[0],saved[0]]),1)
        state=[k for k,d in s.registry.items() if d['state']=='Rajasthan']
        self.assertEqual(len(state),316)
        self.assertEqual(self.verify_directory(state),12)
    def test_all_register_pages(self):
        self.assertEqual(self.verify_directory(list(s.registry)),260)
    def test_pdf_and_csv(self):
        base='/api/reports/'
        data=self.client.get('/api/observations/'+self.key+'?refresh=false').json()
        for history in (False,True):
            raw=self.client.get(base+self.key+'.pdf',params={'history':history})
            self.assertEqual(raw.headers['content-type'],'application/pdf')
            with pymupdf.open(stream=raw.content,filetype='pdf') as doc:
                self.assertEqual(len(doc)>1,history)
                text=doc[0].get_text()
                self.assertIn('Mettur',text)
                self.assertIn('IST',text)
                self.assertTrue(doc[0].get_links())
                for m,v in data['metrics'].items():
                    self.assertIn(reports.fmt(v['value']),text)
                    self.assertIn(reports.date(v['date']),text)
        with pymupdf.open(stream=self.client.get(base+'AN71MH0003.pdf').content,filetype='pdf') as pdf:
            self.assertEqual(pdf[0].get_text().count('No reported value'),4)
        for keys,status in [([],422),(['typo'],400)]:
            self.assertEqual(self.client.post(base+'selection.pdf',json={'keys':keys}).status_code,status)
        self.assertEqual(self.client.post(base+'selection.pdf',content=b' '*180001).status_code,413)
        csvdata=self.client.get('/api/observations.csv')
        rows=list(csv.DictReader(io.StringIO(csvdata.content.decode('utf-8-sig'))))
        self.assertEqual(len(rows),6814)
        self.assertEqual({r['pic'] for r in rows},set(s.registry))
        row=next(r for r in rows if r['pic']==self.key)
        for m,v in data['metrics'].items():
            self.assertEqual(float(row[m+'_value']),v['value'])
            self.assertEqual(row[m+'_observation_ist'],v['date'])
            self.assertEqual(row[m+'_unit'],v['unit'])
    def test_refresh_corrections_and_invalid_values(self):
        row={'source':'tn','date':'2026-01-01','name':'A','url':'https://example.org','level':0.0}
        old={self.key:[row]}
        for value in [-3,float('nan'),float('inf'),False]:
            self.assertFalse(s.valid({**row,'storage':value}))
        new=s.merge(old,{self.key:[dict(row,level=0.75)]})
        self.assertEqual(s.latest(new[self.key])['level']['value'],.75)
        self.assertEqual(s.latest(old[self.key])['level']['value'],0)
        self.assertNotIn('outflow',s.latest(old[self.key]))

if __name__=='__main__':unittest.main(verbosity=2)
