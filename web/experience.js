'use strict';
const JalUX=(()=>{
  const svg=path=>'<svg class="i" viewBox="0 0 24 24" aria-hidden="true"><path d="'+path+'"/></svg>';
  const download=svg('M12 3v12m-5-5 5 5 5-5M4 15v5h16v-5');
  const loader='<span aria-hidden="true" class="waveLoader"><i></i></span>';
  const reduced=()=>document.body.classList.contains('still')||matchMedia('(prefers-reduced-motion:reduce)').matches;
  function ripple(event){
    if(reduced()||event.button>0||event.isPrimary===false)return;
    const b=event.target.closest('button:not(:disabled),a.primary,a.outline,.quick a,.trendSite,.damResult,nav a');
    if(!b||b.closest('.leaflet-container'))return;
    const box=b.getBoundingClientRect(),layer=document.createElement('span');
    layer.setAttribute('aria-hidden','true');
    layer.className='rippleField';
    const x=event.type==='keydown'?box.width/2:event.clientX-box.left,y=event.type==='keydown'?box.height/2:event.clientY-box.top;
    Object.assign(layer.style,{width:box.width+'px',height:box.height+'px',top:box.top+'px',left:box.left+'px',borderRadius:getComputedStyle(b).borderRadius});
    layer.style.setProperty('--px',x+'px');layer.style.setProperty('--py',y+'px');
    layer.innerHTML='<i></i><i></i><b></b><b></b><b></b>';
    (b.closest('dialog')||document.body).append(layer);
    setTimeout(()=>layer.remove(),760)
  }
  document.addEventListener('pointerdown',ripple,{passive:true});
  document.addEventListener('keydown',e=>{if(!e.repeat&&['Enter',' '].includes(e.key))ripple(e)});
  let collapse;
  window.addEventListener('hashchange',()=>collapse?.());
  function map(id,options={}){
    const box=document.getElementById(id);
    box.setAttribute('role','region');
    box.setAttribute('aria-description','Drag to move. Scroll, pinch or double-click to zoom. Keyboard controls use arrows and plus or minus.');
    const m=L.map(box,{...options,preferCanvas:true,zoomSnap:.25,zoomDelta:1,maxZoom:18,scrollWheelZoom:true,
      doubleClickZoom:true,dragging:true,touchZoom:true,keyboard:true,boxZoom:true,inertia:true,
      zoomAnimation:!reduced(),wheelDebounceTime:35,wheelPxPerZoomLevel:95,bounceAtZoomLimits:false});
    const resize=()=>{if(box.isConnected&&box.clientWidth)m.invalidateSize({pan:false,debounceMoveend:true})};
    const observer=new ResizeObserver(resize);observer.observe(box);
    const zoomLabel=()=>box.dataset.zoom=String(m.getZoom());
    m.on('zoomend',zoomLabel);
    L.control.scale({position:'bottomright',imperial:false,maxWidth:96}).addTo(m);
    const ctl=L.control({position:'topleft'});
    ctl.onAdd=()=>{
      const bar=L.DomUtil.create('div','leaflet-bar expandBar');
      L.DomEvent.disableClickPropagation(bar);L.DomEvent.disableScrollPropagation(bar);
      const btn=L.DomUtil.create('button','expandMap',bar);
      btn.type='button';
      const state=open=>{
        btn.title=open?'Exit large map (Esc)':'Expand map';
        btn.setAttribute('aria-label',btn.title);
        btn.setAttribute('aria-pressed',String(open));
        btn.innerHTML=svg(open?'M4 9h5V4M20 9h-5V4M4 15h5v5m11-5h-5v5':'M4 9V4h5m6 0h5v5M4 15v5h5m6 0h5v-5');
      };
      state(false);
      btn.onclick=e=>{
        e.preventDefault();if(collapse)return collapse();
        const dialog=document.createElement('dialog'),slot=document.createElement('div');
        dialog.className='expandedMap';
        dialog.setAttribute('aria-label',box.getAttribute('aria-label')||'Location map');
        slot.style.height=box.offsetHeight+'px';
        box.replaceWith(slot);document.body.append(dialog);dialog.append(box);
        dialog.showModal();document.body.classList.add('mapOpen');
        state(true);resize();box.focus({preventScroll:true});
        collapse=()=>{
          if(!dialog.isConnected)return;
          collapse=undefined;dialog.close();slot.replaceWith(box);dialog.remove();state(false);
          document.body.classList.remove('mapOpen');resize();btn.focus({preventScroll:true})
        };
        dialog.oncancel=e=>{e.preventDefault();collapse?.()};
        dialog.onkeydown=e=>{if(e.key==='Escape'){e.preventDefault();collapse?.()}};
      };
      return bar
    };
    ctl.addTo(m);
    m.on('unload',()=>observer.disconnect());
    return m
  }
  const hint='<span class="gestureHint">Drag to pan · Scroll, pinch or double-click to zoom · Expand for a larger view</span>';
  let water;
  function stopWater(){collapse?.();if(water){water.remove();water=null}}
  function locationMap(host,w){
    if(!window.L||!Number.isFinite(w.lat)||!Number.isFinite(w.lon))return;
    host.insertAdjacentHTML('afterend','<article class="waterGeo"><div class="row"><h3>Location</h3><button class="linkBtn" id="recenterWater">Recenter</button></div><div id="waterMap" class="damMap" aria-label="Water body location"></div>'+hint+'</article>');
    const center=[w.lat,w.lon];
    water=Dams.physicalMap('waterMap').setView(center,8);
    L.circleMarker(center,{radius:9,weight:3,color:'#fff',fillColor:'#056cdc',fillOpacity:1})
      .addTo(water).bindTooltip(esc(w.name),{permanent:true,direction:'top',offset:[0,-12]}).openTooltip();
    document.getElementById('recenterWater').onclick=()=>water.setView(center,8)
  }
  async function save(button,url,keys,feedback){
    if(button.disabled)return;
    const prev=button.innerHTML;
    const amount=n=>Number(n).toLocaleString('en-IN');
    feedback.textContent=keys?'Including all '+amount(keys.length)+' matching dam'+(keys.length===1?'':'s')+'…':'';
    button.disabled=true;button.setAttribute('aria-busy','true');
    button.innerHTML=loader+'Preparing PDF…';
    try{
      const r=window.Published?await window.Published.pdf(url,keys,feedback):await fetch(url,keys?{method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify({keys})}:{});
      if(!r.ok||!r.headers.get('content-type')?.includes('application/pdf')){
        throw Error(r.status===404?'Report unavailable. Refresh the page and retry.':r.status===429?'The PDF queue is busy. Try again shortly.':'Unable to prepare this report. Try again.')
      }
      const pages=Number(r.headers.get('X-Page-Count'));
      if(keys&&Number(r.headers.get('X-Dam-Count'))!==keys.length)throw Error('The export count did not match your selection. Refresh and retry.');
      const file=await r.blob(),a=document.createElement('a');
      a.href=URL.createObjectURL(file);
      a.download=r.headers.get('content-disposition')?.match(/filename="([^"]+)"/)?.[1]||'JalRakshak.pdf';
      document.body.append(a);a.click();a.remove();setTimeout(()=>URL.revokeObjectURL(a.href),60000);
      feedback.textContent=keys?'PDF ready · '+amount(keys.length)+' dam'+(keys.length===1?'':'s')+' · '+amount(pages)+' page'+(pages===1?'':'s'):'PDF ready. Check your downloads.'
    }catch(e){feedback.textContent=e.message||'Unable to download. Please try again.'}
    finally{button.innerHTML=prev;button.disabled=false;button.removeAttribute('aria-busy')}
  }
  function report(host,key){
    host.innerHTML='<label><input type="checkbox"> Include history</label><button type="button" class="primary">'+download+'Download PDF</button><small role="status"></small>';
    const btn=host.querySelector('button');
    btn.onclick=()=>save(btn,'/api/reports/'+encodeURIComponent(key)+'.pdf?history='+host.querySelector('input').checked,null,host.querySelector('small'))
  }
  function selection(entries){
    const msg=document.getElementById('pdfMsg');
    if(!entries.length){msg.textContent='No dams match your filters.';return}
    save(document.getElementById('selectionPdf'),'/api/reports/selection.pdf',entries.map(d=>d.pic),msg)
  }
  return {map,hint,locationMap,stopWater,report,selection,loader}
})();
