/* Public figures (Reports tab and Home). Real numbers from /api/public/stats only: nothing is shown until the server answers. */
let PUB=null,PUBE=false;
async function loadPub(){if(!backend)return;try{const r=await fetch('/api/public/stats');if(r.ok){PUB=await r.json();PUBE=false}else PUBE=true}catch(e){PUBE=true}pubR()}
function pubR(){const x=XT[lang];['pub','pubH'].forEach(id=>{const e=$(id);if(!e)return;
if(!backend){e.hidden=true;return}
const head=`<h2>${x.pubT}</h2>`;e.hidden=false;e.removeAttribute('aria-busy');
if(PUB){const none=!((PUB.live_total||0)+(PUB.historical_total||0)),v=k=>dig(PUB[k]==null?'\u2014':String(PUB[k]));
e.innerHTML=`${head}<p class="pubS">${x.pubS}</p><div class="q pubQ"><div><b>${none?'\u2014':v('overall_resolution_rate_pct')+'%'}</b>${x.pubR}</div><div><b>${v('live_resolved')}</b>${x.pubL}</div><div><b>${v('historical_total')}</b>${x.pubH}</div></div>`}
else if(PUBE)e.innerHTML=`${head}<p class="rcN">${x.pubNA}</p>`;
else{e.setAttribute('aria-busy','true');e.innerHTML=`${head}<div class="sk" aria-hidden="true"></div><div class="sk" style="width:70%" aria-hidden="true"></div>`}})}
