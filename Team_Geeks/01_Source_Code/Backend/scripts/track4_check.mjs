// Track 4 check for the citizen home and navigation. Usage:
//   node scripts/track4_check.mjs http://127.0.0.1:8765
// Start the app with RATE_LIMIT_PER_MIN=100000 (the check opens a few hundred pages from one address; the default is 120 a minute).
// Needs puppeteer-core and a Chromium binary (CHROME_PATH, default /tmp/chromium; see docs/TRACK1_DESIGN_SYSTEM.md).
// Starts nothing itself: the app must already be running. Exit code 1 if any check fails.
import puppeteer from 'puppeteer-core';

const base = process.argv[2] || 'http://127.0.0.1:8765';
const exe = process.env.CHROME_PATH || '/tmp/chromium';
const args = process.env.CHROME_ARGS ? process.env.CHROME_ARGS.split(' ') : ['--no-sandbox', '--disable-gpu'];
const fails = []; let checks = 0;
const ok = (c, m) => { checks++; if (!c) { fails.push(m); console.log('FAIL', m); } };

const post = async (p, body, tok) => (await fetch(base + p, { method: 'POST', headers: { 'Content-Type': 'application/json', ...(tok ? { Authorization: 'Bearer ' + tok } : {}) }, body: JSON.stringify(body) })).json();
const user = 't4_' + Math.random().toString(36).slice(2, 8);
const token = (await post('/api/auth/register', { username: user, password: 'Track4#2026xy', full_name: 'Track Four' })).access_token;
for (const t of ['Water supply stopped in our lane for three days', 'Street light is not working near the school', 'Garbage is not collected near the market', 'Pothole on the road near the bus stand']) {
  const f = new FormData(); f.append('description', t); f.append('taluka', 'Nanded'); f.append('locality', 'Vazirabad'); f.append('consent', 'true'); f.append('language', 'en');
  await fetch(base + '/api/grievances/submit', { method: 'POST', headers: { Authorization: 'Bearer ' + token }, body: f });
}
const stats = await (await fetch(base + '/api/public/stats')).json();

const browser = await puppeteer.launch({ executablePath: exe, args, headless: 'shell' });
async function open(w, h, lang, dark, signed, hook) {
  const page = await browser.newPage();
  await page.setViewport({ width: w, height: h });
  await page.emulateMediaFeatures([{ name: 'prefers-reduced-motion', value: 'reduce' }, { name: 'prefers-color-scheme', value: dark ? 'dark' : 'light' }]);
  await page.evaluateOnNewDocument((l, t, s) => { localStorage.setItem('ss_lang', l); s ? localStorage.setItem('ss_tok', t) : localStorage.removeItem('ss_tok'); }, lang, token, signed);
  await page.setBypassServiceWorker(true);
  await page.setRequestInterception(true);
  page.errs = [];
  page.on('request', r => { if (/fonts\.(googleapis|gstatic)\.com/.test(r.url())) return r.abort(); if (hook && hook(r)) return; r.continue(); });
  page.on('pageerror', e => page.errs.push(String(e)));
  await page.goto(base + '/', { waitUntil: 'networkidle0' });
  await new Promise(r => setTimeout(r, 400));
  return page;
}
const vis = (page, sel) => page.$eval(sel, e => { const r = e.getBoundingClientRect(), s = getComputedStyle(e); return r.width > 0 && r.height > 0 && s.visibility !== 'hidden' && s.display !== 'none'; }).catch(() => false);
const box = (page, sel) => page.$eval(sel, e => { const r = e.getBoundingClientRect(); return { l: r.left, t: r.top, r: r.right, b: r.bottom }; });
const sleep = ms => new Promise(r => setTimeout(r, ms));

// 1. Layout at four widths, three languages, both themes, signed in and out
for (const [w, h] of [[390, 844], [768, 1000], [900, 800], [1280, 800]]) {
  const desk = w >= 900;
  for (const lang of ['mr', 'hi', 'en']) for (const dark of [false, true]) for (const signed of [true, false]) {
    const tag = `${w}px ${lang} ${dark ? 'dark' : 'light'} ${signed ? 'in' : 'out'}`;
    const p = await open(w, h, lang, dark, signed);
    ok(await p.evaluate(() => document.documentElement.scrollWidth <= innerWidth), `${tag}: sideways scroll`);
    ok(p.errs.length === 0, `${tag}: script errors ${p.errs.join('|')}`);
    // since v27.5 a signed-out visitor gets the welcome screen (Track 2), not the signed-out Home this script was first written for
    if (!signed) { ok(await p.evaluate(() => document.body.classList.contains('wel') && !document.getElementById('wl').hidden), `${tag}: signed-out visitor should see the welcome screen`); await p.close(); continue; }
    const n = await box(p, '#nav');
    if (desk) {
      ok(n.t === 0 && n.b <= 64.5, `${tag}: nav is not a top bar`);
      ok(await vis(p, '#pill3'), `${tag}: header language switch hidden`);
      const items = await p.$$eval('#nav button', bs => bs.map(b => { const r = b.getBoundingClientRect(); return { l: r.left, r: r.right, clipped: b.scrollWidth > b.clientWidth + 1 }; }));
      const pill = await box(p, '#pill3'), logo = await box(p, '#lg');
      ok(items.length === 4 && items.every(i => !i.clipped), `${tag}: nav label clipped`);
      ok(items[0].l >= logo.r - 1 && items[3].r <= pill.l + 1, `${tag}: nav touches logo or language switch (${items[0].l}/${logo.r} ${items[3].r}/${pill.l})`);
      ok(!(await vis(p, '#pill')) && !(await vis(p, '#lgph')), `${tag}: phone-only hero parts still shown`);
      const hb = await box(p, '#hero'), sh = await box(p, '.sheet');
      ok(hb.r - hb.l <= 1200.5 && sh.r - sh.l <= 1200.5, `${tag}: content wider than 1200px`);
    } else {
      ok(Math.abs(n.b - h) < 1, `${tag}: bottom bar not at the bottom`);
      ok(!(await vis(p, '#pill3')), `${tag}: header language switch shown on a narrow screen`);
      const m = await box(p, 'main'), cw = m.r - m.l;
      ok(cw <= (w >= 600 ? 720.5 : 480.5), `${tag}: column wider than allowed`);
    }
    ok(await vis(p, '#fileCard') && await vis(p, '#recCard'), `${tag}: file or recent card missing`);
    ok((await vis(p, '#stCard')) === signed, `${tag}: status card should be ${signed ? 'shown' : 'hidden'}`);
    const rows = await p.$$eval('.rcI', r => r.length);
    ok(signed ? rows === 3 : rows === 0, `${tag}: recent rows ${rows}`);
    ok(signed || await vis(p, '#rcLogin'), `${tag}: no log in button when signed out`);
    if (signed) {
      const fig = await p.$eval('#pubH', e => e.innerText);
      ok(fig.replace(/[^0-9]/g, '').includes(String(stats.historical_total).replace(/[^0-9]/g, '')) || lang !== 'en', `${tag}: public figures do not match the server`);
    }
    await p.close();
  }
}

// 2. Every link and button on Home goes somewhere (desktop and phone)
for (const [w, h] of [[1280, 800], [390, 844]]) {
  const p = await open(w, h, 'en', false, true);
  for (let i = 0; i < 4; i++) {
    await p.evaluate(i => document.querySelectorAll('#nav button')[i].click(), i);
    ok(await p.evaluate(i => document.querySelectorAll('.view')[i].classList.contains('on') && document.querySelectorAll('.view.on').length === 1, i), `${w}px: nav item ${i} did not open its screen`);
    ok(await p.evaluate(i => document.querySelectorAll('#nav button')[i].getAttribute('aria-current') === 'page', i), `${w}px: nav item ${i} not marked current`);
  }
  await p.evaluate(() => go(0)); await sleep(150);
  await p.evaluate(() => $('bTrk').click()); ok(await p.evaluate(() => tab === 1), `${w}px: Track my complaint`);
  await p.evaluate(() => go(0));
  for (const [id, dlg] of [['bReg', '#chat'], ['bReg2', '#chat'], ['bQF', '#qf']]) {
    await p.evaluate(id => $(id).click(), id); await sleep(200);
    ok(await p.$eval(dlg, e => e.classList.contains('on')), `${w}px: ${id} did not open ${dlg}`);
    await p.evaluate(d => document.querySelector(d).classList.remove('on'), dlg);
  }
  const first = await p.$eval('.rcI', e => e.dataset.r);
  await p.evaluate(() => document.querySelector('.rcI').click()); await sleep(600);
  ok(await p.evaluate(() => tab === 1), `${w}px: recent row did not open My complaints`);
  ok(await p.evaluate(r => C.ref === r, first), `${w}px: recent row did not select ${first}`);
  await p.evaluate(() => go(0)); await sleep(150);
  await p.evaluate(() => $('rcAll').click()); ok(await p.evaluate(() => tab === 1), `${w}px: View all complaints`);
  await p.close();
  // skip link: first Tab stop on a fresh page, jumps to main
  const q = await open(w, h, 'en', false, true); await q.bringToFront(); await q.keyboard.press('Tab');
  ok(await q.evaluate(() => document.activeElement.id === 'skip' && document.activeElement.getBoundingClientRect().top >= 0), `${w}px: skip link is not the first Tab stop`);
  await q.keyboard.press('Enter'); ok(await q.evaluate(() => document.activeElement.id === 'main'), `${w}px: skip link did not move focus to main`);
  await q.close();
}
{ const p = await open(1280, 800, 'en', false, false);
  ok(await p.evaluate(() => document.body.classList.contains('wel')), 'signed out at 1280px: welcome screen (the old Log in button and #auth dialog no longer exist)'); await p.close(); }

// 3. States of the recent list: loading, error + retry, offline
{ let mode = 'slow';
  const p = await open(1280, 800, 'en', false, true, r => {
    if (!/\/api\/my\/grievances/.test(r.url())) return false;
    if (mode === 'slow') { setTimeout(() => r.continue(), 1500); return true; }
    if (mode === 'fail') { r.respond({ status: 500, contentType: 'application/json', body: '{"detail":"x"}' }); return true; }
    return false; });
  // the page loaded with 'slow' interception: loading state was visible while waiting, then the list arrives
  mode = 'fail'; await p.evaluate(() => { L = []; C = { ...EMPTY }; live = false; sync().then(render); }); await sleep(500);
  ok(await vis(p, '#rcRetry'), 'error state: no Try again button');
  ok((await p.$eval('#recCard', e => e.innerText)).includes('could not be loaded'), 'error state: no message');
  mode = 'ok'; await p.evaluate(() => $('rcRetry').click()); await sleep(1200);
  ok((await p.$$eval('.rcI', r => r.length)) === 3, 'retry did not load the list');
  await p.setOfflineMode(true); await p.evaluate(() => dispatchEvent(new Event('offline'))); await sleep(200);
  ok((await p.$eval('#recCard', e => e.innerText)).includes('offline'), 'offline: no notice');
  ok((await p.$$eval('.rcI', r => r.length)) === 3, 'offline: last list should stay visible');
  await p.close(); }
{ let hold = true;
  const p = await browser.newPage(); await p.setViewport({ width: 1280, height: 800 }); await p.setBypassServiceWorker(true); await p.setRequestInterception(true);
  p.on('request', r => { if (/fonts\./.test(r.url())) return r.abort(); if (/\/api\/my\/grievances/.test(r.url()) && hold) { setTimeout(() => r.continue(), 1200); return; } r.continue(); });
  await p.evaluateOnNewDocument(t => localStorage.setItem('ss_tok', t), token); await p.goto(base + '/', { waitUntil: 'domcontentloaded' }); await sleep(600);
  ok(await p.$eval('#recCard', e => e.getAttribute('aria-busy') === 'true' && !!e.querySelector('.sk')), 'loading: no skeleton while the list loads');
  await p.close(); }

await browser.close();
console.log(`${checks} checks, ${fails.length} failed`);
process.exit(fails.length ? 1 : 0);
