"""JalRakshak AI desktop research server. Run with python day15.py."""
from pathlib import Path
import gzip,json,threading,time
from urllib.request import Request,urlopen
from fastapi import FastAPI,HTTPException,Response
from delivery import Assets, Delivery
import uvicorn
import dam_api
from observatory import service, schedule, reports, news

root=Path(__file__).resolve().parent
web=root/'web'
data=web/'data'
sites=json.loads((data/'stations.json').read_text(encoding='utf-8'))
pilot='cwc0f43704266b7'
app=FastAPI(title='JalRakshak AI research API',version="18.1", lifespan=schedule.lifespan,
            description='Dated gauge, satellite and reservoir observations, May 2026 register and retrospective tests. Flood risk is unassessed. No public warnings.')
app.include_router(dam_api.router)
app.include_router(service.router)
app.include_router(schedule.router)
app.include_router(news.router)
app.include_router(reports.router)
app.add_middleware(Delivery)
lock=threading.Lock()
cache=None

@app.get('/health')
def health():
    return dict(status='ok',version=app.version,records=len(sites),dams=len(dam_api.registry),dam_edition=dam_api.source["edition"],tested=sum('n' in s for s in sites.values()),
                archive_end_ist='2026-12-23 23:00',live_warnings=False)

@app.get('/api/stations')
def stations(q:str='',tested_only:bool=False):
    """Filter by station, river, state, district or basin."""
    terms=q.casefold().split()
    return [s for s in sites.values() if (not tested_only or 'n' in s) and
            all(t in ' '.join(str(s[k]) for k in ('id','name','district','state','basin','river')).casefold() for t in terms)]

@app.get('/api/river')
def river(station:str='jodhpur'):
    if station not in sites:raise HTTPException(404,'Unknown station')
    return {**sites[station],'status':'archived','risk':'unassessed'}

def load(station):
    if station not in sites or 'n' not in sites[station]:
        raise HTTPException(404,'No historical replay for this station')
    with gzip.open(data/(station+'.bin'),'rt',encoding='utf-8') as f:
        return json.load(f)

@app.get('/api/backtest')
def backtest(station:str=pilot):
    results=load(station)
    return {key:value for key,value in results.items() if key!='rows'}

@app.get('/api/replay')
def replay(station:str=pilot):
    """Rows contain the hour index since 1 Jan 2026 00:00 IST, last level,
    observed target, estimated target in metres and an integer review flag."""
    return load(station)

def fetch_archive():
    # The address is fixed and independent of user inputs.
    url=sites[pilot]['url']
    if not url.startswith('https://nwdp.nwic.gov.in/dataset/'):raise ValueError
    req=Request(url,headers={'User-Agent':'JalRakshak-research/15'})
    with urlopen(req,timeout=50) as stream:
        raw=stream.read(65*1024*1024+1)
        if len(raw)>65*1024*1024 or b'Data Acquisition Time' not in raw[:900]:raise ValueError
    return raw

@app.get('/api/latest.csv',response_class=Response)
def latest():
    """Request the CWC pilot basin archive. This file can be delayed or incomplete."""
    global cache
    with lock:
        if cache is None or time.monotonic()-cache[0]>900:
            try:cache=(time.monotonic(),fetch_archive())
            except (OSError,ValueError) as e:raise HTTPException(503,'Archive unavailable') from e
        return Response(content=cache[1],media_type='text/csv',headers={'Cache-Control':'no-store'})

app.mount('/',Assets(directory=web,html=True),name='local')
if __name__=='__main__':
    import socket,sys,webbrowser
    with socket.socket() as listener:
        try:listener.bind(('127.0.0.1',8000))
        except OSError:
            if '--open' not in sys.argv:raise SystemExit('Port 8000 is busy. Stop the previous server and retry.')
            listener.bind(('127.0.0.1',0))
        port=listener.getsockname()[1]
        url='http://127.0.0.1:'+str(port)+'/'
        print('Open '+url+' in a browser. Press Ctrl+C in this window to stop.',flush=True)
        if '--open' in sys.argv:
            threading.Timer(1.2,lambda:webbrowser.open(url)).start()
        uvicorn.Server(uvicorn.Config(app,host='127.0.0.1',port=port)).run(sockets=[listener])
