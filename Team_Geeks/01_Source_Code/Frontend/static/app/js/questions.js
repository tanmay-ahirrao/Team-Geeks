/* Follow-up questions from the assessor agent, drawn inside the case detail (#cdq). All text goes in with textContent.
   Server rules (app/agents/assessor/api.py): GET .../questions returns [{factor,text}] or [] when none are open; POST .../answers takes
   1 or 2 answers (factor -> text up to 300 characters) ONCE for the whole set; a second POST answers 409. So the screen can offer "send what I
   have answered" once, "skip for now", and read-only answers after sending; it cannot save one question at a time (see docs/track7/BACKEND_NEEDED.md). */
let QZ={ref:'',state:'',qs:[],val:{},yn:{},tries:0,urgent:'',note:'',at:0,sent:null},QZtimer=0,QZoff=0,QZskip={};
const QZ_YN={danger:1,vulnerable:1,essential_service:1};   // answered Yes or No first, then in words
const QZ_NUM={people_affected:1};                            // a number or a few words: numeric keyboard, any text accepted
function qzEl(tag,text,cls){const e=document.createElement(tag);if(text)e.textContent=text;if(cls)e.className=cls;return e}
function qzBox(){return $('cdq')||$('qz')}
function qzReset(){clearTimeout(QZtimer);QZ={ref:'',state:'',qs:[],val:{},yn:{},tries:0,urgent:'',note:'',at:0,sent:null};QZoff=0;QZskip={};const b=qzBox();if(b){b.textContent='';delete b.dataset.sig}}
function qzAns(q){const v=(QZ.val[q.factor]||'').trim(),y=QZ.yn[q.factor],l=y?(y==='y'?cx('yes'):cx('no')):'';return(l&&v?l+'. '+v:l||v).slice(0,300)}
const qzCount=()=>QZ.qs.filter(q=>qzAns(q)).length;
/* Only a real reference from the person's own list is ever asked about (v27.5 asked for the placeholder "—" and got a 404). */
function qzRef(){return tk&&live&&!C.sens&&C.stage>=0&&C.ref&&C.ref!=='—'&&L.some(g=>g.ref===C.ref)&&!(CS.gone&&CS.gone===sel)?C.ref:''}
function qzR(){const ref=qzRef();
  if(ref!==QZ.ref){clearTimeout(QZtimer);QZ={ref,state:ref?'load':'',qs:[],val:{},yn:{},tries:0,urgent:'',note:'',at:0,sent:null};if(ref)qzLoad(ref)}
  else if(ref&&QZ.state==='none'&&Date.now()-QZ.at>20000&&QZ.tries<8)qzLoad(ref);
  qzDraw()}
const QZf={};   // one request per reference at a time (the list probe and the open case would otherwise ask twice)
function qzGet(ref){return QZf[ref]||(QZf[ref]=api('/agents/assessor/'+encodeURIComponent(ref)+'/questions',{timeout:12000}).finally(()=>{delete QZf[ref]}))}
async function qzLoad(ref){if(QZoff&&Date.now()-QZoff<6e5){QZ.state='none';QZ.at=Date.now();qzDraw();return}
  try{const r=await qzGet(ref);if(ref!==QZ.ref)return;
    QZ.at=Date.now();QZ.qs=r.questions||[];QZ.state=QZ.qs.length?'ask':'none';CS.qn[ref]=QZ.qs.length;
    if(!QZ.qs.length&&(r.answered||[]).length){QZ.state='sent';QZ.sent=r.answered.map(o=>({q:o.text,a:o.answer}))}
    if(!QZ.qs.length&&QZ.tries++<6)QZtimer=setTimeout(()=>{if(ref===QZ.ref)qzLoad(ref)},5000);
    if(typeof cdList==='function')cdList()}
  catch(e){if(ref!==QZ.ref)return;QZ.at=Date.now();
    if(e&&e.s===404){QZoff=Date.now();QZ.state='none'}                       // the feature is off on this server (or the case is gone): do not ask again for ten minutes
    else if(e&&(e.s===401||e.s===403))QZ.state='none';
    else QZ.state='error'}
  qzDraw()}
function qzDraw(){const box=qzBox();if(!box)return;
  const off=navigator.onLine===false||CS.off,sig=[QZ.ref,QZ.state,lang,QZ.qs.length,QZ.note,off,!!QZskip[QZ.ref],QZ.urgent].join('|');
  if(box.dataset.sig===sig)return;box.dataset.sig=sig;box.textContent='';
  if(!['ask','sending','error','sent'].includes(QZ.state))return;
  const card=qzEl('div','','card cdq');box.appendChild(card);
  if(QZ.state==='error'){card.appendChild(qzEl('h3',cx('qT')));card.appendChild(qzEl('p',cx('qLoadE')));
    const b=qzEl('button',cx('retry'),'sm');b.type='button';b.disabled=off;b.onclick=()=>{QZ.state='load';qzLoad(QZ.ref)};card.appendChild(b);return}
  if(QZ.state==='sent'){const a=qzEl('p',cx('qDone'));a.setAttribute('role','status');card.appendChild(qzEl('h3',cx('qT')));card.appendChild(a);
    if(QZ.urgent){const u=qzEl('p',QZT[lang].u,'cdalert');u.setAttribute('role','alert');card.appendChild(u)}
    const ul=qzEl('ul','','cdro');(QZ.sent||[]).forEach(o=>{const li=qzEl('li');li.appendChild(qzEl('b',o.q));li.appendChild(qzEl('span',o.a));ul.appendChild(li)});card.appendChild(ul);
    card.appendChild(qzEl('p',cx('qSent'),'cdfine'));return}
  if(QZskip[QZ.ref]){card.appendChild(qzEl('h3',cx('qT')));card.appendChild(qzEl('p',cx('qSkipped')));const b=qzEl('button',cx('qUnskip'),'sm');b.type='button';b.onclick=()=>{QZskip[QZ.ref]=false;box.dataset.sig='';qzDraw()};card.appendChild(b);return}
  const hd=qzEl('h3',cx('qT'));hd.id='cdqh';card.appendChild(hd);card.setAttribute('role','group');card.setAttribute('aria-labelledby','cdqh');
  const cnt=qzEl('p','','cdsub');cnt.id='cdqc';card.appendChild(cnt);
  const upd=()=>{cnt.textContent=cx('qCount',{a:qzCount(),b:QZ.qs.length})};upd();
  QZ.qs.forEach((q,i)=>{const fs=qzEl('div','','cdqq'),id='cdq'+i,lab=qzEl('label',q.text);lab.htmlFor=id+(QZ_YN[q.factor]?'t':'');fs.appendChild(lab);
    if(QZ_YN[q.factor]){const g=qzEl('div','','cdyn');g.setAttribute('role','radiogroup');g.setAttribute('aria-label',q.text);
      ['y','n'].forEach(v=>{const r=qzEl('button',v==='y'?cx('yes'):cx('no'),'sm cdyb');r.type='button';r.setAttribute('role','radio');r.setAttribute('aria-checked',String(QZ.yn[q.factor]===v));r.disabled=QZ.state==='sending';
        r.onclick=()=>{QZ.yn[q.factor]=QZ.yn[q.factor]===v?'':v;g.querySelectorAll('button').forEach((x,j)=>x.setAttribute('aria-checked',String(QZ.yn[q.factor]===['y','n'][j])));upd()};g.appendChild(r)});fs.appendChild(g)}
    const inp=QZ_NUM[q.factor]?qzEl('input'):qzEl('textarea');
    if(QZ_NUM[q.factor]){inp.type='text';inp.setAttribute('inputmode','numeric');inp.autocomplete='off'}else inp.rows=2;
    inp.id=id+(QZ_YN[q.factor]?'t':'');inp.maxLength=QZ_YN[q.factor]?280:300;inp.value=QZ.val[q.factor]||'';inp.disabled=QZ.state==='sending';
    if(QZ_YN[q.factor])inp.setAttribute('aria-label',q.text+' — '+cx('qDet'));inp.placeholder=QZ_YN[q.factor]?cx('qDet'):cx('qLen');
    inp.oninput=()=>{QZ.val[q.factor]=inp.value;upd();if(QZ.note){QZ.note='';const n=$('cdqn');if(n)n.textContent=''}};fs.appendChild(inp);card.appendChild(fs)});
  const note=qzEl('p',QZ.note==='empty'?cx('qNeed'):QZ.note==='send'?cx('qSend'):QZ.note==='max'?cx('qMax'):'','cdalert');note.id='cdqn';note.setAttribute('role','alert');card.appendChild(note);
  if(off){const w=qzEl('p',cx('needNet'),'cdfine');w.id='cdqo';card.appendChild(w)}
  const row=qzEl('div','','cdrow'),b=qzEl('button',cx('qSave'),'btn b1');b.type='button';b.disabled=QZ.state==='sending'||off;if(off)b.setAttribute('aria-describedby','cdqo');b.onclick=qzSend;row.appendChild(b);
  const s=qzEl('button',cx('qSkip'),'sm');s.type='button';s.disabled=QZ.state==='sending';s.onclick=()=>{QZskip[QZ.ref]=true;box.dataset.sig='';qzDraw()};row.appendChild(s);card.appendChild(row)}
async function qzSend(){if(QZ.state==='sending')return;const ref=QZ.ref,answers={},shown=[];
  QZ.qs.forEach(q=>{const v=qzAns(q);if(v){answers[q.factor]=v;shown.push({q:q.text,a:v})}});
  if(!shown.length){QZ.note='empty';qzBox().dataset.sig='';qzDraw();return}
  if(shown.length>2){QZ.note='max';qzBox().dataset.sig='';qzDraw();return}
  QZ.state='sending';QZ.note='';qzBox().dataset.sig='';qzDraw();
  try{const r=await api('/agents/assessor/'+encodeURIComponent(ref)+'/answers',{method:'POST',json:{answers},timeout:12000});if(ref!==QZ.ref)return;
    QZ.state='sent';QZ.urgent=r.urgent_help||'';QZ.sent=shown;CS.qn[ref]=0;if(typeof cdList==='function')cdList()}
  catch(e){if(ref!==QZ.ref)return;if(e&&e.s===409)QZ.state='none';else{QZ.state='ask';QZ.note='send'}}   // on failure the typed answers stay in QZ.val
  qzBox().dataset.sig='';qzDraw()}
