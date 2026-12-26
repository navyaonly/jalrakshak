'use strict';
const Live=(()=>{
 let coverage={},bodies=[],byKey=new Map(),generation=0,timer,homeTimer,homeRefresh,waterBack='#water',keepStation=false;
 const normalize=t=>String(t||'').toLowerCase().normalize('NFD').replace(/[\u0300-\u036f]/g,'').replace(/[^a-z0-9\u0900-\u0dff]+/g,' ').trim();
 const exact=(w,q)=>!!w&&w.names.includes(normalize(q));
 let outlines=new Set();
 function coordinate(q){
   const match=String(q).match(/^\s*(\d{1,2}(?:\.\d+)?)\s*,\s*(\d{2}(?:\.\d+)?)\s*$/);
   if(!match)return;
   const lat=+Number(match[1]).toFixed(5),lon=+Number(match[2]).toFixed(5);
   if(lat<6||lat>38||lon<68||lon>98)return;
   const wid='p-'+lat.toFixed(5)+'-'+lon.toFixed(5);
   return {wid,name:lat+'° N, '+lon+'° E',type:window.Published?'Coordinate location':'Satellite lookup',custom:true,lat,lon,names:[normalize(q)]};
 }
 const byId=k=>byKey.get(k)||(/^p-\d{1,2}\.\d{5}-\d{2}\.\d{5}$/.test(k)?coordinate(k.slice(2).replace('-',',')):null);
 const nfmt=v=>Number(v).toLocaleString('en-IN',{maximumFractionDigits:v&&v<.01?6:3});
 const date=(t,year=true)=>{
   if(!t)return 'No observation';
   const parts=t.split('T'),d=new Date(parts[0]+'T00:00:00Z');
   return d.toLocaleDateString('en-GB',{day:'numeric',month:'short',...(year?{year:'numeric'}:{}),timeZone:'UTC'})+(parts[1]?' · '+parts[1].slice(0,5):'')
 };
 const arrow='<svg class="externalArrow" aria-hidden="true" viewBox="0 0 20 20"><path d="M4 16 16 4M4 4h12v12"/></svg>';
 const href=(url,content)=>'<a target="_blank" rel="noopener" href="'+esc(url)+'">'+content+' '+arrow+'</a>';
 const hint=w=>[w.type,w.district,w.state,w.river].filter(Boolean).join(' · ');
 function find(q){
   const coords=coordinate(q);if(coords)return [coords];
   const v=normalize(q);
   if(!v)return q?[]:bodies;
   const bits=v.split(' '),a=[],b=[],c=[],d=[];
   for(const w of bodies){
     if(w.names.includes(v))a.push(w);
     else if(w.names[0].startsWith(v))b.push(w);
     else if(w.names[0].includes(v))c.push(w);
     else if(bits.every(t=>w.text.includes(t)))d.push(w);
   }
   return a.concat(b,c,d)
 }
 function initData(w){
   outlines=new Set(w.mapped);
   const add=o=>{
     const names=[o.name,...(o.aliases||[]),...(coverage[o.wid]?.aliases||[])].map(normalize);
     const text=names.join(' ')+' '+normalize(hint(o)+' '+o.wid);
     const site={...o,names,text,reported:filter(o.wid,'reported')};bodies.push(site);byKey.set(o.wid,site)
   };
   for(const [wid,v] of Object.entries(w.extra))add({...v,wid});
   for(const [wid,[name,state,lat,lon,kind,aliases]] of Object.entries(w.points))add({wid,name,state,lat,lon,type:w.features[kind],aliases});
   bodies.sort((a,b)=>Number(b.reported)-Number(a.reported)||a.name.localeCompare(b.name));
 }
 let directoryOnline=false,retryTimer,connecting=false;
 function availability(ok){
   directoryOnline=ok;
   $('apiOffline').hidden=ok;
   clearTimeout(retryTimer);
   if(!ok)retryTimer=setTimeout(reconnect,30000)
 }
 async function readCoverage(){
   const c=await (await get('/api/coverage')).json();
   if(!c?.TN12HH0005?.sources)throw Error('Invalid coverage response');
   return c
 }
 async function reconnect(){
   if(directoryOnline||connecting)return;
   if(document.hidden){availability(false);return}
   connecting=true;
   try{
     coverage=await readCoverage();availability(true);
     Dams.refresh();
     window.dispatchEvent(new Event('water-reconnected'))
   }catch{availability(false)}
   finally{connecting=false}
 }
 async function load(){
   const [c,w]=await Promise.all([readCoverage().catch(()=>null),get('/api/water-index').then(r=>r.json())]);
   availability(!!c);
   return [c||w.directory||{},w]
 }
 function init(dataset,[c,w]){
   coverage=c;initData(w);
   let directoryStamp=Date.now();
   window.addEventListener('online',reconnect);
   document.addEventListener('visibilitychange',()=>{if(!document.hidden)reconnect()});
   async function renewDirectory(){
     if(document.hidden||view!=='dams'||$('damBrowse').hidden||Date.now()-directoryStamp<180000)return;
     directoryStamp=Date.now();
     try{coverage=await readCoverage();availability(true);Dams.refresh()}catch{availability(false)}
   }
   setInterval(renewDirectory,60000);
   document.addEventListener('visibilitychange',renewDirectory);
   window.addEventListener('hashchange',()=>setTimeout(renewDirectory,100));
   for(const d of dataset.records){
     const labels=coverage[d.pic]?.aliases||[];
     d.aliases=[...new Set(d.aliases.concat(labels.filter(n=>/[a-z]/i.test(n)&&normalize(n)!==normalize(d.name))))];
   }
 }
 function filter(k,rule){
   if(!rule)return true;
   if(rule==='mapped')return outlines.has(k);
   const c=coverage[k],v=c?.values||{};
   if(rule==='reported')return !!Object.keys(v).length;
   if(rule==='four')return !!(v.level&&v.storage&&v.inflow&&v.outflow);
   if(rule==='recent')return Object.values(v).some(row=>['Delayed','Recent'].includes(row[3]));
   return !!c?.sources.includes('ffs')
 }
 function mark(k){return filter(k,'reported')?'<span class="hasData">Readings</span>':filter(k,'cwc')?'<span class="hasData gaugeLink">Gauge link</span>':''}
 function browse(q=''){
   hideSuggestions();$('find').value='';
   const h='#water'+(q?'?'+new URLSearchParams({q}):'');
   if(location.hash===h)route().catch(fail);else location.hash=h
 }
 function open(w){hideSuggestions();$('find').value='';location.hash='#water/'+w.wid}
 function render(key,params){
   const w=byId(key);
   if(w){
     const geo=w.wid.startsWith('g');
     html('water','<div class="row damCrumb"><a href="'+esc(waterBack)+'">‹ Water bodies</a><span>'+(geo?href('https://www.geonames.org/'+w.wid.slice(1),'GeoNames'):w.custom?'Coordinates':'Monitoring site')+'</span></div><div class="damHeading"><h1>'+esc(w.name)+'</h1><p>'+esc(hint(w))+'</p></div><div id="waterLive"></div>');
     show('waterLive',key);JalUX.locationMap($('waterLive'),w);return w.name
   }
   html('water','<div class="sectionHead"><div><h1>Water bodies</h1><p>Search lakes, rivers and monitoring sites. For a missing location, enter coordinates such as 24.57, 93.82 to view the location.</p></div></div><article class="waterFind"><div class="filters"><label>'+icon('search')+'<input type="search" id="waterQ" placeholder="Name, state or latitude, longitude" aria-label="Water body"></label><select id="waterKind" aria-label="Feature type"><option value="">All water features</option></select><a class="outline" href="#dams">Dam directory →</a></div><div class="row"><b id="totalWater" role="status"></b><a id="alsoDam" hidden></a></div><div id="waterList"></div><div class="row pages"><button id="waterPrev">Previous</button><span id="waterPage"></span><button id="waterNext">Next</button></div></article><p class="muted">Locations from '+href('https://www.geonames.org/','GeoNames')+' (CC BY 4.0) and reporting agencies. A mapped location does not imply an active gauge.</p>');
   const q=$('waterQ'),kind=$('waterKind');
   for(const t of [...new Set(bodies.map(w=>w.type))].sort())kind.add(new Option(t,t));
   q.value=params.get('q')||'';kind.value=params.get('type')||'';
   let p=Number.parseInt(params.get('page'))||1;
   function draw(){
     const term=q.value.trim(),r=find(term).filter(w=>!kind.value||w.type===kind.value);
     const last=Math.ceil(r.length/12)||1;
     p=Math.max(1,Math.min(p,last));
     const url=new URLSearchParams();if(term)url.set('q',term);if(kind.value)url.set('type',kind.value);if(p>1)url.set('page',p);
     waterBack='#water'+(url.size?'?'+url:'');history.replaceState(null,'',waterBack);
     put('totalWater',count(r.length)+' matches');
     const damCount=term?Dams.find(term).length:0;
     $('alsoDam').hidden=!damCount;$('alsoDam').href='#dams?'+new URLSearchParams({q:term});put('alsoDam',count(damCount)+' matching dams →');
     html('waterList',r.slice((p-1)*12,p*12).map(w=>'<a href="#water/'+w.wid+'"><span><strong>'+esc(w.name)+'</strong>'+mark(w.wid)+'<small>'+esc(hint(w))+(w.lat?' · '+w.lat.toFixed(3)+'° N, '+w.lon.toFixed(3)+'° E':'')+'</small></span>›</a>').join('')||'<p>No matches. Try a shorter spelling or the dam directory.</p>');
     put('waterPage','Page '+p+' of '+last);$('waterPrev').disabled=p===1;$('waterNext').disabled=p===last;
   }
   q.oninput=kind.oninput=()=>{p=1;draw()};
   for(const [id,v] of [['waterPrev',-1],['waterNext',1]])$(id).onclick=()=>{p+=v;draw();q.scrollIntoView({block:'center'})};
   draw();return 'Water bodies'
 }
 function stop(){
   generation++;clearTimeout(timer);clearInterval(homeTimer);clearInterval(homeRefresh);keepStation=false;
   document.removeEventListener('visibilitychange',onFocus);
   window.removeEventListener('water-reconnected',onFocus);onFocus=null;JalUX.stopWater()
 }
 let onFocus;
 function frontCard(item,i){
   const k=item.pic,d=Dams.get(k),v=coverage[k]?.values||{},a=item.stories?.[0];
   const metric=(label,r)=>'<div><small>'+label+'</small><b>'+(r?nfmt(r[0])+' <em>'+esc(r[1])+'</em>':'—')+'</b><small>'+date(r?.[2])+'</small></div>';
   const rank=a?'<span class="newsRank" aria-label="Rank '+(i+1)+'">0'+(i+1)+'</span>':'';
   const headline=a?'<div class="story"><div class="storySource"><span>'+esc(a.publisher)+'</span><time datetime="'+esc(a.published)+'">'+date(a.published,false)+'</time></div>'+href(a.url,esc(a.headline))+'</div>':'';
   return '<article class="frontCard"><a class="trendSite" href="#dams/'+k+'">'+rank+'<span><strong>'+esc(d.name)+'</strong><small>'+esc(d.state)+(a?' · '+item.publishers+' publisher'+(item.publishers===1?'':'s'):'')+'</small></span><span class="goArrow">'+arrow+'</span></a>'+headline+'<div class="frontReading">'+metric('Water level',v.level)+metric('Storage',v.storage)+'</div></article>'
 }
 function feedInfo(u){
   if(window.Published)return window.Published.feedInfo(u,date);
   const issues=u.sources.filter(x=>x.overdue||x.status==='unavailable').length;
   const successes=u.sources.filter(x=>x.last_ok).length;
   put('updateTitle',!u.running?'Background updates paused':issues?'Updates running · '+issues+' feed'+(issues===1?'':'s')+' delayed':!successes?'Checking sources…':'Automatic updates on');
   $('updatePanel').classList.toggle('running',u.running&&!issues&&successes>0);
   html('updateInfo','<p>'+(u.running?'Last scheduler check '+date(u.checked)+' IST. ':'Saved observations remain available. ')+'In the last 24 hours the server checked '+u.station_attempts_24h+' of '+u.stations+' linked CWC sites. '+u.station_responses_24h+' had a complete response with readings. '+(u.archives?'Regional files are queued daily. '+u.archives_checked_24h+' of '+u.archive_groups+' checked, '+u.archives_ok_24h+' successful.':'Regional station files can be checked on station pages.')+(u.news_period_minutes?' The server checks news every '+u.news_period_minutes+' minutes. Last successful news request '+(u.news_last_ok?date(u.news_last_ok)+' IST':'pending')+'. Satellite checks in the last 24 hours include '+u.satellite_attempts_24h+' cached sites.':'')+'</p>'+table(['Feed','Interval','Last attempt (IST)','Last success (IST)','Status'],u.sources.map(a=>[esc(a.source),a.interval_hours+' h',a.attempt?date(a.attempt):'—',a.last_ok?date(a.last_ok):'—',esc(a.overdue&&a.status==='checked'?'overdue':a.status)]))+'<p>Checks can finish without a newer measurement. Follow the observation dates and source links on each profile. The register and retrospective tests are fixed editions.</p>')
 }
 function home(){
   const clock=()=>put('ist',new Date().toLocaleString('en-GB',{timeZone:'Asia/Kolkata',hour:'2-digit',minute:'2-digit',day:'numeric',month:'short',year:'numeric'})+' IST');
   const token=generation;
   let items=[],record='',busy=false,last=0;
   function dashboard(){
     if(generation!==token)return;
     const cards=items.map(frontCard).join('');
     if(record!==cards&&!$('frontCards').querySelector(':focus')){html('frontCards',cards);record=cards}
     const keys=Object.keys(coverage).filter(k=>Dams.get(k));
     html('coverageBar',[['#dams','6,814','Registered dams'],['#dams?data=reported',directoryOnline?count(keys.filter(k=>filter(k,'reported')).length):'—','Dams with readings'],['#water',count(bodies.length),'Water features & sites'],['#network',count(sites.length),'Station archives']].map(([link,n,label])=>'<a href="'+link+'"><b>'+n+'</b>'+label+'</a>').join(''));
   }
   async function checkFront(poll=false){
     if(token!==generation||document.hidden)return;
     let pending=false;
     await Promise.all(items.map(async ({pic:k})=>{
       if(!coverage[k])return;
       try{
         const r=await (await get('/api/observations/'+k+'?space=false&refresh='+(!poll))).json();
         if(generation!==token)return;
         if(r.checks.some(c=>c.status==='checking'))pending=true;
         coverage[k].values=Object.fromEntries(Object.entries(r.metrics).map(([t,v])=>[t,[v.value,v.unit,v.date,v.status]]))
       }catch{}
     }));
     if(token!==generation)return;
     dashboard();if(pending)timer=setTimeout(()=>checkFront(true),5500)
   }
   async function refresh(){
     if(document.hidden||generation!==token||busy)return;
     busy=true;
     const fetchData=async key=>{try{return await (await get('/api/'+key)).json()}catch{return null}};
     const [news,state,c]=await Promise.all([fetchData('trending'),fetchData('updates'),last||!directoryOnline?readCoverage().catch(()=>null):null]);
     if(generation!==token)return;
     if(c){coverage=c;availability(true)}else if(last||!state)availability(false);
     const ranked=news?.items?.filter(a=>Dams.get(a.pic)&&a.stories?.length)||[];
     items=ranked.length?ranked:['TN12HH0005','UA34VH0012','GJ04VH0630'].map(pic=>({pic}));
     put('trendTitle',ranked.length?'Trending reservoirs':'Selected reservoirs');
     document.querySelector('.newsLabel').hidden=!ranked.length;
     put('newsTime',ranked.length?((news.delayed?'Saved news':news.partial?'Partial news coverage':'News updated')+' · '+date(news.success)+' IST · Past 7 days'+(ranked.length<3?' · Only '+ranked.length+' matched':'')+' · Measurements dated separately'):'No recent matching news available. Showing selected sites with dated readings.');
     if(state)feedInfo(state);else{$('updatePanel').classList.remove('running');put('updateTitle','Update status unavailable');put('updateInfo','The server could not be reached.')}
     dashboard();busy=false;last=Date.now();
     clearTimeout(timer);timer=setTimeout(()=>checkFront(),420);
   }
   clock();homeTimer=setInterval(clock,30000);
   onFocus=e=>{if(!document.hidden&&(e.type==='water-reconnected'||Date.now()-last>30000))refresh()};
   window.addEventListener('water-reconnected',onFocus);
   document.addEventListener('visibilitychange',onFocus);refresh();homeRefresh=setInterval(refresh,180000);
 }
 const icons={
   level:'M3 15q2 -2 5 0t5 0t5 0t4 0M3 20q2 -2 5 0t5 0t5 0t4 0M6 3v8m0-7h6m-6 4h3',
   storage:'M3 7h18l-3 13H6zM5 13q2-2 5 0t5 0t5 0M9 3h6',
   inflow:'M3 5l10 10M4 15h9V6m-8 14h15V5',
   outflow:'M4 5v15h15M10 14 21 3M11 3h10v10',
   satellite:'M2 10l4-4 5 5-4 4zM12 5l3-3 6 6-3 3zM9 8l3-3m-1 6 3-3m-4 9-4 4m9-8q4 1 4 6m-4-3q1 0 1 2',
   refresh:'M20 4v6h-6m6-1a8.5 8.5 0 1 0-1 8'
 };
 const glyph=k=>'<svg viewBox="0 0 24 24" class="i" aria-hidden="true"><path d="'+icons[k]+'"/></svg>';
 const titles={level:'Water level',storage:'Storage',inflow:'Inflow',outflow:'Outflow'};
 function card(id,v){
   const label=id==='outflow'&&v?v.kind:titles[id];
   return '<div class="reading '+id+(v?'':' na')+'"><div class="row"><span>'+glyph(id)+label+'</span>'+(v?'<span class="flag '+v.status+'">'+v.status+'</span>':'')+'</div>'+
    (v?'<b>'+nfmt(v.value)+' <em>'+esc(v.unit)+'</em></b><small>'+date(v.date)+'</small><div class="provider">'+href(v.url,esc(v.label))+'</div>'+
      (id==='storage'&&v.capacity?'<div class="fillLine"><span style="width:'+Math.min(100,100*v.value/v.capacity)+'%"></span></div><small>'+esc(v.kind)+' · '+(100*v.value/v.capacity).toFixed(1)+'%</small>':
      '<small>'+esc(id==='storage'||id==='level'?v.kind:id==='inflow'?'Reported inflow':v.kind==='Outflow'?'Reported outflow':'Partial release')+'</small>'):
     '<b>—</b><small>No reading available</small>')+'</div>'
 }
 function plot(v){
   const pts=v.history;
   if(pts.length<2)return '<p>One reported value. A trend needs at least two observations from the same series.</p>';
   const vals=pts.map(p=>p[1]),times=pts.map(p=>Date.parse(p[0]+(p[0].length===10?'T00:00':'')+'Z'));
   const min=Math.min(...vals),max=Math.max(...vals),x=i=>12+436*(times[i]-times[0])/(times.at(-1)-times[0]||1),y=i=>max===min?70:122-104*(vals[i]-min)/(max-min);
   const line=pts.map((p,i)=>(i?'L':'M')+x(i)+','+y(i)).join(' ');
   return '<div class="plot"><div class="scale"><span>'+nfmt(max)+'</span><span>'+nfmt(min)+'</span></div><svg viewBox="0 0 460 140" preserveAspectRatio="none" aria-label="Observation history, '+esc(v.unit)+'" role="img"><defs><linearGradient id="shade" x1="0" y1="0" x2="0" y2="1"><stop stop-color="#149cff" stop-opacity=".27"/><stop offset="1" stop-color="#149cff" stop-opacity=".01"/></linearGradient></defs>'+[18,70,122].map(h=>'<path stroke-dasharray="4 4" stroke="#cfdfec" d="M0 '+h+'H460"/>').join('')+'<path fill="url(#shade)" d="'+line+'L448 140H12Z"/><path class="drawSeries" pathLength="1" d="'+line+'" stroke="#076be2" stroke-width="2.5" vector-effect="non-scaling-stroke" fill="none"/>'+pts.map(([t,n],i)=>'<circle cx="'+x(i)+'" cy="'+y(i)+'" r="4.3" fill="#0874ee" stroke="white" stroke-width="1.8"><title>'+date(t)+' · '+nfmt(n)+' '+v.unit+'</title></circle>').join('')+'</svg></div><div class="row chartTime"><span>'+date(pts[0][0])+'</span><span>'+date(pts.at(-1)[0])+'</span></div>'
 }
 function historyPanel(panel,metrics,selected){
   const entries=Object.entries(metrics);
   if(!entries.length){panel.innerHTML='<h3>Observation history</h3><p>No dated measurements are available for this location. Only verified station or reservoir reports appear here.</p>';return}
   panel.innerHTML='<div class="row"><h3>Reading history</h3><select aria-label="Measurement history">'+entries.map(([m,v])=>'<option value="'+m+'">'+esc(v.kind)+'</option>').join('')+'</select></div><div class="series"></div>';
   const list=panel.querySelector('select');
   if(selected&&metrics[selected])list.value=selected;
   list.onchange=()=>{
     const v=metrics[list.value];
     panel.querySelector('.series').innerHTML='<small>'+esc(v.label)+' · '+esc(v.station)+' · '+esc(v.unit)+'</small>'+plot(v)+'<details><summary>View '+v.history.length+' observation'+(v.history.length===1?'':'s')+'</summary>'+table(['Date / time (IST)',esc(v.kind)+' ('+v.unit+')'],[...v.history].reverse().map(([t,n])=>[date(t),nfmt(n)]))+'</details>';
   };list.onchange()
 }
 function space(panel,d){
   const s=d.scene,check=d.checks.find(c=>c.source==='space'),coords=d.coords;
   const c=coords?coords[0].toFixed(4)+'° N · '+coords[1].toFixed(4)+'° E':'';
   panel.innerHTML='<div class="row"><h3>'+glyph('satellite')+'Satellite view</h3><span class="satName">Sentinel-2</span></div>'+
    (!s?'<div class="noScene">'+(check?.status==='checking'?'<div class="orbitLoader"></div>Checking satellite passes…':coords?'No usable scene was returned.':'No verified location for this reporting site.')+'</div><small>'+c+'</small>':
     '<div class="satInfo"><div class="satTile"><canvas width="200" height="200" aria-label="Sentinel-2 surface classification around the location"></canvas><i></i></div><div class="satText"><small>Satellite pass · IST</small><strong>'+date(s.observed)+'</strong><small>Water in 4 × 4 km</small><b>'+(s.water==null?'Withheld':s.water.toFixed(3)+' km²')+'</b><small>'+nfmt(s.coverage)+'% classified</small><div class="pixelKey"><span>Water</span><span>Vegetation</span><span>Bare / built</span><span>Uncertain</span></div></div></div><small>'+c+' · '+href(s.url,'Source TIFF')+'</small>')+
      '<p>'+(s?.water===null?'Under 90% classified. Clouds or shadows may obscure water. ':'')+'The 4 × 4 km view includes all nearby water. It cannot measure reservoir level, volume or flow.</p>';
   if(!s)return;
   if(s.extent){
     const a=s.extent;
     panel.insertAdjacentHTML('beforeend','<div class="extent"><strong>Inside the mapped reservoir</strong><span>'+(a.water==null?'Estimate withheld':nfmt(a.water)+' km² of water detected')+'</span><small>'+nfmt(a.coverage)+'% classified · '+nfmt(a.km2)+' km² reference area</small></div>')
   }
   const ctx=panel.querySelector('canvas').getContext('2d'),pixels=ctx.createImageData(200,200),bytes=atob(s.grid);
   const colors={4:[48,143,113],5:[220,197,150],6:[21,103,221]};
   for(let i=0;i<bytes.length;i++){
     const v=bytes.charCodeAt(i);
     pixels.data.set([...(colors[v]||[160,177,195]),255],4*i)
   }
   ctx.putImageData(pixels,0,0);
 }
 async function outline(panel,key,token){
   try{
     const shape=await (await get('/api/boundary/'+key)).json();
     if(generation!==token)return;
     Dams.attach(key,shape);
     if(panel.querySelector('.series'))return;
     const cos=Math.cos(Dams.get(key).lat*Math.PI/180);
     const points=shape.polygons.flat(2);
     let west=Infinity,east=-Infinity,north=-Infinity,south=Infinity;
     for(const [x,y] of points){west=Math.min(x,west);east=Math.max(x,east);north=Math.max(y,north);south=Math.min(y,south)}
     const scale=Math.min(390/((east-west)*cos),145/(north-south));
     const path=shape.polygons.map(poly=>poly.map(ring=>ring.map(([x,y],i)=>(i?'L':'M')+(210+(x-(east+west)/2)*cos*scale).toFixed(1)+' '+(80-(y-(north+south)/2)*scale).toFixed(1)).join('')+'Z').join('')).join('');
     panel.innerHTML='<div class="row"><h3>Reservoir outline</h3><strong>'+nfmt(shape.km2)+' km²</strong></div><svg class="shapePreview" viewBox="0 0 420 160" role="img" aria-label="Mapped reservoir outline"><path pathLength="1" class="drawSeries" fill-rule="evenodd" d="'+path+'"/></svg><small>'+href('https://nwdp.nwic.gov.in/dataset/reservoir','NWDP')+' · Reference area. The present waterline may differ.</small>'
   }catch{}
 }
 function show(id,key){
   const token=++generation,host=$(id),station=key.startsWith('s-');
   host.innerHTML='<div class="row obsHead"><h3>Latest observations</h3><div class="row"><span role="status" class="sync pulse">Loading…</span><button class="refresh">'+glyph('refresh')+'Check now</button></div></div><div class="observed"><div class="reading loadingReading">'+JalUX.loader+' Finding saved readings…</div></div><div class="reportActions" hidden></div><div class="obsNote"></div><div class="obsColumns"><article class="histBox"></article><article class="spaceBox"></article></div><details class="sourceChecks"><summary>Sources and refresh times</summary><div></div></details>';
   const el=sel=>host.querySelector(sel);
   if(window.Published)el('.refresh').lastChild.nodeValue='Reload snapshot';
   JalUX.report(el('.reportActions'),key);
   let lastMetrics='',lastSpace='',busy=false,failedFetch=false,received=0;
   function paint(d){
     const m=d.metrics,checking=d.checks.some(c=>c.status==='checking'),failed=d.checks.filter(c=>['unavailable','partial','busy','offline'].includes(c.status)).length;
     const control=el('.refresh');control.disabled=checking;el('.reportActions').hidden=false;
     el('.sync').textContent=checking?'Checking sources…':failed?failed+' source'+(failed>1?'s':'')+' unavailable · check dates':'Times in IST';
     el('.sync').classList.toggle('pulse',checking);
     const snap=JSON.stringify([m,d.other_level]);
     if(lastMetrics!==snap){
       lastMetrics=snap;
       const components=[m.river,m.spill,m.canal].filter(Boolean).sort((a,b)=>b.date.localeCompare(a.date));
       const release=m.outflow||components[0];
       el('.observed').innerHTML=Object.keys(titles).map(k=>card(k,k==='outflow'?release:m[k])).join('');
       const more=[m.river,m.spill,m.canal].filter(v=>v&&v!==release);
       let note=more.map(v=>'<span>'+esc(v.kind)+' <b>'+nfmt(v.value)+' '+v.unit+'</b> · '+date(v.date)+' · '+href(v.url,v.label)+'</span>').join('');
       const other=d.other_level;
       if(other)note+='<span>Other gauge reference <b>'+nfmt(other.value)+' '+esc(other.unit)+'</b> · '+date(other.date)+' · '+esc(other.status)+' · '+href(other.url,other.label)+'</span>';
       const none=!Object.keys(m).length;
       note+='<p>'+(none?(d.station?'CWC station '+esc(d.station.code)+' has no saved readings.':'No direct public reading is available for this site.'):'Observation times are in IST. MCM means million cubic metres.')+' '+([...Object.values(m),other].some(v=>v?.status==='Older')?'Older values are historical. ':'')+(release&&release!==m.outflow?'The release shown is only one component of outflow. ':'')+'For safety decisions, use '+href('https://ffs.india-water.gov.in/','official advisories')+'.</p>';
       if(other)note+='<p>Level readings use different reference points. A conversion between feet and metres alone cannot reconcile them.</p>';
       if(window.Published)note+='<p>Hourly publication schedule. Reloading checks the published snapshot. See dates above for the actual observations.</p>';
       else if(station)note+='<p>Check now downloads the NWDP station file, which may exceed 50 MB.</p>';
       el('.obsNote').innerHTML=note;
       historyPanel(el('.histBox'),m,el('.histBox select')?.value);
       if(d.boundary)outline(el('.histBox'),key,token);
       if(coverage[key])coverage[key].values=Object.fromEntries(Object.entries(m).map(([k,v])=>[k,[v.value,v.unit,v.date,v.status]]))
     }
     const spaceKey=JSON.stringify([d.scene?.scene,d.scene?.extent,d.checks.find(c=>c.source==='space')?.status]);
     if(lastSpace!==spaceKey){space(el('.spaceBox'),d);lastSpace=spaceKey}
     el('.sourceChecks div').innerHTML=(d.station?'<p>CWC station · '+esc(d.station.name)+' · '+esc(d.station.code)+'</p>':'')+table(['Source','Status','Last attempt (IST)'],d.checks.map(c=>[esc(c.label),c.status==='new'?(window.Published?'Not checked':'On request'):esc(c.status),c.checked?date(c.checked):'—']))+'<p>Open profiles refresh every 15 minutes. The server also checks linked feeds in the background when enabled. Daily and weekly reports use longer intervals. Satellite checks use a six-hour cache. Dates on the cards show when the water was measured.</p>';
     if(window.Published){
       el('.sourceChecks div p:last-child').textContent='Scheduled source checks run separately from your browser. Only the latest published data is displayed. A missing number is unavailable.';
       if(!d.scene && el('.spaceBox .noScene'))el('.spaceBox .noScene').textContent='No satellite observation in this snapshot for this location.';
     }
     return checking
   }
   async function update(force=false,poll=false){
     if(token!==generation||busy)return;
     if(document.hidden&&!force){timer=setTimeout(()=>update(false,poll),30000);return}
     busy=true;clearTimeout(timer);
     if(force&&station)keepStation=true;
     if(force){el('.sync').classList.add('pulse');el('.refresh').disabled=true;el('.sync').textContent='Checking sources…'}
     let pending=false;
     try{
       const data=await (await get('/api/observations/'+encodeURIComponent(key)+'?force='+force+'&refresh='+(!poll)+'&station='+keepStation)).json();
       if(token!==generation||data.id!==key)return;
       pending=paint(data);failedFetch=false;received=Date.now();
     }catch(e){if(token===generation){
       failedFetch=true;
       el('.sync').classList.remove('pulse');
       el('.sync').textContent=lastMetrics?'Reconnecting · showing saved values':'Reconnecting in 30 seconds';
       if(!lastMetrics)el('.observed').innerHTML='<p class="muted">Readings temporarily unavailable. You can still view the location and register.</p>';
       el('.refresh').disabled=false
     }}
     finally{busy=false;if(token===generation)timer=setTimeout(()=>update(false,pending),failedFetch?30000:pending?3200:900000)}
   }
   onFocus=()=>{if(!document.hidden&&(failedFetch||Date.now()-received>=900000))update()};
   document.addEventListener('visibilitychange',onFocus);
   window.addEventListener('water-reconnected',onFocus);
   el('.refresh').onclick=()=>update(true);update()
 }
 return {load,init,find,exact,byId,hint,open,browse,render,filter,mark,home,show,stop};
})();
