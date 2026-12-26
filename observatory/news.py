"""Public headline aggregation. This module has no write path to hydrology data."""
from email.utils import parsedate_to_datetime
from urllib.parse import urlencode,urlsplit
from html import unescape
import json,re,unicodedata,logging
from collections import defaultdict
from datetime import timedelta
from lxml import etree
from fastapi import APIRouter
from .service import registry,root,connect,closing,now,IST,download
from . import service

queries=['(dam OR reservoir) India when:7d','"dam" OR "reservoir" when:7d','("dam" OR "reservoir") ("water" OR "storage" OR "release" OR "flood") when:7d','("dam" OR "reservoir") (India OR Tamil Nadu OR Karnataka OR Maharashtra OR Kerala OR Andhra OR Odisha) when:7d','"dam" India when:3d','"reservoir" India when:3d','("dam" OR "reservoir") (Rajasthan OR Gujarat OR Telangana OR Bihar OR Punjab OR Uttarakhand OR Himachal OR Pradesh) when:7d']
router=APIRouter(prefix='/api')
PERIOD=1800
DAY=86400
def clean(t):
    return re.sub(r'[^a-z0-9]+',' ',unicodedata.normalize('NFKD',t.lower())).strip()
def index():
    byname=defaultdict(set)
    for k,d in registry.items():
        for alias in [d['name'],*d['aliases']]:
            name=re.sub(r'\b(dam|reservoir|multipurpose|project|irrigation|barrage|hep|hpp|tank|weir|main)\b',' ',clean(alias.split('(')[0]))
            n=' '.join(name.split())
            if len(n)>=5 and len(n.split())<=6:byname[n].add(k)
    for name,k in {'nagarjunasagar':'TL47VH0057','nagarjuna sagar':'TL47VH0057','mullaperiyar':'TN255HH0144','polavaram':'AP652HH0184','srisailam':'AP01VH0059','sardar sarovar':'GJ04VH0630'}.items():
        byname[name].add(k)
    return byname
names=index()
strong={'polavaram','singur','nagarjuna sagar','nagarjunasagar','srisailam','mettur','mullaperiyar','hirakud','sardar sarovar','bhakra','bisalpur','jayakwadi','koyna','idukki','tungabhadra'}
general={'upper','lower','water','sagar','south','north','india','power','central','river','krishna','ganga','minor','major','valley','bhavan','narmada','middle','dams','basin','tamil nadu','national','andhra','canal','gates','hydro','indian','storage','village','bridge','state'}
context=re.compile(r'\b(?:dam|dams|barrage|reservoirs?|floodgates?|sluices?|dead storage|water levels?|water supply|inflows?|outflow|spillways?|cusecs?|tmc|dam work|hydel|hydropower|irrigation|storage|water release)\b')
def identify(title):
    t=clean(title)
    if not context.search(t) and not ('polavaram' in t and 'project' in t):return
    words=t.split()
    hits=[]
    for i in range(len(words)):
        for length in range(min(6,len(words)-i),0,-1):
            name=' '.join(words[i:i+length])
            if name in general or name not in names:continue
            right=words[i+length:i+length+1]
            left=words[max(0,i-1):i]
            qualified=any(w in ('dam','reservoir','barrage','weir','tank') for w in right+left)
            if not qualified and name not in strong:continue
            choices=names[name]
            if len(choices)>1:
                choices={k for k in choices if ' '+clean(registry[k]['state'])+' ' in ' '+t+' '}
            if len(choices)==1:
                pic=next(iter(choices))
                # Less distinctive names need an independent geographic match.
                site=registry[pic]
                if pic not in service.feeds and not any(' '+clean(site[f])+' ' in ' '+t+' ' for f in ('state','district') if site[f]):continue
                if not site['commissioned']:continue
                hits.append((length,i,pic))
                break
    if not hits:return
    # Exclude both ambiguous locations and multi-site articles.
    hits.sort(reverse=True)
    exact={k for n,i,k in hits if not any(j<=i and i+n<=j+m and n<m for m,j,_ in hits)}
    if len(exact)==1:return next(iter(exact))
def parse(blob,clock):
    tree=etree.fromstring(blob,parser=etree.XMLParser(no_network=True,resolve_entities=False,load_dtd=False))
    if tree.tag!='rss' or tree.find('channel') is None:raise ValueError('RSS unavailable')
    for item in tree.findall('channel/item')[:160]:
        try:
            url=item.findtext('link','').strip()
            if not re.fullmatch(r'https://news\.google\.com/rss/articles/[A-Za-z0-9_?=.%&-]{8,2400}',url):continue
            publisher=' '.join(item.findtext('source','').split())[:75]
            if not publisher:continue
            host=urlsplit(item.find('source').get('url','')).hostname
            if not host:continue
            title=' '.join(unescape(item.findtext('title','')).split()).removesuffix(' - '+publisher)
            if not 12<=len(title)<=320:continue
            when=parsedate_to_datetime(item.findtext('pubDate')).astimezone(IST)
            if not clock-timedelta(days=7)<=when<=clock:continue
            k=identify(title)
            if not k:continue
            words=title.split()
            yield dict(pic=k,url=url,headline=' '.join(words[:17])+('…' if len(words)>17 else ''),publisher=publisher,
                       domain=host.removeprefix('www.'),published=when.isoformat(timespec='minutes'))
        except (AttributeError,TypeError,ValueError,OverflowError):continue

def ranking(stories,clock):
    from datetime import datetime
    by_pic=defaultdict(list)
    unique=set()
    for a in sorted(stories,key=lambda r:r['published'],reverse=True):
        if a['pic'] not in registry:continue
        age=(clock-datetime.fromisoformat(a['published'])).total_seconds()
        if not 0<=age<7*DAY:continue
        title=clean(a['headline'])
        if title in unique or a['url'] in unique:continue
        unique.update([title,a['url']])
        by_pic[a['pic']].append(a)
    scores=[]
    for k,items in by_pic.items():
        outlets=set()
        score=0
        for a in items:
            age=(clock-datetime.fromisoformat(a['published'])).total_seconds()/DAY
            weight=.18 if a['domain'] in outlets else 1
            score+=weight*2**(-age/3)
            outlets.add(a['domain'])
        scores.append((score,items[0]['published'],k,dict(pic=k,stories=items[:4],count=len(items),publishers=len(outlets))))
    return [v for *_,v in sorted(scores,reverse=True)[:3]]
def url_for(q):
    return 'https://news.google.com/rss/search?'+urlencode(dict(q=q,hl='en-IN',gl='IN',ceid='IN:en'))
def get_feed(q):
    return list(parse(download(url_for(q),2,16,{'User-Agent':'JalRakshak public feed reader/1.0'}),now()))
def initialise():
    with closing(connect()) as cx:
        cx.execute('CREATE TABLE IF NOT EXISTS headlines (id INTEGER PRIMARY KEY, checked REAL, success REAL, sources INTEGER, data TEXT)')
        cx.commit()
def snapshot():
    with closing(connect()) as cx:
        r=cx.execute('SELECT checked,success,sources,data FROM headlines WHERE id=1').fetchone()
    if r and r[1]>=seed["success"]:return dict(checked=r[0],success=r[1],sources=r[2],data=json.loads(r[3]))
    return seed
def refresh():
    from concurrent.futures import ThreadPoolExecutor
    old=snapshot();rows=[];succeeded=0
    with ThreadPoolExecutor(max_workers=2) as pool:
        for result in [pool.submit(get_feed,q) for q in queries]:
            try:rows+=result.result();succeeded+=1
            except Exception as exc:logging.info('Headline request failed (%s)',type(exc).__name__)
    stamp=now().timestamp()
    if succeeded<len(queries):rows+=old['data']
    unique={a['url']:a for a in reversed(rows)}
    kept=[a for a in unique.values() if a['published']>=(now()-timedelta(days=7)).isoformat()]
    with closing(connect()) as cx:
        cx.execute('INSERT OR REPLACE INTO headlines VALUES(1,?,?,?,?)',
                   (stamp,stamp if succeeded else old['success'],succeeded,json.dumps(kept)))
        cx.commit()
initialise()
seed=service.load('headlines.json') if (root/'headlines.json').exists() else {'checked':0,'success':0,'sources':0,'data':[]}
@router.get('/trending')
def trending():
    from datetime import datetime
    s=snapshot();clock=now()
    stamp=lambda t:datetime.fromtimestamp(t,IST).isoformat(timespec='minutes') if t else None
    return dict(items=ranking(s['data'],clock),checked=stamp(s['checked']),success=stamp(s['success']),
                delayed=clock.timestamp()-s['success']>PERIOD*2 or not s['sources'],sources=s['sources'],period=PERIOD,
                partial=s['sources']<len(queries))
