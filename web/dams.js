'use strict';
// Keep the official records intact. Search keys and spelling variants are local to the index.
const DamSearch = (() => {
  const normal = s => s.toLowerCase().normalize('NFD').replace(/[\u0300-\u036f]/g,'')
    .replace(/[^a-z0-9\u0900-\u097f]+/g,' ').trim();
  const key = s => normal(s).replace(/^(all |all the )?(indian )?dams?( in india| of india)?$/,'').replace(/\b(dams?|rivers?)\b|बांध|बाँध/g,' ').trim().replace(/ +/g,' ');
  const pack = s => s.replaceAll(' ','');
  const variants = [
    ['cauvery','kaveri'], ['satluj','sutlej'], ['brahamaputra','brahmaputra'], ['ganga','ganges'],
    ['tapi','tapti'], ['odisha','orissa'], ['uttarakhand','uttaranchal'], ['bengaluru','bangalore'],
    ['mysuru','mysore'], ['maharashtra','maharastra'], ['tumakuru','tumkur'], ['bid','beed'],
    ['aurangabad','chhatrapati sambhajinagar'], ['osmanabad','dharashiv'], ['allahabad','prayagraj'],
    ['ahmadnagar','ahmednagar','ahilyanagar','ahamadnagar'], ['shimoga','shivamogga'], ['bellary','ballari']
  ];
  function create(records){
    const byId=new Map(records.map(d=>[d.pic.toLowerCase(),d]));
    const sorted=[...records].sort((a,b)=>a.name.localeCompare(b.name)||a.state.localeCompare(b.state)||a.pic.localeCompare(b.pic));
    const featured=[...sorted].sort((a,b)=>b.height_m-a.height_m);
    const entries=sorted.map(d=>{
      const names=[d.name,...d.aliases].map(n=>pack(key(n)));
      const place=normal([d.state,d.district,d.river,d.basin].join(' '));
      const more=variants.filter(group=>group.some(term=>(' '+place+' ').includes(' '+term+' '))).flat();
      const fields=[d.name,...d.aliases,d.district,d.state,d.river,d.basin,d.pic,d.type,d.owner,d.purpose,d.status,...more].filter(Boolean).map(normal);
      return {d, names, text:fields.join(' ')+' '+fields.map(pack).join(' '), pic:d.pic.toLowerCase()};
    });
    return q=>{
      const input=key(q), tight=pack(input);
      if(!input)return featured;
      if(byId.has(tight))return [byId.get(tight)];
      const words=input.split(' '), buckets=[[],[],[],[],[]];
      for(const {d,names,text,pic} of entries){
        const exact=pic===tight||names.includes(tight);
        const within=names.some(n=>n.includes(tight));
        if(!exact&&!within&&!words.every(w=>text.includes(w)))continue;
        const rank=exact?0:names.some(n=>n.startsWith(tight))?1:within?2:
          names.some(n=>words.every(w=>n.includes(w)))?3:4;
        buckets[rank].push(d);
      }
      return buckets.flat();
    };
  }
  function exact(d,q){
    const needle=pack(key(q));
    return !!needle&&(d.pic.toLowerCase()===needle||[d.name,...d.aliases].some(n=>pack(key(n))===needle));
  }
  return {create,exact};
})();
if(typeof module!=='undefined')module.exports=DamSearch;

const Dams=(()=>{
  let records,byPic,search,source,subset=[],page=1,active,backLink='#dams',timer;
  const duplicateNames=new Set();
  let resultsMap,pinMap,markers,selected,base,shown=[],outlineLayer;
  const pageSize=8;
  const fields={q:'damQuery',state:'damState',status:'damStatus',data:'damData',sort:'damSort'};
  const place=d=>[d.district,d.state].filter(Boolean).join(', ');
  const coord=d=>[d.lat,d.lon];
  const badge=d=>'<span class="'+(d.commissioned?'done':'building')+'">'+esc(d.status)+'</span>';
  const size=n=>n==null?'—':n.toLocaleString('en-IN',{maximumFractionDigits:9});
  const sourceLink=(page)=>source+'#page='+page;
  const detailsLink=d=>'#dams/'+d.pic;
  const displayName=d=>esc(d.name);
  const extraId=d=>duplicateNames.has(d.name.toLowerCase())?' · '+d.pic:'';
  function init(dataset){
    records=dataset.records;
    source=dataset.source;
    byPic=new Map(records.map(d=>[d.pic,d]));
    search=DamSearch.create(records);
    const seen=new Set();
    for(const d of records){
      const name=d.name.toLowerCase();
      if(seen.has(name))duplicateNames.add(name);
      seen.add(name);
    }
    const done=records.filter(d=>d.commissioned).length;
    const states=[...new Set(records.map(d=>d.state))].sort();
    put('allDams',count(records.length)+' registered dams');
    put('damIntro',count(records.length)+' dams across '+states.length+' states and UTs · '+count(done)+' completed · '+count(records.length-done)+' under construction');
    $('damSource').href=source;
    for(const s of states)$('damState').add(new Option(s,s));
    for(const id of Object.values(fields))$(id).oninput=()=>{page=1;directory()};
    $('damReset').onclick=()=>{for(const id of Object.values(fields))$(id).value='';page=1;directory();$('damQuery').focus()};
    $('damPrev').onclick=()=>turn(page-1);
    $('damNext').onclick=()=>turn(page+1);
    $('damPage').onchange=()=>turn(Number($('damPage').value)||page);
    $('damPage').onkeydown=e=>{if(e.key==='Enter')e.target.blur()};
    $('damToStations').onclick=()=>openDirectory($('damQuery').value.trim());
    $('stationToDams').onclick=()=>browse($('q').value.trim());
    $('selectionPdf').onclick=()=>JalUX.selection(subset);
    $('damFit').onclick=()=>fit();
    $('damRecenter').onclick=()=>pinMap?.setView(coord(active),8);
    $('toggleDamMap').onclick=()=>{
      const show=$('damMapPanel').classList.toggle('opened');
      $('toggleDamMap').setAttribute('aria-expanded',String(show));
      put('toggleDamMap',show?'Hide map':'Show map');
      if(show)mapResults();
    };
    new ResizeObserver(()=>{
      if(view==='dams'&&!active&&$('damMap').clientWidth&&(!resultsMap||shown!==subset))mapResults();
    }).observe($('damMap'));
  }
  function browse(q=''){
    hideSuggestions();$('find').value='';menu(false);
    const href='#dams'+(q?'?'+new URLSearchParams({q}):'');
    if(location.hash===href)route().catch(fail);
    else location.hash=href;
  }
  function open(d){
    hideSuggestions();$('find').value='';
    backLink='#dams';location.hash=detailsLink(d);
  }
  function render(id,params){
    clearTimeout(timer);
    active=byPic.get((id||'').toUpperCase());
    $('damBrowse').hidden=!!active;$('damDetail').hidden=!active;
    if(active){
      profile(active);Live.show('damLive',active.pic);
      return active.name+' · Dams';
    }
    for(const [key,id] of Object.entries(fields))$(id).value=params.get(key)||'';
    page=Number(params.get('page'))||1;
    directory();
    if(id)put('damCount','Unknown dam ID. Showing the directory.');
    return 'Dams';
  }
  function saveFilters(){
    const current=new URLSearchParams();
    for(const [key,id] of Object.entries(fields))if($(id).value)current.set(key,$(id).value);
    if(page>1)current.set('page',page);
    backLink='#dams'+(current.toString()?'?'+current:'');
    if(location.hash!==backLink)history.replaceState(null,'',backLink);
  }
  function directory(preserve=false){
    const state=$('damState').value,status=$('damStatus').value,q=$('damQuery').value.trim(),sort=$('damSort').value;
    subset=search(q).filter(d=>(!state||state===d.state)&&(!status||status===d.status)&&Live.filter(d.pic,$('damData').value));
    if(sort==='alpha')subset.sort((a,b)=>a.name.localeCompare(b.name));
    else if(sort)subset.sort((a,b)=>(b[sort]??-1)-(a[sort]??-1));
    const n=q&&!state&&!status?matches(q).length:0;
    $('damToStations').hidden=!n;
    if(n)put('damToStations','View '+count(n)+' matching station'+(n===1?'':'s')+' ›');
    list();
    clearTimeout(timer);
    if(preserve&&resultsMap){shown=subset;paint()}else timer=setTimeout(mapResults,100);
  }
  function turn(n){
    page=n;list();$('damList').scrollIntoView({block:'start'});
  }
  function list(){
    const total=subset.length,last=Math.ceil(total/pageSize);
    page=Math.max(1,Math.min(last,Math.floor(page)));
    saveFilters();
    const first=(page-1)*pageSize,rows=subset.slice(first,first+pageSize),sort=$('damSort').value;
    const pdf=$('selectionPdf');
    pdf.title='Download all '+count(total)+' matching dams, including those without readings';
    if(!pdf.disabled)put('pdfMsg','');
    put('damCount',total?count(first+1)+'–'+count(first+rows.length)+' of '+count(total)+(total===1?' dam':' dams'):'No matching dams');
    html('damList',rows.length?rows.map(d=>{
      const hint=sort==='height_m'?size(d.height_m)+' m':sort==='gross_mcm'?size(d.gross_mcm)+' MCM':sort==='commissioned'?d.commissioned:d.river;
      return '<a class="damResult" href="'+detailsLink(d)+'"><span><strong>'+displayName(d)+'</strong>'+Live.mark(d.pic)+'<small>'+esc([place(d),hint].filter(Boolean).join(' · ')+extraId(d))+'</small></span>'+badge(d)+'<span class="damArrow" aria-hidden="true">›</span></a>';
    }).join(''):'<p>Try a shorter name, a river or a project code. Clear the filters to search across India.</p>');
    $('damPages').hidden=last<=1;
    $('damPage').max=last||1;$('damPage').value=page;put('damLast',count(last));
    $('damPrev').disabled=page<=1;$('damNext').disabled=page>=last;
  }
  function physicalMap(id){
    const m=JalUX.map(id,{minZoom:3,worldCopyJump:true});
    m.attributionControl.setPrefix(false);
    m.attributionControl.addAttribution('<a href="https://www.naturalearthdata.com/">Natural Earth</a>');
    m.createPane('terrain');m.getPane('terrain').style.zIndex=230;
    base??=get('assets/terrain.json').then(r=>r.json());
    base.then(t=>{
      if(!m.getPane('terrain'))return;
      for(const [key,style] of Object.entries({
        land:{fillColor:'#f0f5ec',color:'#afc7c3',weight:.75},
        lakes:{fillColor:'#cae7ff',color:'#91beda',weight:.8},
        rivers_lake_centerlines:{color:'#72afe6',weight:1.4}
      }))L.geoJSON(t[key],{pane:'terrain',interactive:false,style:{fillOpacity:1,...style}}).addTo(m);
    }).catch(()=>m.attributionControl.addAttribution('Base map unavailable'));
    const streets=L.tileLayer('https://tile.openstreetmap.org/{z}/{x}/{y}.png',{attribution:'© <a href="https://www.openstreetmap.org/copyright">OpenStreetMap</a>'});
    L.control.layers(null,{'Street map':streets},{collapsed:false,position:'bottomleft'}).addTo(m);
    m.on('overlayadd',()=>m.getPane('terrain').style.visibility='hidden');
    m.on('overlayremove',()=>m.getPane('terrain').style.visibility='');
    return m;
  }
  function pin(d,radius=6){
    return L.circleMarker(coord(d),{radius,weight:2,color:'#fff',fillOpacity:1,fillColor:d.commissioned?'#095fec':'#cf6400'}).bindTooltip(displayName(d));
  }
  function fit(){
    if(!resultsMap)return;
    if(!shown.length)resultsMap.setView([22.4,80],4,{animate:false});
    else resultsMap.fitBounds(shown.map(coord),{padding:[26,26],animate:false,maxZoom:9});
    paint();
  }
  function mapResults(){
    if(view!=='dams'||active||!$('damMap').clientWidth||!window.L)return;
    if(!resultsMap){
      resultsMap=physicalMap('damMap');markers=L.layerGroup().addTo(resultsMap);
      resultsMap.on('moveend',paint);
    }
    shown=subset;resultsMap.invalidateSize();resultsMap.closePopup();fit();
  }
  function paint(){
    if(view!=='dams'||active||!resultsMap||!resultsMap.getZoom())return;
    const m=resultsMap,z=m.getZoom(),bounds=m.getBounds().pad(.15),bins=[],grid=new Map(),gap=z>=11?26:44;
    markers.clearLayers();
    // Anchor each cluster at a real record and keep adjacent bubbles apart.
    for(const d of shown){
      if(!bounds.contains(coord(d)))continue;
      const point=m.project(coord(d),z);
      const x=Math.floor(point.x/gap),y=Math.floor(point.y/gap);
      let nearby;
      for(let u=x-1;u<=x+1;u++)for(let v=y-1;v<=y+1;v++){
        const bucket=grid.get(u*1e7+v);
        if(bucket)for(const b of bucket){
          if((!nearby||b.index<nearby.index)&&point.distanceTo(b.point)<gap)nearby=b;
        }
      }
      if(nearby)nearby.group.push(d);
      else{
        const key=x*1e7+y,b={point,group:[d],index:bins.length};
        bins.push(b);if(!grid.has(key))grid.set(key,[]);grid.get(key).push(b)
      }
    }
    for(const {group} of bins){
      if(group.length===1){
        const d=group[0];pin(d).addTo(markers).on('click',()=>open(d));continue;
      }
      const box=L.latLngBounds(group.map(coord)),at=coord(group[0]),n=group.length;
      const icon=L.divIcon({className:'bubble'+(group.every(d=>!d.commissioned)?' buildOnly':group.some(d=>!d.commissioned)?' mixed':''),html:String(n),iconSize:n>=100?[39,39]:[31,31]});
      const done=group.filter(d=>d.commissioned).length;
      const label=count(n)+' dams · '+count(done)+' completed · '+count(n-done)+' under construction';
      const marker=L.marker(at,{icon,title:label,alt:label}).addTo(markers);
      marker.on('click',()=>{
        if(z>=m.getMaxZoom()||box.getNorthEast().equals(box.getSouthWest())){
          const links=group.map(d=>'<a href="'+detailsLink(d)+'">'+displayName(d)+' · '+esc(d.pic)+'</a>').join('');
          L.popup({maxHeight:195}).setLatLng(at).setContent(links).openOn(m);
        }else{
          const zoom=Math.min(m.getMaxZoom(),Math.max(z+1,Math.min(z+3,m.getBoundsZoom(box,false,[60,60]))));
          m.setView(box.getCenter(),zoom,{animate:false});
        }
      });
    }
  }
  function distance(a,b){
    const rad=Math.PI/180;
    const h=Math.sin((a.lat-b.lat)*rad/2)**2+Math.cos(a.lat*rad)*Math.cos(b.lat*rad)*Math.sin((a.lon-b.lon)*rad/2)**2;
    return 12742*Math.asin(Math.sqrt(h));
  }
  function profile(d){
    $('damReturn').href=backLink;
    put('damName',d.name);put('damPic','PIC · '+d.pic);
    put('damLocation',[place(d),d.river].filter(Boolean).join(' · '));html('damBadge',badge(d));
    html('damNumbers',[['Height',d.height_m,'m'],['Length',d.length_m,'m'],['Gross capacity',d.gross_mcm,'MCM'],['Effective capacity',d.effective_mcm,'MCM']]
      .map(([name,value,unit])=>'<div><span>'+name+'</span><b>'+size(value)+(value==null?'':' <small>'+unit+'</small>')+'</b></div>').join(''));
    const facts=[
      ['Year commissioned',d.commissioned||(d.status==='Under construction'?'Under construction':null)],
      ['Dam type',d.type],['Purpose',d.purpose],['River',d.river],['River basin',d.basin],
      ['Design spillway capacity',d.spillway_m3_s==null?null:size(d.spillway_m3_s)+' m³/s'],
      ['Seismic zone',d.seismic_zone],['Owner',d.owner],['Dam safety organisation',d.sdso],
      ['Coordinates',d.coordinates],['Register entry',d.state+' · '+d.state_serial]
    ];
    if(d.aliases.length)facts.push(['Also searchable as',d.aliases.join(' · ')]);
    html('damFacts',facts.map(([label,value])=>'<div><dt>'+label+'</dt><dd>'+esc(value??'—')+'</dd></div>').join(''));
    const note='Height is measured from the lowest foundation. MCM means million cubic metres. A dash indicates an unavailable value.';
    html('damNotes','<p class="muted">'+note+'</p>'+(d.shared_reservoir?'<p class="muted">This reservoir is shared. Its storage is also listed for other structures.</p>':'')+d.notes.map(s=>'<p class="caution">'+esc(s)+'</p>').join(''));
    $('damPdf').href=sourceLink(d.pdf_page);put('damPdf','View NDSA register · PDF page '+d.pdf_page+' (212 MB) ↗');
    if(window.L){
      pinMap??=physicalMap('damPin');
      outlineLayer?.remove();outlineLayer=null;$('damRecenter').onclick=()=>pinMap?.setView(coord(active),8);pinMap.invalidateSize();pinMap.setView(coord(d),8,{animate:false});
      selected?.remove();selected=pin(d,9).addTo(pinMap);
      selected.unbindTooltip().bindTooltip(displayName(d),{permanent:true,direction:'top',offset:[0,-10]}).openTooltip();
    }
    put('damCoords',d.lat.toFixed(5)+'° N, '+d.lon.toFixed(5)+'° E · Register location');
    const near=sites.map(s=>[s,distance(d,s)]).filter(([,km])=>km<=25).sort((a,b)=>a[1]-b[1]).slice(0,3);
    html('damGauges',near.map(([s,km])=>'<a href="#overview/'+esc(s.id)+'">'+esc(s.name)+'<span>'+fmt(km,1)+' km ›</span></a>').join('')+
      '<p class="muted">'+(near.length?'These stations are within 25 km in a straight line. Each reading belongs to its station and may be on another river.':'No archived station within 25 km.')+'</p>');
    $('damName').focus({preventScroll:true});
  }
  function attach(k,shape){
    if(!pinMap||active?.pic!==k||!window.L||outlineLayer)return;
    outlineLayer?.remove();
    outlineLayer=L.geoJSON({type:'MultiPolygon',coordinates:shape.polygons},{interactive:false,style:{color:'#066fbd',weight:1.2,fillColor:'#149af0',fillOpacity:.56}}).addTo(pinMap);
    selected?.bringToFront();
    const focus=()=>pinMap.fitBounds(outlineLayer.getBounds().extend(coord(active)),{padding:[33,35],maxZoom:14,animate:false});
    $('damRecenter').onclick=focus;
    focus();
    put('damCoords',active.lat.toFixed(5)+'° N, '+active.lon.toFixed(5)+'° E · NWDP reference outline')
  }
  function refresh(){if(view==='dams'&&!active&&!$('damList').querySelector(':focus'))directory(true)}
  return {init,render,browse,open,refresh,place,physicalMap,extraId,attach,find:q=>search(q),get:pic=>byPic.get(pic)};
})();
