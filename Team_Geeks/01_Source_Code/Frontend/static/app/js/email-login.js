/* Email code sign-in, password reset, the bot check and account deletion. Each part appears only when the server
   says it is switched on. */
(function(){"use strict";
  const W={en:{cp:'Confirm new password',mm:'Passwords don’t match.',h:'Sign in with email',e:'Your email',s:'Send code',c:'6-digit code',n:'Your name (first time only)',v:'Verify and sign in',
      sent:'If this address can sign in, a code is on its way.',bad:'That code is wrong or has expired.',mail:'Enter a valid email address.',err:'Could not do that. Please try again.',
      f:'Forgot password?',bk:'Back to sign in',fh:'Reset password',np:'New password (8 or more characters)',rs:'Set new password',ok:'Password changed. Your username is {u}.',short:'Use at least 8 characters.',
      bot:'Please complete the check.',pv:'Privacy notice',dh:'Delete my account',dp:'Removes your name, email and complaint details. It cannot be undone. Type DELETE to confirm.',db:'Delete account',open:'You still have open complaints. Delete the account after they are closed.'},
    mr:{cp:'नवीन पासवर्ड पुन्हा लिहा',mm:'दोन्ही पासवर्ड जुळत नाहीत.',h:'ईमेलने साइन इन करा',e:'तुमचा ईमेल',s:'कोड पाठवा',c:'६ अंकी कोड',n:'तुमचे नाव (फक्त पहिल्यांदा)',v:'पडताळा आणि साइन इन करा',
      sent:'या पत्त्याने साइन इन करता येत असल्यास कोड पाठवला आहे.',bad:'कोड चुकीचा आहे किंवा त्याची मुदत संपली आहे.',mail:'योग्य ईमेल पत्ता लिहा.',err:'हे करता आले नाही. पुन्हा प्रयत्न करा.',
      f:'पासवर्ड विसरलात?',bk:'साइन इन वर परत',fh:'पासवर्ड पुन्हा सेट करा',np:'नवीन पासवर्ड (किमान ८ अक्षरे)',rs:'नवीन पासवर्ड ठेवा',ok:'पासवर्ड बदलला. तुमचे युजरनेम {u} आहे.',short:'किमान ८ अक्षरे वापरा.',
      bot:'कृपया तपासणी पूर्ण करा.',pv:'गोपनीयता सूचना',dh:'माझे खाते हटवा',dp:'तुमचे नाव, ईमेल आणि तक्रारीचा तपशील हटवला जाईल. हे परत आणता येणार नाही. खात्रीसाठी DELETE लिहा.',db:'खाते हटवा',open:'तुमच्या काही तक्रारी अजून खुल्या आहेत. त्या बंद झाल्यावर खाते हटवा.'},
    hi:{cp:'नया पासवर्ड दोबारा लिखें',mm:'दोनों पासवर्ड मेल नहीं खाते।',h:'ईमेल से साइन इन करें',e:'आपका ईमेल',s:'कोड भेजें',c:'6 अंकों का कोड',n:'आपका नाम (केवल पहली बार)',v:'सत्यापित करें और साइन इन करें',
      sent:'यदि इस पते से साइन इन हो सकता है, तो कोड भेज दिया गया है।',bad:'कोड गलत है या उसकी अवधि समाप्त हो गई है।',mail:'सही ईमेल पता लिखें।',err:'यह नहीं हो सका। फिर प्रयास करें।',
      f:'पासवर्ड भूल गए?',bk:'साइन इन पर लौटें',fh:'पासवर्ड रीसेट करें',np:'नया पासवर्ड (कम से कम 8 अक्षर)',rs:'नया पासवर्ड रखें',ok:'पासवर्ड बदल गया। आपका यूज़रनेम {u} है।',short:'कम से कम 8 अक्षर रखें।',
      bot:'कृपया जाँच पूरी करें।',pv:'गोपनीयता सूचना',dh:'मेरा खाता हटाएँ',dp:'आपका नाम, ईमेल और शिकायत का विवरण हट जाएगा। इसे वापस नहीं लाया जा सकता। पुष्टि के लिए DELETE लिखें।',db:'खाता हटाएँ',open:'आपकी कुछ शिकायतें अभी खुली हैं। उनके बंद होने के बाद खाता हटाएँ।'}};
  const t=()=>W[lang]||W.en;
  let siteKey='';const widgets={},tokens={},cards=[];
  function el(tag,props){const n=document.createElement(tag);Object.assign(n,props||{});return n}
  function text(tag,key,props){const n=el(tag,props);n.dataset.w=key;return n}
  function field(id,key,props){const box=el('div',{className:'fld'}),input=el('input',Object.assign({id},props));
    box.append(text('label',key,{htmlFor:id}),input);return{box,input}}
  function words(){cards.forEach(root=>root.querySelectorAll('[data-w]').forEach(n=>n.textContent=t()[n.dataset.w]))}

  /* Bot check: one widget per form that needs it. */
  function captcha(name,parent,before){if(!siteKey)return;const box=el('div');parent.insertBefore(box,before);
    const draw=()=>{widgets[name]=window.turnstile.render(box,{sitekey:siteKey,callback:v=>tokens[name]=v,'expired-callback':()=>tokens[name]=''})};
    if(window.turnstile){draw();return}
    let s=document.getElementById('tsApi');
    if(!s){s=el('script',{id:'tsApi',src:'https://challenges.cloudflare.com/turnstile/v0/api.js?render=explicit',async:true});document.head.append(s)}
    s.addEventListener('load',draw)}
  function used(name){tokens[name]='';if(window.turnstile&&widgets[name]!==undefined)window.turnstile.reset(widgets[name])}
  window.ssCaptcha=name=>{const v=tokens[name]||'';setTimeout(()=>used(name),0);return v};

  function signIn(){
    const card=el('section',{className:'card wl-card'}),form=el('form',{noValidate:true}),head=text('h2','h');
    const mail=field('emA','e',{type:'email',autocomplete:'email',maxLength:254});
    const code=field('emC','c',{inputMode:'numeric',autocomplete:'one-time-code',maxLength:6});
    const name=field('emN','n',{autocomplete:'name',maxLength:150});
    const pass=field('emP','np',{type:'password',autocomplete:'new-password',maxLength:128});
    const again=field('emP2','cp',{type:'password',autocomplete:'new-password',maxLength:128});
    const msg=el('p',{className:'err'});msg.setAttribute('role','status');
    const go=text('button','s',{className:'btn b1',type:'submit'});
    const swap=text('button','f',{className:'btn',type:'button'});
    const privacy=text('a','pv',{target:'_blank',rel:'noopener'});
    let step=1,reset=false;
    function show(){code.box.hidden=step===1;name.box.hidden=step===1||reset;pass.box.hidden=again.box.hidden=step===1||!reset;
      head.dataset.w=reset?'fh':'h';go.dataset.w=step===1?'s':reset?'rs':'v';swap.dataset.w=reset?'bk':'f';
      privacy.href='/static/pages/html/privacy.'+(W[lang]?lang:'en')+'.html';words()}
    function restart(){step=1;code.input.value=pass.input.value=again.input.value='';msg.textContent='';show()}
    swap.addEventListener('click',()=>{reset=!reset;restart()});
    mail.input.addEventListener('input',()=>{if(step===2)restart()});
    form.addEventListener('submit',async ev=>{ev.preventDefault();const email=mail.input.value.trim(),otp=code.input.value.trim();msg.textContent='';
      if(!/^\S+@\S+\.\S+$/.test(email)){msg.textContent=t().mail;return}
      if(step===1&&siteKey&&!tokens.mail){msg.textContent=t().bot;return}
      if(step===2&&reset){const m=[pwProblems(pass.input.value,[email.split('@')[0]]),pass.input.value===again.input.value?'':t().mm].filter(Boolean).join('\n');if(m){msg.textContent=m;return}}
      go.disabled=true;
      try{
        if(step===1){const body={email,language:lang,captcha:tokens.mail||'',portal:'citizen'};used('mail');
          await api(reset?'/auth/password/forgot':'/auth/email/request',{method:'POST',timeout:20000,json:body});
          step=2;show();msg.textContent=t().sent;code.input.focus()}
        else if(reset){const r=await api('/auth/password/reset',{method:'POST',timeout:20000,json:{email,code:otp,new_password:pass.input.value}});
          reset=false;restart();msg.textContent=t().ok.replace('{u}',r.username)}
        else{const r=await api('/auth/email/verify',{method:'POST',timeout:20000,json:{email,code:otp,full_name:name.input.value.trim(),portal:'citizen'}});
          restart();await wlDone(r,r.user.username)}
      }catch(e){msg.textContent=e.message==='password_too_common'?pwProblems('aaaaaaaa',[]):e.message==='password_has_name'?pwProblems('zzname99',['zzname']):e.message==='invalid_or_expired_code'?t().bad:e.message==='invalid_email'?t().mail:e.message==='captcha_failed'?t().bot:t().err}
      finally{go.disabled=false}});
    form.append(mail.box,code.box,name.box,pass.box,again.box,msg,go,swap);card.append(head,form,privacy);cards.push(card);
    const host=document.getElementById('wlF');host.parentNode.insertBefore(card,host.nextSibling);
    show();captcha('mail',form,msg);captcha('reg',document.getElementById('wlForm'),document.getElementById('wlE'));
    new MutationObserver(show).observe(document.documentElement,{attributes:true,attributeFilter:['lang']});
    new MutationObserver(()=>{card.hidden=host.hidden}).observe(host,{attributes:true,attributeFilter:['hidden']});
  }

  function deletion(){
    const card=el('div',{className:'card rv in'}),word=el('input',{maxLength:6,autocomplete:'off'}),msg=el('p',{className:'err'});
    const go=text('button','db',{className:'btn',type:'button'});word.setAttribute('aria-label','DELETE');msg.setAttribute('role','status');
    go.addEventListener('click',async()=>{msg.textContent='';go.disabled=true;
      try{await api('/my/delete-account',{method:'POST',json:{confirm:word.value.trim()}});
        try{localStorage.clear();sessionStorage.clear()}catch(e){}location.reload()}
      catch(e){msg.textContent=e.message==='open_cases'?t().open:t().err}
      finally{go.disabled=false}});
    card.append(text('h2','dh'),text('p','dp'),word,go,msg);cards.push(card);
    document.querySelector('#v3 .pad').append(card);words();
    new MutationObserver(words).observe(document.documentElement,{attributes:true,attributeFilter:['lang']});
  }

  api('/auth/email/status').then(r=>{if(!r)return;siteKey=r.captcha_site_key||'';if(r.enabled)signIn();if(r.account_deletion)deletion()}).catch(()=>{});
})();
