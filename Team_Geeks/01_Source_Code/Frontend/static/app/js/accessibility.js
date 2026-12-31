/* Area notices card and the large text / high contrast toggles. */
/* ---- v14: area notices + accessibility toggles ---- */
var A11Y={big:false,hc:false},NTC=[],ntLoaded=false;
try{A11Y=Object.assign(A11Y,JSON.parse(LS.g('ss_a11y')||'{}'))}catch(e){}
function applyA11y(){const h=document.documentElement;h.classList.toggle('a-big',!!A11Y.big);h.classList.toggle('a-hc',!!A11Y.hc);LS.s('ss_a11y',JSON.stringify(A11Y))}
applyA11y();
function extras(){if(!XN||!A11Y)return;const x=XN[lang]||XN.en,g=id=>document.getElementById(id);
 if(g('a11yBigL')){g('a11yBigL').textContent=x.big;g('a11yHcL').textContent=x.hc;
  [['a11yBig','big'],['a11yHc','hc']].forEach(([id,k])=>{const b=g(id);b.textContent=A11Y[k]?x.on:x.off;b.setAttribute('aria-checked',String(!!A11Y[k]));b.setAttribute('aria-label',(k==='big'?x.big:x.hc)+': '+(A11Y[k]?x.on:x.off))})}
 drawNotices();
 if(!ntLoaded){ntLoaded=true;fetch('/api/announcements').then(r=>r.ok?r.json():[]).then(d=>{NTC=Array.isArray(d)?d:[];drawNotices()}).catch(()=>{})}}
function drawNotices(){const c=document.getElementById('ntCard');if(!c||!XN)return;const x=XN[lang]||XN.en;
 if(!NTC.length){c.hidden=true;return}c.hidden=false;c.textContent='';
 const h=document.createElement('h2');h.textContent=x.nt;c.appendChild(h);
 NTC.slice(0,5).forEach(n=>{const pick=o=>o[lang]||o.en||o.mr||o.hi||'';const d=document.createElement('div');d.className='ntI';
  const t=document.createElement('b');t.textContent=pick(n.title);const p=document.createElement('div');p.textContent=pick(n.body);
  const a=document.createElement('small');a.textContent=[n.taluka||x.all,n.locality].filter(Boolean).join(' · ');
  d.appendChild(t);d.appendChild(p);d.appendChild(a);c.appendChild(d)})}
document.addEventListener('click',e=>{const b=e.target.closest&&e.target.closest('#a11yBig,#a11yHc');if(!b)return;
 const k=b.id==='a11yBig'?'big':'hc';A11Y[k]=!A11Y[k];applyA11y();extras()});
extras();
