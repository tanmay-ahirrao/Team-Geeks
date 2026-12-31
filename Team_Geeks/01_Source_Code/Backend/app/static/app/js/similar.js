/* Similar complaints nearby, questions, listen (read aloud) and translate under a reply. */
// ---- similar complaints / join, translate, listen (added) ----
let skipQ=false;
// help-intent:start  Only questions about the process go to help search. Anything else, "?" or not, goes to the filing chat.
const HELPQ=[
/\b(which|what)\b.{0,30}\b(department|dept|office|officer|authority)\b/,
/\bwho\b.{0,20}\b(handles?|is responsible|is in charge|looks after|deals with|(should|do|can) (i|we) (contact|call|approach|tell|complain))/,
/\b(how|where)\b (do|can|should|to)( i| we)?\b.{0,20}\b(report|file|register|lodge|submit|complain|apply|raise|track)\b/,
/\bhow (long|many days)\b.{0,30}\b(does|will) it (usually )?take\b|\bhow long does .{0,40}\btake\b|\b(time limit|sla)\b/,
/\b(what|which) (documents?|papers|information|details)\b.{0,30}\b(need|needed|required)\b/,
/(कौन ?सा|कौन ?से|किस) (विभाग|कार्यालय|दफ़्तर|दफ्तर|अधिकारी)|(विभाग|अधिकारी) कौन|कौन (देखता|संभालता|सँभालता|ज़िम्मेदार|जिम्मेदार)/,
/शिकायत (कैसे|कहा[ँं]|किधर)|(कैसे|कहा[ँं]|किधर) (शिकायत|आवेदन|रिपोर्ट)|कितने दिन (में|लग)|कौन ?से (दस्तावेज़|दस्तावेज|कागज़|कागज)/,
/(कोणता|कोणत्या|कोणते|कुठला|कुठल्या|कुठले) (विभाग|कार्यालय|अधिकार)|(विभाग|अधिकारी) कोणता|कोण (पाहतो|पाहते|बघतो|बघते|हाताळतो|हाताळते|जबाबदार)/,
/तक्रार (कशी|कुठे|कोठे)|(कशी|कुठे|कोठे) (तक्रार|अर्ज)|किती दिवस (लाग|मध्ये|आत)|कोणती (कागदपत्रे|कागदपत्रं|माहिती) (लाग|आवश्यक)/,
/\b(konsa|kaunsa|kaun sa|kis|konta|konti|kontya|kuthla) (vibhag|department|office|adhikari)/,
/\b(shikayat|complaint|takrar) (kaise|kahan|kashi|kuthe)\b|\b(kaise|kahan|kashi|kuthe) (shikayat|complaint|takrar)\b|\b(kitne din|kiti divas)\b/];
const isQ=v=>{const t=v.normalize('NFC').trim().toLowerCase();if(!/[?？]$/.test(t)||t.length>=200)return false;
if(/[.!।]\s+\S/.test(t.replace(/\b(dept|no|st|rd|dr)\./g,'$1')))return false;   // a statement before the question is a report
return HELPQ.some(r=>r.test(t))};
// help-intent:end
async function ask(v){const s=SJ[lang].k;bub('me',esc(v));$('chips').style.display='none';const w=bub('bot','…');
try{const r=await api('/knowledge',{method:'POST',json:{question:v,language:lang}});w.remove();let h;
if(!r.matched||!r.items.length)h=esc(s.no);else h=r.items.map(i=>esc(s.d.replace('{c}',i.category).replace('{d}',i.department).replace('{s}',i.scope||''))+(i.sla_days?'<br>'+esc(s.sla.replace('{n}',i.sla_days)):'')).join('<br><br>')+'<br><br>'+esc(s.how)+'<br><small style="color:var(--mute)">'+esc(s.src)+'</small>';
const d=tools(bub('bot',h),h.replace(/<[^>]+>/g,' '));const b=document.createElement('button');b.className='sm';b.style.marginTop='8px';b.textContent=s.file;b.onclick=()=>{b.disabled=true;skipQ=true;$('inp').value=v.replace(/[?？]\s*$/,'');send()};d.appendChild(b)}
catch(e){w.remove();if(e.s===401){unsend(v);sessionEnded({text:v});return}bub('bot',e.s===429?AT[lang].lim:AT[lang].ai)}}
const IDK=reset=>{const k='ss_idk:'+uid();if(reset){LS.s(k,'');return null}let v=LS.g(k);if(!v){const a=new Uint8Array(16);(window.crypto||{}).getRandomValues?crypto.getRandomValues(a):a.forEach((_,i)=>a[i]=Math.random()*256);v=Array.from(a,b=>b.toString(16).padStart(2,'0')).join('');LS.s(k,v)}return v};
const dstr=(m,t)=>m==null?'':' · '+(m>=1000?'~'+(m/1000)+' km':'~'+m+' m');
// Resolves to a join handle (citizen chose "add my report"), '' (continue as new / nothing similar / any error). Never blocks filing.
async function simCheck(desc,tal,loc,cat,host){if(!live||!tk)return '';const s=SJ[lang];let r;
try{const body={description:desc,taluka:tal,locality:loc||undefined};if(cat)body.category_id=cat;if(gps){const a=gps.split(',');body.latitude=+a[0];body.longitude=+a[1];if(gacc!=null)body.accuracy=Math.round(gacc);if(gsrc)body.location_source=gsrc}if(gasset)body.asset_number=gasset;r=await api('/grievances/similar',{method:'POST',json:body})}catch(e){return ''}
let items=(r&&r.items)||[];if(!items.length)return '';
return new Promise(ok=>{const card=host(`<div class="sj" role="region" aria-label="${esc(s.t)}"><b>${s.t}</b><p style="margin:4px 0 8px;color:var(--mute);font-size:14px">${s.sub}</p><div class="sl"></div><button class="btn b1 nw" style="margin:8px 0 0">${s.neu}</button></div>`);
const list=card.querySelector('.sl'),draw=()=>{list.innerHTML='';items.forEach((it,i)=>{const d=document.createElement('div');d.className='card';d.style.margin='0 0 8px';const age=it.age_days<1?s.today:it.age_days+' '+s.days;
d.innerHTML=`<span class="chip">${it.match==='likely'?s.likely:s.possible}</span><div style="font-weight:600;margin-top:4px">${esc(it.category||'')}</div><small style="color:var(--mute);display:block">${esc(it.locality||'')}, ${esc(it.taluka||'')} · ${age} · ${it.report_count} ${s.rep}${dstr(it.distance_m)}</small><div class="row" style="margin:8px 0 0;gap:8px"><button class="sm jn">${s.join}</button><button class="sm ns">${s.ns}</button></div>`;
d.querySelector('.jn').onclick=()=>{card.remove();ok(it.handle)};
d.querySelector('.ns').onclick=async()=>{try{await api('/grievances/similar/not-same',{method:'POST',json:{handle:it.handle}})}catch(e){}items.splice(i,1);if(!items.length){card.remove();ok('')}else draw()};list.appendChild(d)})};draw();
{const n=document.createElement('small');n.style.cssText='display:block;color:var(--mute);margin:8px 0 0';n.textContent={en:'You get your own complaint number. An officer checks before the two are linked.',hi:'आपको अपना अलग शिकायत नंबर मिलेगा। दोनों को जोड़ने से पहले अधिकारी जाँच करेगा।',mr:'तुम्हाला तुमचा स्वतंत्र तक्रार क्रमांक मिळेल. दोन्ही जोडण्यापूर्वी अधिकारी तपासणी करतील.'}[lang]||'';card.appendChild(n)}card.querySelector('.nw').onclick=()=>{card.remove();ok('')}})}
// listen (server voice, browser voice only if the device has one for the language) - one player at a time, always interruptible
let AUD=null,AURL=null,SPB=null;
function stopSpeak(){if(AUD){try{AUD.pause()}catch(e){}AUD=null}if(AURL){URL.revokeObjectURL(AURL);AURL=null}try{window.speechSynthesis&&speechSynthesis.cancel()}catch(e){}if(SPB){SPB.textContent=''+SJ[lang].spk;SPB.setAttribute('aria-pressed','false');SPB=null}}
async function speak(text,l,btn,note){if(SPB===btn){stopSpeak();return}stopSpeak();SPB=btn;btn.textContent=''+SJ[lang].stp;btn.setAttribute('aria-pressed','true');const done=()=>{if(SPB===btn)stopSpeak()};
try{const r=await fetch('/api/tts',{method:'POST',headers:{Authorization:'Bearer '+tk,'Content-Type':'application/json'},body:JSON.stringify({text:text.slice(0,500),language:l})});if(!r.ok)throw new Error('tts');const b=await r.blob();if(SPB!==btn)return;AURL=URL.createObjectURL(b);AUD=new Audio(AURL);AUD.onended=done;AUD.onerror=done;await AUD.play();return}catch(e){}
try{const ss=window.speechSynthesis,code={mr:'mr',hi:'hi',en:'en'}[l];const v=ss&&ss.getVoices().find(v=>v.lang.toLowerCase().startsWith(code));if(v&&SPB===btn){const u=new SpeechSynthesisUtterance(text);u.voice=v;u.lang=v.lang;u.onend=done;u.onerror=done;ss.speak(u);return}}catch(e){}
done();note(SJ[lang].nov)}
// small Listen / Translate row under an AI reply (needs login: the endpoints are per-user rate limited)
function tools(div,text){if(!div||!text||!live||!tk||text.length<3)return div;const s=SJ[lang];const row=document.createElement('div');row.className='row';row.style.cssText='margin:6px 0 0;justify-content:flex-start;gap:6px;flex-wrap:wrap';
row.innerHTML=`<button class="sm sp" aria-pressed="false">${s.spk}</button><select class="sm tg" aria-label="${s.tr}"><option value="">${s.tr}</option>${['mr','hi','en'].filter(c=>c!==lang).map(c=>`<option value="${c}">${s.lt[c]}</option>`).join('')}</select><span class="tn" role="status" aria-live="polite" style="font-size:13px;color:var(--mute)"></span>`;
const out=document.createElement('div');out.style.cssText='display:none;margin-top:6px;padding-top:6px;border-top:1px solid var(--line)';div.appendChild(row);div.appendChild(out);const note=m=>row.querySelector('.tn').textContent=m;
row.querySelector('.sp').onclick=e=>speak(text,lang,e.currentTarget,note);
row.querySelector('.tg').onchange=async e=>{const tg=e.target.value;if(!tg)return;note('…');try{const r=await api('/translate',{method:'POST',json:{text,source:lang,target:tg}});note('');const tr=r.translated||'';
out.style.display='block';out.innerHTML=`<div lang="${tg}">${esc(tr)}</div><small style="color:var(--mute);display:block;margin-top:4px">${s.mt}${r.verified===false?' '+s.unv:''}</small><div class="row" style="margin:6px 0 0;justify-content:flex-start;gap:6px"><button class="sm so">${s.spk}</button><button class="sm hd">${s.orig}</button></div>`;
out.querySelector('.so').onclick=ev=>speak(tr,tg,ev.currentTarget,note);out.querySelector('.hd').onclick=()=>{out.style.display='none';e.target.value=''}}catch(er){note(er.s===429?AT[lang].lim:s.trf);e.target.value=''}};return div}
$('msgs').setAttribute('aria-live','polite');
