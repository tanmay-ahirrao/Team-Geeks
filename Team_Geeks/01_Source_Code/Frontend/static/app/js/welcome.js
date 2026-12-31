/* Welcome, login and registration (v27.3, Track 2): the only screen a signed-out visitor sees.
   Also owns what happens when a session ends in the middle of work: the unfinished complaint is kept, the person logs in
   again, and the chat or form opens where they left it. Plain script, shares the global scope with the other files. */
const WL={mode:'login',busy:false,mfa:null,user:'',left:0,tm:0,expired:false,kept:false,resume:'',prev:'',text:'',down:false};
const fmt=(s,o)=>s.replace(/\{(\w+)\}/g,(_,k)=>o[k]);
const ICON={f:'<path d="M21 15a2 2 0 01-2 2H7l-4 4V5a2 2 0 012-2h14a2 2 0 012 2z"/>',t:IC[1],c:'<path d="M22 11.1V12a10 10 0 11-5.9-9.1"/><path d="M22 4L12 14.01l-3-3"/>'};

/* ---- Show and hide -------------------------------------------------------------------------------------------- */
function showWelcome(o){o=o||{};
  if(!WL.expired)wlLoadExp();
  document.body.classList.add('wel');$('wl').hidden=false;
  if(WL.mfa)wlBack();else wlStep('cred');
  wlR();window.scrollTo(0,0);
  if(o.focus)setTimeout(()=>$('wlH').focus(),50)}
function hideWelcome(){document.body.classList.remove('wel');$('wl').hidden=true;clearInterval(WL.tm);
  requestAnimationFrame(()=>{geo();sc();nav();pill();reveal()})}
function showAuth(){showWelcome({})}          /* older call sites ask for "the sign-in dialog": there is only the welcome screen now */
function wlStep(s){$('wlF').hidden=s!=='cred';$('wlO').hidden=s!=='otp';$('wlS').hidden=s!=='staff'}

/* Words for the redesigned landing page. */
const WX={en:{wb:'Welcome back! Please enter your details.',lg:'Login',rg:'Sign Up',go:'Sign In',badge:'Grievance Redressal Portal',h:'Your Voice,\nHeard & Resolved',p:'File public grievances, track their status and follow them until they are resolved.',no:'Don\u2019t have an account?',yes:'Already have an account?',dk:'Dark mode',lt:'Light mode'},
hi:{wb:'फिर से स्वागत है! अपनी जानकारी भरें।',lg:'लॉग इन',rg:'साइन अप',go:'साइन इन',badge:'शिकायत निवारण पोर्टल',h:'आपकी आवाज़,\nसुनी और सुलझाई जाएगी',p:'सार्वजनिक शिकायत दर्ज करें, उसकी स्थिति देखें और समाधान तक उस पर नज़र रखें।',no:'खाता नहीं है?',yes:'पहले से खाता है?',dk:'डार्क मोड',lt:'लाइट मोड'},
mr:{wb:'पुन्हा स्वागत आहे! तुमची माहिती भरा.',lg:'लॉग इन',rg:'साइन अप',go:'साइन इन',badge:'तक्रार निवारण पोर्टल',h:'तुमचा आवाज,\nऐकला आणि सोडवला जाईल',p:'सार्वजनिक तक्रार नोंदवा, तिची स्थिती पाहा आणि निवारण होईपर्यंत पाठपुरावा करा.',no:'खाते नाही?',yes:'आधीच खाते आहे?',dk:'डार्क मोड',lt:'लाइट मोड'}};
/* Password rules are never listed on screen: only the mistakes made are shown, after submit. */
const PW={en:{c:'Confirm password',s:'Suggest a password',short:'Use at least 8 characters.',common:'This password is too common.',own:'Don\u2019t use your name or username in the password.',match:'Passwords don\u2019t match.'},
hi:{c:'पासवर्ड दोबारा लिखें',s:'पासवर्ड सुझाएँ',short:'कम से कम 8 अक्षर रखें।',common:'यह पासवर्ड बहुत आम है।',own:'पासवर्ड में अपना नाम या उपयोगकर्ता नाम न रखें।',match:'दोनों पासवर्ड मेल नहीं खाते।'},
mr:{c:'पासवर्ड पुन्हा लिहा',s:'पासवर्ड सुचवा',short:'किमान 8 अक्षरे वापरा.',common:'हा पासवर्ड फार सामान्य आहे.',own:'पासवर्डमध्ये तुमचे नाव किंवा वापरकर्तानाव वापरू नका.',match:'दोन्ही पासवर्ड जुळत नाहीत.'}};
function pwMistakes(p,p2,u,n){const x=PW[lang],l=p.toLowerCase(),m=[];
  if(p.length<8)m.push(x.short);
  if(/password|passw0rd|p@ssw|qwerty|12345678|abcdefgh|letmein|welcome|iloveyou|admin123/.test(l)||/^(.)\1+$/.test(l))m.push(x.common);
  if([u,...n.split(/\s+/)].some(w=>w.length>2&&l.includes(w.toLowerCase())))m.push(x.own);
  if(p!==p2)m.push(x.match);return m}
function pwSuggest(){const S='ABCDEFGHJKLMNPQRSTUVWXYZabcdefghijkmnpqrstuvwxyz23456789@#!-_?',a=new Uint32Array(14);crypto.getRandomValues(a);return Array.from(a,v=>S[v%S.length]).join('')}
const wlDark=()=>{const m=THEME.get();return m==='dark'||(m==='system'&&matchMedia('(prefers-color-scheme:dark)').matches)};

/* ---- Text and state ------------------------------------------------------------------------------------------- */
function wlR(){const t=WT[lang],reg=WL.mode==='reg';
  document.title=t.title;
  $('wlName').textContent=lang==='en'?'Shikayat Sarathi':t.name;$('wlSub').textContent=t.sub;const x=WX[lang];$('wlH').textContent=x.h;$('wlP').textContent=x.p;$('wlBadge').textContent=x.badge;
  $('wlAltT').textContent=reg?x.yes:x.no;$('wlAlt').textContent=reg?x.lg:x.rg;$('wlTh').textContent=wlDark()?'\u2600':'\u263E';$('wlTh').setAttribute('aria-label',wlDark()?x.lt:x.dk);
  $('wlPts').innerHTML=['f','t','c'].map((k,i)=>`<li><svg viewBox="0 0 24 24" aria-hidden="true">${ICON[k]}</svg><span>${t.pts[i]}</span></li>`).join('');
  const sg=$('wlSeg').querySelectorAll('button');sg[0].textContent=x.lg;sg[1].textContent=x.rg;
  sg.forEach(b=>b.setAttribute('aria-pressed',String(b.dataset.m===WL.mode)));$('wlSeg').setAttribute('aria-label',t.lg+' / '+t.rg);
  $('wlT').textContent=reg?t.regT:WX[lang].wb;$('fN').hidden=!reg;$('wlNL').textContent=t.nameL;
  $('wlUL').textContent=t.userL;$('wlUH').hidden=true;
  $('fP2').hidden=$('wlSug').hidden=!reg;$('wlP2L').textContent=PW[lang].c;$('wlSug').textContent=PW[lang].s;
  $('wlPL').textContent=t.passL;$('wlPH').hidden=true;
  $('wlPw').autocomplete=reg?'new-password':'current-password';
  wlShowR();
  $('wlGo').textContent=WL.busy?t.wait:(reg?t.goReg:x.go);
  $('otT').textContent=t.otT;$('otCL').textContent=t.otL;$('otGo').textContent=t.otGo;$('otBk').textContent=t.back;
  if(WL.mfa)$('otP').textContent=fmt(t.otP,{e:WL.mfa.email_masked,m:Math.max(1,Math.round((WL.mfa.expires_in||600)/60))});
  wlReR();
  $('wlSM').textContent=t.staffMsg;$('wlSL').textContent=t.staffLink;
  $('w112T').textContent=t.sosT;$('w112P').textContent=t.sosP;$('w112B').textContent=t.sosB;$('w112B').setAttribute('aria-label',t.sosB+' (112)');
  $('wlStaff').textContent=t.staff;$('wlRetry').textContent=t.retry;
  wlBan()}
function wlShowR(){const t=WT[lang],on=$('wlPw').type==='text';$('wlShow').setAttribute('aria-label',on?t.hide:t.show);$('wlShow').classList.toggle('on',on);$('wlShow').setAttribute('aria-label',on?t.hideA:t.showA);$('wlShow').setAttribute('aria-pressed',String(on))}
function wlReR(){const t=WT[lang],b=$('otRe');b.disabled=WL.left>0||WL.busy;b.textContent=WL.left>0?fmt(t.reW,{s:WL.left}):t.re}
/* The notice above the form: server unreachable > offline > session ended. Never colour alone: icon and words. */
function wlBan(){const t=WT[lang];let m='',retry=false;
  if(WL.down){m=AT[lang].net;retry=true}else if(navigator.onLine===false)m=t.offline;else if(WL.expired)m=WL.kept?t.expKept:t.exp;
  $('wlBan').hidden=!m;$('wlBanT').textContent=m;$('wlRetry').hidden=!retry}
function wlErr(id,msg,focusId){$(id).textContent=msg;const f=focusId&&$(focusId);
  ['wlU','wlPw','otC'].forEach(i=>$(i).removeAttribute('aria-invalid'));
  if(f){f.setAttribute('aria-invalid','true');f.focus()}}
function wlClear(){['wlE','otE'].forEach(i=>$(i).textContent='');['wlU','wlPw','otC'].forEach(i=>$(i).removeAttribute('aria-invalid'))}
function wlBusy(on,btn){WL.busy=on;const b=$(btn);b.disabled=on;b.classList.toggle('busy',on);b.setAttribute('aria-busy',String(on));
  if(btn==='wlGo')wlR();else b.textContent=on?WT[lang].wait:WT[lang].otGo;wlReR()}

/* Words for a failed call, in the person's language. The server's English text is never shown as it is. */
function wlMsg(e){const t=WT[lang],a=AT[lang];
  if(!e.s)return a.net;if(e.s===401)return a.bad;if(e.s===429)return a.lim;if(e.s===409)return t.taken;
  if(e.s===422){const m=e.message||'';return /publicly known/i.test(m)?t.pKnown:/^Username must/i.test(m)?t.uRule:t.generic}
  return e.s>=500?t.server:t.generic}
function wlOtpMsg(e){const t=WT[lang],m=e.message;
  if(m==='invalid_or_expired_code')return t.codeBad;if(m==='too_many_attempts')return t.codeLocked;if(m==='mfa_session_expired')return t.mfaExp;
  if(m==='email_send_failed')return t.mailFail;if(m==='mfa_email_not_set')return t.noEmail;if(e.s===429)return t.codeWait;return wlMsg(e)}

/* ---- Log in and register -------------------------------------------------------------------------------------- */
async function wlCred(ev){ev.preventDefault();if(WL.busy)return;const t=WT[lang],reg=WL.mode==='reg';
  const u=$('wlU').value.trim(),p=$('wlPw').value;wlClear();
  const bad=!u?['wlU',t.uReq]:reg&&!/^[A-Za-z0-9_.-]{3,40}$/.test(u)?['wlU',t.uRule]:!p?['wlPw',t.pReq]:reg&&pwMistakes(p,$('wlPw2').value,u,$('wlN').value).length?['wlPw',pwMistakes(p,$('wlPw2').value,u,$('wlN').value).join('\n')]:null;
  if(bad){wlErr('wlE',bad[1],bad[0]);return}
  if(navigator.onLine===false){wlErr('wlE',t.offline);return}
  wlBusy(true,'wlGo');
  try{const r=await api(reg?'/auth/register':'/auth/login',{method:'POST',timeout:20000,json:reg?{username:u,password:p,full_name:$('wlN').value.trim(),captcha:window.ssCaptcha?window.ssCaptcha('reg'):''}:{username:u,password:p,language:lang,portal:'citizen'}});
    if(r.mfa_required){WL.mfa=r;WL.user=u;$('wlPw').value=$('wlPw2').value='';wlOtp();return}
    await wlDone(r,u,reg)}
  catch(e){wlErr('wlE',wlMsg(e))}
  finally{wlBusy(false,'wlGo')}}

/* The server accepted the sign-in. Staff go to the staff page; citizens go home and pick up unfinished work. */
async function wlDone(r,u,created){const role=r.user&&r.user.role;
  if(role&&role!=='CITIZEN'){wlStaff();return}
  const same=!WL.prev||WL.prev===uidOf(r.access_token);
  tk=r.access_token;LS.s('ss_tok',tk);LS.s('ss_user',u);$('wlPw').value=$('wlPw2').value='';
  if(!same)wipeApp();                              /* someone else logged in on this phone: never show them the last person's draft */
  const go=WL.resume,txt=WL.text;WL.resume='';WL.text='';WL.prev='';WL.expired=false;WL.kept=false;WL.mfa=null;LS.s('ss_exp','');
  hideWelcome();await sync();render();flushPending();emLoad();
  $('live').textContent='';setTimeout(()=>{$('live').textContent=created?WT[lang].created:WT[lang].welcomeBack},30);
  if(same&&go==='chat'){openChat();if(txt&&!$('inp').value)$('inp').value=txt}
  else if(same&&go==='qf'){openQF();qfRestore()}}

function wlStaff(){wlStep('staff');wlBan();   /* the server refuses staff here; if it ever did not, send them to sign in properly */
  setTimeout(()=>location.assign('/officer'),400);
  $('wlPw').value=''}

/* ---- The email-code step (staff two-step sign-in) --------------------------------------------------------------- */
function wlOtp(){wlStep('otp');wlClear();$('otC').value='';wlTick(WL.mfa.resend_after||30);wlR();setTimeout(()=>$('otC').focus(),50);
  $('live').textContent='';setTimeout(()=>{$('live').textContent=$('otP').textContent},30)}
function wlTick(s){clearInterval(WL.tm);WL.left=s;wlReR();if(s<=0)return;
  WL.tm=setInterval(()=>{WL.left=Math.max(0,WL.left-1);wlReR();if(!WL.left)clearInterval(WL.tm)},1000)}
function wlBack(msg){clearInterval(WL.tm);WL.mfa=null;WL.left=0;wlStep('cred');wlClear();$('otC').value='';
  if(msg)$('wlE').textContent=msg;setTimeout(()=>$('wlPw').focus(),50)}
async function wlVerify(ev){ev.preventDefault();if(WL.busy||!WL.mfa)return;const t=WT[lang],code=$('otC').value.replace(/\s/g,'');wlClear();
  if(!/^\d{6}$/.test(code)){wlErr('otE',t.codeShort,'otC');return}
  wlBusy(true,'otGo');
  try{const r=await api('/auth/login/verify',{method:'POST',timeout:20000,json:{mfa_token:WL.mfa.mfa_token,code,portal:'citizen'}});await wlDone(r,WL.user)}
  catch(e){const m=wlOtpMsg(e);if(e.message==='mfa_session_expired'||e.message==='too_many_attempts')wlBack(m);else wlErr('otE',m,'otC')}
  finally{wlBusy(false,'otGo')}}
async function wlResend(){if(WL.left>0||WL.busy||!WL.mfa)return;const t=WT[lang];wlClear();
  try{const r=await api('/auth/login/resend',{method:'POST',timeout:20000,json:{mfa_token:WL.mfa.mfa_token,language:lang,portal:'citizen'}});
    WL.mfa.email_masked=r.email_masked;wlTick(r.resend_after||30);wlR();$('live').textContent='';setTimeout(()=>{$('live').textContent=fmt(t.sentAgain,{e:r.email_masked})},30)}
  catch(e){const m=wlOtpMsg(e);if(e.message==='mfa_session_expired')wlBack(m);else wlErr('otE',m)}}

/* ---- A session ends while someone is working --------------------------------------------------------------------- */
const QFI=['qd','qt','qp','ql','qe'],QFK=()=>'ss_qf:'+uid();
/* The quick form is saved on this phone under the owner's id. The photo is not saved (too large), and the consent box is
   not ticked for the person: they confirm it again when they send. */
function qfSave(){const v={};QFI.forEach(i=>v[i]=$(i).value);v.qr=$('qr').checked;if(!QFI.some(i=>i!=='qt'&&v[i].trim()))return false;LS.s(QFK(),JSON.stringify(v));return true}
function qfRestore(){let v=null;try{v=JSON.parse(LS.g(QFK())||'null')}catch(e){}if(!v)return;
  QFI.forEach(i=>{if(v[i]!==undefined&&!$(i).value)$(i).value=v[i]});$('qr').checked=!!v.qr;LS.s(QFK(),'null');qfR()}
function qfClear(){LS.s(QFK(),'null')}
function uidOf(token){try{return JSON.parse(atob(token.split('.')[1].replace(/-/g,'+').replace(/_/g,'/'))).sub||'u'}catch(e){return 'anon'}}
const hasDraft=()=>MSG.some(m=>m.c==='me')||!!(draft&&(draft.tx||draft.description))||!!$('inp').value.trim()||QFI.some(i=>i!=='qt'&&$(i).value.trim());

/* Call this wherever the server answers 401 to a signed-in person. Keeps what they were writing, closes the sheets,
   and shows the welcome screen with a plain explanation. o.text = a chat message that was just refused. */
function sessionEnded(o){o=o||{};if(!tk)return;
  const res=chatOn?'chat':$('qf').classList.contains('on')?'qf':'',txt=o.text||$('inp').value||'';
  WL.prev=uid();chatSave();const qk=qfSave();$('qc').checked=false;   /* consent is asked again when they send */                       /* while the token still names the owner */
  WL.kept=hasDraft()||qk||!!txt;
  tk='';LS.s('ss_tok','');C={...EMPTY};live=false;if(typeof settingsReset==='function')settingsReset();
  chatOn=false;if(rec){drop=true;rec.stop()}['chat','qf','np'].forEach(i=>$(i).classList.remove('on'));
  WL.resume=res;WL.text=txt;WL.expired=true;
  LS.s('ss_exp',JSON.stringify({u:LS.g('ss_user')||'',kept:WL.kept,res,p:WL.prev,txt}));
  $('wlU').value=LS.g('ss_user')||'';
  render();showWelcome({focus:true})}
/* After a reload the memory is gone; the note on this phone tells the welcome screen what happened. */
function wlLoadExp(){let x=null;try{x=JSON.parse(LS.g('ss_exp')||'null')}catch(e){}if(!x)return;
  WL.expired=true;WL.kept=!!x.kept;WL.resume=x.res||'';WL.prev=x.p||'';WL.text=x.txt||'';if(x.u&&!$('wlU').value)$('wlU').value=x.u}
function wlReset(){WL.expired=false;WL.kept=false;WL.resume='';WL.text='';WL.prev='';WL.mfa=null;LS.s('ss_exp','')}
/* A refused chat message goes back into the box and out of the conversation, so nothing the person typed is lost. */
function unsend(v){$('inp').value=v;const k=$('msgs').lastElementChild;if(k&&k.classList.contains('me')){k.remove();if(MSG.length&&MSG[MSG.length-1].c==='me')MSG.pop();chatSave()}}

/* ---- Wiring ---------------------------------------------------------------------------------------------------- */
$('wlLogo').src=$('s1').src;
$('wlForm').addEventListener('submit',wlCred);$('otForm').addEventListener('submit',wlVerify);
$('otRe').onclick=wlResend;$('otBk').onclick=()=>wlBack();
$('wlSeg').querySelectorAll('button').forEach(b=>b.onclick=()=>{WL.mode=b.dataset.m;wlClear();wlR()});
$('wlShow').onclick=()=>{const p=$('wlPw');p.type=p.type==='password'?'text':'password';wlShowR()};
document.querySelectorAll('#pillW button').forEach(b=>b.onclick=()=>setL(b.dataset.l));
$('wlAlt').onclick=()=>{WL.mode=WL.mode==='reg'?'login':'reg';wlClear();wlR();$('wlU').focus()};
$('wlTh').onclick=()=>{THEME.set(wlDark()?'light':'dark');wlR()};
$('wlSug').onclick=()=>{const v=pwSuggest();$('wlPw').value=$('wlPw2').value=v;$('wlPw').type=$('wlPw2').type='text';wlClear();wlShowR()};
$('wlShow').addEventListener('click',()=>{$('wlPw2').type=$('wlPw').type});
$('wlRetry').onclick=()=>location.reload();
addEventListener('online',wlBan);addEventListener('offline',wlBan);
if(!tk)showWelcome();                           /* signed-out visitors land here before anything else is drawn */
