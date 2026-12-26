"""Observe and score future gauge estimates on this computer. Never sends alerts."""
from model.train import make_features,pilot,up
from day15 import sites,data,fetch_archive,root
import io,sqlite3,json,pandas as pd,numpy as np

def clock():
    return pd.Timestamp.now(tz='Asia/Kolkata').tz_localize(None).floor('s')

def read_archive(raw):
    frame=pd.read_csv(io.BytesIO(raw),low_memory=False)
    assert frame.columns[22]=='River Water Level Manual Hourly (meter)'
    result={}
    for key in (pilot,up):
        s=sites[key]
        part=frame[(frame.Agency=='CWC')&(frame.Station==s['name'])&
                   ((frame.Latitude-s['lat']).abs()<.00005)&((frame.Longitude-s['lon']).abs()<.00005)]
        stamp=pd.to_datetime(part['Data Acquisition Time'],format='%d-%m-%Y %H:%M',errors='coerce')
        v=pd.to_numeric(part.iloc[:,22],errors='coerce')
        levels=pd.Series(v.to_numpy(),index=stamp,name=key).sort_index()
        groups=levels[levels.index.minute==0].groupby(level=0).agg(['min','max','count','size'])
        good=(groups['min']==groups['max'])&(groups['count']==groups['size'])
        result[key]=groups['min'].where(good).rename(key)
    return result

def compute(key,observations,now):
    model=json.loads((data/(key+'-model.json')).read_text())
    obs=observations[key]
    if obs.empty:return 'No readings.'
    latest=obs.index.max()
    age=(now-latest).total_seconds()/3600
    if age<0:return 'Observation is in the future.'
    if age>2:return f'Archive delayed by {age:.1f} hours.'
    if latest<pd.Timestamp('2026-01-01'):return 'Within training period.'
    index=pd.date_range(end=latest,periods=168,freq='h')
    available={}
    for k,(lo,hi) in model['limits'].items():
        s=observations[k].reindex(index)
        s=s.where(s.between(lo,hi))
        if not s.iloc[[-1,-2,-4,-7]].between(*model['support'][k]).all():
            return 'Core readings unavailable, conflicting or out of range at '+sites[k]['name']+'.'
        available[k]=s
    x=make_features(available[key],u=available.get(up) if key==pilot else None).iloc[-1]
    values=x[model['features']].to_numpy()
    delta=model['base']
    for tree in model['trees']:
        node=tree[0]
        while len(node)>1:
            i,q,l,r,missing_left=node
            v=values[i]
            left=missing_left if np.isnan(v) else v<=q
            node=tree[l if left else r]
        delta+=node[0]
    pred=float(x['now'])+delta
    a,b=model['support'][key]
    if not a<=pred<=b:return 'Estimate outside historical fitting range.'
    return latest,float(x['now']),pred

def log(db,obs,now):
    db.execute('''CREATE TABLE IF NOT EXISTS forecasts (
        station TEXT, observed TEXT, issued TEXT, target TEXT, last REAL,
        estimate REAL, actual REAL, checked TEXT, PRIMARY KEY(station,observed))''')
    for key in (pilot,up):
        for target, in db.execute('SELECT target FROM forecasts WHERE station=? AND actual IS NULL',(key,)).fetchall():
            t=pd.Timestamp(target)
            value=obs[key].get(t)
            if t<=now and value is not None and np.isfinite(value) and value>=0:
                db.execute('UPDATE forecasts SET actual=?,checked=? WHERE station=? AND target=? AND actual IS NULL',
                           (float(value),str(now),key,target))
        result=compute(key,obs,now)
        if isinstance(result,str):
            print(sites[key]['name'],'— withheld.',result)
            continue
        t,last,pred=result
        target=t+pd.Timedelta(hours=6)
        cur=db.execute('INSERT OR IGNORE INTO forecasts VALUES (?,?,?,?,?,?,NULL,NULL)',
                  (key,str(t),str(now),str(target),last,pred))
        if cur.rowcount:
            print(sites[key]['name'],f'— experimental gauge estimate {pred:.3f} m for {target} IST, {(target-now).total_seconds()/3600:.2f} hours ahead.')
        else: print(sites[key]['name'],'— this observation has already been used.')
    db.commit()
    df=pd.read_sql_query('SELECT * FROM forecasts ORDER BY issued,station',db)
    scored=df.dropna(subset=['actual'])
    for k,g in scored.groupby('station'):
        print(sites[k]['name'],len(g),'scored. MAE cm',round((100*(g.estimate-g.actual).abs()).mean(),2),
              'baseline cm',round((100*(g['last']-g.actual).abs()).mean(),2))
    return df
if __name__=='__main__':
    print('Research observations only. No warning or assessment of flood risk.')
    try:
        obs=read_archive(fetch_archive())
    except Exception as e:
        raise SystemExit(f'Archive unavailable or format changed. No estimate. {e}')
    with sqlite3.connect(root/'prospective.sqlite') as db:
        df=log(db,obs,clock())
        df.to_csv(root/'prospective_results.csv',index=False)
