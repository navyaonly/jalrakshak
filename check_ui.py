"""Run desktop / phone end-to-end tests in Chromium against an isolated copy of the server."""
import os,contextlib,time,subprocess,tempfile,socket,sys,json
from pathlib import Path
from urllib.request import urlopen
from playwright.sync_api import sync_playwright
import pymupdf
ROOT=Path(__file__).resolve().parent

@contextlib.contextmanager
def server():
    with tempfile.TemporaryDirectory() as temp:
        with socket.socket() as sock:
            sock.bind(('127.0.0.1',0));port=str(sock.getsockname()[1])
        base='http://127.0.0.1:'+port+'/'
        p=subprocess.Popen([sys.executable,'-B','serve.py'],cwd=ROOT,env={**os.environ,'PORT':port,'HOST':'127.0.0.1','JALRAKSHAK_OFFLINE':'1','JALRAKSHAK_CACHE':temp})
        try:
            for i in range(240):
                if p.poll() is not None:raise RuntimeError('Startup failed')
                try:
                    with urlopen(base+'health',timeout=2) as r:
                        if json.load(r)['dams']==6814:break
                except OSError:time.sleep(.25)
            else:raise RuntimeError('Startup timeout')
            yield base
        finally:
            p.terminate();p.wait(timeout=20)

def check(page,base):
    errors=[];page.on('pageerror',lambda e:errors.append(str(e)))
    page.set_default_timeout(24000)
    page.goto(base)
    loc=page.locator
    def see(s):loc(s).first.wait_for(state='visible')
    see('#frontCards a')
    print('Landing',page.evaluate("Math.round(performance.now())"),'ms')
    page.click('#updatePanel summary')
    assert loc('#updateInfo tbody tr').count()==8
    assert 1<=loc('#frontCards article').count()<=3
    for anchor in loc('#frontCards .story a').all():assert anchor.get_attribute('href').startswith('https://news.google.com/rss/articles/')
    page.click('#updatePanel summary')
    def width(w):
        page.set_viewport_size({'width':w,'height':900});page.wait_for_timeout(180)
        assert page.evaluate('document.documentElement.scrollWidth<=innerWidth'),(page.url,w)
    for w in (320,393,760,980,1400):width(w)
    def gestures(selector):
        see(selector+' .expandMap')
        box=loc(selector)
        box.evaluate("el=>el.scrollIntoView({block:'center',behavior:'instant'})")
        page.wait_for_timeout(480)
        def zoom():return float(box.get_attribute('data-zoom'))
        def point():
            b=box.bounding_box()
            return b['x']+.67*b['width'],b['y']+.42*b['height']
        def changed(z):page.wait_for_function('([id,z])=>Number(document.querySelector(id).dataset.zoom)>z',arg=[selector,z],timeout=5000)
        old=zoom()
        x,y=point()
        page.mouse.move(x,y);page.mouse.wheel(0,-230);changed(old)
        page.wait_for_timeout(400)
        z=zoom();page.mouse.dblclick(x,y);changed(z)
        page.wait_for_timeout(410)
        z=zoom()
        canvas=box.locator('.leaflet-map-pane')
        before=canvas.get_attribute('style')
        page.mouse.move(x,y);page.mouse.down();page.mouse.move(x-74,y+45,steps=12);page.mouse.up()
        page.wait_for_timeout(500)
        assert before!=canvas.get_attribute('style'),selector+' drag'
        box.locator('.expandMap').click()
        see('.expandedMap '+selector)
        assert box.bounding_box()['width']>=page.viewport_size['width']*.98
        page.keyboard.press('Escape')
        page.wait_for_function("!document.querySelector('.expandedMap')")
        assert zoom()==z,(selector,zoom(),z)
        box.focus();page.keyboard.press('Equal');changed(z)
        print(selector,'wheel, double-click, pan, expand, escape, keyboard verified')
    def download(selector,ext,history=False,expected=None):
        with page.expect_download(timeout=60000) as b:loc(selector).click()
        result=b.value;assert result.suggested_filename.endswith(ext)
        if ext=='.pdf':
            with pymupdf.open(result.path(),filetype='pdf') as pdf:
                txt=pdf[0].get_text();assert 'JalRakshak' in txt
                if history:assert len(pdf)>1 and 'Mettur' in txt
                if expected:
                    assert len(pdf)==(len(expected)+11)//12
                    actual=[w[4] for item in pdf for w in item.get_text('words') if w[4] in expected]
                    assert len(actual)==len(expected) and set(actual)==expected
                    print('Browser verified',len(actual),'matching dam IDs on',len(pdf),'PDF pages')
        else:assert result.path().stat().st_size>100000
        print('Download',result.suggested_filename)
    page.goto(base+'#dams');see('#damMap .bubble');gestures('#damMap')
    page.select_option('#damState','Rajasthan')
    page.click('#damNext')
    assert page.input_value('#damPage')=='2'
    records=json.loads((ROOT/'web/data/dams.json').read_text(encoding='utf-8'))['records']
    selected={d['pic'] for d in records if d['state']=='Rajasthan'}
    download('#selectionPdf','.pdf',expected=selected)
    assert '316 dams' in loc('#pdfMsg').inner_text()
    page.click('#damReset')
    page.fill('#damQuery','Mettur');see('#damList .damResult')
    download('#selectionPdf','.pdf')
    download('.downloads a[href$="api/observations.csv"]','.csv')
    download('.downloads a[href$="2026.csv"]','.csv')
    page.goto(base+'#dams/TN12HH0005');see('#damLive .observed .reading.level')
    loc('#damLive .reportActions input').check()
    download('#damLive .reportActions button','.pdf',True)
    gestures('#damPin')
    page.goto(base+'#water/g1264851');gestures('#waterMap')
    page.goto(base+'#overview/jodhpur');gestures('#map')
    page.goto(base+'#water/p-24.57000-93.82000');see('#waterMap .expandMap')
    page.goto(base+'#water');see('#waterList')
    page.goto(base+'#dams');see('#damMap .expandMap')
    loc('#damMap .expandMap').click()
    page.goto(base+'#overview');see('#frontCards a')
    assert not page.locator('dialog.expandedMap').count()
    assert not errors,errors

def pinch(page,base):
    page.goto(base+'#dams')
    page.click('#toggleDamMap')
    page.wait_for_selector('#damMap .bubble')
    client=page.context.new_cdp_session(page)
    for path,selector in [('dams','#damMap'),('dams/TN12HH0005','#damPin'),('water/g1264851','#waterMap'),('overview/jodhpur','#map')]:
        page.goto(base+'#'+path)
        page.wait_for_selector(selector+' .expandMap')
        box=page.locator(selector)
        box.evaluate("el=>el.scrollIntoView({block:'center',behavior:'instant'})")
        page.wait_for_timeout(480);bounds=box.bounding_box()
        x=bounds['x']+bounds['width']/2;y=bounds['y']+bounds['height']/2
        def touch(event,d):
            points=[{'x':x+r*d,'y':y,'id':i} for i,r in enumerate((-1,1))] if d else []
            client.send('Input.dispatchTouchEvent',{'type':event,'touchPoints':points})
        z=float(box.get_attribute('data-zoom'))
        touch('touchStart',24)
        for gap in range(26,102,5):touch('touchMove',gap);page.wait_for_timeout(25)
        touch('touchEnd',0)
        page.wait_for_function('([id,z])=>Number(document.querySelector(id).dataset.zoom)>z',arg=[selector,z],timeout=10000)
        print('Pinch',selector,z,'to',box.get_attribute('data-zoom'))
        assert float(box.get_attribute('data-zoom'))>z
        assert page.evaluate('document.documentElement.scrollWidth<=innerWidth')

if __name__=='__main__':
    with server() as base,sync_playwright() as pw:
        browser=pw.chromium.launch(executable_path=os.getenv('JALRAKSHAK_BROWSER') or None)
        try:
            check(browser.new_page(viewport={'width':1400,'height':900},accept_downloads=True),base)
            pinch(browser.new_page(viewport={'width':390,'height':844},is_mobile=True,has_touch=True),base)
            print('All browser checks passed')
        finally:browser.close()
