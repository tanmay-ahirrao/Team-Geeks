// Track 1 screen recorder for the citizen app. Usage:
//   node scripts/track1_snapshots.mjs http://127.0.0.1:8765 docs/track1/before
// Needs puppeteer-core and a Chromium binary (see docs/TRACK1_DESIGN_SYSTEM.md). Reduced motion is forced so two runs of
// the same code give identical pixels. Also writes console errors and failed requests to report.json.
import fs from 'node:fs';
import puppeteer from 'puppeteer-core';

const [base = 'http://127.0.0.1:8765', out = 'docs/track1/shots'] = process.argv.slice(2);
const exe = process.env.CHROME_PATH || '/tmp/chromium';
const args = process.env.CHROME_ARGS ? process.env.CHROME_ARGS.split(' ') : ['--no-sandbox', '--disable-gpu', '--font-render-hinting=none'];
fs.mkdirSync(out, { recursive: true });

const j = async (path, body) => (await fetch(base + path, { method: 'POST', headers: { 'Content-Type': 'application/json' }, body: JSON.stringify(body) })).json();
const user = 'snap_' + Math.random().toString(36).slice(2, 8);
const reg = await j('/api/auth/register', { username: user, password: 'Snapshot#2026x', full_name: 'Snapshot Citizen' });
const token = reg.access_token;

let browser;   // a fresh browser per screen: paint state carried over from earlier pages made wide screens differ by sub-pixel anti-aliasing
const report = { errors: [], failed: [], shots: [] };

async function session({ w, h, dark, lang, signed }) {
  if (browser) await browser.close();
  browser = await puppeteer.launch({ executablePath: exe, args, headless: 'shell' });
  const page = await browser.newPage();
  await page.setViewport({ width: w, height: h, deviceScaleFactor: 1 });
  await page.emulateMediaFeatures([
    { name: 'prefers-reduced-motion', value: 'reduce' },
    { name: 'prefers-color-scheme', value: dark ? 'dark' : 'light' },
  ]);
  await page.evaluateOnNewDocument((lang, token, signed) => {
    localStorage.setItem('ss_lang', lang);
    if (signed) localStorage.setItem('ss_tok', token); else localStorage.removeItem('ss_tok');
  }, lang, token, signed);
  await page.setBypassServiceWorker(true);   // the worker would fetch Google Fonts itself, outside our interception
  await page.setRequestInterception(true);   // Google Fonts is blocked so every run uses the same fallback font (the result then depends only on our code)
  page.on('request', r => (/fonts\.(googleapis|gstatic)\.com/.test(r.url()) ? r.abort() : r.continue()));
  page.on('pageerror', e => report.errors.push(String(e)));
  page.on('console', m => { if (m.type() === 'error') report.errors.push(m.text()); });
  page.on('requestfailed', r => { if (!/fonts\.googleapis|fonts\.gstatic/.test(r.url())) report.failed.push(r.url()); });
  page.on('response', r => { if (r.status() >= 400 && !/\/api\//.test(r.url())) report.failed.push(r.status() + ' ' + r.url()); });
  await page.goto(base + '/', { waitUntil: 'networkidle0' });
  await new Promise(r => setTimeout(r, 2500));
  return page;
}
const shot = async (page, name) => { await page.screenshot({ path: `${out}/${name}.png` }); report.shots.push(name); };
const tabs = async (page, pre) => {
  for (const [i, n] of [[0, 'home'], [1, 'complaints'], [2, 'reports'], [3, 'settings']]) {
    await page.evaluate(i => go(i), i); await new Promise(r => setTimeout(r, 500)); await shot(page, `${pre}-${n}`);
  }
};

// phone, signed out: welcome in each language, dark, login dialog
for (const lang of ['mr', 'hi', 'en']) { const p = await session({ w: 390, h: 844, lang, signed: false }); await shot(p, `phone-out-${lang}`); await p.close(); }
{ const p = await session({ w: 390, h: 844, lang: 'en', dark: true, signed: false }); await shot(p, 'phone-out-en-dark');
  await p.close(); }
{ const p = await session({ w: 390, h: 844, lang: 'en', signed: false });
  await p.evaluate(() => showAuth()); await new Promise(r => setTimeout(r, 600)); await shot(p, 'phone-out-en-login'); await p.close(); }

// phone, signed in: four tabs in each language, dark, dialogs, accessibility toggles
for (const lang of ['mr', 'hi', 'en']) { const p = await session({ w: 390, h: 844, lang, signed: true }); await tabs(p, `phone-in-${lang}`); await p.close(); }
{ const p = await session({ w: 390, h: 844, lang: 'en', dark: true, signed: true }); await tabs(p, 'phone-in-en-dark'); await p.close(); }
{ const p = await session({ w: 390, h: 844, lang: 'en', signed: true });
  await p.evaluate(() => openQF()); await new Promise(r => setTimeout(r, 600)); await shot(p, 'phone-in-en-quickform');
  await p.evaluate(() => $('qf').classList.remove('on')); await p.evaluate(() => openChat()); await new Promise(r => setTimeout(r, 600)); await shot(p, 'phone-in-en-chat');
  await p.evaluate(() => $('chat').classList.remove('on')); await p.evaluate(() => $('bell').click()); await new Promise(r => setTimeout(r, 600)); await shot(p, 'phone-in-en-notices');
  await p.evaluate(() => $('np').classList.remove('on')); await p.evaluate(() => go(3)); await p.click('#a11yHc'); await p.click('#a11yBig'); await new Promise(r => setTimeout(r, 500)); await shot(p, 'phone-in-en-settings-hc-big');
  await p.close(); }

// computer width (the page is still a 480px column today; this records that)
{ const p = await session({ w: 1280, h: 800, lang: 'en', signed: false }); await shot(p, 'desktop-out-en'); await p.close(); }
{ const p = await session({ w: 1280, h: 800, lang: 'en', signed: true }); await tabs(p, 'desktop-in-en'); await p.close(); }
// tablet
{ const p = await session({ w: 768, h: 1024, lang: 'en', signed: true }); await shot(p, 'tablet-in-en-home'); await p.close(); }

fs.writeFileSync(`${out}/report.json`, JSON.stringify(report, null, 1));
console.log(`shots: ${report.shots.length}, console errors: ${report.errors.length}, failed requests: ${report.failed.length}`);
await browser.close();
