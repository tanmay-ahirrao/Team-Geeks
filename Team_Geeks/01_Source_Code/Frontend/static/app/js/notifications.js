/* Bell and notification panel. */
const notes=()=>live?N:Array.from({length:Math.max(C.stage+1,0)},(_,i)=>({ref:C.ref,s:i,sens:C.sens,ts:new Date(2026,10,24+i,10+i,15)}));
const nlabel=n=>{const t=T[lang];return n.sens&&n.s>=1&&n.s<=4?t.under:t.stages[n.s]};
function bell(){const c=notes().filter(n=>n.ts.getTime()>seen).length,b=$('bd');b.textContent=dig(c);b.style.display=c?'block':'none'}
function npR(){const x=XT[lang],a=notes().slice().sort((p,q)=>q.ts-p.ts);$('npT').textContent=x.nt;$('nl').innerHTML=a.length?a.map(n=>`<div class="nt"><b>${nlabel(n)}</b><small>${n.ref} — ${dig(n.ts.toLocaleString(T[lang].loc,{day:'numeric',month:'short',hour:'numeric',minute:'2-digit'}))}</small></div>`).join(''):`<p class="nt">${x.nn}</p>`}
$('bell').onclick=()=>{npR();$('np').classList.add('on');seen=Date.now();LS.s('ss_seen',String(seen));bell()};$('npX').onclick=()=>$('np').classList.remove('on');
