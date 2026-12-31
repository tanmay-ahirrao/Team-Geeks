// Records the computed style of every element of the citizen page in many states, so a refactor can be diffed against it.
//   node scripts/track1_style_dump.mjs http://127.0.0.1:8765 out.json      (then: python scripts/track1_style_diff.py a.json b.json)
// Covers: phone and computer width, light / dark / high contrast + large text, all four tabs, every dialog, three languages.
import fs from 'node:fs';
import puppeteer from 'puppeteer-core';

const [base = 'http://127.0.0.1:8765', outFile = 'styles.json'] = process.argv.slice(2);
const exe = process.env.CHROME_PATH || '/tmp/chromium';
const args = process.env.CHROME_ARGS ? process.env.CHROME_ARGS.split(' ') : ['--no-sandbox', '--disable-gpu'];
const PROPS = ['display','position','top','right','bottom','left','width','height','min-width','min-height','max-width','max-height','margin-top','margin-right','margin-bottom','margin-left',
  'padding-top','padding-right','padding-bottom','padding-left','box-sizing','overflow-x','overflow-y','z-index','flex-grow','flex-shrink','flex-basis','flex-direction','flex-wrap','align-items','align-self','justify-content',
  'grid-template-columns','gap','color','background-color','background-image','opacity','visibility','border-top-width','border-top-style','border-top-color','border-right-width','border-bottom-width','border-left-width',
  'border-top-left-radius','border-top-right-radius','border-bottom-left-radius','border-bottom-right-radius','box-shadow','outline-width','outline-style','outline-color','font-family','font-size','font-weight','font-style','line-height',
  'letter-spacing','text-align','text-decoration-line','text-transform','white-space','overflow-wrap','transform','transform-origin','transition-property','animation-name','animation-iteration-count','cursor','pointer-events','zoom','object-fit','user-select','clip','clip-path'];

const user = 'sty_' + Math.random().toString(36).slice(2, 8);
const reg = await (await fetch(base + '/api/auth/register', { method: 'POST', headers: { 'Content-Type': 'application/json' }, body: JSON.stringify({ username: user, password: 'Snapshot#2026x', full_name: 'Style Dump' }) })).json();
const browser = await puppeteer.launch({ executablePath: exe, args, headless: 'shell' });
const result = {};

const dump = (props) => {
  const o = {};
  [...document.querySelectorAll('html, body, body *')].forEach((e, i) => {
    if (e.tagName === 'SCRIPT') return;
    const cs = getComputedStyle(e), id = e.id ? '#' + e.id : '', cl = typeof e.className === 'string' && e.className ? '.' + e.className.trim().replace(/\s+/g, '.') : '';
    o[i + ':' + e.tagName + id + cl] = props.map(p => cs.getPropertyValue(p)).join('|');
  });
  return o;
};

async function run(label, { w, h, dark, lang, a11y }) {
  const page = await browser.newPage();
  await page.setViewport({ width: w, height: h });
  await page.emulateMediaFeatures([{ name: 'prefers-reduced-motion', value: 'reduce' }, { name: 'prefers-color-scheme', value: dark ? 'dark' : 'light' }]);
  await page.evaluateOnNewDocument((lang, tok, a11y) => { localStorage.setItem('ss_lang', lang); localStorage.setItem('ss_tok', tok); if (a11y) localStorage.setItem('ss_a11y', JSON.stringify({ big: true, hc: true })); }, lang, reg.access_token, a11y);
  await page.goto(base + '/', { waitUntil: 'networkidle0' });
  await new Promise(r => setTimeout(r, 600));
  const states = {
    'tab0': () => go(0), 'tab1': () => go(1), 'tab2': () => go(2), 'tab3': () => go(3),
    'dlg-chat': () => { go(0); openChat(); }, 'dlg-qf': () => { $('chat').classList.remove('on'); openQF(); },
    'dlg-np': () => { $('qf').classList.remove('on'); $('bell').click(); }, 'dlg-auth': () => { $('np').classList.remove('on'); showAuth(); },
  };
  for (const [name, fn] of Object.entries(states)) {
    await page.evaluate(fn); await new Promise(r => setTimeout(r, 450));
    result[`${label}/${name}`] = await page.evaluate(dump, PROPS);
  }
  await page.close();
}
await run('phone-light-en', { w: 390, h: 844, dark: false, lang: 'en' });
await run('phone-dark-en', { w: 390, h: 844, dark: true, lang: 'en' });
await run('phone-light-mr', { w: 390, h: 844, dark: false, lang: 'mr' });
await run('phone-light-hi', { w: 390, h: 844, dark: false, lang: 'hi' });
await run('phone-hc-big-en', { w: 390, h: 844, dark: false, lang: 'en', a11y: true });
await run('desktop-light-en', { w: 1280, h: 800, dark: false, lang: 'en' });
await run('tablet-dark-en', { w: 768, h: 1024, dark: true, lang: 'en' });
fs.writeFileSync(outFile, JSON.stringify(result));
console.log('states', Object.keys(result).length, 'elements in first', Object.keys(Object.values(result)[0]).length);
await browser.close();
