/* My complaints, screen side (Track 7): the list (filters, search, sort, pages), the case detail (header, what happens next, timeline,
   photos, questions, confirm, dispute, rating), the lightbox, and the way in from the bell panel.
   Plain script. Everything user- or server-written goes in with textContent; this file builds DOM nodes only.
   Data side is in complaints.js, the follow-up questions in questions.js, strings in i18n-cases.js, styles in css/cases.css. */
const SVGNS='http://www.w3.org/2000/svg',ICC={};
/* Icon numbers: the line icons added to IC in core.js (0-3 are the navigation icons). */
const I={copy:4,share:5,refresh:6,search:7,check:8,clock:9,alert:10,off:11,cam:12,back:13,x:14,shield:15,tool:16,inbox:17,eye:18,ask:19,star:20,listen:21,plus:22,info:23,next:24};
function ic(i,c){const s=document.createElementNS(SVGNS,'svg');s.setAttribute('viewBox','0 0 24 24');s.setAttribute('aria-hidden','true');s.setAttribute('focusable','false');s.setAttribute('class','cdi'+(c?' '+c:''));
  let t=ICC[i];if(!t){t=ICC[i]=new DOMParser().parseFromString('<svg xmlns="'+SVGNS+'">'+IC[i]+'</svg>','image/svg+xml').documentElement}
  Array.from(t.childNodes).forEach(n=>s.appendChild(document.importNode(n,true)));return s}
/* h('div',{class,text,id,on:{click:f},a:{'aria-label':'x'},disabled:true},[children]) */
function h(tag,o,kids){const e=document.createElement(tag);o=o||{};
  for(const k in o){const v=o[k];if(v===undefined||v===null||v===false)continue;
    if(k==='class')e.className=v;else if(k==='text')e.textContent=v;else if(k==='on'){for(const ev in v)e.addEventListener(ev,v[ev])}
    else if(k==='a'){for(const n in v){if(v[n]!==undefined&&v[n]!==null&&v[n]!==false)e.setAttribute(n,v[n]===true?'':String(v[n]))}}
    else e[k]=v}
  (kids||[]).forEach(c=>{if(c===null||c===undefined||c===false)return;e.appendChild(typeof c==='string'?document.createTextNode(c):c)});return e}
const btn=(text,o,icon)=>h('button',Object.assign({type:'button'},o||{}),[icon!==undefined?ic(icon):null,icon!==undefined?h('span',{text}):text]);
const fmtD=d=>d?dig(new Date(d).toLocaleDateString(T[lang].loc,{day:'numeric',month:'short',year:'numeric'})):'';
const fmtDT=d=>d?dig(new Date(d).toLocaleString(T[lang].loc,{day:'numeric',month:'short',year:'numeric',hour:'numeric',minute:'2-digit'})):'';
const fmtT=ts=>{const d=new Date(ts),n=new Date();return d.toDateString()===n.toDateString()?dig(d.toLocaleTimeString(T[lang].loc,{hour:'2-digit',minute:'2-digit'})):fmtDT(d)};
function rel(d){if(!d)return'';const m=Math.floor((Date.now()-d)/6e4);if(m<1)return cx('rNow');if(m<60)return cx('rMin',{n:m});const hr=Math.floor(m/60);return hr<24?cx('rHr',{n:hr}):cx('rDay',{n:Math.floor(hr/24)})}
const cdOff=()=>navigator.onLine===false||CS.off;
function cdNote(m,k){if(typeof toast==='function')toast(m,k);const l=$('live');if(l){l.textContent='';setTimeout(()=>{l.textContent=m},30)}}
function cdSec(id,sig,fn){const e=$(id);if(!e)return;if(e.dataset.sig===sig)return;e.dataset.sig=sig;e.textContent='';fn(e)}

/* ---- status of one case: a word and an icon, never colour alone ---- */
const cdKind=g=>g.stage<=1?'open':g.stage===5?'done':'prog';
function cdStat(g){const t=T[lang];
  if(g.status==='DISPUTED_REOPENED')return{txt:cx('stDis'),ic:I.alert,k:'dis'};
  if(g.status==='CITIZEN_SATISFIED')return{txt:cx('stSat'),ic:I.check,k:'done'};
  if(g.stage===5)return{txt:t.stages[5],ic:I.check,k:'done'};
  if(g.sens&&g.stage>=1&&g.stage<=4)return{txt:t.under,ic:I.shield,k:'rev'};
  return{txt:t.stages[g.stage]||'',ic:g.stage<=0?I.inbox:g.stage===1?I.eye:I.tool,k:g.stage<=1?'open':'prog'}}
const cdCat=g=>{const c=CS.cats&&CS.cats[g.cat];return c?c.category:''};
function cdNext(g){if(g.status==='RESOLVED')return{ic:I.check,txt:cx('nxC')};
  const q=CS.qn[g.ref];if(q>0&&!g.priv)return{ic:I.ask,txt:q===1?cx('nxQ1'):cx('nxQ',{n:q})};
  if(CS.pc[g.ref]!==undefined&&CS.pc[g.ref]<3&&g.stage<5&&!g.priv)return{ic:I.cam,txt:cx('nxP')};return null}
function cdView(){const q=CS.q.trim().toLowerCase().replace(/\s+/g,' '),qr=q.replace(/[\s-]/g,'');
  const hit=g=>!q||g.ref.toLowerCase().replace(/-/g,'').includes(qr)||g.ref.toLowerCase().includes(q)||(!g.priv&&((g.sum||'').toLowerCase().includes(q)||cdCat(g).toLowerCase().includes(q)||cdName(cdCat(g)).includes(q)));
  const base=L.filter(hit),cnt={all:base.length,open:0,prog:0,done:0};base.forEach(g=>cnt[cdKind(g)]++);
  let a=CS.filter==='all'?base.slice():base.filter(g=>cdKind(g)===CS.filter);
  const tm=d=>d?+d:0;
  if(CS.sort==='old')a.sort((p,r)=>tm(p.created)-tm(r.created));else if(CS.sort==='upd')a.sort((p,r)=>tm(r.upd||r.created)-tm(p.upd||p.created));else a.sort((p,r)=>tm(r.created)-tm(p.created));
  return{a,cnt}}

/* ---- list ---- */
let cdAnnT=0;
function cdAnn(){clearTimeout(cdAnnT);cdAnnT=setTimeout(()=>{const l=$('cdlv');if(l){l.textContent='';l.textContent=cx('res',{n:cdView().a.length})}},350)}
function cdInit(){if($('cdbar'))return;
  const lst=$('lst'),cd=$('cd');if(!lst||!cd)return;
  const chips=h('div',{class:'cdflt',id:'cdflt',a:{role:'group'}});
  ['all','open','prog','done'].forEach(f=>chips.appendChild(h('button',{type:'button',class:'cdch',a:{'data-f':f},on:{click:()=>{CS.filter=f;CS.shown=20;cdList();cdAnn()}}},[h('span',{class:'cdct'}),h('b',{class:'cdcn'})])));
  const inp=h('input',{type:'search',id:'cdsearch',class:'cdin',autocomplete:'off',maxLength:80,a:{enterkeyhint:'search',spellcheck:'false'},on:{input:e=>{CS.q=e.target.value;CS.shown=20;cdList();cdAnn()}}});
  const sel1=h('select',{id:'cdso',class:'cdin',on:{change:e=>{CS.sort=e.target.value;cdList();cdAnn()}}});
  ['new','old','upd'].forEach(v=>sel1.appendChild(h('option',{value:v})));
  const bar=h('div',{id:'cdbar',class:'cdbar'},[chips,h('p',{id:'cdhint',class:'cdfine'}),
    h('div',{class:'cdtools'},[h('label',{class:'cdfld',htmlFor:'cdsearch'},[h('span',{id:'cdql'}),inp]),h('label',{class:'cdfld',htmlFor:'cdso'},[h('span',{id:'cdsl'}),sel1])]),
    h('div',{class:'cdrf'},[btn('',{id:'cdrf',class:'sm cdbtn',on:{click:()=>{if(SY==='loading')return;sync().then(render)}}},I.refresh),h('span',{id:'cdupd',class:'cdfine',a:{role:'status'}})])]);
  lst.append(bar,h('div',{id:'cdst'}),h('ul',{id:'cdls',class:'cdls',a:{role:'list'}}),h('div',{id:'cdmo',class:'cdmo'}),h('p',{id:'cdfn',class:'cdfine'}),h('div',{id:'cdlv',class:'sr',a:{role:'status','aria-live':'polite'}}));
  cd.append(btn('',{id:'cdbk',class:'sm cdbk',on:{click:()=>cdClose()}},I.back),h('div',{id:'cdx'}),h('section',{id:'cdh',class:'card cdh',a:{'aria-labelledby':'cdRef'}}),
    h('section',{id:'cdn',class:'card'}),h('section',{id:'cdt',class:'card'}),h('section',{id:'cdp',class:'card'}),h('div',{id:'cdq'}),h('div',{id:'cda'}),h('p',{id:'cde',class:'cdfine cdempty'}))}
function cdList(){cdInit();const bar=$('cdbar');if(!bar)return;const lst=$('lst');lst.hidden=!tk;if(!tk)return;
  const n=L.length,{a,cnt}=cdView(),st=$('cdst'),ul=$('cdls'),mo=$('cdmo'),off=cdOff();
  bar.hidden=!n;$('cdflt').setAttribute('aria-label',cx('fGrp'));
  bar.querySelectorAll('.cdch').forEach(b=>{const f=b.dataset.f,on=CS.filter===f;b.setAttribute('aria-pressed',String(on));b.classList.toggle('on',on);
    b.firstChild.textContent=cx({all:'fAll',open:'fOpen',prog:'fProg',done:'fDone'}[f]);b.lastChild.textContent=dig(cnt[f])});
  $('cdhint').textContent=cx('fHint');$('cdql').textContent=cx('find');$('cdsearch').placeholder=cx('findPh');$('cdsl').textContent=cx('sort');
  const so=$('cdso');['new','old','upd'].forEach((v,i)=>{so.options[i].textContent=cx({new:'sNew',old:'sOld',upd:'sUpd'}[v])});so.value=CS.sort;
  const rf=$('cdrf');rf.lastChild.textContent=cx('refresh');rf.disabled=SY==='loading';rf.setAttribute('aria-busy',String(SY==='loading'));rf.classList.toggle('spin',SY==='loading');
  const when=CS.off&&CS.stale?CS.stale:CS.at;$('cdupd').textContent=when?cx(CS.off?'updOff':'upd',{t:fmtT(when)}):'';
  $('cdfn').textContent=n?cx('cacheNote'):'';
  /* banners and states */
  st.textContent='';ul.textContent='';mo.textContent='';ul.hidden=false;
  if(off&&n)st.appendChild(h('p',{class:'cdnote',a:{role:'status'}},[ic(I.off),h('span',{text:cx('offB')})]));
  else if(SY==='err'&&n&&!off)st.appendChild(h('div',{class:'cdnote err',a:{role:'alert'}},[ic(I.alert),h('span',{text:cx('err')}),btn(cx('retry'),{class:'sm',on:{click:()=>sync().then(render)}})]));
  if(CS.capped&&n)st.appendChild(h('p',{class:'cdnote',a:{role:'status'}},[ic(I.info),h('span',{text:cx('capN',{a:n,b:CS.total})})]));
  if(!n){ul.hidden=true;
    if(SY==='loading'||SY==='idle'&&tk&&!CS.at&&!CS.lerr){st.appendChild(h('div',{class:'cdsk',a:{'aria-busy':'true','aria-label':cx('loadC')}},[h('div',{class:'sk'}),h('div',{class:'sk',style:'width:70%'}),h('div',{class:'sk',style:'width:85%'})]));return}
    if(off){st.appendChild(h('div',{class:'cdnote err',a:{role:'status'}},[ic(I.off),h('span',{text:cx('offNone')})]));return}
    if(SY==='err'){st.appendChild(h('div',{class:'cdnote err',a:{role:'alert'}},[ic(I.alert),h('span',{text:cx('err')}),btn(cx('retry'),{class:'sm',on:{click:()=>sync().then(render)}})]));return}
    st.appendChild(h('div',{class:'cdempty2'},[h('h3',{text:cx('none')}),h('p',{text:cx('noneP')}),btn(cx('fileB'),{class:'btn b1',on:{click:()=>openChat()}},I.plus)]));return}
  if(!a.length){st.appendChild(h('div',{class:'cdempty2'},[h('p',{text:cx('nomatch')}),btn(cx('clr'),{class:'sm',on:{click:()=>{CS.filter='all';CS.q='';$('cdsearch').value='';CS.shown=20;cdList();cdAnn()}}})]));return}
  const fa=document.activeElement&&ul.contains(document.activeElement)?document.activeElement.dataset.k:'';
  a.slice(0,CS.shown).forEach(g=>ul.appendChild(cdCard(g)));
  const sh=Math.min(CS.shown,a.length);
  mo.appendChild(h('p',{class:'cdfine',text:cx('shown',{a:sh,b:a.length})}));
  if(a.length>CS.shown)mo.appendChild(btn(cx('more'),{id:'cdmore',class:'sm cdbtn',on:{click:()=>{const old=CS.shown;CS.shown+=20;cdList();const nb=ul.children[old]&&ul.children[old].querySelector('.cdo');if(nb)nb.focus({preventScroll:false})}}},I.plus));
  if(fa){const t=ul.querySelector('[data-k="'+fa.replace(/["\\]/g,'')+'"]');if(t)t.focus({preventScroll:true})}}
function cdCard(g){const s=cdStat(g),nx=cdNext(g),on=g.ref===C.ref&&C.stage>=0;
  const meta=[cx('filed',{d:fmtD(g.created)})];
  const o=h('button',{type:'button',class:'cdo hrow',a:{'data-r':g.ref,'data-k':'o:'+g.ref,'aria-label':cx('openC',{ref:g.ref}),'aria-current':on?'true':false},on:{click:()=>cdOpenCase(g.ref)}},[
    h('span',{class:'cdr',text:g.ref}),
    h('span',{class:'cdcat',text:g.priv?cx('sensCat'):cdName(cdCat(g))}),
    h('span',{class:'cdsum',text:g.priv?cx('sensSum'):g.sum}),
    h('span',{class:'cdsr'},[h('span',{class:'cdbad '+s.k},[ic(s.ic),h('span',{text:s.txt})]),h('span',{class:'cdstg',text:cx('stg',{n:g.stage+1})})]),
    h('span',{class:'cdmeta'},[h('span',{text:meta[0]}),g.upd?h('time',{class:'cdupd',dateTime:g.upd.toISOString(),title:fmtDT(g.upd),text:cx('updated',{r:rel(g.upd)})}):null]),
    nx?h('span',{class:'cdnx'},[ic(nx.ic),h('span',{text:nx.txt})]):null]);
  const cp=btn('',{class:'cdcp',a:{'data-k':'c:'+g.ref,'aria-label':cx('copy')+' '+g.ref},on:{click:()=>cdCopy(g.ref)}},I.copy);cp.lastChild.className='sr';cp.lastChild.textContent=cx('copy');
  return h('li',{class:'card cdc'+(on?' on':'')},[o,cp])}

/* ---- opening and closing a case ---- */
async function cdOpenCase(ref){
  if(!L.some(g=>g.ref===ref)){CS.gone=ref;sel='';CS.open=true;cdDetail();return}   // never ask the server for a reference that is not in my own list
  if(tab!==1)go(1);CS.scrollY=window.scrollY;CS.opener=ref;sel=ref;CS.seenSel=ref;CS.gone='';CS.open=true;
  if(!DK&&!(history.state&&history.state.ssCase))history.pushState({ssCase:1},'');
  CS.loading=ref;cdDetail();cdList();await cdLoadCase(ref);render();
  if(!DK&&CS.open){const t=$('cdRef');if(t)t.focus({preventScroll:false})}}
function cdClose(){if(history.state&&history.state.ssCase){history.back();return}cdCloseNow()}
function cdCloseNow(){const r=CS.opener;CS.open=false;CS.gone='';sel='';CS.seenSel='';cdLb(-1);render();window.scrollTo(0,CS.scrollY||0);
  const b=r&&document.querySelector('#cdls [data-k="o:'+r.replace(/["\\]/g,'')+'"]');if(b)b.focus({preventScroll:true})}
addEventListener('popstate',()=>{if(CS.open&&!(history.state&&history.state.ssCase))cdCloseNow()});
/* the way in from Home and from the bell: sel=ref; go(1); await sync(); render(). Phones then show the detail screen. */
function cdAuto(){if(tab!==1)return;
  if(sel&&sel!==CS.seenSel){CS.seenSel=sel;CS.open=true;CS.gone='';if(!DK&&!(history.state&&history.state.ssCase))history.pushState({ssCase:1},'')}
  else if(!sel&&CS.gone&&!CS.open){CS.open=true;if(!DK&&!(history.state&&history.state.ssCase))history.pushState({ssCase:1},'')}}

/* ---- detail ---- */
function cdDetail(){cdInit();const cd=$('cd');if(!cd)return;cdAuto();
  const v1=$('v1');v1.classList.toggle('cd-open',!!CS.open);cd.hidden=!tk;if(!tk)return;
  const gone=!!CS.gone,wait=!!CS.loading&&C.ref!==CS.loading,none=!gone&&!wait&&C.stage<0,part=!C.full;
  $('cdbk').lastChild.textContent=cx('back');
  const show=(id,on)=>{const e=$(id);if(e)e.hidden=!on};
  cdSec('cdx',[gone,wait,C.err,lang,cdOff(),C.ref,none].join('|'),x=>{
    if(gone){x.appendChild(h('div',{class:'card cdgone',a:{role:'alert'}},[ic(I.alert),h('h3',{text:cx('gone'),tabIndex:-1,id:'cdRef'}),h('p',{text:cx('goneP')}),btn(cx('back'),{class:'btn b1',on:{click:()=>cdClose()}},I.back)]))}
    else if(wait){x.appendChild(h('div',{class:'card',a:{'aria-busy':'true','aria-label':cx('loadC')}},[h('div',{class:'sk'}),h('div',{class:'sk',style:'width:70%'}),h('div',{class:'sk',style:'width:85%'})]))}
    else if(C.err==='load'&&C.stage>=0){x.appendChild(h('div',{class:'cdnote err',a:{role:'alert'}},[ic(I.alert),h('span',{text:cx('loadE')}),btn(cx('retry'),{class:'sm',on:{click:async()=>{CS.loading=C.ref;cdDetail();await cdLoadCase(C.ref);render()}}})]))}
    else if(part&&C.stage>=0&&cdOff()){x.appendChild(h('p',{class:'cdnote',a:{role:'status'}},[ic(I.off),h('span',{text:cx('offD')})]))}});
  const ok=!gone&&!wait&&!none;
  show('cdh',ok);show('cdt',ok);show('cdn',ok&&C.stage>=0);show('cdp',ok&&!part);show('cdq',ok&&!part);show('cda',ok&&!part);show('cde',none&&L.length>0);
  $('cde').textContent=none&&L.length?cx('selC'):'';
  if(!ok){if(gone||wait){['cdh','cdt','cdn','cdp','cda'].forEach(i=>{const e=$(i);if(e){e.textContent='';delete e.dataset.sig}})}return}
  cdHead();cdNextC();cdTl();if(!part)cdPhotos2();if(!part){qzDraw();cdActs()}else{$('cdp').textContent='';$('cda').textContent=''}}

function cdPlain(){const t=T[lang];return C.sens&&C.stage>=1&&C.stage<=4?t.under:t.stages[C.stage]||''}
function cdHead(){const s=cdStat(C);
  cdSec('cdh',[C.ref,C.stage,C.status,lang,C.cat,C.loc,C.dep,C.last&&+C.last,C.priv,C.full,cdOff(),!!CS.txtOpen,(C.txt||'').length].join('|'),e=>{
    e.appendChild(h('div',{class:'cdtop'},[h('h2',{id:'cdRef',class:'cdrefh',tabIndex:-1,a:{'aria-label':cx('openC',{ref:C.ref}).replace(C.ref,'')+C.ref},text:C.ref}),
      btn('',{class:'cdcp2 sm',on:{click:()=>cdCopy(C.ref)}},I.copy)]));
    e.querySelector('.cdcp2').lastChild.textContent=cx('copy');
    e.appendChild(h('div',{class:'cdsr'},[h('span',{class:'cdbad '+s.k},[ic(s.ic),h('span',{text:s.txt})]),h('span',{class:'cdstg',text:cx('stg',{n:C.stage+1})})]));
    const dl=h('dl',{class:'cddl'});const row=(k,v)=>{if(!v)return;dl.appendChild(h('dt',{text:k}));dl.appendChild(h('dd',{text:v}))};
    row(cx('dc'),C.priv?'':[C.cat,C.sub].filter(Boolean).map(cdName).join(' – '));row(cx('dd'),C.priv?'':cdName(C.dep));row(cx('df'),fmtDT(C.created||(C.dates&&C.dates[0])));
    row(cx('lastU'),C.last?fmtDT(C.last)+' ('+rel(C.last)+')':'');row(cx('dl'),C.priv?'':[C.loc,C.tal].filter(Boolean).join(', '));
    if(C.token)row(cx('tok'),C.token);
    e.appendChild(dl);
    if(C.priv)e.appendChild(h('p',{class:'cdnote'},[ic(I.shield),h('span',{text:cx('sensNote')})]));
    else if(C.txt){const long=C.txt.length>300;e.appendChild(h('div',{class:'cdwrote'},[h('h3',{text:cx('dw')}),h('p',{class:'cdtxt'+(long&&!CS.txtOpen?' clip':''),id:'cdtxt',text:C.txt}),
      long?btn(CS.txtOpen?cx('rl'):cx('rm'),{class:'sm',a:{'aria-expanded':String(!!CS.txtOpen),'aria-controls':'cdtxt'},on:{click:()=>{CS.txtOpen=!CS.txtOpen;cdHead()}}}):null]))}
    const acts=h('div',{class:'cdrow'});
    acts.appendChild(btn(cx('share'),{class:'sm',on:{click:()=>cdShare()}},I.share));
    if(typeof TTS!=='undefined'&&TTS&&C.stage>=0)acts.appendChild(btn(cx('listen'),{class:'sm',on:{click:()=>say(C.ref.replace(/-/g,' ')+'. '+cdPlain())}},I.listen));
    e.appendChild(acts)})}
function cdNextC(){const k=C.status==='RESOLVED'?'res':(C.status==='CITIZEN_SATISFIED'||C.status==='CLOSED')?'closed':C.status==='DISPUTED_REOPENED'?'dis':'go',dd=k==='go'&&C.due?+C.due:0;
  cdSec('cdn',[C.ref,k,dd,lang].join('|'),e=>{e.appendChild(h('h3',{text:cx('nx')}));
    const p=k==='res'?cx('nxRes'):k==='closed'?cx('nxClosed'):k==='dis'?cx('nxDis'):cx('noti');
    if(k==='go'&&C.due)e.appendChild(h('p',{class:'cdtarget',text:cx('due',{d:fmtD(C.due)})}));
    e.appendChild(h('p',{text:p}))})}
function cdTl(){const t=T[lang],done=C.status==='CITIZEN_SATISFIED'||C.status==='CLOSED',ds=(C.dates||[]).map(d=>d?+d:0).join(','),dp=(C.deptProgress||[]);
  cdSec('cdt',[C.ref,C.stage,C.status,C.sens,lang,ds,dp.map(p=>p.task_id+':'+p.status).join(',')].join('|'),e=>{e.appendChild(h('h3',{text:cx('tl')}));
    if(dp.length&&!C.priv){const dl=h('ul',{class:'cddept',a:{'aria-label':'Department progress'}});
      dp.forEach(p=>{const due=p.due_date?fmtD(new Date(utc(p.due_date))):'';
        dl.appendChild(h('li',{class:'cddept-row'},[h('strong',{text:cdName(p.department_name||p.department_id||'')}),' — ',h('span',{text:(p.category_name||p.category_id||'')+' ('+(p.status||'')+')'}),due?h('small',{text:' · '+due}):null]))});
      e.appendChild(dl)}
    const ol=h('ol',{class:'tl cdtl',a:{'aria-label':cx('tlSr')}});
    t.stages.forEach((nm,i)=>{const k=done||i<C.stage?'d':i===C.stage?'c':'u',hid=C.sens&&i>=1&&i<=4,name=hid?t.under:nm,desc=hid?t.underD:t.sd[i],
        dd=k!=='u'&&C.dates&&C.dates[i]?fmtDT(C.dates[i]):'',sw=t.sw[k==='d'?0:k==='c'?1:2];
      ol.appendChild(h('li',{class:'st '+k,a:{'aria-current':k==='c'?'step':false},style:'--k:'+i},[h('i',{},[k==='d'?ic(I.check):k==='c'?ic(I.clock):null]),
        h('h4',{text:name}),h('span',{class:'cdsw',text:sw}),dd?h('small',{text:dd}):null,h('p',{class:'sd',text:desc})]))});
    e.appendChild(ol)})}

/* ---- copy and share (text only: reference and stage, never the place or what was written) ---- */
async function cdCopy(txt){let ok=false;
  try{if(navigator.clipboard&&navigator.clipboard.writeText){await navigator.clipboard.writeText(txt);ok=true}}catch(e){}
  if(!ok)try{const t=h('textarea',{value:txt,readOnly:true,style:'position:fixed;left:-9999px;top:0'});document.body.appendChild(t);t.select();ok=document.execCommand('copy');t.remove()}catch(e){}
  cdNote(ok?cx('copied'):cx('copyF'),ok?'':'err')}
async function cdShare(){const txt=cx('shareTxt',{ref:C.ref,s:cdPlain()});
  if(navigator.share){try{await navigator.share({text:txt});cdNote(cx('shareDone'))}catch(e){if(e&&e.name!=='AbortError')cdNote(cx('shareF'),'err')}return}
  let ok=false;try{if(navigator.clipboard&&navigator.clipboard.writeText){await navigator.clipboard.writeText(txt);ok=true}}catch(e){}
  cdNote(ok?cx('shareCopy'):cx('shareF'),ok?'':'err')}

/* ---- photos ---- */
function cdPhotos2(){const ref=C.ref,up=CS.up[ref]||[],ph=C.ph||[],off=cdOff(),room=3-ph.length-up.filter(u=>u.state!=='err').length;
  cdSec('cdp',[ref,ph.map(p=>p.id).join(','),up.map(u=>u.id+u.state+u.pct).join(','),lang,off,room,!!C.retake,C.retakeWhy||''].join('|'),e=>{
    e.appendChild(h('h3',{text:cx('phT')+' ('+dig(ph.length)+'/'+dig(3)+')'}));
    if(C.retake){e.appendChild(h('p',{class:'cdalert',a:{role:'alert'},text:'Attached photo could not be used ('+(C.retakeWhy||'low quality')+'). Please upload a clearer photo.'}))}
    const own=ph.filter(p=>p.kind!=='RESOLUTION'),ul=h('ul',{class:'cdph',a:{role:'list'}});
    if(!ph.length&&!up.length)e.appendChild(h('p',{class:'cdfine',text:cx('phNone')}));
    ph.forEach(p=>{const after=p.kind==='RESOLUTION',n=own.indexOf(p)+1,cap=after?cx('phAfter'):cx('phBefore',{n,m:own.length}),img=h('img',{alt:cap,width:96,height:96}),
      b=h('button',{type:'button',class:'cdpb',a:{'aria-label':cx('phOpen',{n:ph.indexOf(p)+1})},on:{click:ev=>cdLb(ph.indexOf(p),ev.currentTarget)}},[img]),li=h('li',{class:'cdpi'+(after?' after':'')},[b,h('span',{class:'cdcap',text:cap})]);
      ul.appendChild(li);cdPhoto(p.id).then(u=>{if(u)img.src=u;else{b.disabled=true;b.textContent='';b.appendChild(h('span',{class:'cdfine',text:cx('phLoadF')}))}})});
    up.forEach(u=>{const li=h('li',{class:'cdpi cdpu '+u.state},[]);
      if(u.state==='err'){li.append(h('span',{class:'cdalert',a:{role:'alert'},text:cx(u.why||'phFail')}),h('span',{class:'cdrow'},[u.blob?btn(cx('phRetry'),{class:'sm',disabled:off,on:{click:()=>cdUpload(ref,u)}}):null,btn(cx('phDis'),{class:'sm',on:{click:()=>{CS.up[ref]=(CS.up[ref]||[]).filter(x=>x!==u);cdPhotos2()}}})]))}
      else if(u.state==='ok')li.append(ic(I.check),h('span',{text:cx('phOk'),a:{role:'status'}}));
      else{const pr=h('progress',{max:100,value:u.pct,a:{'aria-label':cx('phUp',{n:u.pct})}});li.append(pr,h('span',{class:'cdfine',text:cx('phUp',{n:u.pct})}))}
      ul.appendChild(li)});
    if(ul.children.length)e.appendChild(ul);
    const add=btn(cx('phAdd'),{class:'sm cdbtn',id:'cdadd',disabled:off||room<=0,a:{'aria-describedby':(off||room<=0)?'cdaddr':false},on:{click:()=>{const f=$('cdfile');if(f)f.click()}}},I.cam),
      fi=h('input',{type:'file',id:'cdfile',accept:'image/jpeg,image/png,image/webp',multiple:true,hidden:true,on:{change:ev=>{const fs=Array.from(ev.target.files||[]);ev.target.value='';cdAddFiles(fs)}}});
    e.append(add,fi);
    if(off||room<=0)e.appendChild(h('p',{class:'cdfine',id:'cdaddr',text:off?cx('phOff'):cx('phFull')}))})}
async function cdAddFiles(files){const ref=C.ref;if(!files.length||cdOff())return;
  const list=CS.up[ref]=(CS.up[ref]||[]);let room=3-(C.ph||[]).length-list.filter(u=>u.state!=='err').length;
  for(const f of files){if(room<=0){cdNote(cx('phFull'),'err');break}
    const u={id:Date.now()+':'+Math.random().toString(36).slice(2,7),state:'up',pct:0,blob:null,why:''};list.push(u);room--;cdPhotos2();
    if(!/^image\/(jpeg|png|webp)$/.test(f.type||'')){u.state='err';u.why='phType';cdPhotos2();continue}
    try{u.blob=await shrink(f)}catch(e){u.state='err';u.why='phFail';cdPhotos2();continue}
    cdUpload(ref,u)}}
function cdUpload(ref,u){if(!u.blob||cdOff()||u.state==='up'&&u.sending)return;u.state='up';u.pct=0;u.sending=true;u.why='';cdPhotos2();
  const fd=new FormData();fd.append('file',u.blob,'photo.jpg');const x=new XMLHttpRequest();x.open('POST','/api/grievances/'+encodeURIComponent(ref)+'/photo');x.setRequestHeader('Authorization','Bearer '+tk);
  let last=0;x.upload.onprogress=ev=>{if(!ev.lengthComputable)return;u.pct=Math.min(99,Math.round(ev.loaded/ev.total*100));if(u.pct-last>=10){last=u.pct;cdPhotos2()}};
  const fail=why=>{u.sending=false;u.state='err';u.why=why;cdPhotos2()};
  x.onerror=x.ontimeout=()=>fail('phFail');x.timeout=60000;
  x.onload=async()=>{u.sending=false;
    if(x.status===401){setTimeout(sessionLost,0);return}
    if(x.status>=200&&x.status<300){u.state='ok';u.pct=100;
      if(C.ref===ref){C.ph=await cdPhotos(ref);CS.pc[ref]=C.ph.length}
      cdPhotos2();cdList();cdNote(cx('phOk'));
      setTimeout(()=>{CS.up[ref]=(CS.up[ref]||[]).filter(v=>v!==u);if(C.ref===ref)cdPhotos2()},1500);return}
    fail(x.status===413?'phBig':x.status===415?'phType':x.status===409?'phMax':'phFail')};
  x.send(fd)}

/* ---- lightbox: focus trap, Esc, arrows, alt text ---- */
let LB=null;
function cdLb(i,opener){const ph=C.ph||[];
  if(i<0||!ph.length){if(LB){LB.el.remove();document.removeEventListener('keydown',LB.key,true);const o=LB.opener;LB=null;if(o&&o.isConnected)o.focus({preventScroll:true})}return}
  const own=ph.filter(p=>p.kind!=='RESOLUTION');
  const cap=j=>{const p=ph[j];return p.kind==='RESOLUTION'?cx('phAfter'):cx('phBefore',{n:own.indexOf(p)+1,m:own.length})};
  if(!LB){const img=h('img',{class:'cdlbi',alt:''}),pos=h('p',{class:'cdlbp',a:{'aria-live':'polite'}}),
      close=btn('',{class:'sm cdlbx',on:{click:()=>cdLb(-1)}},I.x),prev=btn('',{class:'sm cdlbn',on:{click:()=>cdLb((LB.i+ph.length-1)%ph.length)}},I.back),next=btn('',{class:'sm cdlbn',on:{click:()=>cdLb((LB.i+1)%ph.length)}},I.next);
    const el=h('div',{class:'cdlb',a:{role:'dialog','aria-modal':'true'},on:{click:ev=>{if(ev.target===el)cdLb(-1)}}},[close,h('div',{class:'cdlbs'},[prev,img,next]),pos]);
    const key=ev=>{if(ev.key==='Escape'){ev.preventDefault();ev.stopPropagation();cdLb(-1)}
      else if(ev.key==='ArrowLeft'&&ph.length>1)prev.click();else if(ev.key==='ArrowRight'&&ph.length>1)next.click();
      else if(ev.key==='Tab'){const f=[close,prev,next].filter(b=>!b.hidden);const a=document.activeElement,k=f.indexOf(a);if(k<0){ev.preventDefault();f[0].focus()}else if(ev.shiftKey&&k===0){ev.preventDefault();f[f.length-1].focus()}else if(!ev.shiftKey&&k===f.length-1){ev.preventDefault();f[0].focus()}}};
    document.addEventListener('keydown',key,true);document.body.appendChild(el);LB={el,img,pos,close,prev,next,key,i:0,opener:opener||document.activeElement}}
  LB.i=i;LB.img.alt=cap(i);LB.img.removeAttribute('src');cdPhoto(ph[i].id).then(u=>{if(LB&&LB.i===i&&u)LB.img.src=u});
  LB.el.setAttribute('aria-label',cx('lbOf',{n:i+1,m:ph.length}));LB.pos.textContent=cx('lbOf',{n:i+1,m:ph.length})+' — '+cap(i);
  LB.close.lastChild.textContent=cx('lbClose');LB.prev.lastChild.textContent=cx('lbPrev');LB.next.lastChild.textContent=cx('lbNext');
  LB.close.setAttribute('aria-label',cx('lbClose'));LB.prev.setAttribute('aria-label',cx('lbPrev'));LB.next.setAttribute('aria-label',cx('lbNext'));
  LB.prev.hidden=LB.next.hidden=ph.length<2;if(!LB.el.contains(document.activeElement))LB.close.focus()}

/* ---- confirm resolution, dispute, rating ---- */
function cdActs(){const ref=C.ref,res=C.status==='RESOLVED',m=res?(CS.mode[ref]||'ask'):'ask',busy=!!CS.busy.act,off=cdOff(),dn=CS.done&&CS.done[ref]||'',nt=CS.anote&&CS.anote[ref]||'';
  cdSec('cda',[ref,C.status,m,busy,off,lang,dn,nt,!!C.rating,C.rating&&C.rating.stars,JSON.stringify(C.esc||null)].join('|'),e=>{
    const es=C.esc||{},ew=ESCW[lang]||ESCW.en;
    if(es.rejected_reason)e.appendChild(h('div',{class:'card',a:{role:'status'}},[h('p',{text:ew.rejected}),h('blockquote',{class:'cdquote',text:es.rejected_reason})]));
    const dis=busy||off,why=off?h('p',{class:'cdfine',id:'cdoff',text:cx('needNet')}):null,dd=off?'cdoff':false;
    const note=nt?h('p',{class:'cdalert',a:{role:'alert'},text:cx(nt)}):null;
    if(res){
      if(m==='ask'){e.appendChild(h('div',{class:'card cdcf',a:{role:'group','aria-labelledby':'cdcfq'}},[h('h3',{id:'cdcfq',text:cx('cfQ')}),
        h('div',{class:'cdch2'},[h('div',{},[btn(cx('cfYes'),{class:'btn b1',disabled:dis,a:{'aria-describedby':dd},on:{click:()=>cdMode(ref,'yes')}},I.check),h('p',{class:'cdfine',text:cx('cfYesD')})]),
          es.can_escalate===false?null:h('div',{},[btn(cx('cfNo'),{class:'btn cdno',disabled:dis,a:{'aria-describedby':dd},on:{click:()=>cdMode(ref,'no')}},I.x),h('p',{class:'cdfine',text:cx('cfNoD')})])]),why,note]))}
      else if(m==='yes'){e.appendChild(h('div',{class:'card cdcf',a:{role:'group','aria-labelledby':'cdcfq'}},[h('h3',{id:'cdcfq',text:cx('cfQ')}),h('p',{text:cx('cfAsk')}),
        h('div',{class:'cdrow'},[btn(cx('cfGo'),{class:'btn b1',id:'cdgo',disabled:dis,a:{'aria-busy':busy,'aria-describedby':dd},on:{click:()=>cdConfirm(ref)}},I.check),btn(cx('cfCancel'),{class:'sm',disabled:busy,on:{click:()=>cdMode(ref,'ask')}})]),why,note]))}
      else{const val=CS.dsText[ref]||'',cnt=h('span',{class:'cdfine',id:'cdcnt',text:cx('dsLeft',{n:1000-val.length})}),
        ta=h('textarea',{id:'cdwhy',rows:4,maxLength:1000,value:val,disabled:busy,a:{'aria-describedby':'cdwh cdcnt',required:true},on:{input:ev=>{CS.dsText[ref]=ev.target.value;cnt.textContent=cx('dsLeft',{n:1000-ev.target.value.length});const s=$('cdsh');if(s)s.textContent=''}}});
        if(m==='dsask'){e.appendChild(h('div',{class:'card cdcf',a:{role:'group','aria-labelledby':'cdcfq'}},[h('h3',{id:'cdcfq',text:cx('dsT')}),h('blockquote',{class:'cdquote',text:val}),h('p',{text:cx('dsAsk')}),
          h('div',{class:'cdrow'},[btn(cx('dsYes'),{class:'btn b1',id:'cdgo',disabled:dis,a:{'aria-busy':busy,'aria-describedby':dd},on:{click:()=>cdDispute(ref)}},I.alert),btn(cx('cfCancel'),{class:'sm',disabled:busy,on:{click:()=>cdMode(ref,'no')}})]),why,note]))}
        else e.appendChild(h('div',{class:'card cdcf',a:{role:'group','aria-labelledby':'cdcfq'}},[h('h3',{id:'cdcfq',text:cx('dsT')}),h('label',{htmlFor:'cdwhy',class:'cdlab',text:cx('dsWhy')}),h('p',{class:'cdfine',id:'cdwh',text:cx('dsHint')}),ta,cnt,h('label',{htmlFor:'cdesc',class:'cdlab',text:ew.photo}),h('input',{type:'file',id:'cdesc',accept:'image/jpeg,image/png,image/webp',disabled:busy,on:{change:ev=>{CS.escFile[ref]=ev.target.files[0]||null}}}),h('p',{class:'cdalert',id:'cdsh',a:{role:'alert'}}),
          h('div',{class:'cdrow'},[btn(cx('dsGo'),{class:'btn b1',id:'cdnext',disabled:dis,a:{'aria-describedby':dd},on:{click:()=>{const v=(CS.dsText[ref]||'').trim();if(v.length<3){$('cdsh').textContent=cx('dsShort');ta.focus();return}cdMode(ref,'dsask')}}},I.alert),btn(cx('cfCancel'),{class:'sm',disabled:busy,on:{click:()=>cdMode(ref,'ask')}})]),why,note]))}}
    else if(C.status==='CITIZEN_SATISFIED')e.appendChild(h('div',{class:'card cdok',a:{role:'status'}},[ic(I.check),h('p',{text:dn==='cf'?cx('cfOk'):cx('cfDone')})]));
    else if(C.status==='DISPUTED_REOPENED'&&dn==='ds')e.appendChild(h('div',{class:'card cdok',a:{role:'status'}},[ic(I.alert),h('p',{text:cx('dsOk')})]));
    if(C.status==='RESOLVED'||C.status==='CITIZEN_SATISFIED'||C.status==='CLOSED'){const r=C.rating;
      e.appendChild(h('div',{class:'card cdrate',a:{role:'group','aria-labelledby':'cdrt'}},[h('h3',{id:'cdrt',text:r?CT[lang].thanks:CT[lang].rate}),
        h('div',{class:'cdstars'},[1,2,3,4,5].map(n=>btn('',{class:'cdstar'+(r&&n<=r.stars?' on':''),disabled:!!r||dis,a:{'aria-label':CT[lang].star(n),'aria-pressed':r?String(n<=r.stars):false},on:{click:()=>cdRate(ref,n)}},I.star))),
        r?h('p',{class:'cdfine',text:cx('rateAs',{n:r.stars})}):null,!r?why:null]))}})}
function cdMode(ref,m){CS.mode[ref]=m;if(CS.anote)delete CS.anote[ref];cdActs();const f=m==='dsask'||m==='yes'?$('cdgo'):m==='no'?$('cdwhy'):document.querySelector('#cda .cdcf button');if(f)f.focus()}
async function cdDone(ref,kind){await sync();if(CS.done===undefined)CS.done={};CS.done[ref]=kind;CS.mode[ref]='ask';render();const o=document.querySelector('#cda [role=status]');if(o){o.tabIndex=-1;o.focus({preventScroll:false})}}
async function cdConfirm(ref){if(CS.busy.act||cdOff())return;CS.busy.act=true;if(!CS.anote)CS.anote={};delete CS.anote[ref];cdActs();
  try{await api('/grievances/'+encodeURIComponent(ref)+'/confirm-resolution',{method:'POST'});CS.busy.act=false;await cdDone(ref,'cf')}
  catch(e){CS.busy.act=false;if(e.s===401)return;if(e.s===409){CS.anote[ref]='chg';await sync();render();return}CS.anote[ref]='cfFail';cdActs()}}
async function cdDispute(ref){if(CS.busy.act||cdOff())return;const v=(CS.dsText[ref]||'').trim();if(v.length<3){CS.mode[ref]='no';cdActs();return}
  CS.busy.act=true;if(!CS.anote)CS.anote={};delete CS.anote[ref];cdActs();
  try{await api('/grievances/'+encodeURIComponent(ref)+'/dispute',{method:'POST',json:{dispute_reason:v.slice(0,1000)}});await cdEscPhoto(ref);CS.busy.act=false;CS.dsText[ref]='';await cdDone(ref,'ds')}
  catch(e){CS.busy.act=false;if(e.s===401)return;if(e.s===409){CS.anote[ref]='chg';CS.mode[ref]='ask';await sync();render();return}CS.anote[ref]='dsFail';CS.mode[ref]='no';cdActs()}}   // the typed reason stays in CS.dsText
const ESCW={
  en:{photo:'Add a photo (optional)',rejected:'Your escalation was reviewed and not accepted. Reason:',failed:'Your escalation was sent, but the photo could not be uploaded.'},
  hi:{photo:'फ़ोटो जोड़ें (वैकल्पिक)',rejected:'आपकी अपील की समीक्षा हुई और स्वीकार नहीं की गई। कारण:',failed:'आपकी अपील भेज दी गई, पर फ़ोटो अपलोड नहीं हो सकी।'},
  mr:{photo:'फोटो जोडा (पर्यायी)',rejected:'तुमच्या अपीलाचे पुनरावलोकन झाले आणि ते स्वीकारले नाही. कारण:',failed:'तुमचे अपील पाठवले, पण फोटो अपलोड झाला नाही.'}};
CS.escFile={};
async function cdEscPhoto(ref){const f=CS.escFile[ref];if(!f)return;delete CS.escFile[ref];const fd=new FormData();fd.append('file',f);
  try{const r=await fetch('/api/grievances/'+encodeURIComponent(ref)+'/escalation-photo',{method:'POST',headers:{Authorization:'Bearer '+tk},body:fd});if(!r.ok)throw new Error()}
  catch(e){cdNote((ESCW[lang]||ESCW.en).failed,'err')}}
async function cdRate(ref,n){if(CS.busy.act||cdOff())return;CS.busy.act=true;cdActs();
  try{await api('/grievances/'+encodeURIComponent(ref)+'/rate',{method:'POST',json:{stars:n}});CS.busy.act=false;await sync();render()}
  catch(e){CS.busy.act=false;if(e.s===401)return;cdNote(AT[lang].net,'err');cdActs()}}

/* ---- the bell panel: a tapped notice opens its case, also when a filter or search is on. notifications.js is not touched. ---- */
function cdBell(){document.querySelectorAll('#nl .nt').forEach(n=>{const s=n.querySelector('small');if(!s)return;const ref=(s.textContent||'').split(' — ')[0].trim();if(!L.some(g=>g.ref===ref))return;
  n.dataset.r=ref;n.setAttribute('role','button');n.tabIndex=0;
  const go1=()=>{$('np').classList.remove('on');cdOpenCase(ref)};n.onclick=go1;n.onkeydown=ev=>{if(ev.key==='Enter'||ev.key===' '){ev.preventDefault();go1()}}})}
/* ---- offline, online, reset ---- */
function cdWipe(){const q=$('cdsearch');if(q)q.value='';['cdls','cdst','cdmo','cdx','cdh','cdn','cdt','cdp','cdq','cda'].forEach(i=>{const e=$(i);if(e){e.textContent='';delete e.dataset.sig}});
  const v=$('v1');if(v)v.classList.remove('cd-open');cdLb(-1)}
function cdBoot(){cdInit();if($('bell'))$('bell').addEventListener('click',()=>setTimeout(cdBell,0));
  addEventListener('offline',()=>{CS.off=true;cdList();cdDetail();qzDraw()});addEventListener('online',()=>{CS.off=false;cdList();cdDetail();qzDraw()});
  if(tk&&navigator.onLine===false&&cdFromCache())cdList()}
cdBoot();
