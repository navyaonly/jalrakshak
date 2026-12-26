'use strict';
// The browser never deserializes Python objects. Each tree is a list of numeric nodes.
const RiverModel=(()=>{
 const hour=3600000,ist=19800000;
 function fields(line){
   if(!line.includes('"'))return line.split(',');
   const row=[];let token='',quoted=false;
   for(let i=0;i<line.length;i++){const ch=line[i];if(ch==='"'){if(quoted&&line[i+1]==='"'){i++;token+='"'}else quoted=!quoted}else if(ch===','&&!quoted){row.push(token);token=''}else token+=ch}
   if(quoted)throw Error('Unexpected quote in the CSV.');return [...row,token]
 }
 function parse(text,model,registry){
   const data={},ids=Object.keys(model.limits);
   for(const id of ids)data[id]=new Map();
   const lines=text.replace(/^\uFEFF/,'').trim().split(/\r?\n/);
   const columns=fields(lines.shift()).map(c=>c.trim()),simple=columns.join(',')==='station_id,time_ist,level_m';
   const official=columns[1]==='Station'&&columns[2]==='Agency'&&columns[15]==='Local River'&&columns[21]==='Data Acquisition Time'&&columns[22]==='River Water Level Manual Hourly (meter)';
   if(!simple&&!official)throw Error('Use the example header or the original CWC manual hourly download.');
   let latest=-Infinity;
   for(const line of lines){
    if(!line.trim())continue;
    const r=fields(line);let id,t,x;
    if(simple){if(r.length!==3)throw Error('Each row must have three fields.');[id,t,x]=r.map(v=>v.trim());if(!ids.includes(id))throw Error('Check the station ID against the sample file.')}
    else{
     id=ids.find(k=>registry[k].name===r[1]&&r[2]==='CWC'&&Math.abs(+r[16]-registry[k].lat)<.00005&&Math.abs(+r[17]-registry[k].lon)<.00005);
     if(!id)continue;
     t=(r[21]||'').replace(/^(\d\d)-(\d\d)-(\d{4}) /,'$3-$2-$1 ');x=(r[22]||'').trim();
    }
    const dt=Date.parse(t.replace(' ','T')+'Z');
    if(!/^\d{4}-\d\d-\d\d \d\d:00$/.test(t)||!Number.isFinite(dt)||new Date(dt).toISOString().slice(0,16).replace('T',' ')!==t){
       if(official)continue;
       throw Error('Use YYYY-MM-DD HH:00 in IST for each timestamp.');
    }
    const v=/^[0-9]+(\.[0-9]+)?$/.test(x)?Number(x):NaN;
    const m=data[id];m.set(dt,m.has(dt)&&m.get(dt)!==v?NaN:v);
    if(id===model.key)latest=Math.max(latest,dt)
   }
   if(!Number.isFinite(latest))throw Error('No exact hourly readings found for this station.');
   return {latest,data}
 }
 function features(h,u){
   const diff=(f,k)=>f(0)-f(k);
   const x={now:h(0),h1:h(1),h3:h(3),h6:h(6)};
   for(const lag of [1,2,3,6,12,24])x['change'+lag]=diff(h,lag);
   x.acceleration=x.change1-x.change3/3;
   const recent=Array.from({length:6},(_,i)=>h(i)-h(i+1)).filter(Number.isFinite);
   const mean=recent.reduce((a,b)=>a+b,0)/recent.length;
   x.volatility=recent.length>=3?Math.sqrt(recent.reduce((a,b)=>a+(b-mean)**2,0)/(recent.length-1)):NaN;
   x.volatility=Math.round(x.volatility*1e5)/1e5;
   const week=Array.from({length:168},(_,i)=>h(i)).filter(Number.isFinite).sort((a,b)=>a-b),n=week.length;
   x.week=n>=12?h(0)-(week[Math.floor(n/2)]+week[Math.floor((n-1)/2)])/2:NaN;
   if(u){x.upstream=u(0);for(const lag of [1,3,6,12,18,24])x['up'+lag]=diff(u,lag)}
   return x
 }
 function predict(model,x){
   const z=model.features.map(k=>x[k]);let delta=model.base;
   for(const tree of model.trees){
     let node=tree[0];
     while(node.length>1){let [i,t,l,r,missingLeft]=node;node=tree[(!Number.isFinite(z[i])?missingLeft:z[i]<=t)?l:r]}
     delta+=node[0];
   }
   return x.now+delta
 }
 function run(text,model,registry,now=Date.now()){
   const {data,latest}=parse(text,model,registry);
   const age=(now+ist-latest)/hour;
   if(age<0)throw Error('The newest input is in the future. Check the device clock and IST timestamps.');
   if(latest<Date.UTC(2026,0,1))throw Error('Use observations from 2026 onward to avoid the fitting period.');
   const ids=Object.keys(data);
   const reader=id=>i=>{const v=data[id].get(latest-hour*i);return v>=model.limits[id][0]&&v<=model.limits[id][1]?v:NaN};
   for(const id of ids){
     const s=reader(id);
     if([0,1,3,6].some(i=>!Number.isFinite(s(i))))throw Error('Missing, conflicting or suspect readings at '+registry[id].name+'. Check the latest hour and 1, 3 and 6 hours before it.');
     const support=model.support[id];
     if([0,1,3,6].some(i=>s(i)<support[0]||s(i)>support[1]))throw Error('A core level falls outside the training range at '+registry[id].name+'. Estimate withheld.');
   }
   const f=features(reader(model.key),ids.length>1?reader(ids.find(id=>id!==model.key)):null);
   const v=predict(model,f),bounds=model.support[model.key];
   if(!Number.isFinite(v)||v<bounds[0]||v>bounds[1])throw Error('The estimate is outside the fitted range. Estimate withheld.');
   return {latest,age,estimate:v,last:f.now,missing:model.features.filter(k=>!Number.isFinite(f[k])).length}
 }
 return {run,predict,features,parse}
})();
if(typeof module!=='undefined')module.exports=RiverModel;

// Flow follows the perspective of the spillway. All coordinates are in the artwork's native size.
(()=>{
 const canvas=document.getElementById('flow'),ctx=canvas.getContext('2d'),control=document.getElementById('motion');
 const reduce=matchMedia('(prefers-reduced-motion: reduce)');
 let ready=false,moving=!reduce.matches,visible=false,frame=0,last=0,sec=0;
 try{if(sessionStorage.getItem('motion')==='off')moving=false}catch{}
 const tau=2*Math.PI,rand=Math.random;
 const density=innerWidth<760||navigator.hardwareConcurrency<=4 ? .52 : .85;
 const chutes=[[1246,427,39,82],[1325,412,44,84],[1414,397,50,85],[1509,380,55,88],[1614,361,58,90],[1726,342,65,92],[1850,322,66,94]];
 const jets=chutes.flatMap(([cx,y,w,reach])=>Array.from({length:Math.round(86*density)},()=>{
   const dx=(rand()-.5)*w,depth=(562-y)*(rand()*.18+.82);
   return {x:cx+dx,y:y-dx*.16,reach:reach+rand()*22-11,depth,phase:rand(),speed:.75+rand()*.7,length:.06+rand()*.17,width:.8+rand()*4.5,shade:rand()}
 }));
 const bubbles=Array.from({length:Math.round(310*density)},()=>({x:1140+rand()*670,y:545+rand()*30,seed:rand(),speed:.5+rand()*1.1,mass:rand()*2.4+.45,drift:rand()*120-76,h:rand()*42+9}));
 const mist=Array.from({length:Math.round(60*density)},()=>({x:905+rand()*899,y:565+rand()*16,seed:rand(),r:rand()*55+34,speed:.12+rand()*.32}));
 const spark=Array.from({length:Math.round(370*density)},()=>({x:rand()*1990,y:rand(),seed:rand(),speed:.25+rand()*.65,l:5+rand()*45}));
 const puff=document.createElement('canvas');puff.width=puff.height=160;
 const c=puff.getContext('2d'),grad=c.createRadialGradient(80,80,0,80,80,80);
 grad.addColorStop(0,'#ffffff');grad.addColorStop(.5,'#e8fbff88');grad.addColorStop(1,'#e0f4ff00');c.fillStyle=grad;c.fillRect(0,0,160,160);
 function size(){
  const rect=canvas.getBoundingClientRect(),ratio=Math.min(devicePixelRatio||1,1.7);
  canvas.width=Math.max(1,Math.round(rect.width*ratio));canvas.height=Math.max(1,Math.round(rect.height*ratio));
  ctx.setTransform(canvas.width/2172,0,0,canvas.height/724,0,0);
  if(visible&&ready)draw(sec)
 }
 function draw(t){
  ctx.clearRect(0,0,2172,724);ctx.lineCap='round';
  for(const j of jets){
   let p=(t*j.speed+j.phase)%1,b=Math.min(1,p+j.length),a=Math.min(p,.999);
   ctx.globalAlpha=Math.sin(Math.PI*a)*(.17+j.shade*.57);
   ctx.strokeStyle=j.shade<.24?'#4fbcff':'#fff';ctx.lineWidth=j.width*(.5+p);
   ctx.beginPath();ctx.moveTo(j.x-j.reach*a,j.y+j.depth*a*a);
   ctx.quadraticCurveTo(j.x-j.reach*(a+b)/2,j.y+j.depth*a*b,j.x-j.reach*b,j.y+j.depth*b*b);ctx.stroke();
  }
  ctx.fillStyle='#fff';
  for(const b of bubbles){
   const p=(b.seed+t*b.speed)%1;
   ctx.globalAlpha=Math.sin(Math.PI*p)*.85;
   ctx.beginPath();ctx.arc(b.x+b.drift*p,b.y-4*b.h*p*(1-p),b.mass,0,tau);ctx.fill()
  }
  for(const m of mist){
   const p=(t*m.speed+m.seed)%1,r=m.r*(.9+p*.8);
   ctx.globalAlpha=Math.sin(Math.PI*p)*.32;
   ctx.drawImage(puff,m.x-p*72-r,m.y-r*.6-p*45,2*r,r*1.1)
  }
  for(const s of spark){
   const p=(s.seed+t*s.speed)%1,y=585+s.y*105+4*Math.sin(t*1.8+s.x);
   const x=s.x-p*(28+96*s.y),len=s.l*(.3+s.y)*Math.sin(p*Math.PI);
   if(x>1960-(y-585)*1.5)continue;
   ctx.globalAlpha=Math.pow(Math.sin(p*Math.PI),3)*.85;ctx.lineWidth=1+s.y*2;
   ctx.strokeStyle=s.seed>.4?'#f0ffff':'#2ddfff';
   ctx.beginPath();ctx.moveTo(x,y);ctx.quadraticCurveTo(x+len/2,y+Math.sin(x)*2,x+len,y-1);ctx.stroke();
   if(s.seed>.94&&p>.38&&p<.62){ctx.globalAlpha=Math.sin((p-.38)/.24*Math.PI);ctx.lineWidth=2;ctx.beginPath();ctx.moveTo(x+len/2,y-5);ctx.lineTo(x+len/2,y+5);ctx.stroke()}
  }
  ctx.globalAlpha=1
 }
 function next(now){
  if(now-last>=32){sec+=Math.min(.065,(now-last)/1000);last=now;draw(sec)}
  frame=requestAnimationFrame(next)
 }
 function sync(){
  cancelAnimationFrame(frame);
  if(ready&&moving&&visible&&!document.hidden){last=performance.now();frame=requestAnimationFrame(next)}
  control.querySelector('use').setAttribute('href',moving?'#i-pause':'#i-play');
  control.title=(moving?'Pause':'Play')+' water animation';control.setAttribute('aria-label',control.title);
  document.body.classList.toggle('still',!moving)
 }
 window.addEventListener('catalog-ready',()=>{ready=true;sync()},{once:true});
 control.onclick=()=>{moving=!moving;sync();try{sessionStorage.setItem('motion',moving?'on':'off')}catch{}};
 reduce.addEventListener('change',()=>{moving=!reduce.matches;sync()});
 document.addEventListener('visibilitychange',sync);
 new ResizeObserver(size).observe(canvas);
 new IntersectionObserver(([entry])=>{visible=entry.isIntersecting;sync()}).observe(canvas);
 sync()
})();

'use strict';
const $=id=>document.getElementById(id), put=(id,str)=>$(id).textContent=str, html=(id,str)=>$(id).innerHTML=str;
const esc=s=>String(s??'').replaceAll('&','&amp;').replaceAll('<','&lt;').replaceAll('>','&gt;').replaceAll('"','&quot;');
const fmt=(n,d=2)=>n==null?'—':Number(n).toLocaleString('en-US',{minimumFractionDigits:d,maximumFractionDigits:d}), count=n=>fmt(n,0);
const pilot='cwc0f43704266b7',up='cwc56f2b0c91f7a',start=Date.UTC(2026,0,1),hr=3600000;
const time=h=>new Date(start+hr*h),stamp=h=>time(h).toISOString().slice(0,16).replace('T',' ');
const nice=(h,clock=true)=>time(h).toLocaleString('en-GB',{timeZone:'UTC',day:'2-digit',month:'short',year:'numeric',...(clock?{hour:'2-digit',minute:'2-digit'}:{})});
const stationTime=s=>nice((Date.parse(s.replace(' ','T')+'Z')-start)/hr);
const gauge=s=>s.src==='Rajasthan SW'?'Rajasthan SW':s.river&&s.river!=='nan'&&s.river!=='-'?s.river:s.basin;
const table=(heads,rows)=>'<div class="scroll"><table><thead><tr>'+heads.map(v=>'<th>'+v+'</th>').join('')+'</tr></thead><tbody>'+rows.map(r=>'<tr>'+r.map(v=>'<td>'+v+'</td>').join('')+'</tr>').join('')+'</tbody></table></div>';
const nav=(p='overview',key=site.id)=>'#'+p+'/'+key;
const icon=name=>'<svg aria-hidden="true" class="i"><use href="#i-'+name+'"/></svg>';
const links=()=>'<div class="shortcuts"><a href="'+nav('tests',pilot)+'">Akhuapada</a><a href="'+nav('tests',up)+'">Anandpur</a><a href="'+nav('tests','jodhpur')+'">Jodhpur</a></div>';
function river(s){
 const g=s.river;
 if(!g||g==='Rajasthan SW'||g==='Rajasthan'||g==='-'||g==='nan')return '';
 return /river|dam|reservoir|canal|nala|tank|lake|barrage/i.test(g)?g:g+' River'
}
const placeText=s=>[s.district,s.state].filter(x=>x&&x!=='-'&&x.toLowerCase()!=='nan').join(', ');
function stationTitle(s){
 const r=river(s);
 if(!r||/dam|reservoir|tank|lake|barrage/i.test(s.name)||s.name.toLowerCase().includes(s.river.toLowerCase()))return esc(s.name);
 return esc(r)+' <span>at '+esc(s.name)+'</span>'
}
function resultHint(s){return [river(s),placeText(s)].filter(Boolean).join(' · ')}
function fixSearch(t){return t.normalize('NFD').toLowerCase().replace(/[^a-z0-9\u0900-\u097f]+/g,' ').trim().replace(/\bdams\b/g,'dam').replace(/\brivers\b/g,'river')}
function matches(q){
 const t=fixSearch(q);if(!t)return sites;
 const words=t.split(/\s+/);
 const rank=s=>s.simple===t?0:s.simple.startsWith(t)?1:fixSearch(s.river)===t?2:fixSearch(s.district)===t?3:4;
 return sites.filter(s=>words.every(w=>s.search.includes(w))).sort((a,b)=>rank(a)-rank(b))
}
const baseText='See how much rain is expected near this station. This is a separate weather forecast.';
let networkMetrics,highlight=-1,suggestions=[],mode='overview',toStation=false,inferenceToken=0;
let registry,sites,site,payload,map,markers,selected,chart,view,ix=0,period=168,version=0,page=0,weatherToken=0,terrain,score,weatherSite;
const jumpIndex=k=>{const r=payload.rows, metric=a=>k==='rise'?a[2]-a[1]:k==='worst'?Math.abs(a[2]-a[3]):a[2];return k==='last'?r.length-1:r.reduce((m,a,i)=>metric(a)>metric(r[m])?i:m,0)};
async function get(url){
 if(window.Published && (String(url).startsWith('/api/')||url==='api/latest.csv'))return window.Published.get(url);
 const api=String(url).startsWith('/api/');
 const res=await fetch(url,api?{signal:AbortSignal.timeout(url==='/api/coverage'?12000:30000),cache:'no-store'}:{});
 if(!res.ok)throw Error('Missing '+url);
 return res
}
async function unpack(key){
 const buf=await (await get('data/'+key+'.bin')).arrayBuffer();
 if(new Uint8Array(buf)[0]!==31)return JSON.parse(new TextDecoder().decode(buf));
 return new Response(new Blob([buf]).stream().pipeThrough(new DecompressionStream('gzip'))).json()
}
function fail(e){$('loading').hidden=true;$('error').hidden=false;put('error','This view could not be loaded. Refresh the page or open it in a recent browser. '+e.message);console.error(e)}
function hideSuggestions(){
 $('suggest').hidden=true;$('find').setAttribute('aria-expanded','false');$('find').removeAttribute('aria-activedescendant');highlight=-1
}
function resultSets(q){
 const stations=matches(q),dams=Dams.find(q),water=Live.find(q);
 const exactDam=dams[0]&&DamSearch.exact(dams[0],q);
 const exactStation=stations[0]?.simple===fixSearch(q);
 const preferDam=!!(exactDam||(/^(all )?(indian )?dams?$/i.test(q))||(!exactStation&&dams.length&&(!stations.length||/\bdams?\b/i.test(q)||fixSearch(dams[0].name).startsWith(fixSearch(q)))));
 const preferWater=water[0]?.custom||!!water.length&&!exactDam&&!exactStation&&(Live.exact(water[0],q)||(!preferDam&&!stations.length)||(/lake|pond|sagar|talab|lagoon/i.test(q)&&!preferDam));
 return {stations,dams,water,exactDam,exactStation,preferDam,preferWater};
}
function pick(s){if(!s)return;if(s.wid)Live.open(s);else if(s.pic)Dams.open(s);else selectStation(s.id)}
function drawSuggestions(){
 if(!sites||$('find').disabled)return;
 const q=$('find').value.trim(),{stations,dams,water,preferDam,preferWater}=resultSets(q);
 const groups=(preferWater?[water,dams,stations]:preferDam?[dams,water,stations]:[stations,water,dams]).filter(g=>g.length);
 suggestions=q?groups.flatMap((g,i)=>g.slice(0,i?1:6-groups.length)):
   [Dams.get('TN12HH0005'),Dams.get('GJ04VH0630'),Live.byId('g1273640'),Dams.get('RA11HH0039'),Dams.get('UA34VH0012')].filter(Boolean);
 const damLabel=count(dams.length)+(dams.length===1?' dam':' dams');
 const stationLabel=count(stations.length)+(stations.length===1?' station':' stations');
 put('resultLabel',!q?'Try a dam or station':suggestions.length?damLabel+' · '+count(water.length)+' water features · '+stationLabel:'No matches. Try another spelling or lat, lon.');
 html('matches',suggestions.map((s,i)=>{
   const hint=s.wid?Live.hint(s):s.pic?Dams.place(s)+Dams.extraId(s)+' · '+(Live.filter(s.pic,'reported')?'Readings available':s.status):resultHint(s);
   return '<div role="option" aria-selected="false" id="suggestion'+i+'" data-idx="'+i+'">'+icon('location')+'<div><strong>'+esc(s.name)+'</strong><small>'+esc(hint)+'</small></div><span class="recordType">'+(s.pic?'Dam':s.wid?'Water':'Station')+'</span></div>'
 }).join(''));
 put('allMatches',q&&dams.length?'View '+damLabel:'Browse dams');
 put('stationMatches',q&&stations.length?'View '+stationLabel:'Browse stations');
 $('allMatches').dataset.query=dams.length?q:'';
 $('stationMatches').dataset.query=stations.length?q:'';
 $('waterMatches').onclick=()=>Live.browse(water.length?q:'');
 $('suggest').hidden=false;$('find').setAttribute('aria-expanded','true');$('find').removeAttribute('aria-activedescendant');highlight=-1;
}
$('find').oninput=$('find').onfocus=drawSuggestions;
$('find').onclick=()=>{if($('suggest').hidden)drawSuggestions()};
$('find').onkeydown=e=>{
 if(e.key==='Escape')hideSuggestions();
 if(!['ArrowUp','ArrowDown'].includes(e.key))return;
 e.preventDefault();if($('suggest').hidden)drawSuggestions();if(!suggestions.length)return;
 highlight=highlight<0?(e.key==='ArrowDown'?0:suggestions.length-1):(highlight+(e.key==='ArrowDown'?1:-1)+suggestions.length)%suggestions.length;
 [...$('matches').children].forEach((el,i)=>el.setAttribute('aria-selected',i===highlight));
 const active=$('matches').children[highlight];$('find').setAttribute('aria-activedescendant',active.id);active.scrollIntoView({block:'nearest'})
};
$('matches').onclick=e=>{const o=e.target.closest('[data-idx]');if(o)pick(suggestions[Number(o.dataset.idx)])};
$('finder').onsubmit=e=>{
 e.preventDefault();if(!sites||$('find').disabled)return;
 if(highlight>=0)return pick(suggestions[highlight]);
 const q=$('find').value.trim();
 if(!q)return Dams.browse();
 const {stations,dams,water,exactDam,exactStation,preferDam,preferWater}=resultSets(q);
 if(preferWater){if(water.length===1||(Live.exact(water[0],q)&&!Live.exact(water[1],q)))return pick(water[0]);return Live.browse(q)}
 if(preferDam){
   if(dams.length===1||(exactDam&&!DamSearch.exact(dams[1],q)))return pick(dams[0]);
   Dams.browse(q)
 }else if(stations.length===1||(exactStation&&stations[1]?.simple!==stations[0].simple))pick(stations[0]);
 else if(stations.length)openDirectory(q);
 else drawSuggestions()
};
$('allMatches').onclick=()=>Dams.browse($('allMatches').dataset.query);
$('stationMatches').onclick=()=>openDirectory($('stationMatches').dataset.query);
function menu(open){
 $('navigation').classList.toggle('open',open);$('menu').setAttribute('aria-expanded',open);
 $('menu').setAttribute('aria-label',open?'Close menu':'Open menu');html('menu',icon(open?'close':'menu'))
}
$('menu').onclick=()=>menu(!$('navigation').classList.contains('open'));
document.addEventListener('pointerdown',e=>{if(!e.target.closest('.lookup'))hideSuggestions();if(!e.target.closest('header'))menu(false)});
document.addEventListener('focusin',e=>{if(!e.target.closest('.lookup'))hideSuggestions()});
document.addEventListener('keydown',e=>{
 if(e.key==='Escape'){hideSuggestions();menu(false)}
 if(e.key==='/'&&sites&&!/INPUT|SELECT|TEXTAREA/.test(e.target.tagName)){e.preventDefault();if(document.body.classList.contains('home'))$('find').focus();else if(view==='water'){$('waterQ')?.focus()}else if(view==='network')$('q').focus();else if(view==='dams'){if($('damBrowse').hidden)Dams.browse();else $('damQuery').focus()}else openDirectory()}
});
function go(p='overview',key=site.id){if(location.hash!==nav(p,key))location.hash=nav(p,key);else route().catch(fail)}
function openDirectory(q='',kind='',returnTo='overview'){
 if(!sites)return;mode=returnTo;page=0;$('q').value=q;$('state').value='';$('kind').value=kind;go('network')
}
function selectStation(key,p='overview'){
 hideSuggestions();$('find').value='';toStation=p==='overview';go(p,key)
}
document.addEventListener('click',e=>{
 const a=e.target.closest('a');if(!a||!a.hash||!sites||a.origin!==location.origin)return;
 if(!a.hash.match(/^#(network|method|overview|tests)/))return;
 e.preventDefault();menu(false);const [dest,k]=a.hash.slice(1).split('/');
 if(dest==='overview'&&a.dataset.view){location.hash='#overview';return}
 if(dest==='network')openDirectory();
 else if(dest==='overview'&&!a.dataset.view)selectStation(k||site.id);
 else go(dest,k||site.id)
});
async function route(){
 const [path,query]=location.hash.substring(1).split('?');
 const [section,id]=path.split('/');
 const key=Object.hasOwn(registry,id)?id:site?.id||pilot;
 Live.stop();
 const token=++version;
 view=['overview','network','dams','tests','method','water'].includes(section)?section:'overview';
 const front=view==='overview'&&!id;
 document.body.classList.toggle('home',front);
 $('front').hidden=!front;
 if(front)Live.home();
 $('error').hidden=true;$('app').hidden=false;
 menu(false);hideSuggestions();inferenceToken++;if($('explanation').open)$('explanation').close();
 if(site?.id!==key){
   site=registry[key];payload=null;weatherToken++;$('loadWeather').disabled=false;html('weather','');put('wtime',baseText)
 }
 for(const p of ['overview','network','dams','tests','method','water'])$(p).hidden=p!==view||p==='overview'&&(!payload&&!!site.method);
 document.querySelectorAll('[data-view]').forEach(a=>{
   const p=a.dataset.view;a.href=['water','dams','overview'].includes(p)?'#'+p:nav(p);a.classList.toggle('active',p===view);
   if(p===view)a.setAttribute('aria-current','page');else a.removeAttribute('aria-current')
 });
 const scrollToStation=toStation&&view==='overview';toStation=false;
 if(!scrollToStation)window.scrollTo(0,0);
 if(!front&&!payload&&site.method&&['overview','tests'].includes(view)){
   $(view).hidden=true;$('loading').hidden=false;
   const d=await unpack(site.id);if(token!==version)return;
   payload=d;ix=jumpIndex('peak');$('jump').value='peak';
   $('slide').max=d.rows.length-1;
   const days=[...new Set(d.rows.map(r=>stamp(r[0]+6).slice(0,10)))];
   html('date',days.map(day=>'<option value="'+day+'">'+nice((Date.parse(day+'T00:00Z')-start)/hr,false)+'</option>').join(''));
 }
 if(token!==version)return;
 $('loading').hidden=true;$(view).hidden=false;
 if(front){$('overview').hidden=true;document.title='JalRakshak · India water monitoring';return}
 if(view==='water'){document.title=Live.render(id,new URLSearchParams(query))+' | JalRakshak';return}
 if(view==='overview'){
   overview();Live.show('stationLive','s-'+site.id);
   if(scrollToStation){$('selected').focus({preventScroll:true});$('selected').scrollIntoView({block:'start',behavior:matchMedia('(prefers-reduced-motion: reduce)').matches?'instant':'smooth'})}
 }
 if(view==='tests')tests();
 if(view==='network')directory();
 const damsTitle=view==='dams'?Dams.render(id,new URLSearchParams(query)):'';
 document.title=({dams:damsTitle,network:'Stations',method:'How it works',overview:site.name,tests:'Accuracy · '+site.name})[view]+' | JalRakshak'
}
const levelScene='<svg class="scene" aria-hidden="true" viewBox="0 0 400 176" preserveAspectRatio="none"><defs><linearGradient id="rise" x1="0" x2=".7" y1=".55" y2="1"><stop stop-color="#4fefff"/><stop offset="1" stop-color="#19abff"/></linearGradient></defs><g fill="url(#rise)"><path opacity=".32" d="M0 159C195 207 271 68 400 78V176H0Z"/><path opacity=".37" d="M0 162C140 196 256 143 400 51V176H0Z"/><path opacity=".54" d="M0 164Q141 187 229 142T400 107V176H0Z"/><path opacity=".75" d="M150 176Q276 130 400 131V176Z"/></g><g opacity=".9" stroke="#fff" stroke-linecap="round" stroke-width="2"><path d="M345 30v110m0-110h-22m22 14h-12m12 14h-22m22 14h-12m12 14h-22m22 14h-12m12 14h-22m22 14h-12"/></g><path d="M258 128Q326 86 400 86" stroke="#bffaff" stroke-width="1.7" fill="none" opacity=".94"/><circle fill="#fff" cx="345" cy="94" r="5"/><circle fill="none" stroke="#fff" opacity=".6" cx="345" cy="94" r="10"/></svg>';
function picture(type){
 let content;
 if(type==='target')content='<g transform="translate(69 64) rotate(-18)"><circle r="43" fill="#eaf2ff"/><circle r="33" stroke="#aecbff" fill="#f5faff" stroke-width="7"/><circle r="19" stroke="#659fff" fill="#e6f1ff" stroke-width="7"/><circle r="8" fill="#005eea"/><path d="M0-50v18M0 50V32M50 0H32M-50 0h18" stroke="#186bfb" stroke-width="3.5" stroke-linecap="round"/></g>';
 else{
 const points=type==='up'?'M26 83 54 56 68 69 103 32m-19 1 19-1-1 19':type==='down'?'M26 36 54 63 68 50 103 87m-19-1 19 1-1-19':'M25 61H104';
 content='<defs><linearGradient id="shift" gradientUnits="userSpaceOnUse" x1="23" x2="105" y1="30" y2="83"><stop stop-color="#86d6ff"/><stop offset="1" stop-color="#2076ff"/></linearGradient></defs><circle r="46" cx="67" cy="65" fill="#eaf7ff"/><path d="M15 89q13-9 26 0t26 0 26 0 26 0v9q-13-9-26 0t-26 0-26 0-26 0Z" fill="#77c7ff"/><path d="M23 104q10-6 23 0t23 0 23 0 21 0" stroke="#bceaff" stroke-width="5" stroke-linecap="round" fill="none"/><path d="'+points+'" stroke="url(#shift)" stroke-width="8" stroke-linecap="round" stroke-linejoin="round" fill="none"/>';
 }
 return '<svg class="scene" aria-hidden="true" viewBox="0 0 142 135">'+content+'</svg>'
}
function card(label,value,detail,pic=''){return '<div class="card">'+pic+'<div class="label">'+label+'<button class="explain" aria-label="Explain '+label.toLowerCase()+'">'+icon('info')+'</button></div><div class="number">'+value+'</div><small>'+detail+'</small></div>'}
function overview(){
 const s=site,d=s.change,info=payload?.info;
 put('place',placeText(s));html('title',stationTitle(s));
 html('when',icon('clock')+'<span>Archive · '+stationTime(s.date)+' IST</span>');
 $('replay').hidden=!info;$('noModel').hidden=!!info;
 const change=d===null?'No data':d===0?'No change':(d>0?'Up ':'Down ')+fmt(Math.abs(d),Number.isInteger(d)?0:2)+' <span>cm</span>';
 html('kpis',card('Last archived level',fmt(s.level)+' <span>m</span>','Measured at this station',levelScene)+
 card('Change in 24 hours',change,d===null?'Earlier reading missing':'From '+fmt(s.level-d/100)+' m a day earlier',d===null?'':picture(d>0?'up':d<0?'down':'steady'))+
 (info?card('Average prediction error',fmt(s.mae)+' <span>cm</span>','<a href="'+nav('tests')+'">Based on '+count(s.n)+' past tests</a>',picture('target')):card('Past predictions','Unavailable','<a href="#method">Why some stations lack tests</a>')));
 resetInference();if(info)replay();
 put('coords',s.lat.toFixed(5)+'° N  ·  '+s.lon.toFixed(5)+'° E');
 $('source').href=s.url||'https://nwdp.nwic.gov.in/';put('source','Download readings from '+(s.src==='Rajasthan SW'?'Rajasthan SW':'the Central Water Commission'));
 showMap()
}
function replay(){
 const rows=payload.rows, info=payload.info, r=rows[ix], h=r[0]+6;
 $('slide').value=ix;$('prev').disabled=!ix;$('next').disabled=ix===rows.length-1;
 put('clock',nice(h)+' IST');
 put('origin','Six hours earlier, the water level was '+fmt(r[1])+' m. The prediction was '+(Math.abs(r[2]-r[3])<.0005?'within 1 mm of the reading.':fmt(100*Math.abs(r[2]-r[3]),1)+' cm too '+(r[3]>r[2]?'high.':'low.')));
 html('values',[['Measured',fmt(r[2])+' m'],['Predicted',fmt(r[3],3)+' m'],['Difference',fmt(100*Math.abs(r[2]-r[3]),1)+' cm']].map(([label,v])=>'<div>'+label+'<b>'+v+'</b></div>').join(''));
 $('date').value=stamp(h).slice(0,10);setHours();$('time').value=ix;
 $('flag').hidden=!r[4];put('flag','Use this reading with care. The level changed sharply or matched an unusual value seen before.');
 const left=Math.max(rows[0][0]+6,Math.min(h-Math.floor(period/2),rows.at(-1)[0]+7-period)),right=left+period-1;
 const windowRows=rows.filter(a=>a[0]+6>=left&&a[0]+6<=right), data=new Map(windowRows.map(a=>[a[0]+6,a]));
 put('span',nice(left,false)+' – '+nice(right,false)+' · Height in metres');
 const labels=Array.from({length:period},(_,i)=>left+i);
 const sets=[['Measured',2,'#0967ef'],['Predicted',3,'#ac50c9']].map(([label,key,col],i)=>({label,data:labels.map(l=>data.get(l)?.[key]??null),borderColor:col,borderDash:i?[6,4]:[],backgroundColor:i?'transparent':function(context){const c=context.chart.ctx,g=c.createLinearGradient(0,0,0,245);g.addColorStop(0,'#108bff52');g.addColorStop(1,'#1ca5ff08');return g},fill:!i,borderWidth:2.3,pointRadius:labels.map(l=>l===h?4:data.has(l-1)||data.has(l+1)?0:2),pointBackgroundColor:col,pointHoverRadius:4,spanGaps:false}));
 const q=info.thresholds?.[0]?.m;
 const max=Math.max(...windowRows.map(a=>Math.max(a[2],a[3]))), min=Math.min(...windowRows.map(a=>Math.min(a[2],a[3])));
 const show=q!=null&&q<max+.2&&q>min-.2;
 $('thresholdKey').hidden=!show;put('thresholdKey',show?'Past warning level ('+q+' m)':'');
 if(show)sets.push({label:'Reference',data:labels.map(()=>q),pointRadius:0,borderColor:'#cf841c',borderWidth:1.5,borderDash:[3,3]});
 if(chart)chart.destroy();
 chart=new Chart($('plot'),{type:'line',data:{labels,datasets:sets},plugins:[{id:'cursor',beforeDatasetsDraw(c){const x=c.scales.x.getPixelForValue(h-left);const ctx=c.ctx;ctx.save();ctx.strokeStyle='#91a9af';ctx.setLineDash([3,4]);ctx.beginPath();ctx.moveTo(x,c.chartArea.top);ctx.lineTo(x,c.chartArea.bottom);ctx.stroke();ctx.restore()}}],options:{
 animation:false,maintainAspectRatio:false,interaction:{mode:'index',intersect:false},onClick(e,items,c){const val=labels[c.scales.x.getValueForPixel(e.x)];if(data.has(val))choose(rows.indexOf(data.get(val)))},
 plugins:{legend:{display:false},tooltip:{filter:p=>p.datasetIndex<2,callbacks:{title:points=>points.length?nice(labels[points[0].dataIndex])+' IST':'',label:p=>' '+p.dataset.label+'  '+fmt(p.parsed.y,3)+' m'}}},
 scales:{x:{grid:{display:false},border:{display:false},ticks:{maxRotation:0,autoSkip:true,maxTicksLimit:innerWidth<650?4:7,color:'#4d6686',font:{size:12},callback:(_,i)=>period===48?stamp(left+i).slice(5,16):time(left+i).toLocaleDateString('en-GB',{day:'numeric',month:'short',timeZone:'UTC'})}},y:{grid:{color:'#e3ecec'},border:{display:false},ticks:{color:'#4d6686',maxTicksLimit:6,font:{size:12}}}}
 }});
}
function setHours(){const day=$('date').value;html('time',payload.rows.map((r,i)=>{const dt=stamp(r[0]+6);return dt.startsWith(day)?'<option value="'+i+'">'+dt.slice(-5)+' IST</option>':''}).join(''))}
function choose(i,manual=true){if(i<0||i>=payload.rows.length)return;ix=i;if(manual)$('jump').value='custom';replay()}
$('prev').onclick=()=>choose(ix-1);$('next').onclick=()=>choose(ix+1);
$('slide').oninput=e=>choose(+e.target.value);
$('jump').onchange=e=>choose(jumpIndex(e.target.value),false);
$('date').onchange=()=>{setHours();choose(+$('time').value)};$('time').onchange=e=>choose(+e.target.value);
$('ranges').onclick=e=>{if(e.target.tagName!=='BUTTON')return;period=+e.target.value;for(const b of $('ranges').children)b.setAttribute('aria-pressed',b===e.target);replay()};
function center(){map.setView([site.lat,site.lon],7,{animate:false})}
function showMap(){
 if(!window.L){put('map','Map library unavailable');return}
 if(!map){
   map=JalUX.map('map',{minZoom:3}).setView([site.lat,site.lon],7);
   map.attributionControl.setPrefix(false);map.attributionControl.addAttribution('<a href="https://www.naturalearthdata.com/">Natural Earth</a>');
   map.createPane('physical');map.getPane('physical').style.zIndex=230;
   get('assets/terrain.json').then(r=>r.json()).then(t=>{
    for(const [k,style] of Object.entries({land:{fillColor:'#eff5ed',fillOpacity:1,color:'#b1cbd0',weight:.8},lakes:{color:'#aed3e2',fillOpacity:1,weight:1},rivers_lake_centerlines:{color:'#7bb4ed',weight:1.7,opacity:.95}}))L.geoJSON(t[k],{pane:'physical',interactive:false,style}).addTo(map);
   }).catch(()=>map.attributionControl.addAttribution('Base map unavailable'));
   const labels=L.layerGroup().addTo(map);
   const cities=[['Bhubaneswar',20.27,85.84],['Kolkata',22.57,88.36],['Raipur',21.25,81.63],['Jodhpur',26.29,73.02],['Mumbai',19.08,72.87],['Surat',21.17,72.83],['Chennai',13.08,80.27],['Kochi',9.93,76.27],['Bengaluru',12.97,77.59],['Nagpur',21.15,79.08],['Hyderabad',17.39,78.49],['Jaipur',26.91,75.79],['Delhi',28.61,77.21],['Ranchi',23.35,85.31],['Indore',22.72,75.86],['Bhopal',23.26,77.41],['Cuttack',20.46,85.88],['Balasore',21.49,86.93],['Puri',19.81,85.83],['Rourkela',22.26,84.85],['Sambalpur',21.47,83.97],['Jamshedpur',22.8,86.2],['Visakhapatnam',17.69,83.22],['Pune',18.52,73.86],['Mysuru',12.3,76.65],['Ahmedabad',23.02,72.57]];
   function label(){labels.clearLayers();cities.slice(0,map.getZoom()>=7?cities.length:14).forEach(([name,lat,lon])=>L.marker([lat,lon],{icon:L.divIcon({className:'city',html:name,iconSize:[60,16]}),interactive:false,keyboard:false}).addTo(labels))}
   label();map.on('zoomend',label);
   const osm=L.tileLayer('https://tile.openstreetmap.org/{z}/{x}/{y}.png',{pane:'tilePane',attribution:'© <a href="https://www.openstreetmap.org/copyright">OpenStreetMap</a>'});
   const control=L.control.layers(null,{'Street map':osm},{collapsed:false,position:'bottomleft'}).addTo(map);
   map.on('overlayadd',()=>{map.getPane('physical').style.visibility='hidden';map.removeLayer(labels)});
   map.on('overlayremove',()=>{map.getPane('physical').style.visibility='';labels.addTo(map)});
   markers=sites.map(s=>L.circleMarker([s.lat,s.lon],{radius:5,weight:1.3,color:'#fff',fillColor:s.method?'#095fee':'#829ab3',fillOpacity:.9}).addTo(map).bindTooltip(esc(s.name)).on('click',()=>selectStation(s.id)));
 }
 map.invalidateSize();center();if(selected)selected.remove();
 selected=L.layerGroup().addTo(map);
 for(const radius of [18,9])L.circleMarker([site.lat,site.lon],{radius,interactive:false,weight:radius===9?3:0,color:'white',fillColor:'#142d58',fillOpacity:radius===9?1:.15}).addTo(selected);
 L.tooltip({permanent:true,direction:'top',offset:[0,-13],opacity:1}).setLatLng([site.lat,site.lon]).setContent(esc(site.name)).addTo(selected);
}
$('center').onclick=()=>center();$('mapAll').onclick=()=>map.fitBounds(sites.map(s=>[s.lat,s.lon]),{padding:[20,25]});
function directory(){
 const state=$('state').value,kind=$('kind').value;
 const dq=$('q').value.trim(),damTotal=Dams.find(dq).length;
 $('stationToDams').hidden=mode==='tests'||!damTotal;
 put('stationToDams',dq?'View '+count(damTotal)+' matching dam'+(damTotal===1?'':'s')+' ›':'Browse all '+count(damTotal)+' registered dams ›');
 const subset=matches($('q').value).filter(s=>(!state||state===s.state)&&(!kind||(kind==='pilot'?[pilot,up].includes(s.id):(kind==='yes')===!!s.method)));
 const pages=Math.ceil(subset.length/12);page=Math.max(0,Math.min(page,pages-1));
 put('match',subset.length?count(subset.length)+(subset.length===1?' matching station':' matching stations')+(mode==='tests'?' · Choose one to see its accuracy.':''):'No matching stations. Try another district or clear the filters.');
 html('list',subset.slice(page*12,page*12+12).map(s=>'<button class="place" data-key="'+s.id+'"><b>'+esc(s.name)+'</b><small>'+esc(resultHint(s))+'</small><small>Last archived · '+nice((Date.parse(s.date.replace(' ','T')+'Z')-start)/hr,false)+'</small><span>'+([pilot,up].includes(s.id)?'Try a new prediction':s.method?'View past predictions':'Readings only')+'</span></button>').join(''));
 $('back').disabled=page===0;$('forward').disabled=page>=pages-1;put('page',pages?'Page '+(page+1)+' of '+pages:'No results')
}
$('list').onclick=e=>{const b=e.target.closest('[data-key]');if(b)selectStation(b.dataset.key,mode)};
function turn(n){page+=n;directory();$('network').scrollIntoView({block:'start'})}
$('back').onclick=()=>turn(-1);$('forward').onclick=()=>turn(1);
for(const id of ['q','state','kind'])$(id).oninput=()=>{page=0;directory()};
$('reset').onclick=()=>{for(const id of ['q','state','kind'])$(id).value='';page=0;directory()};
$('search').onclick=()=>openDirectory();$('showTested').onclick=()=>openDirectory('','yes');$('changeTest').onclick=()=>openDirectory('','yes','tests');
const summaryRow=(m,arr)=>[m,count(arr[0]),...arr.slice(1).map(n=>fmt(n,3))];
const headers=['Method','Hours','Average error','RMSE','95th percentile'];
function compare(){
 const info=payload.info,[a,b]=info.metrics[$('group').value];
 const bar=(v,label,cls='')=>'<div class="compareRow '+cls+'"><div class="row"><span>'+label+'</span><b>'+fmt(v)+' cm</b></div><div aria-hidden="true" class="track"><span style="width:'+100*v/Math.max(a[1],b[1],.001)+'%"></span></div></div>';
 const result=a[1]===b[1]?'Both approaches had the same average error.':(a[1]<b[1]?'JalRakshak was closer to the measured level on average.':'Assuming the water level would stay the same worked better here.');
 html('comparison',a[0]?'<p>Across '+count(a[0])+' past '+(a[0]===1?'test':'tests')+', the six-hour predictions were off by <strong>'+fmt(a[1])+' cm on average.</strong> Smaller errors are better.</p>'+bar(a[1],'JalRakshak prediction')+bar(b[1],'Assuming the water level stays the same','alt')+'<p>'+result+'</p><details><summary>See the numbers behind this comparison</summary>'+table(headers,[summaryRow(info.method,a),summaryRow('No change',b)])+'<p>All errors are in centimetres. RMSE gives extra weight to big mistakes. The 95th percentile is the size of error that 95% of predictions stayed within.</p></details>':'<p>There were no matching hours for this choice.</p>');
}
function tests(){
 put('testStation',site.name+' · '+placeText(site)+' · 2026');
 const n=sites.filter(s=>s.method),wins=n.filter(s=>s.mae<s.base).length,losses=n.filter(s=>s.mae>s.base).length;
 html('networkSummary','<h3>How did we do across India?</h3><p>We could compare predictions with actual readings at '+count(n.length)+' stations. Here’s how often our method beat the simple guess that the water level would stay the same.</p><div class="summaryGrid"><div><b>'+wins+'</b>Closer</div><div><b>'+(n.length-wins-losses)+'</b>Tied</div><div><b>'+losses+'</b>Less accurate</div></div>'+table(['Test period','Hours tested','Average error','No-change error'],networkMetrics.map((a,i)=>[['All usable hours','Rises of at least 10 cm','June to September','Before data checks'][i],count(a[1]),fmt(a[2])+' cm',fmt(a[3])+' cm']))+'<p>Each tested hour counts equally. Sudden rises are harder to predict. The final row includes suspect readings from an earlier run. Removing them changed the sample and could have excluded genuine extremes.</p><div class="shortcuts"><a href="data/scores.csv" download>Download results</a><a href="data/unfiltered.csv" download>Before data checks</a><a href="#method">How we tested</a></div>');
 if(!payload){html('metrics','<article><h3>No past predictions for this place</h3><p>There were too few usable readings. Try one of these stations.</p>'+links()+'</article>');$('cross').hidden=$('delays').hidden=true;return}
 const info=payload.info;
 html('metrics','<article><div class="row"><h3>Average six-hour error</h3><select id="group" aria-label="Which hours to compare"><option value="all">All tested hours</option><option value="rising">Water rose by at least 10 cm</option><option value="monsoon">June to September</option><option value="reviewed">Without unusual changes</option></select></div><div id="comparison"></div><details><summary>Training results and data checks</summary><p>We set aside '+count(info.quarantined)+' readings outside the expected range. We kept '+count(info.flagged)+' test hours with unusual changes in the overall scores.</p><p>We trained on '+count(info.init)+' examples, compared seven approaches on '+count(info.val)+' cases in 2025, then used '+count(info.train)+' cases for the final fit. All errors are in centimetres.</p>'+table(headers,Object.entries(info.valid).map(([k,v])=>summaryRow(k+(k===info.method?' · selected':''),v)))+'</details><div class="row left actions"><button class="primary" id="returnChart">See water levels</button><button id="download">'+icon('download')+'Save hourly results</button></div></article>');
 $('group').onchange=compare;compare();$('download').onclick=download;$('returnChart').onclick=()=>selectStation(site.id);
 const f=info.thresholds,rat=(a,b)=>b?fmt(a/b*100,1)+'%':'—';
 const row=(label,[tp,fn,fp])=>[label,tp,fn,fp,rat(tp,tp+fn),rat(tp,tp+fp)];
 $('cross').hidden=false;
 html('cross','<h3>Did we spot high water in time?</h3>'+(f?'<p>For each hour when the water started below the local reference level, we checked whether it reached or passed that level six hours later. Several hours can come from the same event.</p>'+f.map(({m,onset},i)=>{
 const c=payload.cross?.[i],list=[row('Water level prediction',onset[0])];if(c)list.push(row('High water test',c.counts));list.push(row('No change',onset[1]));
 return '<h4>'+fmt(m)+' m · '+(i?'Danger':'Warning')+' level in the 2025 bulletin</h4>'+(c?'<p>The separate high water test caught <strong>'+c.counts[0]+' of '+(c.counts[0]+c.counts[1])+'</strong> high readings. It missed '+c.counts[1]+' and gave '+c.counts[2]+' false alarms.</p>':'')+'<details><summary>Compare the approaches</summary>'+table(['Approach','Caught','Missed','False alarms','Share caught','Correct alarms'],list)+'<p>“Share caught” counts how many actual high readings we spotted. “Correct alarms” counts how often the readings we flagged really did reach the reference level.</p>'+(c?'<p>We trained the high water test on '+count(c.train_pos)+' positive hours and used '+count(c.val_pos)+' more to choose a cutoff in 2025. The test uses class-balanced logistic regression and the F2 score, which gives extra importance to catching rises.</p>':'')+'</details>';
 }).join('')+'<p class="caution">We missed some rises and issued false alarms in these historical tests. A high reading alone does not tell us whether nearby homes flooded. This site issues no live warnings.</p>':'<p>We don’t have confirmed warning heights for this station. Choose Akhuapada or Anandpur to see past high water tests.</p>')+links());
 $('delays').hidden=!payload.delays;
 if(payload.delays)html('delays','<h3>What if the readings arrive late?</h3><p>We tested predictions with older readings and still looked six hours ahead. Each delay had a different set of usable hours.</p>'+table(['Delay','Hours tested','Average error','No-change error'],payload.delays.filter(Boolean).map(a=>[a.delay?a.delay+' hours':'On time',count(a.metrics.all[0][0]),fmt(a.metrics.all[0][1])+' cm',fmt(a.metrics.all[1][1])+' cm'])));
}
function download(){
 const csv=['station_id,issue_ist,target_ist,last_m,observed_m,estimated_m,review',...payload.rows.map(([h,a,b,c,f])=>[site.id,stamp(h),stamp(h+6),a,b,c,f].join(','))].join('\r\n');
 const a=document.createElement('a');a.href=URL.createObjectURL(new Blob([csv],{type:'text/csv'}));a.download=site.id+'-replay.csv';a.click();setTimeout(()=>URL.revokeObjectURL(a.href),2500)
}
$('loadWeather').onclick=async()=>{
 const token=++weatherToken;$('loadWeather').disabled=true;html('weather','');put('wtime','Checking for rain…');
 try{
 const url='https://api.open-meteo.com/v1/forecast?latitude='+site.lat+'&longitude='+site.lon+'&hourly=precipitation&forecast_days=3&timeformat=unixtime';
 const res=await fetch(url,{signal:AbortSignal.timeout(12000)});if(!res.ok)throw Error();
 const {hourly:h,hourly_units:u}=await res.json();
 const t=Math.ceil(Date.now()/hr)*3600,values=Array.from({length:24},(_,i)=>h.precipitation[h.time.indexOf(t+(i+1)*3600)]);
 if(u.precipitation!=='mm'||values.some(n=>!Number.isFinite(n)||n<0))throw Error();
 if(token!==weatherToken)return;
 put('wtime','Starting '+new Date(t*1000).toLocaleString('en-GB',{timeZone:'Asia/Kolkata',dateStyle:'medium',timeStyle:'short'})+' IST · total rain near this station');
 html('weather',[6,12,24].map(n=>'<div>Next '+n+' hours<b>'+fmt(values.slice(0,n).reduce((a,b)=>a+b,0),1)+' mm</b></div>').join(''));
 }catch{if(token===weatherToken)put('wtime','We couldn’t load the rain forecast. Try again later.')}
 finally{if(token===weatherToken)$('loadWeather').disabled=false}
};
async function startApp(){
 let dataset,initial;
 [registry,networkMetrics,dataset,initial]=await Promise.all([...['stations','network','dams'].map(async f=>(await get('data/'+f+'.json')).json()),Live.load()]);
 sites=Object.values(registry).sort((a,b)=>a.name.localeCompare(b.name));for(const s of sites){s.simple=fixSearch(s.name);s.search=fixSearch([s.id,s.name,s.river,s.district,s.state,s.basin,river(s)].join(' '))}
 Live.init(dataset,initial);Dams.init(dataset);$('find').disabled=false;$('finder').querySelector('button').disabled=false;
 const states=[...new Set(sites.map(s=>s.state))].sort();
 for(const st of states)$('state').add(new Option(st,st));
 put('directorySubtitle','Search '+count(sites.length)+' station records across India. Choose a place to see its recorded levels.');
 put('totals','The directory covers '+count(dataset.records.length)+' registered dams. The separate archive has '+count(sites.length)+' station records and '+count(networkMetrics[0][1])+' historical prediction tests at '+count(sites.filter(s=>s.n).length)+' stations.');
 window.addEventListener('hashchange',()=>route().catch(fail));
 await route();window.dispatchEvent(new Event('catalog-ready'))
}
startApp().catch(fail)
function resetInference(){
 ++inferenceToken;$('estimate').hidden=![pilot,up].includes(site.id);$('inferred').hidden=true;
 if($('estimate').hidden)return;
 $('refreshGauge').hidden=false;
 $('template').href='data/'+site.id+'-example.csv';
 put('requirements','See what the model predicts six hours after the last reading. Use '+(site.id===pilot?'Akhuapada and upstream Anandpur':'Anandpur')+' readings.');
}
async function infer(file){
 const key=site.id,token=++inferenceToken;
 const panel=$('inferred');panel.hidden=false;panel.className='';put('inferred','Checking station readings…');
 try{
   if(file?.size>70*1024*1024)throw Error('File exceeds 70 MB.');
   const model=await(await get('data/'+key+'-model.json')).json();
   let raw=file==='example'?await(await get($('template').href)).text():file==='remote'?await(await get('api/latest.csv')).text():await file.text();
   if(window.Published&&file==='remote'&&key===up){
     raw=raw.split(/\r?\n/).filter((line,i)=>!i||line.startsWith(key+',')).join('\n');
   }
   if(token!==inferenceToken||key!==site.id)return;
   const r=RiverModel.run(raw,model,registry),t=(r.latest-start)/hr;
   const historical=r.age>2||file==='example'||Date.now()+19800000<r.latest;
   const match=file==='example'?payload.rows.findIndex(row=>row[0]===t):-1;
   panel.className='caution';
   panel.innerHTML='<strong>'+(historical?'Past example · based on older readings':'Experimental prediction · check your readings')+'</strong><b>'+fmt(r.estimate)+' m at '+nice(t+6)+' IST</b><p>Based on '+fmt(r.last)+' m at '+nice(t)+' IST. '+(r.missing?r.missing+' extra details missing. ':'')+'This cannot tell you whether it will flood.</p>';
  if(match!==-1){
     panel.innerHTML+='<p>The station later measured <strong>'+fmt(payload.rows[match][2])+' m</strong>. This prediction was off by '+fmt(100*Math.abs(payload.rows[match][2]-r.estimate),1)+' cm.</p><button id="seePast">Find this hour on the chart</button>';
     $('seePast').onclick=()=>{choose(match);$('replay').scrollIntoView({block:'center'})}
   }
 }catch(e){if(token===inferenceToken){panel.className='caution';put('inferred','We couldn’t make a prediction. '+(file==='remote'&&e.message.includes('api/latest')?'Archive unavailable. Try the manual CSV download.':e.message))}}
}
$('useCSV').onclick=()=>$('csv').click();$('sample').onclick=()=>infer('example');$('refreshGauge').onclick=()=>infer('remote');
$('csv').onchange=e=>{const f=e.target.files[0];e.target.value='';if(f)infer(f)};
function explain(n){
 const s=site,amount=s.change,d=stationTime(s.date)+' IST';
 const text=[
  ['What does this level mean?','The last archived reading at '+esc(s.name)+' was <b>'+fmt(s.level)+' metres</b> on '+d+'.','Each station measures height from a fixed starting point. This number can’t tell you how deep the river is or how much water is on a nearby road.'],
  ['Did the water rise or fall?',amount==null?'We don’t have a matching reading from a day earlier.':('At '+d+', the water level was <b>'+fmt(s.level)+' m</b>. Exactly 24 hours earlier it was <b>'+fmt(s.level-amount/100)+' m</b>.'),amount==null?'A missing reading does not mean the level stayed the same.':(amount===0?'The two measurements matched. The level could still have changed between them.':'The water '+(amount>0?'rose':'fell')+' by <b>'+fmt(Math.abs(amount),Number.isInteger(amount)?0:2)+' centimetres</b> in that time. There are 100 centimetres in a metre.')],
  s.method?['How close were the predictions?','We compared '+count(s.n)+' six-hour predictions here with the readings taken at those times. They were off by <b>'+fmt(s.mae)+' centimetres on average</b>.','Some predictions missed by more, especially when water rose quickly. This average does not measure the chance of flooding.']:['Why are predictions missing?','There aren’t enough usable readings for this station to compare predictions with real measurements.','You can still see the archived water level and check the local rain forecast.']
 ][n];
 put('helpTitle',text[0]);html('helpText','<p>'+text[1]+'</p><p>'+text[2]+'</p>');$('explanation').showModal();
}
$('kpis').onclick=e=>{const btn=e.target.closest('button.explain');if(btn)explain([...$('kpis').children].indexOf(btn.closest('.card')))};
$('closeHelp').onclick=$('helpDone').onclick=()=>$('explanation').close();
$('explanation').onclick=e=>{if(e.target===$('explanation')&&!e.target.matches(':hover'))$('explanation').close()};
