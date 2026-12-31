/* Install as app row. */
let dip=null;const isStandalone=()=>matchMedia('(display-mode: standalone)').matches||navigator.standalone===true;
addEventListener('beforeinstallprompt',e=>{e.preventDefault();dip=e;instR()});addEventListener('appinstalled',()=>{dip=null;instR()});
function instR(){const r=$('instRow');if(!r)return;const x=XT[lang],ios=/iPad|iPhone|iPod/.test(navigator.userAgent)&&!window.MSStream;r.hidden=!(dip&&!isStandalone());$('instL').textContent=x.inst;$('instB').textContent=x.instBtn;$('instH').hidden=!(ios&&!isStandalone());$('instH').textContent=x.instIos}
$('instB').onclick=async()=>{if(!dip)return;dip['prompt']();try{await dip.userChoice}catch(e){}dip=null;instR()};
