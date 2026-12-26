"""Build printable A4 reports from the same cached observations that the dashboard uses."""
from datetime import datetime
import threading
import pymupdf as pdf
from fastapi import APIRouter, HTTPException, Response
from pydantic import BaseModel, Field
from . import service as s

router=APIRouter(prefix='/api/reports')
ROWS_PER_PAGE=12
def color(v):return tuple(bytes.fromhex(v)[i]/255 for i in range(3))
navy=color('0b2b50'); ink=color('0d3257'); blue=color('075ebd')
aqua=color('61dce6'); muted=color('496683'); pale=color('eff6fc')
teal=color('056b68'); warm=color('975008'); white=(1,1,1)
labels={'level':'Water level','storage':'Storage','inflow':'Inflow','outflow':'Outflow','river':'River release','canal':'Canal flow','spill':'Spillway release'}
def fmt(n):
    if n==0:return '0'
    return f'{n:,.6f}'.rstrip('0').rstrip('.') if abs(n)<.01 else f'{n:,.3f}'.rstrip('0').rstrip('.')
def date(t):
    return datetime.fromisoformat(t).strftime('%d %b %Y'+(' · %H:%M' if 'T' in t else ''))
def site(k):
    if k in s.registry:return s.registry[k]
    if k in s.geo['points']:
        name,state,*_=s.geo['points'][k];return dict(name=name,state=state)
    if k in s.catalog['water']:return s.catalog['water'][k]
    if k.startswith('s-'):return s.sites[k[2:]]
    return dict(name='Coordinate lookup',state='Satellite window')
def name(k):return site(k)['name']
def paragraph(t):return ' '.join(str(t).split())
class Book:
    def __init__(self,title,directory=False):
        self.doc=pdf.open()
        self.doc.set_metadata(dict(title=title,author='JalRakshak',subject='India · Dated water observations'))
        self.files=[str(s.root/'fonts'/f) for f in ('DejaVuSans.ttf','DejaVuSans-Bold.ttf')]
        self.directory=directory
        self.styles=('helv','hebo') if directory else ('Reg','Bold')
        self.fonts=([pdf.Font(f) for f in self.styles] if directory else [pdf.Font(fontfile=f) for f in self.files])
        self.widths=({}, {})
        self.issued=s.now().strftime('%d %b %Y · %H:%M IST')
    def box(self,x,y,w,h,fill):
        if self.directory:
            self.stream.append(f'{self.fill(fill)} {x} {842-y-h} {w} {h} re f')
        else:self.p.draw_rect(pdf.Rect(x,y,x+w,y+h),fill=fill,color=None)
    @staticmethod
    def fill(rgb):return ' '.join(f'{n:.4f}' for n in rgb)+' rg'
    def flush_page(self):
        # A single compressed content stream per directory page avoids tens of
        # thousands of individual content objects for a national export.
        ref=self.doc.get_new_xref()
        self.doc.update_object(ref,'<<>>')
        self.doc.update_stream(ref,('\n'.join(self.stream)+'\n').encode('ascii'))
        self.p.set_contents(ref)
    def rule(self,y):self.box(33,y,529,.6,color('d4e3ef'))
    def measure(self,text,size,b):
        if not self.directory:return self.fonts[b].text_length(text,fontsize=size)
        # The PDF Tj operator uses unkerned glyph advances. Cache these once
        # instead of resolving the font again for every letter on every page.
        widths=self.widths[b]
        for ch in text:
            if ch not in widths:widths[ch]=self.fonts[b].text_length(ch,fontsize=1)
        return size*sum(map(widths.__getitem__,text))
    def text(self,x,y,t,size=10,b=0,c=ink,width=530,right=False):
        t=paragraph(t)
        if self.directory:t=t.replace(' ↗','')
        length=self.measure(t,size,b)
        if length>width:
            size=max(7.4,size*(width-.15)/length)
            length=self.measure(t,size,b)
        while len(t)>2 and length>width:
            t=t[:-2]+'…'
            length=self.measure(t,size,b)
        if right:x-=length
        if self.directory:
            # The register uses Latin-script names. Core PDF fonts here use
            # WinAnsi. Hex strings keep punctuation and parentheses literal.
            label=t.encode('cp1252').hex()
            self.stream.append(f'BT /{self.styles[b]} {size:.3f} Tf {self.fill(c)} {x:.2f} {842-y} Td <{label}> Tj ET')
        else:self.p.insert_text((x,y),t,fontname=self.styles[b],fontsize=size,color=c)
    def page(self,title,subtitle,section,pages=None):
        p=self.p=self.doc.new_page(width=595,height=842)
        if self.directory:
            self.stream=[]
            for label in self.styles:p.insert_font(fontname=label)
        else:
            for label,path in zip(self.styles,self.files):p.insert_font(fontname=label,fontfile=path)
        self.box(0,0,595,67,navy);self.box(0,65,595,3,aqua)
        for y in (29,35,41):
            if self.directory:
                v=842-y
                self.stream.append(f'0.38 0.86 0.90 RG 1.7 w 34 {v} m 41 {v+7} 48 {v-7} 56 {v} c S')
            else:p.draw_bezier((34,y),(41,y-7),(48,y+7),(56,y),width=1.7,color=aqua)
        self.text(66,40,'JalRakshak',16,1,white)
        self.text(561,30,section.upper(),9,1,aqua,315,True)
        self.text(561,46,'Prepared '+self.issued,8.8,0,white,350,True)
        self.text(33,105,title,21,1,navy,525)
        self.text(34,126,subtitle,10,0,muted,525)
        self.rule(791)
        self.text(33,809,'Verify conditions with the operator before making safety decisions.',8.6,0,muted,425)
        self.text(562,809,'Page '+str(len(self.doc))+(f' of {pages}' if pages else ''),8.6,1,blue,98,True)
        self.text(33,824,'All times IST. A date alone means no hour was supplied. MCM = million cubic metres.',8.4,0,muted)
    def header(self,y,cells):
        self.box(33,y,529,26,navy)
        for x,label in cells:self.text(x,y+17,label,9,1,white)
    def link(self,x,y,v,width=126):
        self.text(x,y,v['label']+' ↗',8.7,1,blue,width)
        if v['url'].startswith('https://'):
            self.p.insert_link({'kind':pdf.LINK_URI,'from':pdf.Rect(x,y-12,x+width,y+3),'uri':v['url']})
    def finish(self):
        try:
            if not self.directory:self.doc.subset_fonts()
            # Avoid quadratic stream deduplication on nationwide exports.
            return self.doc.tobytes(garbage=2 if len(self.doc)>10 else 4,deflate=True)
        finally:self.doc.close()
    def summary(self,k,d):
        loc=site(k)
        subtitle='   /   '.join(v for v in (loc.get('district'),loc.get('state'),k,loc.get('status')) if v)
        self.page(name(k),subtitle,'Water readings')
        m=d['metrics']
        rows=[(labels[key],m.get(key)) for key in labels if key in m or key in ('level','storage','inflow','outflow')]
        if d['other_level']:rows.append(('Other level gauge',d['other_level']))
        self.header(149,[(42,'Measurement'),(174,'Reading'),(274,'Observed'),(408,'Source · open link')])
        y=175
        for i,(label,v) in enumerate(rows):
            if i%2==0:self.box(33,y,529,43,pale)
            self.text(42,y+18,label,10,1,navy,124)
            if v:
                self.text(42,y+32,v['kind'] if label!=v['kind'] else 'Reported',8.4,0,muted,120)
                self.text(174,y+20,fmt(v['value'])+' '+v['unit'],10.5,1,ink,94)
                if v['capacity']:self.text(174,y+33,'of '+fmt(v['capacity'])+' MCM',8,0,muted,94)
                self.text(274,y+18,date(v['date']),9.3,0,ink,128)
                self.text(274,y+32,v['status'],8.5,1,warm if v['status'] in ('Older','Delayed') else teal)
                self.link(408,y+18,v)
                self.text(408,y+32,v['station'],8,0,muted,142)
            else:
                self.text(174,y+23,'No reported value',9,0,muted,148)
            y+=43
        self.rule(y)
        y+=28
        self.text(33,y,'Reading guide',12,1,navy)
        tips=['The newest available report is shown for each field. Different sources may use different dates.',
              'An older value is historical. A missing value is unknown. Only a measured zero appears as 0.',
              'River, canal and spillway flows are separate components. They may cover different periods.',
              'Gauge reference points differ. Storage is a volume, while design capacity is a limit.']
        for line in tips:
            y+=16;self.text(34,y,line,9.3,0,muted,522)
        y+=21
        self.box(33,y,529,91,pale)
        self.text(45,y+20,'Sentinel-2  /  Water at the mapped point',10.5,1,teal)
        scene=d['scene']
        if scene:
            water='Estimate withheld' if scene['water'] is None else fmt(scene['water'])+' km² of water'
            self.text(45,y+39,f"{date(scene['observed'])}    ·    {water} in 4 × 4 km    ·    {scene['coverage']}% classified",9,0,ink,504)
            a=scene.get('extent')
            if a and a['water'] is not None:
                self.text(45,y+55,'Inside the reservoir outline, '+fmt(a['water'])+' km² was classified as water.',9,0,ink,504)
            else:self.text(45,y+55,'No complete, sufficiently clear reservoir area estimate is available.',9,0,ink,500)
        else:self.text(45,y+41,'No satellite scene saved for this location.',9,0,muted)
        self.text(45,y+74,'Nearby water can fall within the window. Surface area alone cannot establish volume or flow.',8.7,0,muted,502)
        y+=113
        if d['coords']:self.text(34,y,'Location   '+'   ·   '.join(f'{n:.5f}° {sfx}' for n,sfx in zip(d['coords'],['N','E'])),9,0,muted)
        self.text(34,y+18,'Prepared from saved observations. The printed time at the top is the download time.',8.8,0,muted)
    def history(self,k,d):
        for field,v in d['metrics'].items():
            if len(v['history'])<2:continue
            self.page(name(k),v['kind']+'  ·  '+v['unit']+'  /  '+v['label']+'  /  '+v['station'],'Observation history')
            pts=v['history'];values=[n for t,n in pts]
            self.box(33,146,529,124,pale)
            start=datetime.fromisoformat(pts[0][0])
            secs=[(datetime.fromisoformat(t)-start).total_seconds() for t,n in pts]
            points=[(54+487*t/max(1,max(secs)),246-76*(n-min(values))/(max(values)-min(values)) if max(values)>min(values) else 205) for t,n in zip(secs,values)]
            self.p.draw_polyline(points,color=blue,width=1.7)
            for point in points:self.p.draw_circle(point,2.6,color=white,fill=teal,width=.6)
            self.text(42,286,date(pts[0][0]),8.5,0,muted)
            self.text(549,286,date(pts[-1][0]),8.5,0,muted,196,True)
            self.header(300,[(44,'Observation time'),(276,v['kind']+' ('+v['unit']+')'),(437,'Source')])
            for i,(t,n) in enumerate(reversed(pts)):
                y=326+21*i
                if i%2==0:self.box(33,y,529,21,pale)
                self.text(44,y+14,date(t),9.2)
                self.text(276,y+14,fmt(n),9.5,1)
                self.link(437,y+14,v,113)
            self.text(33,771,'One series per page. The line connects observations and does not estimate missing readings.',8.8,0,muted)
    def dam_identity(self,x,y,k,width):
        # Keep the complete name, even if it needs a second line. The PIC is
        # always printed, including for reservoirs with the same name.
        title=paragraph(name(k))
        measure=lambda t:self.measure(t,10,1)
        state=s.registry[k]['state']
        if self.measure(k+' · '+state,8.2,0)>width-.2:
            self.text(x,y+13,title,10,1,ink,width)
            self.text(x,y+25,k,8.2,0,muted,width)
            self.text(x,y+38,state,8.2,0,muted,width)
            return
        if measure(title)>width:
            splits=[i for i,ch in enumerate(title) if ch==' '] or [len(title)//2]
            cut=min(splits,key=lambda i:max(measure(title[:i]),measure(title[i:].lstrip())))
            self.text(x,y+13,title[:cut],10,1,ink,width)
            self.text(x,y+25,title[cut:],10,1,ink,width)
        else:
            self.text(x,y+18,title,10,1,ink,width)
        self.text(x,y+38,k+'  ·  '+state,8.2,0,muted,width)
    def collection(self,records):
        total=len(records)
        count=sum(bool(m) for _,m in records)
        pages=(total+ROWS_PER_PAGE-1)//ROWS_PER_PAGE
        for start in range(0,total,ROWS_PER_PAGE):
            batch=records[start:start+ROWS_PER_PAGE]
            end=start+len(batch)
            subtitle=f'Dams {start+1:,}–{end:,} of {total:,}    /    {count:,} with saved readings    /    {total-count:,} without readings'
            self.page('Reservoir readings',subtitle,'Dam directory',pages)
            self.header(146,[(40,'No.'),(70,'Dam / PIC / state'),(229,'Level'),(309,'Storage'),(394,'Inflow'),(478,'Outflow')])
            for j,(k,m) in enumerate(batch):
                y=172+j*46
                if j%2==0:self.box(33,y,529,46,pale)
                self.text(40,y+18,str(start+j+1),8.7,0,muted,28)
                self.dam_identity(70,y,k,153)
                if not m:
                    self.text(229,y+18,'No saved readings',9.4,1,muted)
                    location='  ·  '.join(v for v in [s.registry[k].get('district'),s.registry[k].get('river')] if v)
                    if location:self.text(229,y+34,location,8.4,0,muted,324)
                    continue
                for x,metric in zip([229,309,394,478],['level','storage','inflow','outflow']):
                    v=m.get(metric)
                    if v:
                        self.text(x,y+14,fmt(v['value'])+' '+v['unit'],9.4,1,ink,76)
                        self.text(x,y+26,date(v['date'][:10]),8.3,0,muted,76)
                        self.link(x,y+38,v,75)
                    else:self.text(x,y+19,'—',10,0,muted)
            self.rule(725)
            self.text(34,742,'Dates vary by field. A dash means the measurement is unavailable.',9,1,navy)
            self.text(34,757,'Only reported outflow is shown. Open a site PDF for individual releases, reference levels and times.',8.7,0,muted,525)
            self.text(34,772,'Storage definitions vary by agency. Select a source link to check how it was measured.',8.7,0,muted,525)
            self.flush_page()

slots=threading.BoundedSemaphore(2)
def generate(filename,title,render,*,directory=False):
    if not slots.acquire(False):raise HTTPException(429,'Report queue is busy. Retry shortly.')
    try:
        with s.pdf_guard:
            book=Book(title,directory)
            try:
                render(book)
                data=book.finish()
            finally:
                if not book.doc.is_closed:book.doc.close()
        return Response(data,media_type='application/pdf',headers={'Content-Disposition':f'attachment; filename="{filename}.pdf"','Cache-Control':'no-store'})
    finally:slots.release()
@router.get('/{key}.pdf',response_class=Response)
def one(key:str,history:bool=False):
    data=s.observations_for(key,refresh=False)
    def render(book):
        book.summary(key,data)
        if history:book.history(key,data)
    import re
    filename='JalRakshak-'+re.sub('[^a-zA-Z0-9.-]','-',key)+('-history' if history else '')
    return generate(filename,name(key),render)
class Selection(BaseModel):
    keys:list[str]=Field(min_length=1,max_length=6814)
@router.post('/selection.pdf',response_class=Response)
def many(body:Selection):
    keys=list(dict.fromkeys(body.keys))
    if not all(k in s.registry for k in keys):raise HTTPException(400,'Unknown dam ID')
    cached=s.recent_rows()
    # The filtered directory is authoritative. Missing measurements leave the
    # row in place and must never change the selection or its sort order.
    records=[(k,s.latest(cached[k]) if k in cached else {}) for k in keys]
    response=generate('JalRakshak-reservoirs','Reservoir readings',lambda b:b.collection(records),directory=True)
    response.headers['X-Dam-Count']=str(len(records))
    response.headers['X-Page-Count']=str((len(records)+ROWS_PER_PAGE-1)//ROWS_PER_PAGE)
    return response
