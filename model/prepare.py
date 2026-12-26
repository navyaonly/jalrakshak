"""Build a station catalogue and compressed hourly histories. See README for source files."""
from pathlib import Path
import numpy as np, pandas as pd,json,hashlib,sys
root=Path(__file__).resolve().parent
data=root/'data'
folder=Path(sys.argv[1]).resolve()
end=pd.Timestamp('2026-12-23 23:00')
start=pd.Timestamp('2021-01-01')
sites={}; hist={}
def save(k,row,h):
    h=h[(h.index>=start)&(h.index<=end)].sort_index()
    h=h[h.between(0,8999)&np.isfinite(h)]
    if not len(h): return
    h=h.groupby(level=0).agg(['min','max'])
    h=h['max'].where(h['min']==h['max']).dropna()
    if not len(h):return
    last=h.index[-1]
    prev=h.get(last-pd.Timedelta('24h'))
    row.update(id=k,date=str(last)[:16],level=float(h.iloc[-1]),change=None if prev is None else round((h.iloc[-1]-prev)*100,2))
    sites[k]=row
    # Keep timestamps on the hour for six hour tests, never interpolate.
    a=h[h.index.minute==0]
    ticks=((a.index-start)//pd.Timedelta('1h')).to_numpy()
    hist[k]=np.array([ticks,a.to_numpy()])
def read(path):
    d=pd.read_csv(path,usecols=[1,4,6,10,11,15,16,17,21,22],low_memory=False)
    d.columns=['name','state','district','river','basin','local','lat','lon','time','value']
    vals=pd.Series(d.time.unique())
    d.time=d.time.map(dict(zip(vals,pd.to_datetime(vals,format='%d-%m-%Y %H:%M',errors='coerce'))))
    d.value=pd.to_numeric(d.value,errors='coerce')
    return d.dropna(subset=['time','value','lat','lon','name'])
r=pd.read_csv(data/'observations.csv.gz',parse_dates=['time'])
new=read(folder/'raj.csv')
for k,(name,label,lat,lon,district) in json.loads((data/'sites.json').read_text()).items():
    h=r[(r.name==name)&(r.time<'2026-01-01')].set_index('time').level
    a=new[(new.name==name)&(new.district.str.lower()==district)]
    save(k,dict(name=label,state='Rajasthan',district=district.title(),lat=lat,lon=lon,river='Rajasthan SW',basin='Rajasthan',src='Rajasthan SW'),pd.concat([h,a.set_index('time').value]))
def match(name,lat,lon):
    return (name.lower().strip(),round(lat,4),round(lon,4))
lookup={}
for k,v in json.loads((data/'cwc.json').read_text()).items():
    name,label,lat,lon,district=v['site']
    lookup[match(name,lat,lon)]=k
    sites[k]=dict(id=k,name=name,state=v['state'],district=district.title(),lat=lat,lon=lon,river=v['local'],basin=v['basin'],src='CWC telemetry',date=str(pd.to_datetime(v['observation']['observed'],format='%d %b %Y %H:%M'))[:16],level=v['observation']['level_m'],change=v['observation']['change_24h_cm'])
files=[f.strip().split('/')[-1] for f in (data/'manual_urls.txt').read_text().splitlines()]
if '--extend' in sys.argv:
    sites=json.loads((data/'registry.json').read_text())
    with np.load(data/'history.npz') as old:
        hist.update({k:old[k] for k in old.files})
for part in sys.argv[2:]:
    if part=='--extend': continue
    f,g=[folder/'manual'/x for x in files if '_'+part+'_' in x]
    b=read(g)
    if b.empty: continue
    a=read(f)
    both=pd.concat([a,b],ignore_index=True)
    for (name,lat,lon),df in both.groupby(['name','lat','lon']):
        last=df.iloc[-1]
        if last.time.year!=2026 or not(6<lat<38 and 67<lon<98):continue
        key=match(name,lat,lon)
        k=lookup.get(key,'m'+hashlib.sha256(str(key).encode()).hexdigest()[:12])
        lookup[key]=k
        river=last.local if pd.notna(last.local) and last.local!='-' else last.river
        row=dict(name=name,state=last.state,district=str(last.district).title(),lat=lat,lon=lon,river=str(river),basin=str(last.basin),src='CWC manual',part=part)
        save(k,row,df.set_index('time').value)
    print(part,len(sites),flush=True)
    del both,a,b,df
np.savez_compressed(data/'history.npz',**hist)
(data/'registry.json').write_text(json.dumps(sites,allow_nan=False))
