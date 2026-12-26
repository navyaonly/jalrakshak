import prospective as p
import sqlite3,pandas as pd,json
from pathlib import Path
from day15 import load
catalog=p.data
for key in [p.up,p.pilot]:
    data=pd.read_csv(catalog/(key+'-example.csv'),parse_dates=['time_ist'])
    obs={k:g.set_index('time_ist').level_m.rename(k) for k,g in data.groupby('station_id')}
    when=obs[key].index.max()
    i=(when-pd.Timestamp('2026-01-01'))//pd.Timedelta('1h')
    row=next(r for r in load(key)['rows'] if r[0]==i)
    assert abs(p.compute(key,obs,when)[2]-row[3])<1e-6
    assert isinstance(p.compute(key,obs,when-pd.Timedelta(minutes=1)),str)
    assert isinstance(p.compute(key,obs,when+pd.Timedelta(hours=3)),str)
with sqlite3.connect(':memory:') as db:
    first=p.log(db,obs,when)
    assert len(first)>0 and first.actual.isna().all()
    second=p.log(db,obs,when+pd.Timedelta(minutes=20))
    assert first.equals(second)
    obs[key].loc[when+pd.Timedelta(hours=6)]=row[2]
    third=p.log(db,obs,when+pd.Timedelta(hours=10))
    assert third[third.station==key].actual.iloc[0]==row[2]
print('Historical fixture checks passed. No prospective results created.')
