/* Quick complaint form. */
let qphoto=null;
function qfR(){const x=QF[lang];$('qfT').textContent=x.t;$('chQF').textContent=x.form;$('bQF').textContent=x.form;$('qL1').textContent=x.d;$('qL2').textContent=x.tal;$('qL3').textContent=x.pin;$('qL4').textContent=x.loc;$('qL5').textContent=x.ex;$('qL6').textContent=XT[lang].recur;$('qL7').textContent=CT[lang].cons;$('qph').textContent=x.ph;$('qgp').textContent=(gps?'\u2713 ':'')+x.gp;$('qs').textContent=T[lang].ok;$('qpn').textContent=qphoto?x.got:'';$('qd').placeholder=T[lang].ph;
if(!$('qt').options.length)$('qt').innerHTML=TAL.map(a=>`<option>${a}</option>`).join('')}
function openQF(){qfR();$('qres').innerHTML='';$('qfE').textContent='';$('qfN').textContent='';$('qf').classList.add('on')}
$('bQF').onclick=openQF;$('chQF').onclick=()=>{if(rec){drop=true;rec.stop()}chatOn=false;$('chat').classList.remove('on');openQF()};$('qfX').onclick=()=>$('qf').classList.remove('on');
$('qph').onclick=()=>$('qfi').click();
$('qfi').onchange=async()=>{const f=$('qfi').files[0];$('qfi').value='';if(!f)return;try{qphoto=await shrink(f)}catch(e){qphoto=null;$('qfE').textContent=XT[lang].pfail}qfR()};
$('qgp').onclick=()=>pin((m,ok)=>{if(!ok){$('qfE').textContent=m;qfR();return}$('qfE').textContent='';if(TAL.includes(gtal))$('qt').value=gtal;if(gloc&&!$('ql').value.trim())$('ql').value=gloc;qfR()});
$('qs').onclick=async()=>{const x=QF[lang],t=T[lang],xt=XT[lang],d=$('qd').value.trim(),pin=$('qp').value.trim();$('qfE').textContent='';
if(d.length<5){$('qfE').textContent=x.need;return}if(pin&&!/^\d{6}$/.test(pin)){$('qfE').textContent=x.badpin;return}if(BAD.test(d)){$('qfE').textContent=t.warn;return}
if(!tk&&await probe()){showAuth();return}
const res=$('qres'),done=(ref,tok,sens,extra)=>{qfClear();res.innerHTML=`<div class="card"><b>${t.saved}</b> <b>${esc(ref)}</b>${tok?`<br><span class="mono">${esc(tok)}</span>`:''}${sens?`<br>${t.sens}`:''}${extra.map(m=>`<p style="margin-top:6px">${m}</p>`).join('')}<button class="btn b1" id="qtr" style="margin:10px 0 0">${x.track}</button></div>`;$('qtr').onclick=()=>{$('qf').classList.remove('on');go(1)};['qd','qp','ql','qe'].forEach(i=>$(i).value='');$('qr').checked=false;$('qc').checked=false;qphoto=null;qfR()};
if(!$('qc').checked){$('qfE').textContent=CT[lang].consNeed;return}
if(!locGate($('ql').value.trim(),qphoto)){$('qfE').textContent=LT[lang].need;return}
if(tk){FILE.review({from:'qf',consent:$('qc').checked,fields:{description:d,taluka:$('qt').value,locality:$('ql').value.trim()||'General Area',pincode:pin,additional_info:$('qe').value.trim(),language:{mr:'Marathi',hi:'Hindi',en:'English'}[lang],is_recurring:$('qr').checked?'true':'false'},photos:()=>qphoto?[qphoto]:[],removePhoto:()=>{qphoto=null;qfR()},qphoto:()=>qphoto});return}
if(!await queue({description:d,taluka:$('qt').value,locality:$('ql').value.trim()||'General Area',pincode:pin,additional_info:$('qe').value.trim(),language:{mr:'Marathi',hi:'Hindi',en:'English'}[lang],is_recurring:$('qr').checked?'true':'false'},{photo:qphoto})){$('qfE').textContent=FILE.F('noSave');return}qfClear();qphoto=null;res.innerHTML=`<div class="card" role="status">${CT[lang].queued}</div>`;['qd','qp','ql','qe'].forEach(i=>$(i).value='');qfR()};
