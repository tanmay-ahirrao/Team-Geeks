/* My complaints, data side (Track 7): loading the list in pages of 100, the selected case, photos, and the offline copy.
   Drawing is in case-detail.js (lstR() below is what render() calls). Plain script, shares the global scope.
   Rules kept from before: SY is 'idle' | 'loading' | 'ok' | 'err' (Home reads it); L is newest first (Home shows the first three);
   STAGE in session.js is the only status -> stage mapping. A 401 goes through sessionEnded(); this file never clears the token itself. */
const CASE_PAGE=100,CASE_MAX=1000,CASE_TTL=7*864e5,CASE_KEY='ss_cases:';
let SYG=0;   // generation of the last sync(): an older answer that arrives late is dropped
const CS={filter:'all',sort:'new',q:'',shown:20,open:false,gone:'',cats:null,deps:null,total:0,capped:false,at:0,off:false,stale:0,
  qn:{},pc:{},loading:'',lerr:'',scrollY:0,opener:'',dsText:{},mode:{},busy:{},up:{},seenSel:''};
const caseUid=()=>{try{return uid()}catch(e){return 'anon'}};
const caseShort=(t,n)=>Array.from(String(t||'').replace(/\s+/g,' ').trim()).slice(0,n).join('');

/* One list row from the server. Text of a private complaint is never kept in memory or on the phone. */
function cdItem(g){const it={ref:g.reference_no,stage:stageOf(g.status),status:g.status,tok:g.incident_token||'',
  created:g.created_at?new Date(utc(g.created_at)):null,upd:g.updated_at?new Date(utc(g.updated_at)):null,cat:g.category_id||'',dep:g.department_id||'',
  due:g.due_date?new Date(utc(g.due_date)):null,sens:g.status==='SENSITIVE_HOLD',priv:true,sum:''};
  if(g.photo_count!==undefined)CS.pc[it.ref]=g.photo_count;if(g.open_questions!==undefined)CS.qn[it.ref]=g.open_questions;
  cdMark(it,g.raw_text);return it}
/* priv = show no text, category, place, department or date target. True for sensitive cases and whenever a known category is marked private. */
function cdMark(it,txt){const c=it.cat&&CS.cats?CS.cats[it.cat]:null;it.priv=!!(it.sens||(it.cat&&(!c||c.sensitive||c.identity_hiding)));it.sum=it.priv?'':caseShort(txt!==undefined?txt:it.sum,160)}
async function cdMeta(){
  if(!CS.cats)try{const a=await api('/categories');CS.cats={};a.forEach(c=>{CS.cats[c.category_id]=c})}catch(e){}
  if(!CS.deps)try{const a=await api('/departments');CS.deps={};a.forEach(d=>{CS.deps[d.department_id]=d.department_name})}catch(e){}}
async function cdLoadAll(my){let off=0,total=0;const seen=new Map();
  for(;;){const l=await api('/my/grievances?limit='+CASE_PAGE+'&offset='+off);if(my!==SYG)return null;total=l.total||0;const it=l.items||[];
    it.forEach(g=>{if(!seen.has(g.reference_no))seen.set(g.reference_no,g)});off+=it.length;if(!it.length||off>=total||off>=CASE_MAX)break}
  return{items:Array.from(seen.values()),total}}

/* The offline copy: references, stage, category, a short summary and dates. Never photos, never the full detail,
   never the text of a private complaint. Key contains the user id, 7 days, cleared by casesReset(). */
function cdSave(){try{if(!tk)return;const k=CASE_KEY+caseUid(),items=L.slice(0,200).map(g=>{const o={r:g.ref,s:g.status,c:g.created?+g.created:0,u:g.upd?+g.upd:0,p:g.priv?1:0,z:g.sens?1:0};
    if(!g.priv){o.k=g.cat;o.m=g.sum}return o});localStorage.setItem(k,JSON.stringify({t:Date.now(),n:CS.total,items}))}catch(e){}}
function cdCache(){try{const x=JSON.parse(localStorage.getItem(CASE_KEY+caseUid())||'null');if(!x||!Array.isArray(x.items)||Date.now()-x.t>CASE_TTL){if(x)localStorage.removeItem(CASE_KEY+caseUid());return null}return x}catch(e){return null}}
function cdFromCache(){const x=cdCache();if(!x)return false;
  L=x.items.map(o=>({ref:o.r,stage:stageOf(o.s),status:o.s,tok:'',created:o.c?new Date(o.c):null,upd:o.u?new Date(o.u):null,cat:o.k||'',dep:'',due:null,sens:!!o.z,priv:!!o.p,sum:o.p?'':(o.m||'')}));
  CS.total=x.n||L.length;CS.stale=x.t;CS.off=true;live=true;SY='err';return true}
/* Forget everything about the last person: memory, the offline copy, photo pictures. Called by wipeApp() and endSession(). */
function casesReset(){SYG++;CS.filter='all';CS.sort='new';CS.q='';CS.shown=20;CS.open=false;CS.gone='';CS.total=0;CS.capped=false;CS.at=0;CS.off=false;CS.stale=0;
  CS.qn={};CS.pc={};CS.loading='';CS.lerr='';CS.opener='';CS.dsText={};CS.mode={};CS.busy={};CS.up={};CS.seenSel='';CS.done={};CS.anote={};CS.txtOpen=false;sel='';
  try{Object.keys(PU).forEach(k=>{try{URL.revokeObjectURL(PU[k])}catch(e){}delete PU[k]})}catch(e){}
  try{const del=[];for(let i=0;i<localStorage.length;i++){const k=localStorage.key(i);if(k&&k.indexOf(CASE_KEY)===0)del.push(k)}del.forEach(k=>localStorage.removeItem(k))}catch(e){}
  if(typeof qzReset==='function')qzReset();if(typeof cdWipe==='function')cdWipe()}

/* Photo pictures are fetched with the token and kept as blob addresses until log-out. */
const PUF={};
function cdPhoto(id){if(PU[id])return Promise.resolve(PU[id]);if(PUF[id])return PUF[id];
  return PUF[id]=fetch('/api/photos/'+id,{headers:{Authorization:'Bearer '+tk}}).then(async r=>{delete PUF[id];if(r.status===401){setTimeout(sessionLost,0);return null}if(!r.ok)return null;return PU[id]=URL.createObjectURL(await r.blob())}).catch(()=>{delete PUF[id];return null})}
function phR(){}   // the old photo strip is gone; the photos card is drawn by case-detail.js
function skel(){if(typeof cdList==='function')cdList()}
function lstR(){$('hiT').textContent=XT[lang].hi;if(typeof cdList==='function'){cdList();cdDetail()}}

/* Build the global case C (read by render(), Home and Reports) from the list row it and the server's detail d. */
function cdFill(it,d,ph){if(d.grievance.status){it.status=d.grievance.status;it.stage=stageOf(it.status)}   // the detail is fresher than the list row
  const stg=it.stage,dates=[new Date(utc(d.grievance.created_at))],hist=[];
  (d.status_history||[]).forEach(x=>{const s=SM[x.to_status];const ts=new Date(utc(x.timestamp));hist.push({s,ts,st:x.to_status});if(s!==undefined&&!dates[s])dates[s]=ts});
  for(let i=stg-1;i>=1;i--)if(!dates[i]&&dates[i+1])dates[i]=dates[i+1];
  const sens=it.status==='SENSITIVE_HOLD'||d.policy_verdict_public==='PRIORITY_REVIEW';it.sens=sens;cdMark(it,d.grievance.raw_text);
  const res=L.filter(g=>g.stage===5).length,cg=d.category||{};
  if(hist.length)it.upd=hist[hist.length-1].ts;
  C={ref:it.ref,token:it.tok,stage:stg,status:it.status,sens,priv:it.priv,disputed:null,list:CS.total||L.length,res,pro:(CS.total||L.length)-res,dates,ph,rating:d.my_rating||null,esc:d.escalation||null,
    retake:!!d.grievance.photo_needs_retake,retakeWhy:d.grievance.photo_retake_reason||'',
    txt:it.priv?'':(d.grievance.raw_text||''),tal:it.priv?'':(d.grievance.taluka||''),loc:it.priv?'':(d.grievance.locality||''),
    cat:it.priv?'':(cg.category||''),sub:it.priv?'':(cg.subcategory||''),due:(it.priv||stg===5)?null:(d.grievance.due_date?new Date(utc(d.grievance.due_date)):it.due),
    dep:(it.priv||!it.dep||!CS.deps)?'':(CS.deps[it.dep]||''),deptProgress:Array.isArray(d.department_progress)?d.department_progress:[],created:dates[0],last:hist.length?hist[hist.length-1].ts:null,full:true};
  CS.pc[it.ref]=ph.length}
async function cdPhotos(ref){try{return(await api('/grievances/'+encodeURIComponent(ref)+'/photos')).items||[]}catch(e){if(e.s===401)throw e;return[]}}
/* A case from the list only (offline, or the detail could not be fetched): what the list knows, nothing more. */
function cdPartial(it,err){const res=L.filter(g=>g.stage===5).length;
  C={...EMPTY,ref:it.ref,token:it.tok,stage:it.stage,status:it.status,sens:it.sens,priv:it.priv,list:CS.total||L.length,res,pro:(CS.total||L.length)-res,dates:it.created?[it.created]:[],ph:[],rating:null,
    txt:'',tal:'',loc:'',cat:'',sub:'',due:null,dep:'',created:it.created,last:it.upd,full:false,err:err||''}}

async function sync(){if(!tk)return;const my=++SYG;SY='loading';skel();recR();
  try{
    await cdMeta();
    const l=await cdLoadAll(my);if(!l||my!==SYG)return;
    live=true;SY='ok';CS.off=false;CS.stale=0;CS.lerr='';CS.total=l.total;CS.capped=l.total>l.items.length;CS.at=Date.now();
    const it=l.items;
    if(!it.length){C={...EMPTY};L=[];N=[];cdSave();return}
    L=it.map(cdItem);
    const ds=await Promise.all(it.slice(0,5).map(g=>api('/grievances/'+encodeURIComponent(g.reference_no)).catch(e=>{if(e.s===401)throw e;return null})));
    if(my!==SYG)return;
    N=[];ds.forEach((d,i)=>{if(!d)return;const sens=d.policy_verdict_public==='PRIORITY_REVIEW',row=L[i];
      (d.status_history||[]).forEach(x=>{const s=SM[x.to_status];if(s!==undefined)N.push({ref:d.grievance.reference_no,s,sens,ts:new Date(utc(x.timestamp))})});
      if(sens)row.sens=true;cdMark(row,d.grievance.raw_text);const h=d.status_history||[];if(h.length)row.upd=new Date(utc(h[h.length-1].timestamp))});
    let k=L.findIndex(g=>g.ref===sel);CS.gone='';
    if(sel&&k<0){CS.gone=sel;sel=''}            // a reference that is not in my own list is never requested
    if(k<0)k=0;const row=L[k];
    let d=ds[k];if(!d&&k<5)d=null;
    try{if(!d)d=await api('/grievances/'+encodeURIComponent(row.ref));if(my!==SYG)return;
      cdFill(row,d,await cdPhotos(row.ref))}
    catch(e){if(e.s===401)throw e;if(e.s===403||e.s===404){CS.gone=row.ref;L=L.filter(g=>g!==row);cdPartial(L[0]||row,'')}else cdPartial(row,'load')}
    if(my!==SYG)return;
    cdSave()}
  catch(e){if(my!==SYG)return;
    if(e.s===401){sessionEnded();SY='idle'}
    else{SY='err';CS.lerr='load';if(navigator.onLine===false||e.s===undefined){CS.off=true;if(!L.length)cdFromCache();else CS.stale=CS.at||Date.now()}}}
  finally{if(my===SYG)recR()}}

/* Open one case from the list (not a whole sync): detail and photos of that case only. */
async function cdLoadCase(ref){const row=L.find(g=>g.ref===ref);if(!row){CS.gone=ref;return}
  sel=ref;CS.gone='';CS.loading=ref;const my=SYG;
  if(navigator.onLine===false||CS.off){cdPartial(row,'off');CS.loading='';return}
  try{const d=await api('/grievances/'+encodeURIComponent(ref));if(my!==SYG||sel!==ref)return;cdFill(row,d,await cdPhotos(ref));CS.off=false}
  catch(e){if(my!==SYG||sel!==ref)return;
    if(e.s===401){sessionEnded();return}
    if(e.s===403||e.s===404){CS.gone=ref;sel='';row.priv=true}
    else{cdPartial(row,e.s===undefined?'off':'load');if(e.s===undefined)CS.off=true}}
  finally{if(CS.loading===ref)CS.loading=''}}
