'use strict';
// Render the active filter in exact display order. The DOM only contains a single
// page, so take the complete list of IDs from the directory instead.
window.WaterPDF=async(ids,key,values,history,feedback)=>{
 const {PDFDocument,StandardFonts,rgb,PDFString}=window.PDFLib;
 const pdf=await PDFDocument.create(),normal=await pdf.embedFont(StandardFonts.Helvetica),bold=await pdf.embedFont(StandardFonts.HelveticaBold);
 const ink=rgb(.04,.18,.32),blue=rgb(.02,.36,.69),muted=rgb(.29,.39,.5),pale=rgb(.93,.97,1),white=rgb(1,1,1);
 const nice=x=>Number(x).toLocaleString('en-US',{maximumFractionDigits:6});
 const labels=['Water level','Storage','Inflow','Outflow'],fields=['level','storage','inflow','outflow'];
 const time=t=>t?t.replace('T',' ').slice(0,16):'—';
 const repertoire=new Set(normal.getCharacterSet());
 const safe=raw=>Array.from(String(raw??''),c=>repertoire.has(c.codePointAt(0))?c:'?').join('');
 let page;
 function rect(x,y,width,height,color=pale){page.drawRectangle({x,y:842-y-height,width,height,color})}
 function text(x,y,t,size=10,font=normal,color=ink,width=535){
   let str=safe(t,font);
   if(!str)return;
   const len=font.widthOfTextAtSize(str,size);
   if(len>width)size=Math.max(7,size*width/len);
   if(font.widthOfTextAtSize(str,size)>width){
     while(str.length && font.widthOfTextAtSize(str+'…',size)>width)str=str.slice(0,-1);
     str+='…'
   }
   page.drawText(str,{x,y:842-y,size,font,color})
 }
 function source(x,y,r){
   text(x,y,r.label,8,bold,blue,125);
   if(!r.url?.startsWith('https://'))return;
   const box=pdf.context.obj({Type:'Annot',Subtype:'Link',Rect:[x,840-y,x+120,851-y],Border:[0,0,0],
     A:{S:'URI',URI:PDFString.of(r.url)}});
   page.node.addAnnot(pdf.context.register(box))
 }
 function start(title,sub){
   page=pdf.addPage([595,842]);rect(0,0,595,92,ink);
   text(32,26,'JalRakshak    /    Reservoir observations',11,bold,white);
   text(32,57,title,20,bold,white,528);text(32,77,sub,9,normal,white,528);
   rect(32,781,531,1);
   text(32,800,'Observation dates are in IST. A dash means unavailable. Only reported total outflow is shown as outflow.',9,normal,muted);
   text(32,818,'For research use. Check official sources before making safety decisions.',8,normal,muted)
 }
 function rowName(d,x,y,w){
   const words=d.name.split(' ');let a=words.shift()||'';
   while(words.length&&bold.widthOfTextAtSize(a+' '+words[0],9)<=w)a+=' '+words.shift();
   text(x,y,a,9,bold,ink,w);text(x,y+11,words.join(' '),9,bold,ink,w);
   text(x,y+26,d.pic,8,bold,blue,w);text(x,y+37,d.state,8,normal,muted,w)
 }
 let filename;
 if(ids){
   if(!ids.length||ids.length!==new Set(ids).size||!ids.every(k=>Dams.get(k)))throw Error('Selection changed. Refresh the page.');
   filename='JalRakshak-reservoirs.pdf';
   let total=0;
   for(let a=0;a<ids.length;a+=12){
     start('Reservoir readings','Dams '+nice(a+1)+'–'+nice(Math.min(a+12,ids.length))+' of '+nice(ids.length)+'    /    Current filter and order');
     ['#','Dam and code',...labels].forEach((l,i)=>text([33,65,221,308,395,482][i],117,l,10,bold,blue));
     for(const [j,id] of ids.slice(a,a+12).entries()){
       const y=128+j*53,d=Dams.get(id),m=values[id]?.values||{};
       if(j%2===0)rect(30,y,535,53);
       text(33,y+15,++total,8,normal,muted);rowName(d,65,y+12,148);
       if(!Object.keys(m).length){text(221,y+24,'No saved readings',9,normal,muted);continue}
       fields.forEach((f,i)=>{
         const r=m[f],x=221+87*i;
         text(x,y+18,r?nice(r[0])+' '+r[1]:'—',9,bold,ink,80);
         if(r){text(x,y+31,r[2].slice(0,10),8,normal,muted);text(x,y+42,r[2].slice(11,16),8,normal,muted)}
       })
     }
     if(a%120===0){feedback.textContent='Preparing '+nice(total)+' of '+nice(ids.length)+' dams…';await new Promise(r=>setTimeout(r,0))}
   }
   if(total!==ids.length||pdf.getPageCount()!==Math.ceil(total/12))throw Error('Incomplete PDF. Retry.');
 }else{
   const d=Dams.get(key)||Live.byId(key)||registry[key.slice(2)]||{};
   const title=d.name||key,m=values.metrics;
   filename='JalRakshak-'+key+(history?'-history':'')+'.pdf';
   start(title,[key,d.district,d.state].filter(Boolean).join('   /   '));
   text(32,120,'Published readings',15,bold);
   const components=['river','canal','spill'].filter(f=>m[f]);
   const list=[...fields,...components].map((k,i)=>[m[k]?.kind||labels[i],m[k]]);
   if(values.other_level)list.push(['Other gauge reference',values.other_level]);
   for(const [i,[name,r]] of list.entries()){
     const y=137+64*i;
     if(i%2===0)rect(30,y,535,64);
     text(40,y+24,name,11,bold,ink,155);
     if(!r){text(205,y+24,'No reported value',10,normal,muted);continue}
     text(205,y+24,nice(r.value)+' '+r.unit,13,bold,blue,194);text(205,y+43,time(r.date),9,normal,muted);
     source(416,y+24,r);text(416,y+43,r.station,8,normal,muted,140)
   }
   text(32,687,'Check each measurement date and source separately.',11,bold);
   text(32,707,'Levels can use different vertical reference points. MCM means million cubic metres.',9);
   text(32,723,'A canal or river release is only part of total outflow. Components are shown separately.',9);
   if(values.scene)text(32,751,'Sentinel-2 pass    '+time(values.scene.observed)+' IST. Image coverage is not a gauge reading.',9,normal,muted);
   if(history)for(const r of [...Object.values(m),values.other_level].filter(Boolean)){
     const pts=r.history||[];
     if(!pts.length)continue;
     start(title,'Reading history    /    '+r.kind+'    /    '+r.unit);
     text(32,122,r.kind+' ('+r.unit+')',14,bold);source(422,122,r);
     const line=pts.map(p=>p[1]),lo=Math.min(...line),hi=Math.max(...line);
     rect(32,142,530,133);
     const at=str=>Date.parse(str+(str.length===10?'T00:00':'')+'+05:30');
     const ts=pts.map(p=>at(p[0])),scale=(ts.at(-1)-ts[0])||1;
     const xy=i=>({x:49+493*(ts[i]-ts[0])/scale,y:842-254+(hi===lo?46:(line[i]-lo)*94/(hi-lo))});
     for(let i=0;i<line.length;i++){
       if(i)page.drawLine({start:xy(i-1),end:xy(i),thickness:1.5,color:blue});
       page.drawCircle({...xy(i),size:2.6,color:blue})
     }
     text(32,296,'Minimum   '+nice(lo)+'    /    Maximum   '+nice(hi)+'    /    '+pts.length+' observations',10,bold,blue);
     text(39,325,'Date and time (IST)',10,bold);text(300,325,'Value ('+r.unit+')',10,bold);
     pts.forEach(([t,v],i)=>{const y=346+i*21;if(i%2===0)rect(32,y-14,530,21);text(39,y,time(t),10);text(300,y,nice(v),10,bold)})
   }
 }
 const pages=pdf.getPageCount();
 pdf.getPages().forEach((p,i)=>{page=p;text(465,818,'Page '+(i+1)+' of '+pages,9,bold,blue)});
 pdf.setTitle('JalRakshak | Reservoir readings');pdf.setAuthor('JalRakshak');
 return new Response(await pdf.save(),{headers:{'Content-Type':'application/pdf','Content-Disposition':'attachment; filename="'+filename+'"',
   'X-Page-Count':String(pages),'X-Dam-Count':String(ids?.length||1)}})
};
