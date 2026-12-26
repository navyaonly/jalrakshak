// GitHub Pages runs without a request server. Read paths relative to the project URL.
'use strict';
window.Published=(()=>{
 let keys,shapes,loader;
 const loadScript=file=>new Promise((ok,fail)=>{
   const el=document.createElement('script');el.src='assets/'+file+'.js';
   el.onload=ok;el.onerror=()=>fail(Error('PDF tools could not load. Try again.'));document.head.append(el)
 });
 const read=async(path,fixed=false)=>{
   const r=await fetch('api/'+path,{cache:fixed?'default':'no-cache',signal:AbortSignal.timeout(30000)});
   if(!r.ok)throw Error('Published file unavailable: '+path);
   return r
 };
 function age(v){
   if(!v)return;
   const timed=v.date.includes('T'),metric=Date.parse(v.date+(timed?'':'T00:00')+'+05:30');
   const hours=(Date.now()-metric)/3600000;
   if(!Number.isFinite(hours)||hours<0)return 'Check date';
   if(v.source==='weekly')return Math.floor(hours/24)<=8?'Weekly':'Older';
   if(!timed)return hours<48?'Daily':'Older';
   return hours<=6?'Recent':hours<=24?'Delayed':'Older'
 }
 async function profile(key){
   if(!keys.has(key)){
     const row=Dams.get(key)||Live.byId(key);
     if(!row)throw Error('Unknown site');
     return {id:key,checks:[],metrics:{},coords:Number.isFinite(row.lat)?[row.lat,row.lon]:null,
       boundary:shapes.has(key),other_level:null,scene:null,station:null}
   }
   const d=await (await read('observations/'+encodeURIComponent(key)+'.json')).json();
   if(d.id!==key)throw Error('Unexpected site');
   for(const v of [...Object.values(d.metrics),d.other_level])if(v)v.status=age(v);
   return d
 }
 async function data(path){
   if(path==='water-index'){
     const w=await (await read('water-index.json',true)).json();
     keys=new Set(w.available);shapes=new Set(w.mapped);return w
   }
   if(path.startsWith('observations/'))return profile(decodeURIComponent(path.slice(13)));
   if(path.startsWith('boundary/')){
     const r=await read(path+'.bin',true);
     const blob=await r.blob();
     return new Response(blob.stream().pipeThrough(new DecompressionStream('gzip'))).json()
   }
   const result=await (await read(path+'.json')).json();
   if(path==='trending'){
     if(Date.now()-Date.parse(result.success)>7200000||!result.success)result.delayed=true;
     for(const v of result.items)v.stories=v.stories.filter(st=>{
       const diff=Date.now()-Date.parse(st.published);return diff>=0&&diff<7*86400000
     })
   }
   if(path==='coverage'){
     for(const f of Object.values(result))for(const v of Object.values(f.values)){
       v[3]=age({date:v[2],source:v[3]==='Weekly'?'weekly':''});
     }
   }
   return result
 }
 async function get(url){
   if(url==='api/latest.csv')return read('latest.csv');
   const path=url.split('?')[0].slice(5);
   return Response.json(await data(path))
 }
 function feedInfo(u,date){
   const lag=Date.now()-Date.parse(u.checked),late=!Number.isFinite(lag)||lag>3*3600000;
   const failed=u.sources.filter(x=>x.overdue||!x.last_ok||x.status==='unavailable').length;
   put('updateTitle',(late?'Snapshot delayed':failed?'Partial coverage':'Last snapshot')+' · '+date(u.checked)+' IST');
   $('updatePanel').classList.toggle('running',!late&&!failed);
   html('updateInfo','<p>Scheduled hourly. This snapshot includes '+count(u.dam_readings)+' registered dams with at least one reading. Each measurement has its own date. In the preceding 24 hours the job checked '+u.station_attempts_24h+' of '+u.stations+' linked CWC sites and '+u.archives_checked_24h+' of '+u.archive_groups+' archived sources.</p>'+
     table(['Feed','Interval','Last attempt (IST)','Last success (IST)','Status'],u.sources.map(x=>[esc(x.source),x.interval_hours+' h',x.attempt?date(x.attempt):'—',x.last_ok?date(x.last_ok):'—',esc(x.overdue?'overdue':x.status)]))+
     '<p>News and satellite checks run during scheduled builds. Satellite passes rotate across '+u.satellite_sites+' saved locations. A new build may contain older measurements. The register and historical tests are fixed editions.</p>');
 }
 async function pdf(url,ids,feedback){
   if(!loader)loader=loadScript('pdf-lib.min').then(()=>loadScript('pdf'));
   try{await loader}catch(e){loader=null;throw e}
   const key=ids?null:decodeURIComponent(url.split('?')[0].split('/').pop().slice(0,-4));
   const history=url.endsWith('history=true');
   const report=ids?await data('coverage'):await profile(key);
   return window.WaterPDF(ids,key,report,history,feedback)
 }
 return {get,pdf,feedInfo}
})();
