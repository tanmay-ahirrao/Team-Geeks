/* Public map and open data (Reports tab). Aggregated ~1 km cells from /api/public/map only.
   The card stays hidden unless the server answers with data: no backend (static demo) or flag off (404) shows nothing.
   All server text goes in through textContent. */
(function(){
const TX={
mr:{t:'सार्वजनिक तक्रार नकाशा',s:'सुमारे १ कि.मी. चौकटींमधील एकत्रित आकडे. एका महिन्यात {n} पेक्षा कमी तक्रारी असलेले गट आणि संवेदनशील तक्रारी दाखवल्या जात नाहीत.',per:'कालावधी',d:{1:'१ महिना',3:'३ महिने',12:'१२ महिने'},done:'फक्त पूर्ण झालेले महिने दाखवले आहेत.',low:'कमी तक्रारी',high:'जास्त तक्रारी',area:'रंग परिसर दाखवतात, रस्ते नाहीत.',map:'तक्रारींचा नकाशा. हेच आकडे प्रकार व तालुक्यानुसार खालील तक्त्यात आहेत.',tb:'प्रकार आणि तालुक्यानुसार तक्रारी',c:'प्रकार',tk:'तालुका',n:'एकूण',o:'प्रलंबित',dl:'डेटा डाउनलोड करा',load:'माहिती आणत आहे…',none:'या कालावधीत दाखवण्याइतक्या तक्रारी नाहीत. मोठा कालावधी निवडून पाहा.',err:'नकाशाची माहिती आणता आली नाही.',retry:'पुन्हा प्रयत्न करा',nomap:'नकाशा दाखवता आला नाही. आकडे तक्त्यात आहेत.'},
hi:{t:'सार्वजनिक शिकायत नक्शा',s:'लगभग 1 कि.मी. के खानों के सामूहिक आँकड़े। एक महीने में {n} से कम शिकायतों वाले समूह और संवेदनशील शिकायतें नहीं दिखाई जातीं।',per:'अवधि',d:{1:'१ महीना',3:'३ महीने',12:'१२ महीने'},done:'केवल पूरे हो चुके महीने दिखाए गए हैं।',low:'कम शिकायतें',high:'ज़्यादा शिकायतें',area:'रंग इलाके दिखाते हैं, सड़कें नहीं।',map:'शिकायतों का नक्शा। यही आँकड़े श्रेणी और तालुका के अनुसार नीचे तालिका में हैं।',tb:'श्रेणी और तालुका के अनुसार शिकायतें',c:'श्रेणी',tk:'तालुका',n:'कुल',o:'लंबित',dl:'डेटा डाउनलोड करें',load:'जानकारी लाई जा रही है…',none:'इस अवधि में दिखाने लायक पर्याप्त शिकायतें नहीं हैं। लंबी अवधि चुनकर देखें।',err:'नक्शे की जानकारी नहीं लाई जा सकी।',retry:'फिर कोशिश करें',nomap:'नक्शा नहीं दिखाया जा सका। आँकड़े तालिका में हैं।'},
en:{t:'Public complaint map',s:'Combined counts in squares of about 1 km. Groups with fewer than {n} complaints in a month and sensitive cases are not shown.',per:'Period',d:{1:'1 month',3:'3 months',12:'12 months'},done:'Only completed months are shown.',low:'Fewer complaints',high:'More complaints',area:'Colours show areas, not roads.',map:'Map of complaints. The table below gives counts by category and taluka.',tb:'Complaints by category and taluka',c:'Category',tk:'Taluka',n:'Total',o:'Open',dl:'Download the data',load:'Loading…',none:'There are not enough complaints to show for this period. Try a longer period.',err:'The map data could not be loaded.',retry:'Try again',nomap:'The map could not be shown. The counts are in the table.'}};
const HEAT='/static/vendor/leaflet-heat/leaflet-heat-global.js';
const HEAT_COLOURS={.5:'#1a9641',.75:'#ffd000',1:'#d7191c'};   // the same three colours as .pmapBar
let months=3,data=null,state='idle',seq=0,map=null,layer=null,heat=null,heatL=null,fit=true,ui=null;

function el(tag,cls,parent){const e=document.createElement(tag);if(cls)e.className=cls;if(parent)parent.appendChild(e);return e}

function build(card){
  const u={card};
  u.h=el('h2','',card);u.h.id='pmapT';card.setAttribute('role','region');card.setAttribute('aria-labelledby','pmapT');
  u.sub=el('p','pubS',card);
  u.seg=el('div','seg',card);u.seg.setAttribute('role','group');
  u.months=[1,3,12].map(m=>{const b=el('button','sm',u.seg);b.type='button';b.onclick=()=>{if(m===months&&state!=='err')return;months=m;fit=true;load()};return[m,b]});
  u.done=el('p','pmapDone',card);
  u.msg=el('p','rcN',card);u.msg.setAttribute('role','status');
  u.retry=el('button','sm',card);u.retry.type='button';u.retry.onclick=()=>load();
  u.body=el('div','',card);
  u.map=el('div','pmapM',u.body);
  u.key=el('div','pmapKey',u.body);
  u.low=el('span','',u.key);el('span','pmapBar',u.key).setAttribute('aria-hidden','true');u.high=el('span','',u.key);
  u.area=el('p','pmapDone',u.body);
  u.wrap=el('div','pmapW',u.body);u.wrap.tabIndex=0;u.wrap.setAttribute('role','region');
  const tb=el('table','pmapTb',u.wrap);u.cap=el('caption','sr',tb);
  const tr=el('tr','',el('thead','',tb));u.th=[0,1,2,3].map(()=>{const h=el('th','',tr);h.scope='col';return h});
  u.rows=el('tbody','',tb);
  u.dlT=el('p','pmapDl',card);
  const links=el('div','pmapL',card);
  u.links=['csv','json'].map(f=>{const a=el('a','sm',links);a.setAttribute('download','');a.textContent=f.toUpperCase();return[f,a]});
  return u}

function draw(){
  if(!ui||ui.card.hidden)return;
  const x=TX[lang],ok=state==='ok',has=ok&&(data.rows.length>0||data.cells.length>0);
  ui.h.textContent=x.t;
  ui.sub.textContent=x.s.replace('{n}',dig(data?data.min_cell:5));
  ui.seg.setAttribute('aria-label',x.per);
  ui.months.forEach(([m,b])=>{b.textContent=x.d[m];b.setAttribute('aria-pressed',String(m===months))});
  ui.done.textContent=x.done;ui.low.textContent=x.low;ui.high.textContent=x.high;ui.area.textContent=x.area;
  ui.msg.textContent=state==='load'?x.load:state==='err'?x.err:ok&&!has?x.none:'';
  ui.msg.hidden=!ui.msg.textContent;
  ui.retry.textContent=x.retry;ui.retry.hidden=state!=='err';
  ui.body.hidden=!has;ui.dlT.hidden=!has;ui.dlT.textContent=x.dl;
  ui.links.forEach(([f,a])=>{a.parentNode.hidden=!has;a.href=`/api/public/open-data.${f}?months=${months}`});
  ui.cap.textContent=x.tb;ui.wrap.setAttribute('aria-label',x.tb);
  [x.c,x.tk,x.n,x.o].forEach((s,i)=>ui.th[i].textContent=s);
  ui.rows.textContent='';
  if(!has)return;
  data.rows.forEach(r=>{const tr=el('tr','',ui.rows),h=el('th','',tr);h.scope='row';h.textContent=r.category;
    el('td','',tr).textContent=r.taluka;el('td','',tr).textContent=dig(r.count);el('td','',tr).textContent=dig(r.open)});
  drawMap()}

async function drawMap(){
  const x=TX[lang];ui.map.setAttribute('aria-label',x.map);ui.map.setAttribute('role','region');
  ui.map.hidden=ui.key.hidden=ui.area.hidden=!data.cells.length;
  if(!data.cells.length)return;
  try{await lpLeaflet();await heatPlugin()}catch(e){ui.map.hidden=ui.key.hidden=ui.area.hidden=true;ui.msg.textContent=TX[lang].nomap;ui.msg.hidden=false;return}
  if(state!=='ok'||ui.body.hidden||!ui.map.offsetWidth)return;
  const L=window.L;
  if(!map){map=L.map(ui.map,{scrollWheelZoom:false,maxZoom:15}).setView([19.15,77.31],9);   // closer than 15 says nothing about 1 km cells
    L.tileLayer('https://tile.openstreetmap.org/{z}/{x}/{y}.png',{maxZoom:19,referrerPolicy:'strict-origin-when-cross-origin',attribution:'&copy; OpenStreetMap contributors'}).addTo(map);
    layer=L.layerGroup().addTo(map);
    map.on('zoomend',sizeHeat)}
  map.invalidateSize();layer.clearLayers();
  if(fit){fit=false;map.fitBounds(data.cells.map(c=>[c.lat,c.lon]),{padding:[24,24],maxZoom:14,animate:false})}
  drawHeat();
  const h=0.005,t=TX[lang];   // cells are 0.01 degree; lat/lon is the centre. Squares are invisible until hovered but open the counts.
  data.cells.forEach(c=>{const tip=document.createElement('span');tip.textContent=`${t.n}: ${dig(c.count)}, ${t.o}: ${dig(c.open)}`;
    L.rectangle([[c.lat-h,c.lon-h],[c.lat+h,c.lon+h]],{className:'pmapC',weight:1,fillOpacity:0}).bindPopup(tip).addTo(layer)})}

// Loaded after Leaflet, which it needs. A failed download can be tried again.
function heatPlugin(){
  if(window.L.heatLayer)return Promise.resolve();
  if(!heatL)heatL=new Promise((ok,no)=>{const s=document.createElement('script');s.src=HEAT;s.onload=ok;
    s.onerror=()=>{heatL=null;s.remove();no()};document.head.appendChild(s)});
  return heatL}

// Radius in pixels for the current zoom, so a spot covers about 1 km on the ground (never too small to see).
function heatSize(){
  const perPx=156543.03*Math.cos(map.getCenter().lat*Math.PI/180)/2**map.getZoom();
  const radius=Math.max(8,Math.round(450/perPx));
  return{radius,blur:Math.max(6,Math.round(radius*.6))}}
function sizeHeat(){if(heat&&ui.map.offsetWidth)heat.setOptions(heatSize())}

// Only the published cells are drawn, weighted by count. max is at least 10 so one small group is not the hottest possible.
function drawHeat(){
  const points=data.cells.map(c=>[c.lat,c.lon,c.count]),
    opts={...heatSize(),max:Math.max(10,...data.cells.map(c=>c.count)),maxZoom:0,minOpacity:.35,gradient:HEAT_COLOURS};
  if(!heat)heat=window.L.heatLayer(points,opts).addTo(map);
  else{heat.setOptions(opts);heat.setLatLngs(points)}}

function hide(){data=null;state='idle';ui.card.hidden=true}

async function load(){
  if(!ui||!backend)return;
  const n=++seq,shown=!ui.card.hidden;
  if(shown){state='load';draw()}
  let r=null,body=null;
  try{r=await fetch('/api/public/map?months='+months);if(r.ok)body=await r.json()}catch(e){}
  if(n!==seq)return;                                   // a newer period was chosen meanwhile
  if(r&&r.status===404){hide();return}                 // feature is off
  if(body&&Array.isArray(body.cells)&&Array.isArray(body.rows)){data=body;state='ok';ui.card.hidden=false;draw();return}
  if(r&&r.ok){hide();return}                           // a static host answering with something else
  if(!r&&!shown){hide();return}                        // no server
  state='err';ui.card.hidden=false;draw()}

const card=document.getElementById('pmap'),view=document.getElementById('v2');
if(!card||!view)return;
ui=build(card);
let was=view.classList.contains('on');
new MutationObserver(()=>{const on=view.classList.contains('on');if(on&&!was)load();was=on}).observe(view,{attributes:true,attributeFilter:['class']});
new MutationObserver(draw).observe(document.documentElement,{attributes:true,attributeFilter:['lang']});
})();
