"""Test the generated output at a project subpath without contacting GitHub."""
import os,sys,threading,tempfile,shutil,json,csv
from pathlib import Path
from http.server import SimpleHTTPRequestHandler,ThreadingHTTPServer
from playwright.sync_api import sync_playwright
import pymupdf
from check_ui import check,pinch
root=Path(__file__).resolve().parent
site=root/'dist'
assert (site/'index.html').is_file(),'Build the site with python publish.py --offline first.'
prefix='/water-portal/'
class Handler(SimpleHTTPRequestHandler):
    def do_GET(self):
        if not self.path.startswith(prefix):return self.send_error(404)
        self.path=self.path[len(prefix)-1:]
        super().do_GET()
    def __init__(self,*args,**kw):super().__init__(*args,**kw,directory=str(site))
    def log_message(self,*args):pass

def big_pdf(page,base):
    page.goto(base+'#dams')
    page.wait_for_selector('#selectionPdf')
    with page.expect_download(timeout=150000) as d:
        page.click('#selectionPdf')
    expected={r['pic'] for r in json.loads((site/'data/dams.json').read_text(encoding='utf8'))['records']}
    with pymupdf.open(d.value.path(),filetype='pdf') as doc:
        assert len(doc)==568
        codes=[w[4] for p in doc for w in p.get_text('words') if w[4] in expected]
        assert len(codes)==len(expected) and set(codes)==expected
    print('Full directory verified in the browser. 6,814 distinct IDs on 568 pages.')

if __name__=='__main__':
    with ThreadingHTTPServer(('127.0.0.1',0),Handler) as server,sync_playwright() as pw:
        threading.Thread(target=server.serve_forever,daemon=True).start()
        base='http://127.0.0.1:'+str(server.server_port)+prefix
        browser=pw.chromium.launch(executable_path=os.environ.get('JALRAKSHAK_BROWSER') or None)
        errors=[]
        def create(**kw):
            page=browser.new_page(accept_downloads=True,**kw)
            page.on('pageerror',lambda e:errors.append(str(e)))
            page.on('response',lambda r:errors.append(str(r.status)+' '+r.url) if r.status>=400 and '127.0.0.1' in r.url else None)
            return page
        try:
            desktop=create(viewport={'width':1400,'height':900})
            check(desktop,base)
            print('Desktop passed')
            pinch(create(viewport={'width':390,'height':844},is_mobile=True,has_touch=True),base)
            if '--full' in sys.argv:big_pdf(create(),base)
            assert not errors,errors
            print('GitHub project subpath passed.')
        finally:
            if errors:print(errors[:6])
            browser.close();server.shutdown()
