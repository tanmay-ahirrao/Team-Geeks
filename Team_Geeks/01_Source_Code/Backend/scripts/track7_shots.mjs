// Track 7 screenshots into docs/track7/screens/. Usage: ADMIN_PASSWORD=... node scripts/track7_shots.mjs http://127.0.0.1:8765
// Same server setup as track7_flows.mjs. Questions and the "received" stage are shown through intercepted responses (the server has the agents
// off and staff cannot set RECEIVED); those shots are named *-mock-*.
import puppeteer from 'puppeteer-core';
import zlib from 'node:zlib';
import fs from 'node:fs';
const base = process.argv[2] || 'http://127.0.0.1:8765', exe = process.env.CHROME_PATH || '/tmp/chromium', APW = process.env.ADMIN_PASSWORD || 'Adm1n#Track7pw!';
const out = 'docs/track7/screens/'; fs.mkdirSync(out, { recursive: true });
const sleep = ms => new Promise(r => setTimeout(r, ms)), rnd = () => Math.random().toString(36).slice(2, 8);
const J = async (m, p, body, tok) => { const r = await fetch(base + p, { method: m, headers: { 'Content-Type': 'application/json', ...(tok ? { Authorization: 'Bearer ' + tok } : {}) }, body: body ? JSON.stringify(body) : undefined }); return { s: r.status, d: await r.json().catch(() => null) }; };
const sub = async (tok, text) => { for (let t = 0; t < 4; t++) { const f = new FormData(); f.append('description', text); f.append('taluka', 'Nanded'); f.append('locality', 'Vazirabad'); f.append('consent', 'true'); f.append('language', 'en'); const r = await fetch(base + '/api/grievances/submit', { method: 'POST', headers: { Authorization: 'Bearer ' + tok }, body: f }); if (r.status === 200) return (await r.json()).reference_no; await sleep(300); } };
const reg = async n => (await J('POST', '/api/auth/register', { username: n + rnd(), password: 'Track7#2026xy', full_name: 'Citizen ' + n })).d.access_token;
const admin = (await J('POST', '/api/auth/login', { username: 'admin', password: APW, portal: 'admin' })).d.access_token;
const crc = (() => { const t = []; for (let n = 0; n < 256; n++) { let c = n; for (let k = 0; k < 8; k++) c = c & 1 ? 0xedb88320 ^ (c >>> 1) : c >>> 1; t[n] = c >>> 0; } return b => { let c = 0xffffffff; for (const x of b) c = t[(c ^ x) & 255] ^ (c >>> 8); return (c ^ 0xffffffff) >>> 0; }; })();
const chunk = (ty, d) => { const b = Buffer.alloc(8 + d.length + 4); b.writeUInt32BE(d.length, 0); b.write(ty, 4); d.copy(b, 8); b.writeUInt32BE(crc(b.subarray(4, 8 + d.length)), 8 + d.length); return b; };
const png = () => { const w = 320, h = 240, raw = Buffer.alloc((w * 3 + 1) * h); for (let y = 0; y < h; y++) { raw[y * (w * 3 + 1)] = 0; for (let x = 0; x < w * 3; x++) raw[y * (w * 3 + 1) + 1 + x] = (Math.random() * 255) | 0; } const ih = Buffer.alloc(13); ih.writeUInt32BE(w, 0); ih.writeUInt32BE(h, 4); ih[8] = 8; ih[9] = 2; return Buffer.concat([Buffer.from([137, 80, 78, 71, 13, 10, 26, 10]), chunk('IHDR', ih), chunk('IDAT', zlib.deflateSync(raw)), chunk('IEND', Buffer.alloc(0))]); };
const S = await reg('Shots'), Z = await reg('Empty');
const R = {}; R.tri = await sub(S, 'Street light is not working near the school gate'); R.prog = await sub(S, 'Water supply stopped in our lane for three days'); R.res = await sub(S, 'Garbage is not collected near the market'); R.sens = await sub(S, 'My supervisor sexually harassed me at work and threatened me');
for (let i = 0; i < 6; i++) await sub(S, 'Pothole number ' + i + ' on the road near the bus stand');
await J('PATCH', `/api/grievances/${R.tri}/status`, { status: 'TRIAGED' }, admin); await J('PATCH', `/api/grievances/${R.prog}/status`, { status: 'IN_PROGRESS' }, admin);
await J('PATCH', `/api/grievances/${R.res}/status`, { status: 'RESOLVED' }, admin);
{ const f = new FormData(); f.append('file', new Blob([png()], { type: 'image/png' }), 'a.png'); const r = await fetch(`${base}/api/grievances/${R.prog}/photo`, { method: 'POST', headers: { Authorization: 'Bearer ' + S }, body: f }); console.log('photo', r.status); }
const browser = await puppeteer.launch({ executablePath: exe, args: ['--no-sandbox', '--disable-gpu'], headless: 'shell' });
let n = 0;
async function page(tok, o = {}) {
  const { w = 390, h = 844, lang = 'en', mode = 'light', hook } = o; const p = await browser.newPage(); p.errs = [];
  await p.setViewport({ width: w, height: h });
  await p.emulateMediaFeatures([{ name: 'prefers-reduced-motion', value: 'reduce' }, { name: 'prefers-color-scheme', value: mode === 'dark' ? 'dark' : 'light' }]);
  await p.evaluateOnNewDocument((l, t, th) => { localStorage.setItem('ss_lang', l); if (t) localStorage.setItem('ss_tok', t); if (th) localStorage.setItem('ss_theme', th); else localStorage.removeItem('ss_theme'); }, lang, tok, mode === 'manual-dark' ? 'dark' : '');
  await p.setBypassServiceWorker(true); await p.setRequestInterception(true);
  p.on('request', r => { if (/fonts\.(googleapis|gstatic)/.test(r.url())) return r.abort(); if (hook && hook(r)) return; r.continue(); });
  p.on('pageerror', e => p.errs.push(String(e)));
  await p.goto(base + '/', { waitUntil: 'networkidle0' }); await sleep(300); return p;
}
const to1 = async p => { await p.evaluate(() => go(1)); await p.waitForFunction(() => SY === 'ok' || SY === 'err', { timeout: 15000 }).catch(() => {}); await sleep(500); };
const open = async (p, ref) => { await p.evaluate(r => cdOpenCase(r), ref); await sleep(1100); };
const shot = async (p, name, full = true) => {   // tall pages: grow the viewport (a fullPage capture would drag fixed bars and hidden sheets into the picture)
  const v = p.viewport(); let h = v.height; if (full) { h = Math.min(3200, Math.max(v.height, await p.evaluate(() => document.documentElement.scrollHeight))); await p.setViewport({ ...v, height: h }); await sleep(250); }
  await p.screenshot({ path: `${out}${name}.png` }); if (full) await p.setViewport(v); n++; };
// ---- matrix: list and detail, 4 sizes x 3 languages x light / dark (phone setting) / manual dark ----
for (const [w, h] of [[360, 640], [390, 844], [768, 1024], [1280, 800]]) for (const lang of ['en', 'hi', 'mr']) for (const mode of ['light', 'dark', 'manual-dark']) {
  const p = await page(S, { w, h, lang, mode }); await to1(p); const tag = `${w}x${h}-${lang}-${mode}`;
  if (w < 900) { await shot(p, `${tag}-list`, false); await open(p, R.prog); await shot(p, `${tag}-detail-stage4`); } else { await open(p, R.prog); await shot(p, `${tag}-twopane-stage4`, false); }
  if (p.errs.length) console.log('ERR', tag, p.errs); await p.close(); }
// ---- states, 390x844, English, light ----
{ const p = await page(Z); await to1(p); await shot(p, '390x844-en-list-empty', false); await p.close(); }
{ const p = await page(S, { hook: r => { if (/\/my\/grievances/.test(r.url())) { setTimeout(() => r.continue(), 6000); return true; } return false; } }); await p.evaluate(() => go(1)); await sleep(1200); await shot(p, '390x844-en-list-loading', false); await p.close(); }
{ const p = await page(S, { hook: r => { if (/\/my\/grievances/.test(r.url())) { r.respond({ status: 500, contentType: 'application/json', body: '{"detail":"boom"}' }); return true; } return false; } }); await to1(p); await shot(p, '390x844-en-list-error', false); await p.close(); }
{ const p = await page(S); await to1(p); await p.setOfflineMode(true); await p.evaluate(() => { L = []; C = { ...EMPTY }; live = false; sync().then(render); }); await sleep(1200); await shot(p, '390x844-en-list-offline-saved', false); await p.setOfflineMode(false); await p.close(); }
for (const f of ['open', 'prog', 'done']) { const p = await page(S); await to1(p); await p.click(`.cdch[data-f=${f}]`); await sleep(200); await shot(p, `390x844-en-list-filter-${f}`, false); await p.close(); }
{ const p = await page(S); await to1(p); await p.evaluate(() => { CS.q = 'pothole'; cdList(); }); await shot(p, '390x844-en-list-search', false); await p.close(); }
// ---- detail at the stages a case can be in (STAGE has no case that is "current" at 2 or 4) ----
for (const [k, name] of [['tri', 'stage2-reviewed'], ['prog', 'stage4-under-investigation'], ['res', 'stage6-resolved']]) { const p = await page(S); await to1(p); await open(p, R[k]); await shot(p, `390x844-en-detail-${name}`); await p.close(); }
{ const p = await page(S); await p.evaluate(r => { const f = window.fetch; window.fetch = async (...a) => { const x = await f(...a); const u = String(a[0]); if (u.includes('/my/grievances') || u.includes('/grievances/' + r)) { const j = await x.clone().json(); const fix = o => { if (o && o.status === 'TRIAGED') o.status = 'RECEIVED'; if (o && o.grievance && o.grievance.status === 'TRIAGED') o.grievance.status = 'RECEIVED'; }; (j.items || []).forEach(fix); fix(j); fix(j.grievance); return new Response(JSON.stringify(j), { status: 200, headers: { 'Content-Type': 'application/json' } }); } return x; }; }, R.tri);
  await to1(p); await open(p, R.tri); await shot(p, '390x844-en-detail-mock-stage1-received'); await p.close(); }
{ const p = await page(S); await to1(p); await open(p, R.res); await p.evaluate(() => document.querySelectorAll('#cda .cdcf button')[0].click()); await sleep(200); await shot(p, '390x844-en-detail-confirm'); await p.close(); }
{ const p = await page(S); await to1(p); await open(p, R.res); await p.evaluate(() => document.querySelectorAll('#cda .cdcf button')[1].click()); await sleep(200); await p.type('#cdwhy', 'The light stopped working again after two days'); await shot(p, '390x844-en-detail-dispute'); await p.close(); }
{ const p = await page(S); await to1(p); await open(p, R.prog); await p.click('#cdp .cdpb'); await sleep(700); await shot(p, '390x844-en-lightbox', false); await p.close(); }
{ const p = await page(S); await to1(p); await open(p, R.sens); await shot(p, '390x844-en-detail-sensitive'); await p.evaluate(r => cdCloseNow()); await p.evaluate(r => { CS.q = r; cdList(); }, R.sens); await shot(p, '390x844-en-list-sensitive', false); await p.close(); }
{ const Q = [{ factor: 'danger', text: 'Can this hurt someone right now? Please describe the danger.' }, { factor: 'people_affected', text: 'About how many homes or people are affected?' }];
  const p = await page(S, { hook: r => { if (/assessor\/.*\/questions/.test(r.url())) { r.respond({ status: 200, contentType: 'application/json', body: JSON.stringify({ questions: Q }) }); return true; } return false; } });
  await to1(p); await open(p, R.prog); await sleep(500); await p.evaluate(() => document.querySelector('#cdq .cdyb').click()); await p.type('#cdq1', '30'); await shot(p, '390x844-en-detail-mock-questions'); await p.close(); }
{ const p = await page(S, { lang: 'mr' }); await to1(p); await open(p, R.res); await shot(p, '390x844-mr-detail-resolved'); await p.close(); }
await browser.close(); console.log('screenshots', n);
