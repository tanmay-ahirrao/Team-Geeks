/* Account row in Settings, and log out. Signing in lives on the welcome screen (welcome.js). */
function acct(){const a=AT[lang];$('acL').textContent=a.acc;$('acB').textContent=tk?a.out:a.t;$('acB').parentNode.style.display=backend?'':'none'}
/* Forget everything the last person was doing: chat, quick form, photos. Used by log out and when someone else logs in. */
function wipeApp(){if(typeof casesReset==='function')casesReset();C={...EMPTY};hist=[];MSG=[];CONF=false;draft={tx:'',lc:''};$('msgs').innerHTML='';$('inp').value='';live=false;L=[];N=[];step=0;photos=[];qphoto=null;
['qd','qp','ql','qe'].forEach(i=>$(i).value='');$('qr').checked=false;$('qc').checked=false;$('qres').innerHTML='';
document.querySelectorAll('.fbn').forEach(e=>e.remove());$('fsB').textContent='';$('frB').textContent=''}
$('acB').onclick=()=>{if(!tk){showWelcome({focus:true});return}signOut(false)};   /* signOut() is in settings.js: tells the server, then endSession() */
