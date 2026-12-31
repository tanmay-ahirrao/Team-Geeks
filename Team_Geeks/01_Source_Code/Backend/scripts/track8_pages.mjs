// Track 8 browser check: information pages, error pages, offline page. Usage:
//   node scripts/track8_pages.mjs http://127.0.0.1:8766 [part]      part = layout | a11y | behaviour | print | nojs | offline | axe | shots | all
// Start the app first:  RATE_LIMIT_PER_MIN=100000 DATABASE_URL=sqlite:////tmp/t8.db DEMO_MODE=true ENV=dev uvicorn app.main:app --port 8766
// Recipe: npm i puppeteer-core @sparticuz/chromium axe-core   (CHROME_PATH defaults to /tmp/chromium, AXE_PATH to node_modules/axe-core/axe.min.js)
// The "offline" part needs SERVER_PID=<pid of uvicorn>: it stops the server to get a real offline condition.
// Screenshots go to docs/track8/screens/. Exit code 1 if any check fails.
import puppeteer from 'puppeteer-core';
import fs from 'node:fs';
import path from 'node:path';

const base = process.argv[2] || 'http://127.0.0.1:8766';
const part = process.argv[3] || 'all';
const exe = process.env.CHROME_PATH || '/tmp/chromium';
const args = process.env.CHROME_ARGS ? process.env.CHROME_ARGS.split(' ') : ['--no-sandbox', '--disable-gpu'];
const axePath = process.env.AXE_PATH || 'node_modules/axe-core/axe.min.js';
const OUT = path.resolve('docs/track8/screens');
fs.mkdirSync(OUT, { recursive: true });
const fails = []; let checks = 0;
const ok = (c, m) => { checks++; if (!c) { fails.push(m); console.log('FAIL', m); } };
const sleep = ms => new Promise(r => setTimeout(r, ms));
const PAGES = ['about', 'how-it-works', 'help', 'contact', 'privacy', 'terms', 'accessibility'];
const LANGS = process.env.ONLY_LANG ? process.env.ONLY_LANG.split(',') : ['mr', 'hi', 'en'];   // ONLY_LANG=en splits the long matrices into several runs
const THEMES = ['light', 'osdark', 'mdark'];
const SIZES = [[360, 640], [390, 844], [768, 1024], [1280, 800]];
// a signed-in citizen for the Settings card (the app shows only the welcome screen to a signed-out visitor)
const post = async (u, body) => (await fetch(base + u, { method: 'POST', headers: { 'Content-Type': 'application/json' }, body: JSON.stringify(body) })).json();
const token = part === 'offline' ? '' : (await post('/api/auth/register', { username: 't8_' + Math.random().toString(36).slice(2, 8), password: 'Track8#2026xy', full_name: 'Track Eight' })).access_token;
const browser = await puppeteer.launch({ executablePath: exe, args, headless: 'shell' });

async function open(url, o = {}) {
  const { w = 390, h = 844, lang = 'mr', theme = 'light', big = false, hc = false, js = true, bypass = true, csp = false, store = true, signed = false } = o;
  const page = await browser.newPage();
  await page.setViewport({ width: w, height: h });
  await page.emulateMediaFeatures([{ name: 'prefers-color-scheme', value: theme === 'osdark' ? 'dark' : 'light' }, { name: 'prefers-reduced-motion', value: 'no-preference' }]);
  if (!js) await page.setJavaScriptEnabled(false);
  if (store && js) await page.evaluateOnNewDocument((l, t, b, c, tk) => {
    if (!sessionStorage.getItem('t8init')) {
      if (tk) localStorage.setItem('ss_tok', tk); else localStorage.removeItem('ss_tok');
      localStorage.setItem('ss_lang', l);
      if (t === 'mdark') localStorage.setItem('ss_theme', 'dark'); else localStorage.removeItem('ss_theme');
      localStorage.setItem('ss_a11y', JSON.stringify({ big: b, hc: c }));
      sessionStorage.setItem('t8init', '1');
    }
  }, lang, theme, big, hc, signed ? token : '');
  if (bypass) await page.setBypassServiceWorker(true);
  if (csp) await page.setBypassCSP(true);
  page.errs = [];
  page.on('pageerror', e => page.errs.push('pageerror ' + e));
  page.on('console', m => { if (m.type() === 'error' && !(o.expect && /status of (404|403|405|500)/.test(m.text()))) page.errs.push('console ' + m.text()); });   // Chrome logs the page's own deliberate 404
  page.on('requestfailed', r => page.errs.push('failed ' + r.url()));
  page.on('response', r => { if (r.status() >= 400 && !o.expect) page.errs.push(r.status() + ' ' + r.url()); });
  const resp = await page.goto(base + url, { waitUntil: o.idle ? 'networkidle0' : 'load' });
  if (js) await page.evaluate(() => document.fonts && document.fonts.ready);
  page.resp = resp;
  return page;
}
const noHScroll = p => p.evaluate(() => document.documentElement.scrollWidth <= window.innerWidth + 1 && document.body.scrollWidth <= window.innerWidth + 1);
const tag = (u, o) => `${u} ${o.lang || 'mr'}/${o.theme || 'light'}${o.big ? '/big' : ''}${o.hc ? '/hc' : ''} ${o.w || 390}x${o.h || 844}`;

// ---------------------------------------------------------------------------------------------------- layout: every page, language, theme, size
if (part === 'layout' || part === 'all') {
  for (const pg of [...PAGES.map(p => '/' + p), '/nope-xyz', '/about/x']) for (const lang of LANGS) for (const theme of THEMES) for (const [w, h] of SIZES) {
    const err = pg === '/nope-xyz' || pg === '/about/x';
    const o = { lang, theme, w, h, expect: err };
    const page = await open(pg, o);
    const info = await page.evaluate(() => ({ lang: document.documentElement.lang, h1: document.querySelectorAll('h1').length, title: document.title, bg: getComputedStyle(document.body).backgroundColor, fs: parseFloat(getComputedStyle(document.querySelector('main p')).fontSize), cls: document.documentElement.className }));
    ok(await noHScroll(page), 'no horizontal scroll ' + tag(pg, o));
    ok(page.errs.length === 0, 'no console/network errors ' + tag(pg, o) + ' ' + page.errs.join('|'));
    ok(info.lang === lang && info.h1 === 1 && info.fs >= 16, `lang/h1/font ${tag(pg, o)} ${JSON.stringify(info)}`);
    ok(page.resp.status() === (err ? 404 : 200), 'status ' + tag(pg, o));
    if (theme === 'light') ok(info.bg === 'rgb(246, 250, 252)', 'light background ' + tag(pg, o) + info.bg);
    else ok(info.bg === 'rgb(14, 24, 34)', 'dark background ' + tag(pg, o) + info.bg);
    await page.close();
  }
}
// ---------------------------------------------------------------------------------------------------- a11y: large text x high contrast x theme x language
if (part === 'a11y' || part === 'all') {
  for (const pg of PAGES.map(p => '/' + p)) for (const lang of LANGS) for (const theme of THEMES) for (const big of [false, true]) for (const hc of [false, true]) for (const [w, h] of [[360, 640], [1280, 800]]) {
    if (!big && !hc) continue;                  // plain case is in "layout"
    const o = { lang, theme, big, hc, w, h };
    const page = await open(pg, o);
    const info = await page.evaluate(() => ({ big: document.documentElement.classList.contains('a-big'), hc: document.documentElement.classList.contains('a-hc'), zoom: getComputedStyle(document.body).zoom }));
    ok(info.big === big && info.hc === hc, 'a11y classes ' + tag(pg, o));
    ok(await noHScroll(page), 'no horizontal scroll ' + tag(pg, o));
    ok(page.errs.length === 0, 'no errors ' + tag(pg, o));
    await page.close();
  }
}
// ---------------------------------------------------------------------------------------------------- behaviour
if (part === 'behaviour' || part === 'all') {
  // skip link + focus order + visible focus
  for (const pg of PAGES.map(p => '/' + p)) {
    const page = await open(pg, { lang: 'en' });
    await page.keyboard.press('Tab');
    const first = await page.evaluate(() => ({ c: document.activeElement.className, top: document.activeElement.getBoundingClientRect().top }));
    ok(first.c.includes('skip') && first.top >= 0, 'skip link is first tab stop and visible ' + pg + JSON.stringify(first));
    await page.keyboard.press('Enter');
    ok(await page.evaluate(() => document.activeElement.id === 'main'), 'skip link moves focus to main ' + pg);
    const exp = await page.evaluate(() => [...document.querySelectorAll('a[href],button:not([hidden]),summary,[tabindex="0"]')].filter(e => { const r = e.getBoundingClientRect(); return !e.closest('[hidden]') && getComputedStyle(e).visibility !== 'hidden' && (r.width > 0 || r.height > 0) && !e.classList.contains('skip'); }).length);
    ok(await page.evaluate(() => ![...document.querySelectorAll('[tabindex]')].some(e => +e.getAttribute('tabindex') > 0)), 'no positive tabindex ' + pg);
    await page.evaluate(() => { document.activeElement.blur(); window.scrollTo(0, 0); });
    await page.focus('body'); let bad = [], seen = 0;
    for (let i = 0; i < Math.min(exp + 2, 70); i++) {
      await page.keyboard.press('Tab');
      const f = await page.evaluate(() => { const e = document.activeElement, s = getComputedStyle(e); return { t: e.tagName, ow: parseFloat(s.outlineWidth), os: s.outlineStyle, h: e.getBoundingClientRect().height, w: e.getBoundingClientRect().width, id: e.id, txt: (e.textContent || '').slice(0, 20) }; });
      if (f.t !== 'BODY') { seen++; if (!(f.ow >= 2 && f.os !== 'none')) bad.push(f.t + ':' + f.txt); if (f.h < 43.5 && f.t !== 'DIV') bad.push('small:' + f.t + ':' + f.txt + ':' + Math.round(f.h)); }
    }
    ok(bad.length === 0, 'every focusable has a visible outline and is >=44px high ' + pg + ' ' + bad.slice(0, 5).join(','));
    ok(seen >= Math.min(exp, 60), `tab reaches the controls ${pg} (${seen}/${exp})`);
    await page.close();
  }
  // keyboard FAQ
  { const page = await open('/help', { lang: 'en' });
    await page.focus('summary'); await page.keyboard.press('Enter');
    ok(await page.evaluate(() => document.querySelector('details').open), 'FAQ opens with Enter');
    await page.keyboard.press('Space');
    ok(await page.evaluate(() => !document.querySelector('details').open), 'FAQ closes with Space');
    await page.keyboard.press('Tab'); await page.keyboard.press('Enter');
    ok(await page.evaluate(() => document.querySelectorAll('details')[1].open), 'next question opens with Tab+Enter');
    const w = await page.evaluate(() => document.querySelector('details').getBoundingClientRect().width); ok(w > 300, 'faq width');
    await page.close(); }
  // keyboard language switch, no reload, title/description/lang change
  { const page = await open('/privacy', { lang: 'mr' });
    await page.evaluate(() => { window.__mark = 1; });
    await page.focus('a.lg[data-l=en]'); await page.keyboard.press('Enter'); await sleep(200);
    const r = await page.evaluate(() => ({ mark: window.__mark, lang: document.documentElement.lang, title: document.title, desc: document.querySelector('meta[name=description]').content, h1: document.querySelector('h1').textContent, ls: localStorage.getItem('ss_lang'), cur: document.querySelector('a.lg[aria-current]').dataset.l, live: document.getElementById('live').textContent, banner: document.querySelector('.banner').textContent, url: location.search }));
    ok(r.mark === 1 && r.lang === 'en' && r.ls === 'en' && r.cur === 'en' && r.h1 === 'Privacy' && /Privacy/.test(r.title) && /collects/.test(r.desc), 'keyboard language switch without reload ' + JSON.stringify(r));
    ok(/Draft, not reviewed by a lawyer/.test(r.banner) && r.live.includes('English') && r.url === '', 'draft banner English, live region, URL cleaned');
    // persistence to another page and to the app
    await page.goto(base + '/terms', { waitUntil: 'networkidle0' });
    ok(await page.evaluate(() => document.documentElement.lang === 'en' && document.querySelector('h1').textContent === 'Terms of use'), 'language persists to next page');
    await page.goto(base + '/', { waitUntil: 'networkidle0' }); await sleep(300);
    ok(await page.evaluate(() => document.documentElement.lang === 'en'), 'language persists into the app');
    await page.close(); }
  // app -> pages: language chosen in the app, large text, high contrast, theme
  { const page = await open('/', { idle: true, lang: 'hi', theme: 'mdark', big: true, hc: true, store: false, bypass: true });
    await page.evaluate(() => { localStorage.setItem('ss_lang', 'hi'); localStorage.setItem('ss_theme', 'dark'); localStorage.setItem('ss_a11y', JSON.stringify({ big: true, hc: true })); });
    await page.goto(base + '/contact', { waitUntil: 'networkidle0' });
    const r = await page.evaluate(() => ({ lang: document.documentElement.lang, theme: document.documentElement.dataset.theme, cls: document.documentElement.className, h1: document.querySelector('h1').textContent }));
    ok(r.lang === 'hi' && r.theme === 'dark' && r.cls.includes('a-big') && r.cls.includes('a-hc'), 'settings chosen in the app apply on the pages ' + JSON.stringify(r));
    await page.close(); }
  // first paint: classes and language are set before the first paint
  { const page = await browser.newPage(); await page.setBypassServiceWorker(true);
    await page.evaluateOnNewDocument(() => { if (!sessionStorage.t8) { localStorage.setItem('ss_lang', 'en'); localStorage.setItem('ss_theme', 'dark'); localStorage.setItem('ss_a11y', '{"big":true,"hc":true}'); sessionStorage.t8 = 1; }
      window.__t = {}; new MutationObserver(() => { const c = document.documentElement; if (!window.__t.cls && c.classList.contains('a-big') && c.dataset.theme === 'dark') window.__t.cls = performance.now(); }).observe(document, { attributes: true, subtree: true });
      new PerformanceObserver(l => { for (const e of l.getEntries()) if (e.name === 'first-contentful-paint') window.__t.fcp = e.startTime; }).observe({ type: 'paint', buffered: true }); });
    await page.goto(base + '/help', { waitUntil: 'networkidle0' }); await sleep(300);
    const t = await page.evaluate(() => ({ ...window.__t, lang: document.documentElement.lang, h1: document.querySelector('h1').textContent }));
    ok(t.cls !== undefined && t.fcp !== undefined && t.cls < t.fcp && t.lang === 'en' && t.h1 === 'Help and FAQ', 'theme and text size set before first contentful paint, English shown ' + JSON.stringify(t));
    await page.close(); }
  // ?lang= wins and is saved; error pages; emergency links
  { const page = await open('/about?lang=hi', { lang: 'en', store: false });
    ok(await page.evaluate(() => document.documentElement.lang === 'hi' && localStorage.getItem('ss_lang') === 'hi'), '?lang=hi is applied and saved'); await page.close(); }
  for (const pg of ['/contact', '/nope-xyz', '/about']) { const page = await open(pg, { lang: 'en', expect: true });
    ok(await page.evaluate(() => [...document.querySelectorAll('a[href="tel:112"]')].length >= 1), 'tel:112 present ' + pg);
    ok(await page.evaluate(() => !!document.querySelector('footer a[href="/staff"]') && !!document.querySelector('footer a[href="/privacy"]')), 'footer links ' + pg); await page.close(); }
  // app rows: welcome (signed out) and Settings card
  for (const lang of LANGS) {
    let page = await open('/', { idle: true, lang }); await sleep(400);
    const w = await page.evaluate(() => [...document.querySelectorAll('#wlInfo a')].map(a => { const r = a.getBoundingClientRect(); return { t: a.textContent, h: Math.round(r.height), w: Math.round(r.width), href: a.getAttribute('href'), vis: r.width > 0 }; }));
    ok(w.length === 3 && w.every(x => x.t && x.vis && x.h >= 44 && x.w >= 44), `welcome link row visible, 3 links, 44x44px ${lang} ${JSON.stringify(w)}`);
    ok(!w.some(x => /agree|सहमत|मान्य/.test(x.t)), 'no "you agree" wording');
    ok(await noHScroll(page), 'welcome has no horizontal scroll ' + lang);
    await page.close(); page = await open('/', { idle: true, lang, signed: true }); await sleep(600);
    await page.evaluate(() => { const b = document.querySelectorAll('#nav button'); b[b.length - 1].click(); }); await sleep(300);
    const s = await page.evaluate(() => { const c = document.getElementById('infCard'); const r = c.getBoundingClientRect(); return { t: document.getElementById('infT').textContent, n: c.querySelectorAll('a').length, empty: [...c.querySelectorAll('a,h2,p')].filter(e => !e.textContent.trim()).length, vis: r.height > 0, prev: c.previousElementSibling && c.previousElementSibling.id, small: [...c.querySelectorAll('a')].filter(a => { const q = a.getBoundingClientRect(); return q.width < 43.5 || q.height < 43.5; }).length }; });
    ok(s.t && s.n === 7 && s.empty === 0 && s.vis && s.small === 0, `Settings card ${lang} ${JSON.stringify(s)}`);
    await page.close();
  }
  { const page = await open('/', { idle: true, lang: 'en', signed: true }); await sleep(500); await page.evaluate(() => { const b = document.querySelectorAll('#nav button'); b[b.length - 1].click(); }); await sleep(300);
    await page.evaluate(() => document.getElementById('infH').click()); await page.waitForNavigation({ waitUntil: 'networkidle0' });
    ok(new URL(page.url()).pathname === '/help', 'Settings card opens /help'); await page.close(); }
}
// ---------------------------------------------------------------------------------------------------- print
if (part === 'print' || part === 'all') {
  for (const pg of ['privacy', 'terms', 'help']) for (const lang of LANGS) {
    const page = await open('/' + pg, { lang });
    await page.emulateMediaType('print');
    const r = await page.evaluate(() => { const vis = s => { const e = document.querySelector(s); return !!e && getComputedStyle(e).display !== 'none'; }; const a = document.querySelector('main a[href^="/"]'); return { head: vis('.pg-head'), foot: vis('.pg-foot'), toc: vis('.toc'), skip: vis('.skip'), after: a ? getComputedStyle(a, '::after').content : '', det: [...document.querySelectorAll('details')].every(d => d.open || getComputedStyle(d.querySelector('.ans')).display !== 'none'), bg: getComputedStyle(document.body).backgroundColor }; });
    ok(!r.head && !r.foot && !r.toc && !r.skip, `print hides header, footer, contents, skip link ${pg} ${lang}`);
    if (pg === 'help' || pg === 'terms' || pg === 'privacy') ok(r.after === '' || r.after.includes('('), 'print shows link URLs ' + pg + r.after);
    ok(r.det && r.bg === 'rgb(255, 255, 255)', `print: answers visible, white page ${pg} ${lang}`);
    const pdf = await page.pdf({ format: 'A4', printBackground: false });
    const pages = (Buffer.from(pdf).toString('latin1').match(/\/Type\s*\/Page[^s]/g) || []).length;
    ok(pdf.length > 5000 && pages >= 1 && pages <= 12, `print PDF A4 ${pg} ${lang} pages=${pages}`);
    if (lang === 'en') fs.writeFileSync(path.join(OUT, `print-${pg}-en.pdf`), pdf);
    await page.close();
  }
}
// ---------------------------------------------------------------------------------------------------- JavaScript off
if (part === 'nojs' || part === 'all') {
  for (const pg of PAGES.map(p => '/' + p)) {
    const page = await open(pg, { js: false });
    const r = await page.evaluate(() => ({ h1: document.querySelector('h1').textContent.trim(), len: document.querySelector('main').innerText.length, lang: document.documentElement.lang, vis: getComputedStyle(document.body).visibility, hid: [...document.querySelectorAll('[data-js]')].every(e => e.hidden) }));
    ok(r.h1 && r.len > 300 && r.lang === 'mr' && r.vis === 'visible', `content readable with JavaScript off ${pg} ${JSON.stringify(r)}`);
    ok(await noHScroll(page), 'no h-scroll with JS off ' + pg);
    await page.close();
  }
  { const page = await open('/privacy', { js: false });
    await Promise.all([page.waitForNavigation(), page.click('a.lg[data-l=en]')]);
    ok(await page.evaluate(() => document.documentElement.lang === 'en' && document.querySelector('h1').textContent === 'Privacy'), 'language link works with JavaScript off (?lang=en)');
    await page.close(); }
  { const page = await open('/nope-xyz', { js: false, expect: true }); ok(page.resp.status() === 404 && (await page.evaluate(() => !!document.querySelector('a[href="tel:112"]'))), '404 page with JS off, tel:112'); await page.close(); }
}
// ---------------------------------------------------------------------------------------------------- axe
if (part === 'axe' || part === 'all') {
  const axe = fs.readFileSync(axePath, 'utf8'); const viol = {};
  const run = async (url, o, label) => {
    const page = await open(url, { ...o, csp: true, expect: o.expect });
    await page.evaluate(axe);
    const res = await page.evaluate(async () => (await axe.run(document, { resultTypes: ['violations'] })).violations.map(v => ({ id: v.id, impact: v.impact, n: v.nodes.length, help: v.help, ex: v.nodes.slice(0, 2).map(n => n.target.join(' ') + ' :: ' + (n.failureSummary || '').split('\n').slice(1, 3).join(' ')) })));
    for (const v of res) { const k = label + ' | ' + v.id; viol[k] = viol[k] || { ...v, where: new Set() }; viol[k].where.add(url + ' ' + o.lang + '/' + o.theme + (o.big || o.hc ? '/big+hc' : '')); }
    await page.close(); return res.length;
  };
  let n = 0;
  for (const pg of [...PAGES.map(p => '/' + p), '/nope-xyz']) for (const lang of LANGS) for (const theme of ['light', 'mdark']) for (const x of [false, true]) { n++; await run(pg, { lang, theme, big: x, hc: x, expect: pg === '/nope-xyz' }, 'pages'); }
  for (const lang of ['mr', 'en']) { await run('/static/pages/offline.html', { lang }, 'offline'); }
  // the app screens that the Accessibility page talks about (welcome, Settings) - for the honest "gaps" list
  for (const lang of ['en', 'mr']) { for (const theme of ['light', 'mdark']) await run('/', { lang, theme }, 'app welcome'); }
  const out = Object.entries(viol).map(([k, v]) => ({ k, id: v.id, impact: v.impact, nodes: v.n, help: v.help, where: [...v.where].slice(0, 6), ex: v.ex }));
  fs.writeFileSync(path.join(OUT, '..', 'axe-results.json'), JSON.stringify({ pagesRun: n, violations: out }, null, 1));
  console.log('axe: pages-run', n, 'violation kinds', out.length); for (const o of out) console.log(' ', o.k, o.impact, o.nodes, o.help, o.ex[0] || '');
  ok(true, 'axe finished (violations are listed in docs/track8/axe-results.json; they are reported, not asserted)');
}
// ---------------------------------------------------------------------------------------------------- screenshots
if (part === 'shots' || part === 'all') {
  const set = [['mr', 'light', 360, 640], ['hi', 'mdark', 390, 844], ['en', 'light', 768, 1024], ['en', 'mdark', 1280, 800]];
  for (const pg of [...PAGES.map(p => '/' + p), '/nope-xyz']) for (const [lang, theme, w, h] of set) {
    const page = await open(pg, { lang, theme, w, h, expect: pg === '/nope-xyz' });
    await page.screenshot({ path: path.join(OUT, `${pg === '/nope-xyz' ? '404' : pg.slice(1)}-${lang}-${theme}-${w}.png`), fullPage: true }); await page.close();
  }
  { const page = await open('/static/pages/offline.html', { lang: 'en', theme: 'light', w: 390, h: 844 }); await page.screenshot({ path: path.join(OUT, 'offline-en-light-390.png'), fullPage: true }); await page.close(); }
  { const page = await open('/privacy', { lang: 'en', big: true, hc: true, w: 390, h: 844 }); await page.screenshot({ path: path.join(OUT, 'privacy-en-bighc-390.png'), fullPage: true }); await page.close(); }
  for (const lang of ['mr', 'en']) { let page = await open('/', { idle: true, lang, w: 390, h: 844 }); await sleep(400); await page.screenshot({ path: path.join(OUT, `app-welcome-${lang}-390.png`) }); await page.close();
    page = await open('/', { idle: true, lang, w: 390, h: 844, signed: true }); await sleep(600);
    await page.evaluate(() => { const b = document.querySelectorAll('#nav button'); b[b.length - 1].click(); }); await sleep(300);
    await page.evaluate(() => document.getElementById('infCard').scrollIntoView()); await sleep(200); await page.screenshot({ path: path.join(OUT, `app-settings-card-${lang}-390.png`) }); await page.close(); }
}
// ---------------------------------------------------------------------------------------------------- offline (real: the server is stopped)
if (part === 'offline') {
  const pid = +process.env.SERVER_PID; ok(!!pid, 'SERVER_PID given');
  const page = await browser.newPage(); await page.setViewport({ width: 390, height: 844 });
  await page.evaluateOnNewDocument(() => { if (!sessionStorage.t8) { localStorage.setItem('ss_lang', 'en'); sessionStorage.t8 = 1; } });
  await page.goto(base + '/', { waitUntil: 'networkidle0' });
  await page.evaluate(() => navigator.serviceWorker.ready); await sleep(2500);
  const cached = await page.evaluate(async () => { const ks = await caches.keys(); const c = await caches.open(ks[0]); return { name: ks[0], urls: (await c.keys()).map(r => new URL(r.url).pathname + new URL(r.url).search) }; });
  ok(cached.name === 'shikayat-sarathi-shell-v6', 'cache name unchanged ' + cached.name);
  for (const u of ['/about', '/how-it-works', '/help', '/contact', '/privacy', '/terms', '/accessibility', '/static/pages/offline.html', '/static/pages/css/pages.css?v=1', '/static/pages/js/pages.js?v=1', '/static/pages/js/pages-content.js?v=1', '/static/pages/js/pages-boot.js?v=1', '/static/pages/js/site-config.js?v=1', '/static/app/js/i18n-info.js?v=27.6', '/static/app/css/info.css?v=27.6'])
    ok(cached.urls.includes(u), 'precached: ' + u);
  ok(!cached.urls.some(u => u.startsWith('/api/')), 'no /api URL in the cache');
  await page.goto(base + '/privacy', { waitUntil: 'networkidle0' });                 // visited once, online
  await page.goto(base + '/static/pages/html/about.en.html', { waitUntil: 'networkidle0' }).catch(() => {});
  process.kill(pid); await sleep(1500);                                                // server gone: a real offline condition
  let r = await page.goto(base + '/privacy', { waitUntil: 'load' }).catch(e => null);
  ok(await page.evaluate(() => document.querySelector('h1').textContent === 'Privacy' && !!document.querySelector('.banner')), 'visited page opens offline (from cache)');
  await page.goto(base + '/terms?lang=hi', { waitUntil: 'load' }).catch(() => null);
  ok(await page.evaluate(() => document.documentElement.lang === 'hi' && !!document.querySelector('h1')), 'a page saved without ?lang opens offline with ?lang=hi');
  await page.goto(base + '/never-visited-xyz', { waitUntil: 'load' }).catch(() => null);
  const off = await page.evaluate(() => ({ h1: document.querySelector('h1') && document.querySelector('h1').textContent, tel: !!document.querySelector('a[href="tel:112"]'), retry: [...document.querySelectorAll('[data-retry]')].map(b => !b.hidden), robots: document.querySelector('meta[name=robots]') && document.querySelector('meta[name=robots]').content, css: getComputedStyle(document.body).backgroundColor }));
  ok(off.h1 === 'आप ऑफ़लाइन हैं' && off.tel && off.retry[0] === true && off.robots === 'noindex', 'never-visited page shows the offline page, in the language saved by the previous step (Hindi) ' + JSON.stringify(off));
  await page.screenshot({ path: path.join(OUT, 'offline-real-en-390.png'), fullPage: true });
  await page.goto(base + '/', { waitUntil: 'load' }).catch(() => null);
  ok(await page.evaluate(() => !!document.getElementById('nav')), 'the app shell still opens offline');
  await page.close();
}
await browser.close();
console.log(`\n${checks} checks, ${fails.length} failed`);
if (fails.length) { console.log(fails.slice(0, 40).join('\n')); process.exit(1); }
