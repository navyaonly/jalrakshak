"""Create a complete GitHub Pages site in dist/. No incoming requests or account keys."""
import os, sys, json, shutil, time, hashlib, csv, io, gzip
from concurrent.futures import ThreadPoolExecutor
from contextlib import closing
from pathlib import Path
from functools import lru_cache
from zipfile import ZipFile
from datetime import timedelta
BASE = Path(__file__).resolve().parent
os.environ.setdefault('JALRAKSHAK_CACHE',str(BASE/'.water-cache'))
os.environ['JALRAKSHAK_ARCHIVES']='1'
from observatory import service as s, schedule, news
from day15 import sites, pilot

OUT=BASE/'dist'
API=OUT/'api'
PUB=BASE/'publication'

def update(*,quick=False):
    start=time.time()
    stamps=schedule.cache_times()
    def due(src,hours):
        last,result=stamps.get(src,(0,'new'))
        delay=min(hours,1) if result in ('unavailable','partial') else hours
        return start-last>=delay*3600
    def run(task,src,key=''):
        previous=s.read(task)[2]
        s.work(task,src,key,s.point(key) if src=='space' else None,previous)
        print(task,s.read(task)[1],flush=True)
    def age(k):return stamps.get(k,(0,''))[0]
    def stations():
        due_keys=sorted((k for k in s.catalog['stations'] if due('ffs:'+k,20)),
                         key=lambda k:(age('ffs:'+k),k not in s.registry,k))
        for key in due_keys[:1 if quick else 32]:
            if time.time()-start>900:break
            run('ffs:'+key,'ffs',key)
            time.sleep(1)
    def archives():
        order=sorted(schedule.groups.items(),key=lambda pair:(age('gauge:'+pair[0]),sites[pair[1][2:]]['url']!=sites[pilot]['url']))
        waiting=[(h,k) for h,k in order if due('gauge:'+h,22)]
        for h,k in waiting[:1 if quick else 2]:run('gauge:'+h,'gauge',k)
    def scenes():
        # Rotate the saved Sentinel sites. Only match by the original location key.
        targets=sorted((k for k in s.scenes if due('space:'+k,6)),key=lambda k:age('space:'+k))
        for k in targets[:1 if quick else 4]:
            if time.time()-start>750:break
            run('space:'+k,'space',k)
    with ThreadPoolExecutor(max_workers=5) as pool:
        work=[pool.submit(f) for f in (stations,archives,scenes)]
        if start-news.snapshot()['checked']>=2700:work.append(pool.submit(news.refresh))
        for source in schedule.regional:
            if due(source,s.hours[source]):work.append(pool.submit(run,source,source))
        for job in work:job.result()
    with closing(s.connect()) as db:
        assert db.execute('PRAGMA integrity_check').fetchone()[0]=='ok'
        db.execute('PRAGMA wal_checkpoint(TRUNCATE)')

def write(file,obj):
    file.write_text(json.dumps(obj,ensure_ascii=False,separators=(',',':'),allow_nan=False),encoding='utf-8')

def pilot_csv():
    key='gauge:'+hashlib.sha256(sites[pilot]['url'].encode()).hexdigest()[:16]
    rows=s.read(key)[2]
    out=io.StringIO(newline='')
    writer=csv.writer(out)
    writer.writerow(['station_id','time_ist','level_m'])
    for id in (pilot,'cwc56f2b0c91f7a'):
        for r in rows.get('s-'+id,[]):
            if s.valid(r) and r.get('level') is not None:writer.writerow([id,r['date'].replace('T',' '),r['level']])
    return out.getvalue()

def build():
    if OUT.is_symlink():raise ValueError('Unsafe output directory')
    if OUT.exists():shutil.rmtree(OUT)
    # Copy public application files only. Database and Python sources stay out of the published artifact.
    for f in (BASE/'web').rglob('*'):
        if not f.is_file():continue
        rel=f.relative_to(BASE/'web')
        if f.is_symlink() or any(x.startswith('.') for x in rel.parts) or f.suffix not in {
            '.js','.css','.html','.svg','.json','.csv','.bin','.woff2','.webp','.txt'}:
            raise ValueError('Unexpected file in web folder')
        (OUT/rel).parent.mkdir(parents=True,exist_ok=True)
        shutil.copyfile(f,OUT/rel)
    for f in ['pages.js','pdf.js','pdf-lib.min.js','pdf-licenses.txt']:
        shutil.copyfile(PUB/f,OUT/'assets'/f)
    (API/'boundary').mkdir(parents=True)
    (API/'observations').mkdir()
    (OUT/'.nojekyll').touch()
    with ZipFile(s.root/'boundaries.zip') as z:
        for k in sorted(s.mapped):
            if k not in s.registry or not k.isalnum():raise ValueError('Invalid polygon key')
            (API/'boundary'/(k+'.bin')).write_bytes(gzip.compress(z.read(k),compresslevel=4,mtime=0))
    # Read identical source batches once. No worker is running during serialization.
    original=s.read
    s.read=lru_cache(maxsize=None)(s.read)
    try:
        keys=sorted(set(s.feeds)|set(s.scenes)|set(s.samples)|{'s-'+k for k in sites})
        assert len({k.lower() for k in keys})==len(keys)
        counts=0
        for k in keys:
            if not k.replace('-','').replace('_','').isalnum():raise ValueError('Unknown profile key '+k)
            profile=s.observations_for(k,refresh=False)
            if k not in s.scenes:
                profile['checks']=[c for c in profile['checks'] if c['source']!='space']
            assert profile['id']==k
            if k in s.registry and profile['metrics']:counts+=1
            write(API/'observations'/(k+'.json'),profile)
        coverage=s.coverage()
        write(API/'coverage.json',coverage)
        write(API/'water-index.json',{**json.loads(s.index_bytes),'available':keys})
        status=schedule.status()
        status.pop('running',None)
        status.update(mode='scheduled',checked=s.now().isoformat(timespec='seconds'),dams=len(s.registry),
                      dam_readings=counts,period_minutes=60,news_period_minutes=60,satellite_sites=len(s.scenes))
        write(API/'updates.json',status)
        write(API/'trending.json',news.trending())
        data=s.csv_bytes()
        (API/'observations.csv').write_bytes(data)
        assert len(list(csv.DictReader(io.StringIO(data.decode('utf-8-sig')))))==len(s.registry)==6814
        assert counts>=260 and len(s.mapped)==5956 and 'level' in coverage['TN12HH0005']['values']
        (API/'latest.csv').write_text(pilot_csv(),encoding='utf-8',newline='')
    finally:s.read=original
    p=OUT/'index.html'
    index=p.read_text(encoding='utf8').replace('<script defer src="experience.js">','<script defer src="assets/pages.js"></script><script defer src="experience.js">')
    for before,after in [
        ('href="/api/observations.csv"','href="api/observations.csv"'),('href="/api/updates"','href="api/updates.json"'),
        ('The running server checks linked sources even when this page is closed.', 'This site publishes dated snapshots on an hourly schedule. A check reads the latest published copy. Source reports may arrive late.'),
        ('News is checked every 30 minutes.', 'Each hourly job checks the news feeds.'),
        ('Check the latest file','Use published station file'),
        ('Automatic updates','Scheduled updates'),
        ('<h3>Satellite coverage</h3>','<h3>Satellite coverage</h3><p>Scheduled checks rotate through 22 satellite sites. Other locations have maps without on-demand imagery.</p>')]:
        index=index.replace(before,after)
    assert 'src="assets/pages.js"' in index and 'href="/api/' not in index
    p.write_text(index,encoding='utf8')
    print('Built',len(keys),'published profiles;',counts,'registered dams with saved observations;',len(list(OUT.rglob('*'))),'paths')
    print('Source status',[(x['source'],x['status']) for x in status['sources']])

if __name__=='__main__':
    if '--offline' not in sys.argv:update(quick='--quick' in sys.argv)
    build()
