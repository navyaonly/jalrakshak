"""Read bounded responses only from the public data providers."""
import json, urllib.request,urllib.parse
from concurrent.futures import ThreadPoolExecutor
from .parsers import *
def download(url,limit=12,timeout=30,headers=None):
    if not url.startswith('https://'):raise ValueError("HTTPS required")
    request=urllib.request.Request(url,headers={'User-Agent':'JalRakshak-India/2 (local research dashboard)',**(headers or {})})
    with urllib.request.urlopen(request,timeout=timeout) as r:
        if not r.geturl().startswith('https://'):raise ValueError('Unsafe redirect')
        data=r.read(limit*1048576+1)
    if len(data)>limit*1048576:raise ValueError('Response exceeds limit')
    return data

WEEK_PAGE='https://rsms.cwc.gov.in/frameWork/web/bulletin-report-page'
WEEK_RE=r'https://rsms\.cwc\.gov\.in/admin/storage/bulletins/bulletin-\d\d-\d\d-20\d\d-\d+\.pdf'
TN='https://tnagriculture.in/ARS/home/reservoir/'
METRO='https://cmwssb.tn.gov.in/lake-level'
KL='https://sdma.kerala.gov.in/dam-water-level/'
KA='https://nwdp.nwic.gov.in/dataset/e35dc28a-6f9c-486d-b598-87a21397018e/resource/26800982-045c-41de-821d-b1ca080a79a8/download/karnataka_man_reservoir_data.csv'
AP='https://nwdp.nwic.gov.in/dataset/e2dc7dae-f0b5-46ed-a7c4-1edd0a73064c/resource/'
URLS={'ka':KA,'chennai':METRO,'aplevel':AP+'6b4a1ebf-413c-4503-ba59-59518e97471b/download/reservior_water_level_manual_daily_andhra_pradesh_sw_ap_2026_2030.csv',
'apstorage':AP+'576f26ce-eb63-4de7-9ddd-aebcc60202c2/download/reservior_storage_manual_daily_andhra_pradesh_sw_ap_2026_2030.csv'}
FFS='https://ffs.india-water.gov.in/'
def observed_url(station,code):
    def expr(k,v,op='eq'):
        return {'expression':{'valueIsRelationField':False,'fieldName':k,'operator':op,'value':v}}
    conditions={'where':{'where':expr('id.stationCode',station),'and':expr('id.datatypeCode',code)},'and':expr('dataValue','false','null')}
    encode=lambda d:json.dumps(d,separators=(',',':'))
    query={'page-number':0,'page-size':12,'specification':encode(conditions),
        'sort-criteria':encode({'sortOrderDtos':[{'sortDirection':'DESC','field':'id.dataTime'}]})}
    return FFS+'iam/api/new-entry-data/specification/sorted-page?'+urllib.parse.urlencode(query)
def observed(station,code):
    data=download(observed_url(station,code),1,25,{'Content-Type':'application/json','class-name':'NewEntryDataDto'})
    return list(observations(json.loads(data),station,code))
# Corporate proxies can use a system CA that a bundled browser lacks.
# Keep TLS verification on and use the same public site in a fresh browser.
def system_fetch(route):
    req=route.request
    parts=urllib.parse.urlsplit(req.url)
    if parts.scheme!='https' or parts.netloc not in ('rsms.cwc.gov.in','maps.googleapis.com','maps.gstatic.com','fonts.googleapis.com','fonts.gstatic.com') or req.method not in ('POST','GET','OPTIONS') or req.resource_type in ('image','font','media'):
        return route.abort()
    try:
        headers={k:v for k,v in req.headers.items() if k.lower() not in ('connection','content-length','host','accept-encoding')}
        query=urllib.request.Request(req.url,method=req.method,data=req.post_data_buffer,headers=headers)
        with urllib.request.urlopen(query,timeout=15) as r:
            hs={k:v for k,v in r.headers.items() if k.lower() not in ('content-length','transfer-encoding','connection')}
            route.fulfill(status=r.status,headers=hs,body=r.read(12582912))
    except OSError as e:
        route.abort()

def bulletin_url():
    # The weekly index is client-rendered. Only read links published in the page.
    from playwright.sync_api import sync_playwright
    import os
    with sync_playwright() as p:
        proxy=os.getenv('HTTPS_PROXY') or os.getenv('https_proxy')
        for opts in ([{'executable_path':os.environ['JALRAKSHAK_BROWSER']}] if os.getenv('JALRAKSHAK_BROWSER') else [])+[{'channel':'msedge'},{'channel':'chrome'},{}]:
            try:browser=p.chromium.launch(headless=True,proxy={'server':proxy} if proxy else None,**opts);break
            except Exception:continue
        else:raise RuntimeError('Install a supported Chromium browser')
        try:
            page=browser.new_page()
            try:page.goto(WEEK_PAGE,wait_until='domcontentloaded',timeout=35000)
            except Exception as e:
                if not proxy or 'CERT_AUTHORITY_INVALID' not in str(e):raise
                page.close()
                page=browser.new_page()
                page.route('**/*',system_fetch)
                page.goto(WEEK_PAGE,wait_until='domcontentloaded',timeout=120000)
            page.wait_for_selector('a[href*="bulletin-"][href$=".pdf"]',state='attached',timeout=65000)
            links=page.locator('a[href]').evaluate_all('(a)=>a.map(el=>el.href)')
            valid=[url for url in links if re.fullmatch(WEEK_RE,url)]
            return max(valid,key=lambda u:dt(re.search(r'\d\d-\d\d-20\d\d',u)[0],'%d-%m-%Y'))
        finally:browser.close()
def report(source):
    if source=='weekly':
        url=bulletin_url()
        from .service import pdf_guard
        pdf=download(url,24)
        with pdf_guard:return url,list(weekly(pdf).values())
    if source=='tn':
        # This portal sometimes echoes the selected date over the most recent
        # table. Never advance the date on an identical multi-reservoir table.
        chosen=None
        for delta in range(3):
            date=(now().date()-timedelta(days=delta)).isoformat()
            try:
                rows=list(daily(download(TN+date,3,15),expected=date))
                if len(rows)<5:continue
                signature=tuple(sorted((r['name'],r['level'],r['storage'],r['inflow'],r['outflow']) for r in rows))
                if chosen and chosen[2]!=signature:return chosen[:2]
                chosen=(TN+date,rows,signature)
            except (OSError,ValueError,StopIteration):continue
        if chosen:return chosen[:2]
        raise ValueError('No dated Tamil Nadu report')
    if source in ('hydro','irrigation'):
        power=source=='hydro'
        tree=html.fromstring(download(KL,3))
        ident='KSEB' if power else 'IRR'
        url=next(urllib.parse.urljoin(KL,u) for u in tree.xpath('//a/@href') if re.fullmatch(r'(?:https://sdma\.kerala\.gov\.in)?/wp-content/uploads/20\d\d/\d\d/'+ident+r'-SITE[-\d]*\.pdf',u))
        from .service import pdf_guard
        pdf=download(url,5)
        with pdf_guard:return url,list(kerala(pdf,power))
    url=URLS[source]
    if source=='chennai':return url,list(daily(download(url,3),True))
    data=download(url,48,65)
    return url,list(karnataka(data) if source=='ka' else andhra(data,source[2:]))
