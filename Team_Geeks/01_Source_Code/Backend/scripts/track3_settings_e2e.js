// v27.4 Track 3 browser-level check (jsdom). Needs: npm install jsdom (in any folder on NODE_PATH) and the app running on :8765 with
//   DATABASE_URL=sqlite:////tmp/e2e.db ENV=dev DEMO_MODE=true RATE_LIMIT_LOGIN_PER_MIN=100000 RATE_LIMIT_REGISTER_PER_MIN=100000 uvicorn app.main:app --port 8765
// Run: node scripts/track3_settings_e2e.js   (prints PASS/FAIL per check). It is not a replacement for a real phone or a screen reader.
const {JSDOM}=require('jsdom');const B='http://localhost:8765';
const j=async(p,o={})=>{const r=await fetch(B+'/api'+p,{method:o.method||'GET',headers:{'Content-Type':'application/json',...(o.tok?{Authorization:'Bearer '+o.tok}:{})},body:o.json?JSON.stringify(o.json):undefined});let d=null;try{d=await r.json()}catch(e){}return {s:r.status,d}};
const sleep=ms=>new Promise(r=>setTimeout(r,ms));const res=[];const ok=(n,c,x)=>{res.push((c?'PASS ':'FAIL ')+n+(c?'':'  -> '+JSON.stringify(x)))};
async function boot(tok,lang){const errs=[];const dom=await JSDOM.fromURL(B+'/',{runScripts:'dangerously',resources:'usable',pretendToBeVisual:true,
 beforeParse(w){w.fetch=(u,o)=>fetch(new URL(u,B).href,o);w.matchMedia=q=>({matches:/dark/.test(q)?false:false,addEventListener(){},addListener(){}});
  w.IntersectionObserver=class{observe(e){e.classList.add('in')}unobserve(){}disconnect(){}};w.scrollTo=()=>{};w.HTMLElement.prototype.scrollIntoView=()=>{};
  w.localStorage.setItem('ss_tok',tok||'');w.localStorage.setItem('ss_lang',lang||'en');w.addEventListener('error',e=>errs.push(String(e.message)));
  Object.defineProperty(w.navigator,'serviceWorker',{value:{register:()=>Promise.resolve()},configurable:true});}});
 await sleep(1800);dom.errs=errs;return dom}
const g=(w,e)=>w.eval(e);
(async()=>{
 const u='e2e_'+Math.random().toString(36).slice(2,9),P='Correct-Horse-9';
 let r=await j('/auth/register',{method:'POST',json:{username:u,password:P,full_name:'Asha Patil'}});const tokA=r.d.access_token;
 const tokB=(await j('/auth/login',{method:'POST',json:{username:u,password:P,portal:'citizen'}})).d.access_token;
 let d=await boot(tokA,'en');let w=d.window,$=i=>w.document.getElementById(i);
 w.go(3);await sleep(700);
 ok('settings cards visible when signed in',!$('prCard').hidden&&!$('seCard').hidden);
 ok('account sign-in row hidden when signed in',$('acB').parentNode.style.display==='none');
 ok('username + name shown',$('unV').textContent===u&&$('nmIn').value==='Asha Patil',[$('unV').textContent,$('nmIn').value]);
 // name
 $('nmIn').value='  Asha   <b>Patil</b> ';$('nmIn').dispatchEvent(new w.Event('input'));$('nmSv').click();await sleep(700);
 ok('name saved, shown as text not html',$('nmMsg').textContent==='Name saved.'&&$('nmIn').value==='Asha <b>Patil</b>'&&!w.document.querySelector('#prCard b b'),[$('nmMsg').textContent,$('nmIn').value]);
 // theme
 const btn=[...$('thSeg').querySelectorAll('button')];ok('3 theme buttons',btn.length===3&&btn[0].getAttribute('aria-pressed')==='true');
 btn[2].click();await sleep(100);ok('dark applied + stored',w.document.documentElement.getAttribute('data-theme')==='dark'&&w.localStorage.getItem('ss_theme')==='dark');
 [...$('thSeg').querySelectorAll('button')][1].click();ok('light applied',w.document.documentElement.getAttribute('data-theme')==='light');
 [...$('thSeg').querySelectorAll('button')][0].click();ok('auto removes attribute',!w.document.documentElement.hasAttribute('data-theme'));
 // language switch relabels
 w.setL('hi');await sleep(150);ok('Hindi labels',$('seT').textContent==='सुरक्षा'&&$('outHere').textContent==='इस डिवाइस से लॉग आउट',[$('seT').textContent]);
 w.setL('mr');await sleep(150);ok('Marathi labels',$('seT').textContent==='सुरक्षा'&&$('pwOpen').textContent==='पासवर्ड बदला',[$('pwOpen').textContent]);w.setL('en');await sleep(100);
 // password form validation
 $('pwOpen').click();await sleep(100);ok('form opens, focus on current',!$('pwBox').hidden&&w.document.activeElement===$('pwC')&&$('pwOpen').getAttribute('aria-expanded')==='true');
 const sub=()=>$('pwBox').dispatchEvent(new w.Event('submit',{cancelable:true,bubbles:true}));
 sub();await sleep(50);ok('empty current -> message + invalid',$('pwMsg').textContent==='Enter your current password.'&&$('pwC').getAttribute('aria-invalid')==='true');
 $('pwC').value=P;$('pwN').value='short';sub();await sleep(50);ok('short new',$('pwMsg').textContent==='Use at least 8 characters.');
 $('pwN').value='Another-Pass-77';$('pwN2').value='Another-Pass-78';sub();await sleep(50);ok('mismatch',$('pwMsg').textContent==='The two new passwords don’t match.');
 $('pwN2').value='Another-Pass-77';$('pwC').value='wrong-password-1';sub();await sleep(700);ok('wrong current -> message, still signed in',$('pwMsg').textContent==='The current password is wrong.'&&g(w,'tk')===tokA,[ $('pwMsg').textContent]);
 $('pwSh').checked=true;$('pwSh').dispatchEvent(new w.Event('change'));ok('show passwords toggles type',$('pwC').type==='text'&&$('pwN').type==='text');
 $('pwC').value=P;sub();await sleep(900);const newTok=g(w,'tk');
 ok('change ok: new token kept, form closed, toast',newTok&&newTok!==tokA&&$('pwBox').hidden&&$('toast').textContent.startsWith('Password changed')&&$('pwC').value==='',[$('toast').textContent]);
 ok('fields cleared and masked after success',$('pwN').value===''&&$('pwN').type==='password');
 ok('server: old tokens dead, new works',(await j('/auth/me',{tok:tokA})).s===401&&(await j('/auth/me',{tok:tokB})).s===401&&(await j('/auth/me',{tok:newTok})).s===200);
 ok('localStorage holds the new token only',w.localStorage.getItem('ss_tok')===newTok);
 // log out everywhere with confirmation
 const tokC=(await j('/auth/login',{method:'POST',json:{username:u,password:'Another-Pass-77',portal:'citizen'}})).d.access_token;
 $('outAll').click();await sleep(100);ok('confirm panel shown, focus on Cancel',!$('outPanel').hidden&&w.document.activeElement===$('outNo'));
 $('outNo').click();await sleep(50);ok('cancel hides panel and keeps session',$('outPanel').hidden&&g(w,'tk')===newTok);
 $('outAll').click();await sleep(50);$('outYes').click();await sleep(900);
 ok('everywhere: signed out here, cards hidden, sign-in row back',g(w,'tk')===''&&$('prCard').hidden&&$('acB').parentNode.style.display!=='none'&&w.localStorage.getItem('ss_tok')==='');
 ok('everywhere: other device token dead',(await j('/auth/me',{tok:tokC})).s===401&&$('toast').textContent==='You are logged out on all devices.',[$('toast').textContent]);
 ok('no JS errors',d.errs.length===0,d.errs);
 // log out here only
 const t1=(await j('/auth/login',{method:'POST',json:{username:u,password:'Another-Pass-77',portal:'citizen'}})).d.access_token,t2=(await j('/auth/login',{method:'POST',json:{username:u,password:'Another-Pass-77',portal:'citizen'}})).d.access_token;
 d=await boot(t1,'en');w=d.window;$=i=>w.document.getElementById(i);w.go(3);await sleep(600);$('outHere').click();await sleep(800);
 ok('here: this device out, other still in',g(w,'tk')===''&&(await j('/auth/me',{tok:t1})).s===401&&(await j('/auth/me',{tok:t2})).s===200);
 // session ended elsewhere is noticed
 d=await boot(t2,'en');w=d.window;$=i=>w.document.getElementById(i);w.go(3);await sleep(600);
 const t3=(await j('/auth/login',{method:'POST',json:{username:u,password:'Another-Pass-77',portal:'citizen'}})).d.access_token;await j('/auth/logout-all',{method:'POST',tok:t3});
 Object.defineProperty(w.document,'hidden',{value:false,configurable:true});w.document.dispatchEvent(new w.Event('visibilitychange'));await sleep(900);
 ok('revoked elsewhere: page signs out and the welcome screen explains why (v27.5: Track 2 shows this instead of a toast)',g(w,'tk')===''&&g(w,"document.body.classList.contains('wel')")&&!$('wlBan').hidden&&$('wlBanT').textContent.length>0,[g(w,'tk'),$('wlBanT').textContent]);
 // booting with an already-dead token
 d=await boot('dead.token.here','en');w=d.window;await sleep(300);ok('stale token at start-up is dropped',g(w,'tk')===''&&w.localStorage.getItem('ss_tok')==='',[w.localStorage.getItem('ss_tok')]);
 // signed out: theme row available, security hidden
 w=d.window;w.go(3);await sleep(300);$=i=>w.document.getElementById(i);ok('signed out: theme usable, profile/security hidden',!$('thRow').hidden&&$('prCard').hidden&&$('seCard').hidden);
 console.log(res.join('\n'));console.log(res.filter(x=>x.startsWith('FAIL')).length+' failed of '+res.length);process.exit(0)})().catch(e=>{console.log(res.join('\n'));console.error('CRASH',e);process.exit(1)});
