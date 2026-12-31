/* v27.4 Track 3: account and settings. Profile (name, email), theme, change password, log out on this device or everywhere.
   Everything the person types is written with textContent / value, never as HTML. */
const ST={
en:{profT:'Profile',unL:'Username',nmL:'Full name',nmSave:'Save name',nmSaved:'Name saved.',nmErr:'Couldn’t save your name. Please try again.',nmBad:'The name has characters we can’t accept.',nmStaff:'Your name is kept by an administrator.',
thL:'Theme',thSys:'Auto (device)',thLight:'Light',thDark:'Dark',thSet:'Theme set to',
secT:'Security',pwL:'Password',pwBtn:'Change password',pwCur:'Current password',pwNew:'New password',pwNew2:'Repeat new password',pwShow:'Show passwords',pwSave:'Change password',pwCancel:'Cancel',pwHint:'At least 8 characters. Changing it logs you out on every other device.',
pwReq:'Enter your current password.',pwWrong:'The current password is wrong.',pwSame:'The new password must be different from the current one.',pwMis:'The two new passwords don’t match.',pwShort:'Use at least 8 characters.',pwPub:'This password is publicly known. Choose another.',pwUser:'The password can’t be your username.',pwLim:'Too many attempts. Wait a minute and try again.',pwNet:'Can’t reach the server. Nothing was changed.',pwDone:'Password changed. Other devices were logged out.',
outHere:'Log out on this device',outAll:'Log out on all devices',outAllQ:'Log out everywhere? Every device, including this one, will need to log in again.',outAllYes:'Yes, log out everywhere',outAllNo:'Cancel',outAllErr:'Couldn’t reach the server, so you are still logged in. Please try again.',
outHereOff:'Logged out on this device, but the server couldn’t be reached. The old session ends by itself within 8 hours. When you are online, use “Log out on all devices”.',
sessEnd:'Your session has ended. Please log in again.',outDone:'You are logged out.',outAllDone:'You are logged out on all devices.'},
hi:{profT:'प्रोफ़ाइल',unL:'उपयोगकर्ता नाम',nmL:'पूरा नाम',nmSave:'नाम सहेजें',nmSaved:'नाम सहेज लिया गया।',nmErr:'नाम सहेजा नहीं जा सका। कृपया फिर कोशिश करें।',nmBad:'नाम में ऐसे अक्षर हैं जो स्वीकार नहीं हैं।',nmStaff:'आपका नाम प्रशासक द्वारा रखा जाता है।',
thL:'थीम',thSys:'अपने-आप (डिवाइस)',thLight:'हल्की',thDark:'गहरी',thSet:'थीम बदली:',
secT:'सुरक्षा',pwL:'पासवर्ड',pwBtn:'पासवर्ड बदलें',pwCur:'मौजूदा पासवर्ड',pwNew:'नया पासवर्ड',pwNew2:'नया पासवर्ड दोबारा लिखें',pwShow:'पासवर्ड दिखाएँ',pwSave:'पासवर्ड बदलें',pwCancel:'रद्द करें',pwHint:'कम से कम 8 अक्षर। बदलने पर बाकी सभी डिवाइस से लॉग आउट हो जाएगा।',
pwReq:'मौजूदा पासवर्ड लिखें।',pwWrong:'मौजूदा पासवर्ड गलत है।',pwSame:'नया पासवर्ड मौजूदा पासवर्ड से अलग होना चाहिए।',pwMis:'दोनों नए पासवर्ड एक जैसे नहीं हैं।',pwShort:'कम से कम 8 अक्षर लिखें।',pwPub:'यह पासवर्ड सबको पता है। कोई दूसरा चुनें।',pwUser:'पासवर्ड आपका उपयोगकर्ता नाम नहीं हो सकता।',pwLim:'बहुत ज़्यादा कोशिशें। एक मिनट रुककर फिर कोशिश करें।',pwNet:'सर्वर से संपर्क नहीं हो पा रहा। कुछ भी नहीं बदला।',pwDone:'पासवर्ड बदल गया। बाकी डिवाइस से लॉग आउट हो गया।',
outHere:'इस डिवाइस से लॉग आउट',outAll:'सभी डिवाइस से लॉग आउट',outAllQ:'सभी जगह से लॉग आउट करें? इस डिवाइस समेत हर डिवाइस पर दोबारा लॉग इन करना होगा।',outAllYes:'हाँ, सभी जगह से लॉग आउट',outAllNo:'रद्द करें',outAllErr:'सर्वर से संपर्क नहीं हो पाया, इसलिए आप अभी भी लॉग इन हैं। कृपया फिर कोशिश करें।',
outHereOff:'इस डिवाइस पर लॉग आउट हो गया, पर सर्वर से संपर्क नहीं हो पाया। पुराना सत्र 8 घंटे में अपने आप खत्म हो जाएगा। इंटरनेट मिलने पर “सभी डिवाइस से लॉग आउट” दबाएँ।',
sessEnd:'आपका सत्र खत्म हो गया। कृपया फिर लॉग इन करें।',outDone:'आप लॉग आउट हो गए।',outAllDone:'सभी डिवाइस से लॉग आउट हो गया।'},
mr:{profT:'प्रोफाइल',unL:'वापरकर्तानाव',nmL:'पूर्ण नाव',nmSave:'नाव जतन करा',nmSaved:'नाव जतन केले.',nmErr:'नाव जतन करता आले नाही. कृपया पुन्हा प्रयत्न करा.',nmBad:'नावात स्वीकारता न येणारी अक्षरे आहेत.',nmStaff:'तुमचे नाव प्रशासक ठेवतो.',
thL:'थीम',thSys:'आपोआप (डिव्हाइस)',thLight:'फिकट',thDark:'गडद',thSet:'थीम बदलली:',
secT:'सुरक्षा',pwL:'पासवर्ड',pwBtn:'पासवर्ड बदला',pwCur:'सध्याचा पासवर्ड',pwNew:'नवीन पासवर्ड',pwNew2:'नवीन पासवर्ड पुन्हा लिहा',pwShow:'पासवर्ड दाखवा',pwSave:'पासवर्ड बदला',pwCancel:'रद्द करा',pwHint:'किमान 8 अक्षरे. बदलल्यावर इतर सर्व डिव्हाइसवरून लॉग आउट होईल.',
pwReq:'सध्याचा पासवर्ड लिहा.',pwWrong:'सध्याचा पासवर्ड चुकीचा आहे.',pwSame:'नवीन पासवर्ड सध्याच्या पासवर्डपेक्षा वेगळा हवा.',pwMis:'दोन्ही नवीन पासवर्ड जुळत नाहीत.',pwShort:'किमान 8 अक्षरे लिहा.',pwPub:'हा पासवर्ड सर्वांना माहीत आहे. दुसरा निवडा.',pwUser:'पासवर्ड तुमचे वापरकर्तानाव असू शकत नाही.',pwLim:'खूप प्रयत्न झाले. एक मिनिट थांबून पुन्हा प्रयत्न करा.',pwNet:'सर्व्हरशी संपर्क होत नाही. काहीही बदलले नाही.',pwDone:'पासवर्ड बदलला. इतर डिव्हाइसवरून लॉग आउट झाले.',
outHere:'या डिव्हाइसवरून लॉग आउट',outAll:'सर्व डिव्हाइसवरून लॉग आउट',outAllQ:'सर्वत्र लॉग आउट करायचे? या डिव्हाइससह प्रत्येक डिव्हाइसवर पुन्हा लॉग इन करावे लागेल.',outAllYes:'होय, सर्वत्र लॉग आउट',outAllNo:'रद्द करा',outAllErr:'सर्व्हरशी संपर्क झाला नाही, त्यामुळे तुम्ही अजून लॉग इन आहात. कृपया पुन्हा प्रयत्न करा.',
outHereOff:'या डिव्हाइसवर लॉग आउट झाले, पण सर्व्हरशी संपर्क झाला नाही. जुने सत्र 8 तासांत आपोआप संपेल. इंटरनेट मिळाल्यावर “सर्व डिव्हाइसवरून लॉग आउट” दाबा.',
sessEnd:'तुमचे सत्र संपले. कृपया पुन्हा लॉग इन करा.',outDone:'तुम्ही लॉग आउट झालात.',outAllDone:'सर्व डिव्हाइसवरून लॉग आउट झाले.'}};
const stx=()=>ST[lang]||ST.en;
let ME=null,pwOpen=false,pwBusy=false,outAsk=false,nmDirty=false;

/* A short message that does not block anything. Errors stay longer. */
function toast(m,k){const t=$('toast');if(!t)return;t.textContent=m;t.className='on'+(k?' '+k:'');clearTimeout(toast.h);toast.h=setTimeout(()=>{t.className=''},k==='err'?9000:5000)}

/* The Settings screen's own memory: profile, password boxes, email step. Also called by sessionEnded() (welcome.js). */
function settingsReset(){EM=null;emStep=0;ME=null;nmDirty=false;pwOpen=false;outAsk=false;['pwC','pwN','pwN2'].forEach(i=>{if($(i))$(i).value=''})}

/* Forget this person on this device: the one place that clears the signed-in state on a deliberate log out.
   wipeApp() (account.js) clears the chat, quick form and photos; the welcome screen is shown at the end. */
function endSession(){if(typeof casesReset==='function')casesReset();tk='';LS.s('ss_tok','');LS.s('ss_user','');if(typeof wlReset==='function')wlReset();wipeApp();settingsReset();render();
 if(typeof showWelcome==='function')showWelcome({focus:true})}

/* The server ended this session (logged out elsewhere, password changed, account disabled). Called by api() on a 401.
   Goes through sessionEnded() (welcome.js) so that what the person was writing is kept and the welcome screen explains what happened. */
function sessionLost(){if(!tk)return;if(typeof sessionEnded==='function'){sessionEnded();return}endSession();toast(stx().sessEnd,'err')}

/* Log out. "Everywhere" must reach the server, or it has not happened and we say so; "here" always signs out on this device. */
async function signOut(all){const x=stx();if(!tk)return true;
 const pend=PK(),n=FILE.readQueue(pend).length;let unsent='keep';
 if(n){unsent=await FILE.askLogout(n);if(!unsent)return false}
 const done=()=>{endSession();if(unsent==='discard')FILE.clearQueue(pend)};
 try{await api(all?'/auth/logout-all':'/auth/logout',{method:'POST',keep401:true})}
 catch(e){if(e.s!==401){if(all){toast(x.outAllErr,'err');return false}done();toast(dig(x.outHereOff),'err');return true}}
 done();toast(all?x.outAllDone:x.outDone);return true}

/* Another tab or device may have ended this session: check quietly when the page comes back into view. */
let lastChk=0;document.addEventListener('visibilitychange',()=>{if(document.hidden||!tk||Date.now()-lastChk<30000)return;lastChk=Date.now();api('/auth/me').catch(()=>{})});

async function meLoad(){if(!tk){ME=null;stR();return}try{ME=await api('/auth/me')}catch(e){}stR()}

function setMsg(id,text,kind){const e=$(id);e.textContent=text||'';e.className='msg'+(kind?' '+kind:'')}
function bad(id,on){const e=$(id);if(on)e.setAttribute('aria-invalid','true');else e.removeAttribute('aria-invalid')}

function stR(){const x=stx();if(!$('prCard'))return;const on=!!(tk&&backend);
 $('prCard').hidden=!on;$('seCard').hidden=!on;
 if(tk)$('acB').parentNode.style.display='none';                         /* the Security card has the log-out buttons */
 /* theme (works signed out too) */
 $('thL').textContent=x.thL;const cur=window.THEME?THEME.get():'system';$('thRow').hidden=!window.THEME;
 $('thSeg').setAttribute('aria-label',x.thL);$('thSeg').textContent='';
 [['system',x.thSys],['light',x.thLight],['dark',x.thDark]].forEach(([v,l])=>{const b=document.createElement('button');b.type='button';b.className='sm';b.textContent=l;b.setAttribute('aria-pressed',String(cur===v));
  b.onclick=()=>{THEME.set(v);stR();$('live').textContent='';setTimeout(()=>{$('live').textContent=x.thSet+' '+l},30)};$('thSeg').appendChild(b)});
 if(!on)return;
 /* profile */
 $('prT').textContent=x.profT;$('unL').textContent=x.unL;$('unV').textContent=ME?ME.username:'…';$('nmLb').textContent=x.nmL;$('nmSv').textContent=x.nmSave;
 const staff=!!(ME&&ME.role!=='CITIZEN');$('nmIn').readOnly=staff||!ME;$('nmSv').hidden=staff;
 if(ME&&!nmDirty&&document.activeElement!==$('nmIn'))$('nmIn').value=ME.full_name||'';
 if(staff)setMsg('nmMsg',x.nmStaff);
 /* security */
 $('seT').textContent=x.secT;$('pwL').textContent=x.pwL;$('pwOpen').textContent=pwOpen?x.pwCancel:x.pwBtn;$('pwOpen').setAttribute('aria-expanded',String(pwOpen));$('pwOpen').setAttribute('aria-controls','pwBox');
 $('pwBox').hidden=!pwOpen;$('pwCL').textContent=x.pwCur;$('pwNL').textContent=x.pwNew;$('pwN2L').textContent=x.pwNew2;$('pwShL').textContent=x.pwShow;$('pwGo').textContent=x.pwSave;$('pwHint').textContent=dig(x.pwHint);
 $('outHere').textContent=x.outHere;$('outAll').textContent=x.outAll;$('outAll').setAttribute('aria-expanded',String(outAsk));
 $('outPanel').hidden=!outAsk;$('outQ').textContent=x.outAllQ;$('outYes').textContent=x.outAllYes;$('outNo').textContent=x.outAllNo}

/* --- profile name --- */
$('nmIn').addEventListener('input',()=>{nmDirty=true;setMsg('nmMsg','')});
$('nmSv').onclick=async()=>{const x=stx();if(!ME||ME.role!=='CITIZEN')return;$('nmSv').disabled=true;setMsg('nmMsg','');
 try{ME=await api('/auth/me',{method:'PATCH',json:{full_name:$('nmIn').value},keep401:true});nmDirty=false;$('nmIn').value=ME.full_name||'';setMsg('nmMsg',x.nmSaved,'ok')}
 catch(e){if(e.s===401)sessionLost();else setMsg('nmMsg',e.s===422?x.nmBad:x.nmErr,'err')}
 $('nmSv').disabled=false};

/* --- change password --- */
function pwClose(){pwOpen=false;['pwC','pwN','pwN2'].forEach(i=>{$(i).value='';$(i).type='password';bad(i,false)});$('pwSh').checked=false;setMsg('pwMsg','')}
$('pwOpen').onclick=()=>{if(pwOpen){pwClose();stR();$('pwOpen').focus()}else{pwOpen=true;stR();$('pwC').focus()}};
$('pwSh').onchange=()=>['pwC','pwN','pwN2'].forEach(i=>{$(i).type=$('pwSh').checked?'text':'password'});
$('pwBox').addEventListener('keydown',e=>{if(e.key==='Escape'){pwClose();stR();$('pwOpen').focus()}});
$('pwBox').addEventListener('submit',async e=>{e.preventDefault();if(pwBusy)return;const x=stx();
 const cur=$('pwC').value,n1=$('pwN').value,n2=$('pwN2').value;['pwC','pwN','pwN2'].forEach(i=>bad(i,false));
 const fail=(id,msg)=>{bad(id,true);setMsg('pwMsg',msg,'err');$(id).focus()};
 if(!cur)return fail('pwC',x.pwReq);
 {const m=pwProblems(n1,[ME&&ME.username,ME&&ME.full_name]);if(m)return fail('pwN',m)}
 if(n1!==n2)return fail('pwN2',x.pwMis);
 if(n1===cur)return fail('pwN',x.pwSame);
 pwBusy=true;$('pwGo').disabled=true;setMsg('pwMsg','');
 try{const r=await api('/auth/change-password',{method:'POST',json:{current_password:cur,new_password:n1},keep401:true});
  tk=r.access_token;LS.s('ss_tok',tk);pwClose();stR();toast(x.pwDone);$('live').textContent=x.pwDone;$('pwOpen').focus()}
 catch(er){const m=er.message;
  if(er.s===401){sessionLost()}
  else if(m==='wrong_current_password')fail('pwC',x.pwWrong);
  else if(m==='password_unchanged')fail('pwN',x.pwSame);
  else if(m==='publicly_known_password')fail('pwN',x.pwPub);
  else if(m==='password_is_username')fail('pwN',x.pwUser);
   else if(m==='password_too_common'||m==='password_has_name')fail('pwN',pwProblems(m==='password_too_common'?'aaaaaaaa':'zzname99',m==='password_has_name'?['zzname']:[]));
  else if(er.s===429)setMsg('pwMsg',x.pwLim,'err');
  else if(er.s===422)fail('pwN',x.pwShort);
  else setMsg('pwMsg',x.pwNet,'err')}
 pwBusy=false;$('pwGo').disabled=false});

/* --- log out --- */
$('outHere').onclick=async()=>{$('outHere').disabled=true;await signOut(false);$('outHere').disabled=false};
$('outAll').onclick=()=>{outAsk=!outAsk;stR();if(outAsk)$('outNo').focus()};
$('outNo').onclick=()=>{outAsk=false;stR();$('outAll').focus()};
$('outPanel').addEventListener('keydown',e=>{if(e.key==='Escape'){outAsk=false;stR();$('outAll').focus()}});
$('outYes').onclick=async()=>{$('outYes').disabled=true;const ok=await signOut(true);$('outYes').disabled=false;if(!ok)$('outYes').focus()};
