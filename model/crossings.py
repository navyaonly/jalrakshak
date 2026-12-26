"""Research appendix. Test NEW threshold exceedance at t + 6 given current level below.
Not a public warning model or a probability forecast. Same holdout inspected elsewhere.
"""
from train import *
from sklearn.linear_model import LogisticRegression
from sklearn.impute import SimpleImputer
from sklearn.metrics import precision_recall_curve
def counts(actual,hit):
    a=np.asarray(actual,dtype=bool)
    return [int(x.sum()) for x in (hit&a,~hit&a,hit&~a,~hit&~a)]
def run(k,q):
    h=series(k)
    x=build_frame(h,0,series(up) if k==pilot else None)
    x=x[x.now<q]
    # Freeze coefficients before cutoff selection. No retraining after the cutoff.
    y=x.pop('target').ge(q)
    a=x.index<'2024-12-31 18:00'
    v=(x.index>='2025-01-01')&(x.index<'2025-12-31 18:00')
    t=x.index>='2026-01-01'
    if min(y[a].sum(),y[v].sum())<5:return None
    model=make_pipeline(SimpleImputer(strategy='median'),StandardScaler(),LogisticRegression(C=.25,max_iter=1000,class_weight='balanced'))
    model.fit(x[a],y[a])
    score=model.predict_proba(x)[:,1]
    precision,recall,cuts=precision_recall_curve(y[v],score[v])
    f2=5*precision*recall/(4*precision+recall+1e-12)
    cut=cuts[np.argmax(f2[:-1])]
    hit=score[t]>=cut
    trues=y[t]
    # Cluster true hours that are at most 24 hours apart. This is a descriptive
    # count, not independent flood confirmation. A cluster can contain several rises.
    positive=trues[trues].index
    groups=(positive.to_series().diff()>pd.Timedelta('24h')).cumsum()
    detected=pd.Series(hit[trues.to_numpy()],index=positive).groupby(groups).any()
    return dict(m=q,train_pos=int(y[a].sum()),val_pos=int(y[v].sum()),counts=counts(trues,hit),
                clusters=len(detected),found=int(detected.sum()),
                windows=[[str(dt),int(real),int(call)] for dt,real,call in zip(trues.index,trues,hit) if real or call])
if __name__=='__main__':
    result={k:[run(k,q) for q in qs] for k,qs in thresholds.items()}
    (out/'crossings.json').write_text(json.dumps(result))
    for k,rows in result.items():
        for row in rows:print(k, {a:v for a,v in row.items() if a!='windows'} if row else 'Not enough data')
