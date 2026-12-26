"""Read only observed quantities. Refuse changed headings and missing cells."""
import csv, io, math, re
from datetime import datetime, timedelta, timezone
from decimal import Decimal, InvalidOperation
from lxml import html
import pymupdf

IST=timezone(timedelta(hours=5,minutes=30))
def now():
    return datetime.now(IST)
def normal(s):
    return re.sub('[^a-z0-9]','',s.lower())
def numeric(x,lo=0,hi=1000000):
    if x is None or isinstance(x,bool):return None
    try:
        v=str(x).strip()
        if ',' in v and not re.fullmatch(r'\d{1,3}(,\d{3})+(\.\d+)?',v):return None
        d=Decimal(v.replace(',',''))
        if d.is_finite() and lo<=d<=hi:return float(d)
    except (InvalidOperation,ValueError):pass
    return None
def dt(s,fmt):
    return datetime.strptime(s,fmt).date().isoformat()

def weekly(data):
    records={}
    with pymupdf.open(stream=data,filetype='pdf') as doc:
        for n,page in enumerate(doc):
            heading=' '.join(page.get_text().split()[:125])
            report=re.match(r'^\d+ WEEKLY REPORT OF (\d+) IMPORTANT RESERVOIRS OF INDIA (\d\d\.\d\d\.20\d\d) ',heading)
            if not report or '(STATE)' not in heading or '(BCM)' not in heading or 'LEVEL' not in heading:continue
            words=page.get_text('words')
            starts=sorted((y,int(t)) for x,y,_,_,t,*_ in words if 26<x<40 and 115<y<797 and t.isdigit())
            for idx,(y,serial) in enumerate(starts):
                end=starts[idx+1][0] if idx+1<len(starts) else min(y+27,795)
                def col(l,h,lines=False):
                    return ' '.join(t for yy,x,t in sorted((round(yy,1),x,t) for x,yy,_,_,t,*_ in words if l<=x<h and y-.9<=yy<(end-.9 if lines else y+.9)))
                name=col(41,84,True).split(' TOTAL FOR')[0];state=col(84,119,True)
                if not name or not state:continue
                try:day=dt(col(240,275),'%d.%m.%Y')
                except ValueError:continue
                level=numeric(col(276,299.5),0,5500)
                storage=numeric(col(299.5,329))
                cap=numeric(col(213,240))
                pct=numeric(col(329,361),0,130)
                if not cap or storage is None or level is None or pct is None:continue
                if abs(storage-cap*pct/100)>.0025:continue
                if serial in records:raise ValueError('Repeated weekly row')
                records[serial]=dict(name=name,state=state,date=day,level=level,storage=round(storage*1000,3),
                    capacity=round(cap*1000,3),percent=pct,kind='Live storage',page=n+1,issue=dt(report[2],'%d.%m.%Y'))
    if len(records)<100:raise ValueError('Insufficient validated bulletin rows')
    return records

CFS=.028316846592
def tables(data):
    tree=html.fromstring(data,parser=html.HTMLParser(no_network=True))
    words=lambda el:' '.join(' '.join(el.itertext()).split())
    return words(tree),[[words(t) for t in r.xpath('./th|./td')] for r in tree.xpath('//tr')]
def scale(cell,unit=1.0):
    v=numeric(cell,0,10000000)
    return None if v is None else round(v*unit,7)
def daily(data,metro=False,expected=None):
    text,rows=tables(data)
    m=re.search(r'Lake Storage As On\s*-\s*(\d{2}/\d{2}/20\d{2})' if metro else r'DATE\s*:-\s*(\d\d-\d\d-20\d\d)',text)
    if not m:raise ValueError('Missing report date')
    date=dt(m[1].replace('/','-'),'%d-%m-%Y')
    if expected and date!=expected:raise ValueError('Date mismatch')
    keys=['reservoir','full','capacity','level','storage']+(['storagelevel'] if metro else [])+['inflow','outflow']
    header=next(r for r in rows if len(r)>=len(keys))
    if any(k not in normal(c) for k,c in zip(keys,header)) or 'cusec' not in normal(header[len(keys)-1]) or 'mcft' not in normal(header[4]):raise ValueError('Check daily units')
    seen=set()
    for row in rows:
        if len(row)<len(keys) or row==header or normal(row[0])=='total':continue
        name=row[0]
        if name in seen:raise ValueError('Repeated row')
        seen.add(name)
        capacity=scale(row[2],CFS);storage=scale(row[4],CFS)
        if not capacity or storage is not None and storage>capacity*1.2:continue
        i=6 if metro else 5
        yield dict(name=name,date=date,level=numeric(row[3]),unit='ft',storage=storage,capacity=capacity,
            kind='Reported storage',inflow=scale(row[i],CFS),outflow=scale(row[i+1],CFS),levelkind='Tank level' if metro else 'Reservoir gauge')
def karnataka(data):
    rows=csv.reader(io.TextIOWrapper(io.BytesIO(data),encoding='utf-8-sig'))
    h=next(rows)
    if [normal(h[i]) for i in (0,4,6,7,8,11,12,13)]!=['reservoirname','monitoringdate','reservoirlevelft','designgrosscapacitytmc','grosscapacitytmc','inflowcusecs','outflowtorivercusecs','canalwithdrawalcusecs']:raise ValueError('Check reservoir headers')
    today=now().date().isoformat()
    latest={}
    for r in rows:
        if len(r)<14:continue
        date=r[4][6:10]+'-'+r[4][3:5]+'-'+r[4][:2]
        if date>today or date<'2025-01-01':continue
        latest[r[0],date]=r
    keep={}
    for n,t in latest:keep.setdefault(n,[]).append(t)
    keep={n:set(sorted(s,reverse=True)[:14]) for n,s in keep.items()}
    for (name,date),r in latest.items():
        if date not in keep[name]:continue
        storage=scale(r[8],1000*CFS);cap=scale(r[7],1000*CFS)
        if not cap or not numeric(r[6]) or storage is not None and storage>cap*1.2:continue
        yield dict(name=name,date=dt(date,'%Y-%m-%d'),level=numeric(r[6]),unit='ft',storage=storage,
            capacity=cap,kind='Gross storage',inflow=scale(r[11],CFS),river=scale(r[12],CFS),canal=scale(r[13],CFS))
def kerala(data,power):
    with pymupdf.open(stream=data,filetype='pdf') as doc:
        page=doc[0];text=' '.join(page.get_text().split())
        if 'Water Level' not in text or ('Current Spillway Release (cumecs)' if power else 'Outflow (m3/second)') not in text or '(MCM)' not in text:raise ValueError('Check Kerala headers')
        date=dt(re.search(r'\d\d/\d\d/20\d\d',text)[0],'%d/%m/%Y')
        w=page.get_text('words')
        for x,y,_,_,n,*_ in w:
            if y<151 or not (16<x<23 if power else 144<x<154) or not n.rstrip("\u0333").isdigit():continue
            def field(lo,hi,offset=0,tolerance=1.7):
                return ' '.join(s for a,b,_,_,s,*_ in w if lo<=a<hi and abs(b-y-offset)<tolerance and re.search('[A-Za-z0-9]',s))
            name=(field(26,86,0,7) if power else field(155,221,0,7)).strip('() ')
            if power:
                level=field(161,194).split()
                if len(level)!=2 or level[1] not in ('ft','m'):continue
                yield dict(name=name,date=date,level=numeric(level[0]),unit=level[1],storage=numeric(field(368,403)),
                      kind='Live storage',capacity=numeric(field(335,365)),spill=numeric(field(438,464)))
            else:
                yield dict(name=name,date=date,level=numeric(field(303,325)),storage=numeric(field(435,471)),
                    kind='Reported storage',outflow=numeric(field(505,530)))
def andhra(data,metric):
    rows=csv.reader(io.TextIOWrapper(io.BytesIO(data),encoding='utf-8-sig'))
    h=next(rows)
    if h[18]!='Data Acquisition Time' or not h[19].endswith('level (m)' if metric=='level' else 'storage (mcm)'):raise ValueError('Unexpected AP units')
    for r in rows:
        if len(r)!=20 or numeric(r[19]) is None:continue
        date=datetime.strptime(r[18],'%d-%m-%Y %H:%M').isoformat(timespec='minutes')
        yield dict(name=r[1],date=date,lat=float(r[16]),lon=float(r[17]),kind='Reported storage',**{metric:numeric(r[19])})
OBS={'HHS':'level','FIN':'inflow','FOU':'river','FOL':'canal'}
def observations(rows,station,code):
    for row in rows:
        key=row['id']
        if key['stationCode']!=station or key['datatypeCode']!=code:raise ValueError('Wrong station or measurement')
        t=datetime.fromisoformat(key['dataTime'])
        if t.tzinfo:t=t.astimezone(IST).replace(tzinfo=None)
        if t>now().replace(tzinfo=None):continue
        v=numeric(row['dataValue'],0,5500 if code=='HHS' else 300000)
        if v is not None:yield dict(name=station,date=t.isoformat(timespec='minutes'),**{OBS[code]:v})
