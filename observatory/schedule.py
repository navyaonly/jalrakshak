"""One scheduler per installation. Background work shares the interactive cache."""
from contextlib import asynccontextmanager,closing
from datetime import datetime
import hashlib,logging,os,threading,time
from fastapi import APIRouter
from . import service as s,news

router=APIRouter(prefix='/api')
stop=threading.Event()
running=False
heartbeat=0
last_start=0
regional=tuple(s.catalog['targets'])
# A single national archive can contain many stations. Stream one region at a time.
groups={hashlib.sha256(d['url'].encode()).hexdigest()[:16]:'s-'+k for k,d in s.sites.items()}
def enabled():
    return os.getenv('JALRAKSHAK_OFFLINE')!='1' and os.getenv('JALRAKSHAK_AUTO','1')!='0'
def archives():
    return os.getenv('JALRAKSHAK_ARCHIVES','0')=='1'
def cache_times():
    with closing(s.connect()) as db:
        return {k:(t,status) for k,t,status in db.execute('SELECT id,checked,status FROM cache')}

def next_station(stamps,ts,busy):
    # Failed feeds get a bounded retry. Never starve a site that hasn't been queried.
    candidates=[]
    for k in s.catalog['stations']:
        name='ffs:'+k
        if name in busy:continue
        checked,status=stamps.get(name,(0,'new'))
        delay=3600 if status in ('unavailable','partial') else 72000
        if ts-checked>=delay:candidates.append((checked,k not in s.registry,k))
    return min(candidates)[2] if candidates else None

def tick(clocks,ts):
    global heartbeat
    stamps=cache_times()
    with s.guard:busy=set(s.jobs)
    if clocks.get('reports',0)<=ts:
        clocks['reports']=ts+60
        for src in regional:
            t,status=stamps.get(src,(0,'new'))
            if src not in busy and ts-t>=(900 if status=='unavailable' else 3600*s.hours[src]):
                s.fetch(src,'',None,True,False,True)
    if clocks.get('ffs',0)<=ts:
        clocks['ffs']=ts+55
        k=next_station(stamps,ts,busy)
        if k:s.fetch('ffs',k,None,True,False,True)
    if archives() and clocks.get('gauge',0)<=ts:
        clocks['gauge']=ts+120
        for h,k in sorted(groups.items(),key=lambda v:stamps.get('gauge:'+v[0],(0,''))[0]):
            t,status=stamps.get('gauge:'+h,(0,'new'))
            if ts-t>=(7200 if status=='unavailable' else 79200):
                s.fetch('gauge',k,None,True,False,True)
                break
    if clocks.get('space',0)<=ts:
        clocks['space']=ts+180
        with closing(s.connect()) as db:
            recent=[k for k, in db.execute('SELECT id FROM activity WHERE opened>? ORDER BY opened DESC LIMIT 60',(ts-86400,))]
        for k in recent:
            checked,status=stamps.get('space:'+k,(0,'new'))
            if k in s.registry and ts-checked>=(7200 if status=='unavailable' else 21600):
                s.fetch('space',k,s.point(k),True,False,True)
                break
    heartbeat=ts

def loop():
    clocks={}
    while not stop.is_set():
        try:tick(clocks,time.time())
        except Exception:logging.exception('Refresh cycle failed. Retrying.')
        if stop.wait(4):break

def headlines():
    while not stop.wait(5):
        try:
            if time.time()-news.snapshot()['checked']>=news.PERIOD:news.refresh()
        except Exception:logging.exception('Headline refresh failed')
        if stop.wait(55):break

@asynccontextmanager
async def lifespan(app):
    global running,last_start,heartbeat
    threads=[]
    if enabled():
        stop.clear()
        last_start=time.time()
        heartbeat=0  # Only a successful scan counts as a heartbeat.
        for target in (loop,headlines):
            th=threading.Thread(target=target,daemon=True,name=target.__name__)
            threads.append(th);th.start()
        running=True
    try:yield
    finally:
        running=False;stop.set()
        for th in threads:th.join(.4)

def stamp(ts):
    return datetime.fromtimestamp(ts,s.IST).isoformat(timespec='seconds') if ts else None
@router.get('/updates')
def status():
    ts=time.time()
    cache=cache_times()
    with closing(s.connect()) as db:
        successful=dict(db.execute('SELECT id,stamp FROM last_ok'))
    with s.guard:busy=set(s.jobs)
    def describe(k):
        t,result=cache.get(k,(0,'waiting'))
        last=successful.get(k)
        overdue=bool(ts-last>3600*s.hours[k]+900) if last else bool(last_start and ts-last_start>900)
        return dict(source=s.sources[k],attempt=stamp(t),last_ok=stamp(last),overdue=overdue,
                    status='checking' if k in busy else result,interval_hours=s.hours[k])
    reports=[describe(k) for k in regional]
    up=running and 0<=ts-heartbeat<180
    n=news.snapshot()
    return dict(running=up,checked=stamp(heartbeat),started=stamp(last_start),
                reports_overdue=sum(item['overdue'] for item in reports),
                news_checked=stamp(n['checked']),news_last_ok=stamp(n['success']),
                news_period_minutes=news.PERIOD//60,
                satellite_attempts_24h=sum(t>=ts-86400 for k,(t,_) in cache.items() if k.startswith('space:')),
                archives=archives(),archive_groups=len(groups),
                archives_checked_24h=sum(t>=ts-86400 for k,(t,_) in cache.items() if k.startswith('gauge:')),
                archives_ok_24h=sum(t>=ts-86400 for k,t in successful.items() if k.startswith('gauge:')),
                pending=len(busy),sources=reports,
                stations=len(s.catalog['stations']),station_attempts_24h=sum(t>=ts-86400 for k,(t,_) in cache.items() if k.startswith('ffs:')),
                station_responses_24h=sum(t>=ts-86400 for k,t in successful.items() if k.startswith('ffs:')))
