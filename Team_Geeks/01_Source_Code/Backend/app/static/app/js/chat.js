/* Chat window: messages, saved chat, offline queue, sending, voice dictation. */
// chatbot
let chatOn=false;
const TTS='speechSynthesis' in window;
let voices=[],netFail=false;
const loadVoices=()=>{voices=speechSynthesis.getVoices()};
if(TTS){loadVoices();speechSynthesis.addEventListener&&speechSynthesis.addEventListener('voiceschanged',loadVoices)}
function say(s){if(!TTS||!s)return;const u=new SpeechSynthesisUtterance(s);u.lang={mr:'mr-IN',hi:'hi-IN',en:'en-IN'}[lang];
if(!voices.length)loadVoices();
const find=c=>voices.find(v=>v.lang.replace('_','-')===c)||voices.find(v=>v.lang.slice(0,2)===c.slice(0,2));
const v=find(u.lang)||(lang==='mr'?find('hi-IN'):null);if(v){u.voice=v;u.lang=v.lang}
const busy=speechSynthesis.speaking||speechSynthesis.pending;if(busy)speechSynthesis.cancel();
const go=()=>{speechSynthesis.resume();speechSynthesis.speak(u)};busy?setTimeout(go,100):go()}
const uid=()=>{try{return JSON.parse(atob(tk.split('.')[1].replace(/-/g,'+').replace(/_/g,'/'))).sub||'u'}catch(e){return 'anon'}};
const CK=()=>'ss_chat:'+uid(),PK=()=>'ss_pend:'+uid();
function chatSave(){if(restoring)return;LS.s(CK(),JSON.stringify({hist:hist.slice(-30),draft,msgs:MSG.slice(-60),confirm:CONF,t:Date.now()}))}
function chatClear(){MSG=[];CONF=false;LS.s(CK(),'null')}
function noteMsg(c,h){if(restoring||h==='…'||/\bcf\b/.test(c)||/<img/.test(h)||!/^(bot|me)$/.test(c))return;MSG.push({c,h});chatSave()}
function chatRestore(){let sv=null;try{sv=JSON.parse(LS.g(CK())||'null')}catch(e){}if(!sv||!((sv.msgs&&sv.msgs.length)||(sv.draft&&sv.draft.tx)))return false;
restoring=true;$('msgs').innerHTML='';MSG=sv.msgs||[];hist=sv.hist||[];draft=sv.draft||{tx:'',lc:''};MSG.forEach(m=>bub(m.c,m.h));restoring=false;
bub('bot',CT[lang].restored);if(sv.confirm&&(draft.description||draft.tx))confirmCard();return true}
const bub=(c,h)=>{const d=document.createElement('div');d.className='m '+c;d.innerHTML=h;const tx=d.textContent.trim();if(TTS&&c==='bot'&&tx.length>3&&tx!=='…'){const b=document.createElement('button');b.className='spk';FILE.setIco(b,'spk',FL[lang].aSpk);b.onclick=()=>say(tx);d.appendChild(b)}$('msgs').appendChild(d);$('msgs').scrollTop=1e9;noteMsg(c,h);return d};
const esc=s=>String(s==null?'':s).replace(/[&<>"'`]/g,c=>({'&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;',"'":'&#39;','`':'&#96;'}[c]));
function chatLang(){$('msgs').innerHTML='';MSG=[];step=0;hist=[];simp=false;$('chips').style.display='';bub('bot',T[lang].b1)}
function openChat(){chatOn=true;$('chat').classList.add('on');if(!$('msgs').children.length&&!chatRestore())chatLang();setTimeout(()=>$('inp').focus(),350)}
$('chX').onclick=()=>{stopSpeak();if(rec){drop=true;rec.stop()}chatOn=false;$('chat').classList.remove('on')};
const SENS=/wire|electric|shock|fire|gas leak|abuse|harass|threat|तार|करंट|वीज|आग|धमकी|छळ|धमकी/i;
const BAD=/\b\d{4}\s?\d{4}\s?\d{4}\b|\botp\b|password|पासवर्ड|ओटीपी/i;
function demoSend(v){const t=T[lang];
if(BAD.test(v)){bub('bot',t.warn);return}
if(step===0){draft.tx=v;chatSave();step=1;setTimeout(()=>bub('bot',t.b2),400)}
else if(step===1){draft.lc=v;chatSave();step=2;setTimeout(confirmCard,400)}}
const ownWords=()=>hist.filter(m=>m.role==='user').map(m=>m.content).join('\n').slice(0,6000);
function confirmCard(){const t=T[lang],x=XT[lang];const dd=draft.description||draft.tx||'',lc0=draft.locality||draft.lc||'',lc=lc0||gloc,tl=TAL.includes(draft.taluka)?draft.taluka:(TAL.includes(gtal)?gtal:'Unknown');
CONF=true;chatSave();const d=bub('bot cf',`${t.b3}<label>${t.tx}<textarea class="cx" rows="3">${esc(dd)}</textarea></label>${live&&tk?`<button type="button" class="sm en" style="margin:0 0 8px">${SJ[lang].enh}</button><div class="eo" role="status" aria-live="polite"></div>`:''}<label>${t.lc}<input class="cl" value="${esc(lc)}"></label><label>${x.tal}<select class="ct"><option value="Unknown" ${tl==='Unknown'?'selected':''}>${{mr:'माहीत नाही',hi:'पता नहीं',en:'Not sure'}[lang]}</option>${TAL.map(a=>`<option ${a===tl?'selected':''}>${a}</option>`).join('')}</select></label><label style="display:flex;gap:8px;align-items:center"><input type="checkbox" class="cr" style="width:auto;margin:0"> ${x.recur}</label><label style="display:flex;gap:8px;align-items:center;margin-top:6px"><input type="checkbox" class="cc" style="width:auto;margin:0"> ${CT[lang].cons}</label><button class="btn b1 ok" style="margin:8px 0 0">${t.ok}</button>`);const q=s=>d.querySelector(s);
if(q('.en'))q('.en').onclick=async()=>{const s=SJ[lang],orig=q('.cx').value.trim(),o=q('.eo'),b=q('.en');if(orig.length<5)return;b.disabled=true;o.textContent='…';
try{const r=await api('/intake/enhance',{method:'POST',json:{text:orig,language:lang}});if(!r.enhanced){o.textContent=s.enNone;return}
o.innerHTML=`<div class="card" style="margin:0 0 8px"><b>${s.enT}</b><div lang="${lang}" style="margin:4px 0">${esc(r.enhanced)}</div><small style="color:var(--mute);display:block">${s.enNote}</small><div class="row" style="margin:8px 0 0;gap:8px"><button type="button" class="sm eu">${s.use}</button><button type="button" class="sm ek">${s.keep}</button></div></div>`;
o.querySelector('.eu').onclick=()=>{q('.cx').value=r.enhanced;o.textContent=''};o.querySelector('.ek').onclick=()=>{o.textContent=''}}
catch(er){o.textContent=er.s===429?AT[lang].lim:s.enF}finally{b.disabled=false}};
q('.ok').onclick=async()=>{const b=q('.ok');if(b.dataset.saving)return;draft.description=draft.tx=q('.cx').value;draft.locality=draft.lc=q('.cl').value;draft.taluka=q('.ct').value;const rc=q('.cr').checked;if(!q('.cc').checked){bub('bot',esc(CT[lang].consNeed));return}
if(!locGate(draft.locality,photos.length)){bub('bot',esc(LT[lang].need));return}
if(live&&tk){FILE.review({from:'chat',consent:true,fields:{original:ownWords(),description:draft.description,taluka:draft.taluka,locality:draft.locality||'General Area',language:draft.language||{mr:'Marathi',hi:'Hindi',en:'English'}[lang],category_id:draft.category_id||'',urgency:draft.urgency||'',is_recurring:rc?'true':'false'},photos:()=>photos,removePhoto:i=>photos.splice(i,1),after:ref=>upPh(ref)});return}
b.dataset.saving='1';const saved=await queue({original:ownWords(),description:draft.description||draft.tx,taluka:draft.taluka||'Unknown',locality:draft.locality||'General Area',language:draft.language||{mr:'Marathi',hi:'Hindi',en:'English'}[lang],category_id:draft.category_id||'',urgency:draft.urgency||'',is_recurring:rc?'true':'false'},{after:photos.slice()});delete b.dataset.saving;
if(!saved){bub('bot',esc(FILE.F('noSave')));return}
photos=[];chatClear();draft={tx:'',lc:''};step=0;bub('bot',CT[lang].queued)}}
async function send(){const v=$('inp').value.trim();if(!v||busy)return;const t=T[lang];
if(BAD.test(v)){$('inp').value='';bub('bot',t.warn);return}
if(v.length>2000){bub('bot',CT[lang].long);return}
if(!tk){if(await probe()){showAuth();return}$('inp').value='';bub('me',esc(v));demoSend(v);return}
if(isQ(v)&&!skipQ){$('inp').value='';await ask(v);return}skipQ=false;
busy=true;$('snd').disabled=true;$('inp').value='';$('chips').style.display='none';bub('me',esc(v));const w=bub('bot','…');
try{const r=await api('/intake/chat',{method:'POST',timeout:25000,json:{conversation_history:hist.slice(-30),message:v,language:lang,...(gps?{location:locObj()}:{})}});w.remove();turn(r,v)}
catch(e){w.remove();if(e.s===401){unsend(v);sessionEnded({text:v});return}
if(e.s===429){bub('bot',AT[lang].lim);return}
aiOut(v)}finally{busy=false;$('snd').disabled=false}}
// AI timed out, failed or is down: say so, then move to the Quick form with everything the citizen typed.
/* Save an unsent report for this account. Resolves false if it could not be stored; the caller then keeps the form. */
async function queue(f,o){o=o||{};f.consent='true';Object.assign(f,locFields());const ok=await FILE.keep(f,FILE.keyFor(f),o.photo,o.after);if(ok)gclr();return ok}
let flushing=false,flushAgain=false,flushTimer=null;
/* Send what is waiting, one at a time. A report the server rejects is marked and skipped, so it never blocks the others. */
async function flushPending(){if(!tk||navigator.onLine===false)return;if(flushing){flushAgain=true;return}
const owner=PK(),token=tk,auth={Authorization:'Bearer '+token};let wait=0,stuck=false;flushing=true;
const post=async(url,body)=>{const c=new AbortController(),t=setTimeout(()=>c.abort(),35000);try{return await fetch(url,{method:'POST',headers:auth,body,signal:c.signal})}finally{clearTimeout(t)}};
try{for(const id of FILE.readQueue(owner).map(x=>x.id)){
if(tk!==token)break;                              /* signed out or another account: stop */
const f=FILE.readQueue(owner).find(x=>x.id===id);if(!f||f.state)continue;
if(!f.ref){let r;try{r=await post('/api/grievances/submit',FILE.formOf(f.fields,f.idk,f.photo?FILE.fromData(f.photo):null))}catch(e){wait=30;break}
if(r.status===401)break;if(r.status===429){wait=Math.max(1,parseInt(r.headers.get('Retry-After'),10)||30);break}if(r.status>=500){wait=30;continue}
const d=await r.json().catch(()=>null);
if(!r.ok){f.err=r.status;f.state=FILE.stateFor(r.status,d,f);FILE.putItem(owner,f);FILE.release(f.idk);stuck=true;continue}
if(!d||!d.reference_no){wait=30;continue}
f.ref=d.reference_no;f.photo=null;FILE.release(f.idk);FILE.putItem(owner,f);
if(tk===token){sel=f.ref;try{await sync();render()}catch(e){}FILE.sent(f.ref);if(chatOn)bub('bot',esc(CT[lang].sent+' '+f.ref))}}
while(f.after.length&&tk===token){const fd=new FormData();fd.append('file',FILE.fromData(f.after[0]),'photo.jpg');
let r;try{r=await post('/api/grievances/'+encodeURIComponent(f.ref)+'/photo',fd)}catch(e){wait=30;break}
if(r.status===401||r.status===429||r.status>=500){wait=30;break}
if(!r.ok){f.err=r.status;f.state='failed';stuck=true;break}
f.after.shift();FILE.putItem(owner,f)}
if(f.ref&&!f.after.length)FILE.dropItem(owner,f.id);else if(f.state)FILE.putItem(owner,f)}}
finally{flushing=false;clearTimeout(flushTimer);if(wait)flushTimer=setTimeout(flushPending,wait*1000);
if(stuck&&tk===token)FILE.attention();else FILE.refreshPending();if(flushAgain){flushAgain=false;flushPending()}}}
addEventListener('online',flushPending);
function aiOut(v){const typed=hist.filter(m=>m.role==='user').map(m=>m.content).concat(v).join('\n');bub('bot',esc(AT[lang].ai));chatSave();if(rec){drop=true;rec.stop()}chatOn=false;$('chat').classList.remove('on');openQF();$('qd').value=typed;$('qfN').textContent=CT[lang].fall;$('qd').focus()}
$('snd').onclick=send;$('inp').onkeydown=e=>{if(e.key==='Enter')send()};
const mblk=sec=>!window.isSecureContext||sec?XT[lang].mhttps:XT[lang].mden+'<br><small style="color:var(--mute)">'+XT[lang].mhttps+'</small>';
function dictate(){const R=window.SpeechRecognition||window.webkitSpeechRecognition;if(!R){bub('bot',!window.isSecureContext?XT[lang].mhttps:T[lang].nomic);return}
const r=new R(),m=$('mic');r.lang={mr:'mr-IN',hi:'hi-IN',en:'en-IN'}[lang];r.interimResults=true;r.maxAlternatives=1;sr=r;
r.onresult=e=>{let t='';for(let i=0;i<e.results.length;i++)t+=e.results[i][0].transcript;$('inp').value=t};
r.onerror=e=>e.error==='aborted'?0:(e.error==='network'||e.error==='language-not-supported'?netFail=true:0,bub('bot',e.error==='not-allowed'||e.error==='service-not-allowed'?mblk(e.error==='service-not-allowed'):e.error==='no-speech'?XT[lang].vfail:T[lang].nomic));
r.onend=()=>{sr=null;FILE.micState('idle')};
try{r.start();FILE.micState('rec')}catch(e){sr=null;bub('bot',T[lang].nomic)}}
$('mic').onclick=async()=>{if(rec){rec.stop();return}if(sr){sr.stop();return}
if((netFail||!(window.SpeechRecognition||window.webkitSpeechRecognition))&&live&&tk&&navigator.mediaDevices&&window.MediaRecorder){let s;FILE.micState('ask');try{s=await navigator.mediaDevices.getUserMedia({audio:true})}catch(e){FILE.micState('denied');bub('bot',mblk(e&&e.name==='SecurityError'));return}
const ch=[];const mt=['audio/webm;codecs=opus','audio/webm','audio/mp4','audio/ogg;codecs=opus'].find(m=>MediaRecorder.isTypeSupported&&MediaRecorder.isTypeSupported(m));rec=new MediaRecorder(s,mt?{mimeType:mt}:undefined);let tm;rec.ondataavailable=e=>ch.push(e.data);
rec.onstop=()=>{clearTimeout(tm);s.getTracks().forEach(t=>t.stop());rec=null;if(drop){drop=false;FILE.micState('idle');return}FILE.micState('proc');const b=new Blob(ch,{type:(ch[0]&&ch[0].type)||'audio/webm'});if(b.size>5e6){bub('bot',XT[lang].long);return}if(b.size<1500){bub('bot',XT[lang].vfail);return}voiceSend(b)};
rec.start();FILE.micState('rec');tm=setTimeout(()=>rec&&rec.stop(),30000);return}
dictate()};

