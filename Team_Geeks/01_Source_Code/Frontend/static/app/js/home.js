/* Citizen home (v27.5, Track 4): the "Recent complaints" card and the skip link. The public figures card is in reports.js,
   the desktop switch (DK) in core.js. States of the list: signed out, loading, error, offline, empty, filled. */
const RCN=3;   // complaints shown on Home; the rest are one tap away in My complaints
function miniN(n){let h='';for(let i=0;i<6;i++)h+=`<span class="${i<=n?'d':''}"></span>`+(i<5?`<u class="${i<n?'d':''}"></u>`:'');return `<div class="mini" aria-hidden="true">${h}</div>`}
function recR(){const e=$('recCard');if(!e)return;const x=XT[lang],t=T[lang],a0=live?L:(C.stage>=0?[{ref:C.ref,stage:C.stage,created:null}]:[]),
 a=a0.slice().sort((p,q)=>(q.created?+q.created:0)-(p.created?+p.created:0)),off=typeof navigator!=='undefined'&&navigator.onLine===false,
 had=e.contains(document.activeElement);let h=`<h2 id="rcT">${x.rcT}</h2>`;e.removeAttribute('aria-busy');
if(backend&&!tk)h+=`<p class="rcN">${x.rcIn}</p><button type="button" class="sm rcB" id="rcLogin">${AT[lang].t}</button>`;
else if(SY==='loading'&&!a.length){e.setAttribute('aria-busy','true');h+='<div class="sk" aria-hidden="true"></div><div class="sk" style="width:70%" aria-hidden="true"></div><div class="sk" style="width:85%" aria-hidden="true"></div>'}
else if(SY==='err'&&!a.length)h+=`<p class="rcN" role="status">${off?x.rcOff:x.rcErr}</p>${off?'':`<button type="button" class="sm rcB" id="rcRetry">${x.rcRetry}</button>`}`;
else if(!a.length)h+=`<p class="rcN">${x.rcNone}</p>`;
else{h+=`<div class="rcL">`+a.slice(0,RCN).map(g=>`<button type="button" class="rcI" data-r="${esc(g.ref)}"><span class="rcM"><b class="rcR">${esc(g.ref)}</b><span class="rcS">${t.stages[g.stage]||''}</span>${g.created?`<small>${dig(g.created.toLocaleDateString(t.loc,{day:'numeric',month:'short',year:'numeric'}))}</small>`:''}${miniN(g.stage)}</span><svg viewBox="0 0 24 24" aria-hidden="true"><path d="M9 6l6 6-6 6"/></svg></button>`).join('')+`</div>`;
 if(off||SY==='err')h+=`<p class="rcN" role="status">${x.rcStale}</p>`;
 h+=`<button type="button" class="sm rcB" id="rcAll">${x.rcAll}${live?' ('+dig(a.length)+')':''}</button>`}
e.innerHTML=h;
e.querySelectorAll('.rcI').forEach(b=>b.onclick=async()=>{sel=b.dataset.r;go(1);if(live){await sync();render()}});
const on=(id,f)=>{const b=$(id);if(b)b.onclick=f};on('rcAll',()=>go(1));on('rcLogin',()=>showAuth());on('rcRetry',()=>{sync().then(render)});
if(had){const hh=$('rcT');hh.tabIndex=-1;hh.focus({preventScroll:true})}}
function homeR(){recR();$('stCard').hidden=!!(backend&&!tk);const k=$('skip');if(k)k.textContent=XT[lang].skip}
// Back online: reload the list and the public figures; going offline: say so.
addEventListener('offline',recR);
addEventListener('online',()=>{loadPub();if(tk&&backend)sync().then(render);else recR()});
