"""Match observations to a fixed identity. Cache source batches atomically."""
import logging, os, sqlite3, time, threading, hashlib, gzip
from collections import defaultdict
from pathlib import Path
from contextlib import closing
from fastapi import APIRouter,HTTPException,Request
from fastapi.responses import Response
from .network import *
from .space import satellite, boundary, mapped
from dam_api import registry

root=Path(__file__).parent
def load(name):return json.loads((root/name).read_text(encoding='utf-8'))
catalog=load('catalog.json')
geo=load('waters.json')
samples=load('samples.json')
scenes=load('scenes.json')
sites=load('../web/data/stations.json')
feeds=defaultdict(list)
for source,targets in catalog['targets'].items():
    for k in set(targets.values()):feeds[k].append(source)
for key in catalog['stations']:feeds[key].append('ffs')
router=APIRouter(prefix='/api',tags=['Observations'])
hours={'tn':2,'chennai':2,'hydro':3,'irrigation':3,'ka':8,'weekly':12,'aplevel':12,'apstorage':12,'space':6,'ffs':.25,'gauge':6}
metrics=('level','storage','inflow','outflow','river','canal','spill')
sources={'ffs':'CWC gauge','weekly':'CWC weekly','tn':'TN Agriculture','chennai':'Chennai Metro Water','hydro':'Kerala KSEB','irrigation':'Kerala Irrigation','ka':'Karnataka NWDP','aplevel':'AP NWDP level','apstorage':'AP NWDP storage','gauge':'NWDP station','space':'Sentinel-2'}
def valid(row):
    try:
        value=datetime.fromisoformat(row['date']).replace(tzinfo=IST)
        vals=[row[m] for m in metrics if row.get(m) is not None]
        return bool(vals) and value<=now() and all(isinstance(v,(int,float)) and numeric(v) is not None for v in vals)
    except (ValueError,KeyError,TypeError):return False
def map_rows(src,url,rows):
    result=defaultdict(list)
    for r in rows:
        label=normal(r['name'])+(':'+normal(r['state']) if src=='weekly' else '')
        k=catalog['targets'][src].get(label)
        if not k or not valid(r):continue
        if src.startswith('ap'):
            d=registry.get(k) or catalog['water'][k]
            if math.hypot(d['lat']-r['lat'],d['lon']-r['lon'])>.05:continue
        result[k].append({**r,'url':url,'source':src})
    if not result:raise ValueError('No matched observations')
    return result
def gauge(url):
    # Files contain many sites. Require the registered coordinates and station name.
    if not url.startswith('https://nwdp.nwic.gov.in/dataset/'):raise ValueError('Unknown source')
    group={(round(d['lat'],5),round(d['lon'],5)):d for d in sites.values() if d['url']==url}
    rows=csv.reader(io.TextIOWrapper(io.BytesIO(download(url,110,95)),encoding='utf-8-sig'))
    h=next(rows);ti=h.index('Data Acquisition Time');la=h.index('Latitude');lo=h.index('Longitude')
    if not re.match('(?:river )?water level',h[-1],re.I) or not re.search(r'\((?:m|meter|metre)\)',h[-1],re.I):raise ValueError('Unexpected water-level column')
    result=defaultdict(dict)
    cutoffs={}
    ceiling=now().isoformat(timespec='minutes')[:16]
    for r in rows:
        if len(r)!=len(h):continue
        try:d=group.get((round(float(r[la]),5),round(float(r[lo]),5)))
        except ValueError:continue
        if not d or d['src']!='Rajasthan SW' and normal(d['name'])!=normal(r[1]):continue
        t=r[ti];stamp=t[6:10]+'-'+t[3:5]+'-'+t[:2]+'T'+t[11:16]
        if not re.fullmatch(r'20\d\d-\d\d-\d\dT\d\d:\d\d',stamp):continue
        if stamp>ceiling or stamp<cutoffs.get(d['id'],''):continue
        v=numeric(r[-1],0,5500);items=result['s-'+d['id']]
        if stamp in items and items[stamp]!=v:v=None
        items[stamp]=v
        # Bound memory even for large combined files. Inputs need not be sorted.
        if len(items)>=128:
            valid_times=sorted((t for t,v in items.items() if v is not None),reverse=True)
            if len(valid_times)>32:
                cutoff=cutoffs[d['id']]=valid_times[31]
                result['s-'+d['id']]={t:v for t,v in items.items() if t>=cutoff}
    out={}
    for k,items in result.items():
        rs=[]
        for t,v in sorted(items.items(),reverse=True):
            if v is None:continue
            r=dict(name=sites[k[2:]]['name'],date=t,level=v,source='gauge',url=url)
            if valid(r):rs.append(r)
            if len(rs)==20:break
        if rs:out[k]=rs
    if not out:raise ValueError('No matching gauge')
    return out
def merge(a,b):
    out={}
    for k in set(a)|set(b):
        group=defaultdict(dict)
        for r in a.get(k,[])+b.get(k,[]):
            if not valid(r):continue
            for m in metrics:
                if r.get(m) is not None:group[m][r['date']]=r
        keep={id(r):r for series in group.values() for _,r in sorted(series.items(),reverse=True)[:24]}
        out[k]=list(keep.values())
    return out
def latest(records):
    by_metric={}
    reference=now()
    records=[r for r in records if valid(r)]
    for m in metrics:
        rs=[r for r in records if r.get(m) is not None]
        if not rs:continue
        # Time-stamped observations take precedence over date-only entries on the same day.
        rs.sort(key=lambda r:(r['date'],r['source']!='weekly',r['source']!='ka'),reverse=True)
        r=rs[0]
        if len(r['date'])>10:age=(reference-datetime.fromisoformat(r['date']).replace(tzinfo=IST)).total_seconds()/3600
        else:age=(reference.date()-datetime.fromisoformat(r['date']).date()).days*24
        status=('Weekly' if age<=192 else 'Older') if r['source']=='weekly' else (('Recent' if age<=6 else 'Delayed' if age<=24 else 'Older') if len(r['date'])>10 else ('Daily' if age<=24 else 'Older'))
        kind={'level':r.get('levelkind','Water level'),'storage':r.get('kind','Storage'),'inflow':'Inflow','outflow':'Outflow','river':'River outflow','canal':'Canal outflow' if r['source']=='ffs' else 'Canal withdrawal','spill':'Spillway release'}[m]
        unit=r.get('unit','m') if m=='level' else 'MCM' if m=='storage' else 'm³/s'
        same=[v for v in rs if v['source']==r['source'] and v.get('unit')==r.get('unit') and v.get('kind')==r.get('kind') and (r['source']!='ffs' or r['name']==v['name'])]
        history=dict((v['date'],v[m]) for v in reversed(same))
        by_metric[m]=dict(value=r[m],date=r['date'],source=r['source'],label=sources[r['source']],status=status,
            kind=kind,unit=unit,station=r['name'],url=r['url']+('#page='+str(r['page']) if r.get('page') else ''),
            history=list(history.items())[-20:],capacity=r.get('capacity') if m=='storage' else None)
    return by_metric

cache_dir=Path(os.environ.get('JALRAKSHAK_CACHE',str(Path.home()/'.jalrakshak')))
cache_dir.mkdir(parents=True,exist_ok=True)
db=cache_dir/'water-v4.sqlite'
# Upgrade the old desktop cache once. Never alter the old database.
old=cache_dir/'water-v3.sqlite'
if old.is_file() and not db.exists():
    try:
        temp=cache_dir/('upgrade-'+str(os.getpid())+'.sqlite')
        with closing(sqlite3.connect(old.resolve().as_uri()+'?mode=ro',uri=True)) as source_db,closing(sqlite3.connect(temp)) as dest:
            if source_db.execute('SELECT 1 FROM cache LIMIT 1').fetchone():
                source_db.backup(dest)
        if temp.exists():temp.replace(db)
    except (OSError,sqlite3.Error,ValueError) as exc:logging.warning('Unable to copy the previous cache (%s)',type(exc).__name__)
def connect():
    return sqlite3.connect(db,timeout=10)
with closing(connect()) as cx:
    cx.execute('PRAGMA journal_mode=WAL')
    cx.execute('CREATE TABLE IF NOT EXISTS cache (id TEXT PRIMARY KEY, checked REAL, status TEXT, data TEXT)')
    # The scheduler scans only small status values, even after hundreds of satellite downloads.
    cx.execute('CREATE INDEX IF NOT EXISTS cache_health ON cache(id,checked,status)')
    cx.execute('CREATE TABLE IF NOT EXISTS activity (id TEXT PRIMARY KEY, opened REAL)')
    cx.execute('CREATE TABLE IF NOT EXISTS last_ok (id TEXT PRIMARY KEY, stamp REAL)')
    cx.commit()
guard=threading.RLock()
jobs=set()
pool=ThreadPoolExecutor(max_workers=5,thread_name_prefix='water')
remote=ThreadPoolExecutor(max_workers=5,thread_name_prefix='readings')
bulk=ThreadPoolExecutor(max_workers=1,thread_name_prefix='regional-files')
pdf_guard=threading.RLock()
def read(task):
    with closing(connect()) as cx:
        r=cx.execute('SELECT checked,status,data FROM cache WHERE id=?',(task,)).fetchone()
    return (r[0],r[1],json.loads(r[2])) if r else (0,'new',{})
def work(task,src,k,coords,prior):
    status='checked'
    result=prior
    try:
        if src=='space':
            s=satellite(*coords,key=k)
            if not prior or s['observed']>=prior['observed']:result=s
        elif src=='ffs':
            code=catalog['stations'][k]['code']
            pending=[remote.submit(observed,code,v) for v in OBS]
            readings=[];errors=0
            for future in pending:
                try:readings.extend(future.result())
                except Exception:errors+=1
            if errors==len(OBS):raise ValueError('Gauge service did not respond')
            if errors:status='partial'
            elif not readings:status='empty'
            result=merge(prior,{k:[{**r,'source':'ffs','url':FFS} for r in readings]})
        elif src=='gauge':result=merge(prior,gauge(sites[k[2:]]['url']))
        else:
            url,records=report(src)
            result=merge(prior,map_rows(src,url,records))
    except Exception as e:
        logging.warning('%s unavailable (%s). Saved results retained.',task,type(e).__name__)
        status='unavailable'
    try:
        with closing(connect()) as cx:
            cx.execute('INSERT OR REPLACE INTO cache VALUES(?,?,?,?)',(task,time.time(),status,json.dumps(result,allow_nan=False)))
            if status=='checked' and src!='space':
                cx.execute('INSERT OR REPLACE INTO last_ok VALUES(?,?)',(task,time.time()))
            if src=='space':cx.execute("DELETE FROM cache WHERE id IN (SELECT id FROM cache WHERE id LIKE 'space:%' ORDER BY checked DESC LIMIT -1 OFFSET 750)")
            cx.commit()
        if src not in ('space','gauge') and status in ('checked','partial'):
            with cache_lock:
                global coverage_cache,export_cache
                coverage_cache=export_cache=None
    except (sqlite3.Error,ValueError,TypeError,OSError):
        logging.exception('Could not save %s. Check the persistent volume.',task)
    finally:
        with guard:jobs.discard(task)
def fetch(src,k,coords,refresh,force,background=False):
    task=src
    if src in ('space','ffs'):task+=':'+k
    elif src=='gauge':task+=':'+hashlib.sha256(sites[k[2:]]['url'].encode()).hexdigest()[:16]
    with guard:
        checked,status,data=read(task)
        interval=120 if force else 900 if status in ('unavailable','partial') else hours[src]*3600
        if background and src=='ffs':
            interval=3600 if status in ('unavailable','partial') else 20*3600
        if os.getenv('JALRAKSHAK_OFFLINE')=='1':status='offline'
        elif refresh and time.time()-checked>=interval and task not in jobs:
            if len(jobs)<(7 if background else 14) and (src!='gauge' or not any(t.startswith('gauge:') for t in jobs)) and (src!='space' or sum(t.startswith('space:') for t in jobs)<4):
                jobs.add(task)
                (bulk if src=='gauge' else pool).submit(work,task,src,k,coords,data)
            else:status='busy'
        info=dict(source=src,label=sources[src],status='checking' if task in jobs else status,
           checked=datetime.fromtimestamp(checked,IST).isoformat(timespec='minutes') if checked else None)
        return data,info
def point(k):
    if re.fullmatch(r'p-\d{1,2}\.\d{5}-\d{2}\.\d{5}',k):
        lat,lon=map(float,k.split('-')[1:])
        if 6<=lat<=38 and 68<=lon<=98:return lat,lon
    if k in geo['points']:return tuple(geo['points'][k][2:4])
    d=registry.get(k) or catalog['water'].get(k) or (sites.get(k[2:]) if k.startswith('s-') else None)
    if not d:raise HTTPException(404,'Unknown site')
    return (d['lat'],d['lon']) if d.get('lat') is not None else None
@router.get('/observations/{key}')
def observations_for(key:str,refresh:bool=True,force:bool=False,station:bool=False,space:bool=True):
    coords=point(key)
    rows=list(samples.get(key,[]));checks=[]
    if key.startswith('s-'):
        site=sites[key[2:]]
        rows.append(dict(name=site['name'],source='gauge',date=site['date'].replace(' ','T'),level=site['level'],url=site['url']))
    for src in (['gauge'] if key.startswith('s-') else feeds.get(key,[])):
        data,check=fetch(src,key,coords,refresh and (src!='gauge' or station),force)
        if check['status']=='checked' and not data.get(key):check['status']='unmatched'
        checks.append(check)
        rows=data.get(key,[])+rows
    scene=None
    if coords and space:
        if refresh and os.getenv('JALRAKSHAK_OFFLINE')!='1' and key in registry:
            with closing(connect()) as cx:
                cx.execute('INSERT OR REPLACE INTO activity VALUES(?,?)',(key,time.time()))
                cx.commit()
        data,check=fetch('space',key,coords,refresh,force)
        checks.append(check)
        scene=max([v for v in (data,scenes.get(key)) if v and v['observed']<=now().isoformat()],key=lambda r:r['observed'],default=None)
    vals=latest(rows)
    other_level=None
    if 'level' in vals:
        unit=vals['level']['unit']
        other_level=latest([r for r in rows if r.get('unit','m')!=unit]).get('level')
    return dict(id=key,other_level=other_level,now=now().isoformat(timespec='minutes'),checks=checks,metrics=vals,
                station=catalog['stations'].get(key),scene=scene,coords=coords,boundary=key in mapped)
index_bytes=json.dumps(dict(**geo,extra=catalog['water'],mapped=sorted(mapped)),ensure_ascii=False,separators=(',',':')).encode()
index_gz=gzip.compress(index_bytes,compresslevel=5,mtime=0)
@router.get('/water-index')
def water_index(request:Request):
    compressed='gzip' in request.headers.get('accept-encoding','').lower()
    headers={'Cache-Control':'public, max-age=3600','Vary':'Accept-Encoding'}
    if compressed:headers['Content-Encoding']='gzip'
    return Response(index_gz if compressed else index_bytes,media_type='application/json',headers=headers)
@router.get('/boundary/{key}')
def footprint(key:str):
    shape=boundary(key)
    if not shape:raise HTTPException(404,'No matched boundary')
    return shape
def recent_rows():
    # Reading the directory never starts downloads.
    data={k:list(v) for k,v in samples.items()}
    with closing(connect()) as cx:
        for entry, in cx.execute("SELECT data FROM cache WHERE id NOT LIKE 'space:%' AND id NOT LIKE 'gauge:%'"):
            for k,v in json.loads(entry).items():data[k]=v+data.get(k,[])
    return data

cache_lock=threading.Lock()
coverage_cache=None
@router.get('/coverage')
def summary_response():
    global coverage_cache
    with cache_lock:
        if coverage_cache is None or time.monotonic()-coverage_cache[0]>=60:
            body=json.dumps(coverage(),ensure_ascii=False,separators=(',',':')).encode()
            coverage_cache=(time.monotonic(),body)
        return Response(coverage_cache[1],media_type='application/json',headers={'Cache-Control':'no-store'})

def coverage():
    data=recent_rows()
    summary={}
    for k,fs in feeds.items():
        vals=latest(data.get(k,[]))
        aliases=list(dict.fromkeys([r['name'] for r in samples.get(k,[]) if r['source']!='ffs']))
        if k in catalog['stations']:aliases.extend(catalog['stations'][k].values())
        summary[k]=dict(sources=fs,aliases=aliases,values={m:[v['value'],v['unit'],v['date'],v['status']] for m,v in vals.items()})
    return summary


export_cache=None
@router.get('/observations.csv',response_class=Response)
def export():
    """Export saved readings, without triggering a nationwide download."""
    global export_cache
    with cache_lock:
        if export_cache is None or time.monotonic()-export_cache[0]>30:
            export_cache=(time.monotonic(),csv_bytes())
        return Response(export_cache[1],media_type='text/csv',headers={'Content-Disposition':'attachment; filename="India-dam-observations.csv"','Cache-Control':'no-store'})

def csv_bytes():
    rows=recent_rows()
    buf=io.StringIO(newline='')
    writer=csv.writer(buf)
    fields=('value','unit','observation_ist','age_class','definition','source','source_url')
    writer.writerow(['pic','name','state','district','reservoir_outline','cwc_station_code']+
        [m+'_'+field for m in metrics for field in fields])
    def plain(v):
        return "'"+v if isinstance(v,str) and v.lstrip().startswith(('=','+','-','@')) else v
    for k,d in registry.items():
        values=latest(rows[k]) if k in rows else {}
        record=[k,d['name'],d['state'],d['district'],k in mapped,catalog['stations'].get(k,{}).get('code','')]
        for m in metrics:
            v=values.get(m,{})
            record.extend(v.get(f,'') for f in ('value','unit','date','status','kind','label','url'))
        writer.writerow(list(map(plain,record)))
    return buf.getvalue().encode('utf-8-sig')
