/* Chat: turn handling, photo shrinking and upload, location helpers, server voice. */
function turn(r,v){if(r.action_required==='AI_UNAVAILABLE'){aiOut(v);return}hist.push({role:'user',content:v},{role:'assistant',content:r.assistant_reply||''});tools(bub('bot',esc(r.assistant_reply||'')),r.assistant_reply||'');if(r.ai_mode==='fallback'&&!simp){simp=true;bub('bot',XT[lang].simple)}if(r.draft){draft=r.draft;chatSave()}if(r.action_required==='CONFIRMATION')confirmCard()}
function shrink(f){return new Promise((ok,no)=>{const im=new Image(),u=URL.createObjectURL(f);im.onload=()=>{const s=Math.min(1,1280/Math.max(im.width,im.height)),c=document.createElement('canvas');c.width=Math.round(im.width*s);c.height=Math.round(im.height*s);c.getContext('2d').drawImage(im,0,0,c.width,c.height);URL.revokeObjectURL(u);c.toBlob(b=>b?ok(b):no(),'image/jpeg',.8)};im.onerror=no;im.src=u})}
$('cam').onclick=()=>{if(photos.length>=3){bub('bot',XT[lang].pmax);return}$('fi').click()};
$('fi').onchange=async()=>{const f=$('fi').files[0];$('fi').value='';if(!f)return;if(photos.length>=3){bub('bot',XT[lang].pmax);return}try{const b=await shrink(f);photos.push(b);bub('me','<img alt="'+esc(FL[lang].photoAlt.replace('{n}',photos.length))+'" src="'+URL.createObjectURL(b)+'">')}catch(e){bub('bot',XT[lang].pfail)}};
const phTip=s=>{s=String(s||'');const x=XT[lang];return /blur/i.test(s)?x.blur:/dark/i.test(s)?x.dark:/bright|glare/i.test(s)?x.glare:''};
async function upPh(ref){const ps=photos;photos=[];if(!ps.length||!live||!tk||!ref)return;
/* A photo that cannot be sent now is queued under this account; the citizen is told either way. */
const later=async rest=>{const ok=await FILE.keep({description:draft.description||draft.tx||ref},ref+':photos',null,rest,ref);const m=ok?FILE.F('stPhoto',{ref}):XT[lang].pfail;bub('bot',esc(m));toast(m,ok?undefined:'err')};
for(let i=0;i<ps.length;i++){const fd=new FormData();fd.append('file',ps[i],'photo.jpg');try{const r=await fetch('/api/grievances/'+encodeURIComponent(ref)+'/photo',{method:'POST',headers:{Authorization:'Bearer '+tk},body:fd});const d=await r.json().catch(()=>null);
if(r.status===429||r.status>=500){await later(ps.slice(i));return}
if(!r.ok){const m=phTip(d&&d.detail)||XT[lang].pfail;bub('bot',m);toast(m,'err');continue}const tp=d.analysis&&!d.analysis.ok?phTip((d.analysis.reasons||[]).join(' ')):'';if(tp)bub('bot',tp)}catch(e){await later(ps.slice(i));return}}}
const gclr=()=>{gps=null;gacc=null;gtal='';gloc='';locReset()},locObj=()=>{const a=gps.split(',');return{lat:+a[0],lon:+a[1],taluka:gtal||null,locality:gloc||null}},gpsFd=fd=>{Object.entries(locFields()).forEach(([k,v])=>fd.append(k,v))};
function pin(say){openLocation(say)}
$('gps').onclick=()=>pin(m=>bub('bot',esc(m)));
const vdn=()=>{bstt=!!(window.SpeechRecognition||window.webkitSpeechRecognition);return bstt?XT[lang].vdown2:XT[lang].vdown};
async function voiceSend(blob){const x=XT[lang],w=bub('bot','…'),t=(blob.type||'').toLowerCase(),ext=t.includes('mp4')?'m4a':t.includes('ogg')?'ogg':t.includes('wav')?'wav':'webm',fd=new FormData();fd.append('file',blob,'voice.'+ext);fd.append('conversation_history',JSON.stringify(hist.slice(-30)));fd.append('language',lang);
try{const r=await fetch('/api/intake/voice',{method:'POST',headers:{Authorization:'Bearer '+tk},body:fd});const d=await r.json().catch(()=>null);w.remove();
if(!r.ok){if(r.status===401){sessionEnded();return}const code=String((d&&(d.code||d.detail))||'');bub('bot',code==='audio_too_long'||r.status===413||/longer/.test(code)?x.long:r.status===429?AT[lang].lim:code==='mic_blocked'?mblk(false):code==='audio_too_short'||code==='unsupported_audio'||r.status===415||r.status===422?x.vfail:vdn());return}
$('chips').style.display='none';const tx=(d.transcription&&d.transcription.transcript)||'';if(d.action_required==='TRANSCRIPT_CONFIRMATION'){const c=bub('bot cf',`${x.vconf}<textarea rows="3">${esc(tx)}</textarea><button class="btn b1" style="margin:0">${x.vuse}</button>`),ta=c.querySelector('textarea'),bt=c.querySelector('button');bt.onclick=()=>{bt.disabled=true;$('inp').value=ta.value;send()};FILE.micState('done');return}
if(tx)bub('me',esc(tx));turn(d,tx)}
catch(e){w.remove();FILE.micState('fail');bub('bot',vdn())}}
