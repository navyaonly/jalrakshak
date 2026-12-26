"""Six-hour station tests. All predictors end at or before the last available hour."""
from pathlib import Path
import os
for key in ['OPENBLAS_NUM_THREADS','OMP_NUM_THREADS','MKL_NUM_THREADS','NUMEXPR_NUM_THREADS']:
    os.environ[key]='1'
import numpy as np,pandas as pd,json,sys
from concurrent.futures import ProcessPoolExecutor
from sklearn.ensemble import HistGradientBoostingRegressor,ExtraTreesRegressor
from sklearn.linear_model import Ridge
from sklearn.preprocessing import StandardScaler
from sklearn.pipeline import make_pipeline

root=Path(__file__).resolve().parent
base=root/'data'
out=root/'output'
out.mkdir(exist_ok=True)
sites=json.loads((base/'registry.json').read_text())
origin=pd.Timestamp('2021-01-01')
ticks=pd.date_range(origin,'2026-12-23 23:00',freq='h')
pilot='cwc0f43704266b7'
up='cwc56f2b0c91f7a'
thresholds={pilot:[17.83,18.33],up:[37.44,38.36]}
def clean_bounds(k,s):
    boundary='2025-07-01' if sites[k]['src']=='Rajasthan SW' else '2025-01-01'
    past=s[s.index<boundary].dropna()
    if past.size<300:return -np.inf,np.inf
    low,mid,high=past.quantile([.25,.5,.75])
    width=max(30,10*(high-low))
    return float(mid-width),float(mid+width)

def series(k,raw=False):
    with np.load(base/'history.npz') as db:
        i,x=db[k]
    s=np.full(len(ticks),np.nan)
    s[i.astype(int)]=x
    h=pd.Series(s,index=ticks,name=k)
    if raw:return h
    low,high=clean_bounds(k,h)
    return h.where(h.between(low,high))

def make_features(h,delay=0,u=None):
    level=h.shift(delay)
    x=pd.DataFrame({'now':level,'h1':level.shift(1),'h3':level.shift(3),'h6':level.shift(6)})
    for lag in [1,2,3,6,12,24]:
        x['change'+str(lag)]=level-level.shift(lag)
    x['acceleration']=x.change1-x.change3/3
    x['volatility']=level.diff().rolling(6,min_periods=3).std()
    if u is not None or h.name == up: x['volatility']=x['volatility'].round(5)
    x['week']=level-level.rolling(168,min_periods=12).median()
    if u is not None:
        upper=u.shift(delay)
        x['upstream']=upper
        for lag in [1,3,6,12,18,24]:
            x['up'+str(lag)]=upper-upper.shift(lag)
    return x

def build_frame(h,delay,u=None):
    x=make_features(h,delay,u)
    x['target']=h.shift(-6)
    return x.dropna(subset=['now','h1','h3','h6','target'])

def boost(key):
    return HistGradientBoostingRegressor(loss='squared_error' if key=='Boost L2' else 'absolute_error',max_iter=80,max_leaf_nodes=12,learning_rate=.087,l2_regularization=1.5,early_stopping=False,random_state=71)

def estimate(a,b,key):
    x=a.drop(columns='target')
    z=b.drop(columns='target')
    y=a.target-a.now
    now=b.now.values
    if key=='Persistence':return now
    if key=='Median':return b[['now','h1','h3','h6']].median(axis=1).values
    if key=='Damped trend':return now+.5*(b.now-b.h3).values
    if key=='Ridge':
        model=make_pipeline(StandardScaler(),Ridge(alpha=50))
        med=x.median().fillna(0)
        x=x.fillna(med)
        z=z.fillna(med)
    if key=='Extra trees':
        model=ExtraTreesRegressor(n_estimators=40,min_samples_leaf=10,max_features=.8,max_depth=15,random_state=71,n_jobs=1)
        med=x.median().fillna(0)
        x=x.fillna(med)
        z=z.fillna(med)
    if key.startswith('Boost'):
        model=boost(key)
    return now+model.fit(x,y).predict(z)

def measures(y,p):
    e=100*(p-y)
    return [len(e),round(float(abs(e).mean()),3),round(float(np.sqrt((e**2).mean())),3),round(float(np.quantile(abs(e),.95)),3)] if len(e) else [0,None,None,None]

def report(k,delay=0):
    h=series(k)
    frame=build_frame(h,delay,series(up) if k==pilot else None)
    boundary=pd.Timestamp('2025-07-01' if sites[k]['src']=='Rajasthan SW' else '2025-01-01')
    cut=pd.Timestamp('2026-01-01')
    end=frame.index+pd.Timedelta(hours=6)
    a=frame[end<boundary];v=frame[(frame.index>=boundary)&(end<cut)]
    tr=frame[end<cut];t=frame[frame.index>=cut]
    if min(map(len,[a,v,t]))<300 or a.target.nunique()<5:return None
    assert a.index[-1]+pd.Timedelta(hours=6)<v.index[0] and tr.index[-1]+pd.Timedelta(hours=6)<t.index[0]
    methods=['Persistence','Median','Damped trend','Ridge','Boost L2','Boost L1','Extra trees']
    scores={}
    for m in methods:
        p=estimate(a,v,m)
        scores[m]=measures(v.target.values,p)
    best=min(methods,key=lambda m:scores[m][1])
    # Demand a 2 percent validation advantage before replacing persistence.
    if scores[best][1]>=scores['Persistence'][1]*.98:best='Persistence'
    predicted=estimate(tr,t,best)
    actual=t.target.values
    last=t.now.values
    rise=actual-last>=.099999
    flags=(t[['now','h1','h3','h6','target']].max(axis=1)-t[['now','h1','h3','h6','target']].min(axis=1)).values>=1
    if k=='jodhpur':flags|=t[['now','h1','h3','h6','target']].eq(191.46).any(axis=1).values
    groups={'all':np.ones(len(t),dtype=bool),'rising':rise,'reviewed':~flags,'monsoon':np.isin(t.index.month,[6,7,8,9])}
    metrics={g:[measures(actual[ix],p[ix]) for p in (predicted,last)] for g,ix in groups.items()}
    info=dict(quarantined=int(series(k,raw=True).count()-h.count()),method=best,train=len(tr),init=len(a),val=len(v),valid=scores,metrics=metrics,delay=delay,flagged=int(flags.sum()))
    if k in thresholds:
        def confusion(q,pred,mask):
            ishigh=actual[mask]>=q
            call=pred[mask]>=q
            return [int(np.sum(ishigh&call)),int(np.sum(ishigh&~call)),int(np.sum(~ishigh&call)),int(np.sum(~ishigh&~call))]
        info['thresholds']=[dict(m=q,all=[confusion(q,p,groups['all']) for p in (predicted,last)],onset=[confusion(q,p,last<q) for p in (predicted,last)]) for q in thresholds[k]]
    ms=((t.index-cut)//pd.Timedelta(hours=1)).astype(int)
    if delay==0:
        rows=list(zip(ms,last,actual,predicted.round(6),flags.astype(int).tolist()))
        (out/(k+'.json')).write_text(json.dumps(dict(info=info,rows=rows),separators=(',',':'),allow_nan=False))
    return info
def worker(k):
    if 'reuse' in sys.argv and (out/(k+'.json')).exists():
        return json.loads((out/(k+'.json')).read_text())['info']
    return report(k)
if __name__=='__main__':
    with np.load(base/'history.npz') as db:keys=[pilot,up]+sorted(set(db.files)-{pilot,up})
    if 'pilot' in sys.argv:keys=[pilot,up,'jodhpur','jalore','pali','barmer']
    with ProcessPoolExecutor(max_workers=5) as pool:
        for k,row in zip(keys,pool.map(worker,keys)):
            if row:print(k,row['method'],row['metrics']['all'],flush=True)
    for k in [pilot,up,'jodhpur']:
        delays=[report(k,i) for i in [0,6,14,24]]
        (out/(k+'-delay.json')).write_text(json.dumps(delays,allow_nan=False))
