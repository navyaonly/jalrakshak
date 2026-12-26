"""Export learned trees and small hourly test fixtures for browser inference.
The export format contains numbers only and requires no pickle loader.
"""
import sys,json,csv
from train import *
dest=Path(sys.argv[1]) if len(sys.argv)>1 else root.parent/'web/data'
dest.mkdir(exist_ok=True,parents=True)
def fit(k):
    series_by_id={k:series(k)}
    if k==pilot:series_by_id[up]=series(up)
    h=series_by_id[k]
    frame=build_frame(h,0,series_by_id.get(up) if k==pilot else None)
    train=frame[frame.index<'2025-12-31 18:00']
    # Same estimator factory and frame as train.py. Capture the fitted instance.
    info=json.loads((out/(k+'.json')).read_text())['info']
    x=train.drop(columns='target')
    model=boost(info['method'])
    model.fit(x,train.target-train.now)
    assert model.n_iter_==80
    trees=[]
    for stage in model._predictors:
        tree=[]
        for n in stage[0].nodes:
            tree.append([float(n['value'])] if n['is_leaf'] else [int(n['feature_idx']),float(n['num_threshold']),int(n['left']),int(n['right']),int(n['missing_go_to_left'])])
        trees.append(tree)
    levels={i:clean_bounds(i,series(i,True)) for i in series_by_id}
    # Only keep levels within the historical fitting range for new estimates.
    support={i:[float(s[s.index<'2026-01-01'].min()),float(s[s.index<'2026-01-01'].max())] for i,s in series_by_id.items()}
    data=dict(key=k,features=list(x.columns),base=float(model._baseline_prediction.item()),trees=trees,limits=levels,support=support)
    (dest/(k+'-model.json')).write_text(json.dumps(data,separators=(',',':'),allow_nan=False))
    rows=json.loads((out/(k+'.json')).read_text())['rows']
    t0=pd.Timestamp('2026-01-01')
    # Include a retrospective example with a six-hour rise.
    selected=next(a for a in rows if a[0]>4400 and a[2]-a[1]>.15 and not a[4] and all(np.isfinite(s.at[t0+pd.Timedelta(hours=a[0]-i)]) for s in series_by_id.values() for i in [0,1,3,6,12]))
    issue=t0+pd.Timedelta(hours=selected[0])
    with open(dest/(k+'-example.csv'),'w',newline='') as f:
        w=csv.writer(f)
        w.writerow(['station_id','time_ist','level_m'])
        for i,s in series_by_id.items():
            for t,v in s.loc[issue-pd.Timedelta(hours=167):issue].dropna().items():
                w.writerow([i,t.strftime('%Y-%m-%d %H:%M'),v])
    print(k,issue,selected)
if __name__=='__main__':
    for k in [pilot,up]:fit(k)
