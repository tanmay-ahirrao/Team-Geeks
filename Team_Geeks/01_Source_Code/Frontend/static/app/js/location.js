/* Location screen: are you at the spot, best GPS reading in 20 s, confirm a pin on the map. */
/* Location screen (Track 1): "are you there?" -> best GPS reading in 20 s -> confirm a pin on the map.
   Uses the page's globals: $, lang, api, tk, XT, TAL, bub, gps, gacc, gtal, gloc. */
const LP_WAIT_MS = 20000, LP_GOOD_M = 10, LP_WEAK_M = 30, LP_DRAG_M = 3;
let gsrc = null, gconf = false, gdev = null, gcap = '', gsecs = null, gmark = '', gasset = '', lpWarned = false;
function locReset(){gsrc=null;gconf=false;gdev=null;gcap='';gsecs=null;gmark='';gasset='';lpWarned=false}
/* the shared format, as sent to the server (also kept with a complaint queued while offline) */
function locFields(){const f={};if(gmark)f.landmark=gmark;if(gasset)f.asset_number=gasset;if(!gps)return f;const a=gps.split(',');
  f.latitude=a[0];f.longitude=a[1];if(gacc!=null)f.accuracy=String(Math.round(gacc));
  f.location_source=gsrc||'GPS';f.location_confirmed=gconf?'true':'false';
  if(gcap)f.captured_at=gcap;if(gsecs!=null)f.capture_seconds=String(gsecs);
  if(gdev){f.device_latitude=gdev.lat.toFixed(6);f.device_longitude=gdev.lon.toFixed(6);f.device_accuracy=String(Math.round(gdev.acc))}
  return f}
/* An uncertain location asks for a landmark or photo once; a second press always goes through (emergencies). */
function locGate(typed,hasPhoto){const unsure=!gps||gsrc==='MANUAL_PIN'||gacc==null||gacc>LP_WEAK_M;
  const landmark=gmark||(typed&&typed!=='General Area'&&typed!==gloc);
  if(!unsure||landmark||hasPhoto||lpWarned)return true;lpWarned=true;return false}

let lpL=null;
function lpLeaflet(){if(window.L)return Promise.resolve();if(lpL)return lpL;
  lpL=new Promise((ok,no)=>{const c=document.createElement('link');c.rel='stylesheet';c.href='/static/vendor/leaflet/leaflet.css';document.head.appendChild(c);
    const s=document.createElement('script');s.src='/static/vendor/leaflet/leaflet.js';s.onload=ok;s.onerror=()=>{lpL=null;no()};document.head.appendChild(s)});
  return lpL}

let LPS=null;                       // the open screen, or null
function lpClose(){const S=LPS;if(!S)return;LPS=null;if(S.watch!=null)navigator.geolocation.clearWatch(S.watch);clearTimeout(S.timer);if(S.map)S.map.remove();S.el.remove()}

function openLocation(say){lpClose();const x=LT[lang];
  const el=document.createElement('aside');el.id='lp';el.setAttribute('role','dialog');el.setAttribute('aria-modal','true');
  el.innerHTML=`<div class="ch"><span>${x.t}</span><button id="lpX" aria-label="Close">×</button></div><div id="lpB"></div>`;
  document.body.appendChild(el);
  const S=LPS={el,say,t0:Date.now(),watch:null,timer:null,best:null,map:null,pin:null};
  $('lpX').onclick=lpClose;
  $('lpB').innerHTML=`<p>${x.ask}</p><button class="btn b1" id="lpYes">${x.yes}</button><button class="sm" id="lpNo">${x.no}</button>`;
  $('lpYes').onclick=()=>lpRead(S);$('lpNo').onclick=()=>lpMap(S,x.tap)}

function lpRead(S){const x=LT[lang];
  if(!navigator.geolocation){lpMap(S,x.fail);return}
  $('lpB').innerHTML=`<p role="status">${x.find} <b id="lpAcc"></b></p><button class="btn b1" id="lpUse" disabled>${x.use}</button>`;
  const done=msg=>{if(LPS!==S||S.watch==null)return;navigator.geolocation.clearWatch(S.watch);S.watch=null;clearTimeout(S.timer);
    const b=S.best;if(b){gdev=b;lpMap(S,b.acc>LP_WEAK_M?x.weak:x.tap)}else lpMap(S,msg||x.fail)};
  S.watch=navigator.geolocation.watchPosition(p=>{if(LPS!==S)return;const c=p.coords;
      if(!S.best||c.accuracy<S.best.acc){S.best={lat:c.latitude,lon:c.longitude,acc:c.accuracy,at:new Date(p.timestamp||Date.now()).toISOString()};
        $('lpAcc').textContent='±'+Math.round(c.accuracy)+' m';$('lpUse').disabled=false}
      if(c.accuracy<=LP_GOOD_M)setTimeout(done,0)},
    e=>{if(e&&e.code===1)done(x.den)},{enableHighAccuracy:true,maximumAge:0,timeout:LP_WAIT_MS});
  S.timer=setTimeout(done,LP_WAIT_MS);
  $('lpUse').onclick=()=>done()}

async function lpMap(S,note){const x=LT[lang],b=S.best;
  $('lpB').innerHTML=`<p id="lpN" role="status">${note}</p><div class="lpq"><input id="lpQ" placeholder="${x.q}" aria-label="${x.q}"><button class="sm" id="lpGo">${x.go}</button></div><div id="lpR"></div><div id="lpM"></div><button class="sm" id="lpSat" hidden>${x.sat}</button><input id="lpK" maxlength="160" placeholder="${x.mark}" aria-label="${x.mark}" value="${gmark.replace(/"/g,'&quot;')}"><input id="lpA" maxlength="40" placeholder="${x.pole}" aria-label="${x.pole}" value="${gasset.replace(/"/g,'&quot;')}"><button class="btn b1" id="lpOk" disabled>${x.ok}</button>`;
  try{await lpLeaflet()}catch(e){if(LPS!==S)return;lpNoMap(S);return}
  if(LPS!==S)return;
  const m=S.map=window.L.map('lpM',{zoomControl:true}).setView(b?[b.lat,b.lon]:[19.15,77.31],b?17:12);
  const street=window.L.tileLayer('https://tile.openstreetmap.org/{z}/{x}/{y}.png',{maxZoom:19,referrerPolicy:'strict-origin-when-cross-origin',attribution:'&copy; OpenStreetMap contributors'}).addTo(m);
  const place=ll=>{if(S.pin)S.pin.setLatLng(ll);else{S.pin=window.L.marker(ll,{draggable:true,autoPan:true}).addTo(m)}$('lpOk').disabled=false};
  if(b){window.L.circle([b.lat,b.lon],{radius:b.acc,weight:1,interactive:false}).addTo(m);place([b.lat,b.lon])}
  m.on('click',e=>place(e.latlng));
  setTimeout(()=>{if(LPS===S)m.invalidateSize()},350);
  $('lpOk').onclick=()=>lpConfirm(S,S.pin.getLatLng(),true);
  const search=async()=>{const q=$('lpQ').value.trim(),out=$('lpR');if(q.length<3)return;let items=[];
    try{items=(await api('/geo/search?q='+encodeURIComponent(q))).items||[]}catch(e){}
    if(LPS!==S)return;out.textContent=items.length?'':x.none;
    items.forEach(it=>{const bt=document.createElement('button');bt.className='sm lpi';bt.textContent=it.name;
      bt.onclick=()=>{out.textContent='';place([it.latitude,it.longitude]);m.setView([it.latitude,it.longitude],17)};out.appendChild(bt)})};
  $('lpGo').onclick=search;$('lpQ').onkeydown=e=>{if(e.key==='Enter'){e.preventDefault();search()}};
  try{const c=await api('/geo/map-config');if(LPS!==S||!c.satellite_url)return;
    const sat=window.L.tileLayer(c.satellite_url,{maxZoom:19,attribution:c.satellite_attribution||''});let on=false;const btn=$('lpSat');btn.hidden=false;
    btn.onclick=()=>{on=!on;m.removeLayer(on?street:sat);(on?sat:street).addTo(m);btn.textContent=on?x.str:x.sat}}catch(e){}}

/* No map (offline, first visit): the reading can still be shared, but it is not marked as confirmed. */
function lpNoMap(S){const x=LT[lang],b=S.best;$('lpM').style.display='none';$('lpQ').parentNode.hidden=true;$('lpN').textContent=x.nomap;
  const ok=$('lpOk');ok.textContent=x.use;ok.disabled=!b;ok.onclick=()=>lpConfirm(S,{lat:b.lat,lng:b.lon},false)}

async function lpConfirm(S,ll,onMap){const x=LT[lang],X=XT[lang],b=S.best,mark=$('lpK').value.trim(),asset=$('lpA').value.trim();
  const moved=!b||(window.L&&window.L.latLng(b.lat,b.lon).distanceTo(ll)>LP_DRAG_M);
  $('lpOk').disabled=true;let r=null;
  if(tk){try{r=await api('/geo/resolve?lat='+ll.lat.toFixed(6)+'&lon='+ll.lng.toFixed(6))}catch(e){}}
  if(LPS!==S)return;
  if(r&&r.in_district===false){$('lpN').textContent=X.gout;$('lpOk').disabled=false;return}
  gps=ll.lat.toFixed(6)+','+ll.lng.toFixed(6);gsrc=moved?'MANUAL_PIN':'GPS';gacc=moved?null:b.acc;gconf=onMap;gmark=mark;gasset=asset;lpWarned=false;
  gcap=(!moved&&b.at)||new Date().toISOString();gsecs=Math.round((Date.now()-S.t0)/100)/10;
  gtal=TAL.includes(r&&r.taluka)?r.taluka:'';gloc=(r&&r.locality)||'';
  const say=S.say;lpClose();
  say(X.gok+' '+([gtal,gloc].filter(Boolean).join(' · ')||gps)+(gsrc==='GPS'?' (±'+Math.round(gacc)+' m)':' ('+x.mine+')'),true)}
