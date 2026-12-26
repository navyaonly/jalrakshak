"""Run with python check.py. Does not download anything."""
import os
os.environ["JALRAKSHAK_OFFLINE"]="1"
import json,gzip,math
from pathlib import Path
from unittest.mock import patch
from fastapi.testclient import TestClient
import day15
from statistics import mean
here=Path(__file__).resolve().parent
data=here/'web/data'
origins=0
for k,s in day15.sites.items():
    if not s.get('method'):continue
    obj=day15.load(k)
    rows=obj['rows']
    assert len(rows)==s['n']
    assert all(0<=r[0]<=8561 and all(math.isfinite(x) for x in r) for r in rows)
    assert all(a[0]<b[0] for a,b in zip(rows,rows[1:]))
    for col,label in [(3,'mae'),(1,'base')]:
        assert abs(mean(100*abs(r[col]-r[2]) for r in rows)-s[label])<.0006, k
    origins+=len(rows)
    if obj.get('cross'):
        for t,c in zip(obj['info']['thresholds'],obj['cross']):
            assert sum(t['onset'][0])==sum(c['counts'])
            assert t['onset'][0][0]+t['onset'][0][1]==sum(c['counts'][:2])
assert json.loads((data/'network.json').read_text())[0][1]==origins
with TestClient(day15.app) as client:
    for path in ['/','/docs','/health','/research.js','/api/river','/api/stations','/api/backtest','/api/replay','/data/stations.json','/data/network.json','/assets/terrain.json','/data/cwc0f43704266b7.bin']:
        assert client.get(path).status_code==200,path
    assert client.get('/api/river?station=invalid').status_code==404
    assert len(client.get('/api/stations?q=Jodhpur').json())==1
    assert client.get('/api/river').json()['risk']=='unassessed'
    with patch.object(day15,'fetch_archive',side_effect=OSError()):
        assert client.get('/api/latest.csv').status_code==503
    with patch.object(day15,'fetch_archive',return_value=b'example') as mock:
        for _ in range(2):assert client.get('/api/latest.csv').content==b'example'
        assert mock.call_count==1
print('Passed local API checks and recomputed both errors on',origins,'rows.')
