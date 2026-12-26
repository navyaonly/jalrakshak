"""Offline checks for dam register edition, coverage, numeric data and API."""
import os
os.environ["JALRAKSHAK_OFFLINE"]="1"
import csv
import json
from pathlib import Path
from fastapi.testclient import TestClient
from register.build import validate, SOURCE
from day15 import app

data = Path(__file__).parent/'web/data'
record_set = json.loads((data/'dams.json').read_text(encoding='utf-8'))
assert record_set['source']==SOURCE and record_set['edition']=='May 2026'
records = record_set['records']
validate(records)
assert all(83 <= r['pdf_page'] <= 547 and 6 < r['lat'] < 38 and 68 < r['lon'] < 98 for r in records)
assert all(r['commissioned'] is None or 0 < r['commissioned'] <= 2026 for r in records)
assert len({r['state'] for r in records})==31
assert sum(bool(r['notes']) and 'gross storage' in r['notes'][0] for r in records)==2
assert sum(r['gross_mcm'] is None for r in records)==12
assert sum(r['effective_mcm'] is None for r in records)==15
with (data/'India-Dams-NRSD-2026.csv').open(encoding='utf-8-sig', newline='') as f:
    for d, row in zip(records,csv.DictReader(f),strict=True):
        for field,value in d.items():
            if isinstance(value,list):
                value=(' | ' if field=='aliases' else ' ').join(value)
            assert row[field]==('' if value is None else str(value)),(field,d['pic'])
        assert row['source_url']==SOURCE+'#page='+str(d['pdf_page'])
with TestClient(app) as client:
    assert client.get('/health').json()['dams']==6814
    for path in ('/dams.css','/dams.js','/data/dams.json','/data/India-Dams-NRSD-2026.csv'):
        assert client.get(path).status_code==200
    def search(**kwargs):
        response=client.get('/api/dams',params=kwargs)
        assert response.status_code==200
        return response.json()
    assert search(limit=1)['total']==6814 and len(search(offset=6811)['items'])==3
    assert search(status='under_construction')['total']==216
    assert search(status='completed')['total']==6598
    assert search(state='Rajasthan')['total']==316
    assert search(state='Maharashtra',status='under_construction')['total']==149
    assert search(q='Sardar Sarovar Dam')['items'][0]['pic']=='GJ04VH0630'
    assert search(q='KRS')['items'][0]['name']=='K.R.Sagara Dam'
    assert search(q='Polavaram')['items'][0]['commissioned'] is None
    assert search(q='ra11hh0039')['items'][0]['name']=='Jawai'
    assert search(q='Hirakud',state='Odisha')['items'][0]['river']=='Mahanadi'
    assert search(q='xxxxzzz')['total']==0
    assert client.get('/api/dams/no-such-dam').status_code==404
    assert client.get('/api/dams?limit=-1').status_code==422
    profile=client.get('/api/dams/ua34vh0012').json()
    assert profile['height_m']==260.5 and profile['pdf_page']==540
    assert client.get('/api/replay?station=UA34VH0012').status_code==404
print('Verified all 6,814 dam records against the state totals and CSV. Dam API checks passed.')
