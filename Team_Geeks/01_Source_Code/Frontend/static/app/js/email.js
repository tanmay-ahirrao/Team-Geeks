/* Settings: add and verify an email address. */
let EM=null,emStep=0,emTo='';
async function emLoad(){if(!tk){EM=null;emStep=0;emR();return}try{EM=await api('/me/email')}catch(e){EM=null}emR()}
function emR(){const c=CT[lang],row=$('emRow'),box=$('emBox');if(!row)return;if(!tk){row.style.display='none';box.innerHTML='';return}row.style.display='';
$('emL').textContent=c.emL+(EM&&EM.verified?' · '+EM.email_masked:'');$('emB').textContent=emStep?c.emBack:(EM&&EM.verified?c.emChange:c.emAdd);
$('emB').onclick=()=>{emStep=emStep?0:1;emR()};
if(!emStep){box.innerHTML=EM&&EM.verified?`<p class="sd" role="status">✓ ${c.emOK}</p>`:'';return}
const err=m=>`<p id="emE" role="alert" style="color:#b42318;font-size:14px;margin:6px 0">${esc(m||'')}</p>`;
if(emStep===1){box.innerHTML=`<label class="ck" style="display:block"><span>${c.emAsk}</span><input id="emIn" type="email" inputmode="email" autocomplete="email" maxlength="254"></label>${err()}<button class="btn b1" id="emGo" style="margin:6px 0 0">${c.emSend}</button>`;
$('emGo').onclick=async()=>{const v=$('emIn').value.trim();if(!v)return;$('emGo').disabled=true;try{const r=await api('/me/email/request',{method:'POST',json:{email:v,language:lang}});emTo=r.email_masked;emStep=2;emR()}catch(e){$('emE').textContent=c.emErr[e.message]||AT[lang].net;$('emGo').disabled=false}}}
else{box.innerHTML=`<p class="sd" role="status">${c.emSent} ${esc(emTo)}</p><label class="ck" style="display:block"><span>${c.emCode}</span><input id="emCd" inputmode="numeric" pattern="[0-9]*" maxlength="6" autocomplete="one-time-code" style="letter-spacing:.3em;text-align:center"></label>${err()}<button class="btn b1" id="emGo" style="margin:6px 0 0">${c.emVerify}</button>`;
$('emGo').onclick=async()=>{const v=$('emCd').value.trim();if(v.length!==6)return;$('emGo').disabled=true;try{await api('/me/email/verify',{method:'POST',json:{code:v}});emStep=0;await emLoad();$('live').textContent=c.emDone}catch(e){$('emE').textContent=c.emErr[e.message]||AT[lang].net;$('emGo').disabled=false}}}}
