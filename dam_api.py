"""Offline query API for the published register, independent of the gauge archive."""
import json
from pathlib import Path
import re
from typing import Literal
from unicodedata import normalize
from fastapi import APIRouter, HTTPException, Query

router = APIRouter(prefix='/api/dams', tags=['Dam register'])
source = json.loads((Path(__file__).parent / 'web/data/dams.json').read_text(encoding='utf-8'))
registry = {d['pic']:d for d in source['records']}

def clean(value):
    raw = re.sub('[\u0300-\u036f]', '', normalize('NFD',value.casefold()))
    return re.sub(r'[^a-z0-9\u0900-\u097f]+', ' ', raw).strip()

def key(value):
    return ' '.join(re.sub(r'\b(dams?|rivers?)\b|बांध|बाँध', ' ', clean(value)).split())

def index(d):
    names = [d['name'], *d['aliases']]
    terms = names+[d[k] for k in ('pic','state','district','river','basin','type','owner','purpose','status')]
    terms = [clean(t) for t in terms if t]
    return (d, [key(n).replace(' ','') for n in names], ' '.join(terms+[t.replace(' ','') for t in terms]))

entries = [index(d) for d in sorted(registry.values(), key=lambda d:d['name'].casefold())]

@router.get('')
def dams(q:str=Query('',max_length=250),state:str='',status:Literal['completed','under_construction']|None=None,
         offset:int=Query(0,ge=0),limit:int=Query(100,ge=1,le=6814)):
    """Search by dam, alias, PIC, river, basin or district. The state filter takes a full state/UT name."""
    query = key(q)
    compact = query.replace(' ','')
    terms = query.split()
    matches = []
    for d, names, text in entries:
        if state and d['state'].casefold()!=state.strip().casefold():
            continue
        if status and d['status'].lower().replace(' ','_')!=status:
            continue
        if not query or compact in names or compact==d['pic'].lower():
            rank = 0
        elif any(n.startswith(compact) for n in names):
            rank = 1
        elif any(compact in n for n in names):
            rank = 2
        elif all(t in text for t in terms):
            rank = 3
        else:
            continue
        matches.append((rank,d))
    matches.sort(key=lambda x:x[0])
    return dict(edition=source['edition'],source=source['source'],total=len(matches),
                offset=offset,items=[d for _,d in matches[offset:offset+limit]])

@router.get('/{pic}')
def dam(pic:str):
    """Look up one dam by project identification code. Levels and forecasts are separate station data."""
    record = registry.get(pic.upper())
    if not record:
        raise HTTPException(404,'Unknown dam code')
    return {**record, 'edition':source['edition'], 'source':source['source']+'#page='+str(record['pdf_page'])}
