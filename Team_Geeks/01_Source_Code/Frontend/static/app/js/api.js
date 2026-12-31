/* API helper, backend probe, taluka list and the shared screen state. */
async function api(p,o={}){const h={};if(tk)h.Authorization='Bearer '+tk;if(o.json!==undefined)h['Content-Type']='application/json';
const ac=o.timeout?new AbortController():null,tm=ac&&setTimeout(()=>ac.abort(),o.timeout);let r;try{r=await fetch('/api'+p,{method:o.method||'GET',headers:h,body:o.json!==undefined?JSON.stringify(o.json):undefined,signal:ac?ac.signal:undefined})}finally{if(tm)clearTimeout(tm)}let d=null;try{d=await r.json()}catch(e){}
if(!r.ok){const e=new Error(typeof(d&&d.detail)==='string'?d.detail:'ERR');e.s=r.status;if(r.status===401&&tk&&!o.keep401&&!/^\/auth\/(login|register)/.test(p)&&typeof sessionLost==='function')setTimeout(sessionLost,0);throw e}return d}
async function probe(){try{const r=await fetch('/api/health');const d=await r.json();backend=r.ok&&!!d}catch(e){backend=false}return backend}
const TAL=['Nanded', 'Ardhapur', 'Mudkhed', 'Bhokar', 'Biloli', 'Degloor', 'Deglur', 'Kandhar', 'Loha', 'Naigaon', 'Hadgaon', 'Kinwat', 'Mahur', 'Dharmabad', 'Umri', 'Himayatnagar', 'Mukhed'];
let simp=false,sel='',L=[],N=[],photos=[],gps=null,gacc=null,gtal='',gloc='',sr=null,bstt=false,rec=null,drop=false,seen=+(LS.g('ss_seen')||0);const PU={};
