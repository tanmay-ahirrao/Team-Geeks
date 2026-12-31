// Track 5 baseline: what does the CURRENT quick form do on rapid taps, lost responses and server errors?
//   node scripts/track5_baseline.mjs http://127.0.0.1:8777   (server: DEMO_MODE=true ENV=dev, fresh SQLite, high rate limits)
import puppeteer from 'puppeteer-core';
const base = process.argv[2] || 'http://127.0.0.1:8777';
const wait = ms => new Promise(r => setTimeout(r, ms));
const api = async (p, o = {}) => { const r = await fetch(base + '/api' + p, { ...o, headers: { 'Content-Type': 'application/json', ...(o.headers || {}) } }); return { s: r.status, j: await r.json().catch(() => ({})) }; };
const out = {};
async function fresh() {
  const u = 'b5_' + Math.random().toString(36).slice(2, 8);
  const r = await api('/auth/register', { method: 'POST', body: JSON.stringify({ username: u, password: 'Passw0rd!x', full_name: 'Base Line' }) });
  return r.j.access_token;
}
const count = async tok => (await api('/my/grievances', { headers: { Authorization: 'Bearer ' + tok } })).j;
const total = j => (Array.isArray(j) ? j : (j.items || j.grievances || [])).length;
const browser = await puppeteer.launch({ executablePath: process.env.CHROME_PATH || '/tmp/chromium', args: ['--no-sandbox', '--disable-gpu'], headless: 'shell' });
// `mode` is installed before the app loads: it wraps fetch for the submit URL only.
//   lost   -> the real request is sent and processed by the server, then the page sees a network failure (response lost)
//   N      -> the page sees a synthetic HTTP N answer without the server being called
async function page(tok, mode) {
  const p = await browser.newPage(); await p.setViewport({ width: 390, height: 844 });
  await p.evaluateOnNewDocument((t, mode) => {
    localStorage.setItem('ss_tok', t); localStorage.setItem('ss_lang', 'en');
    const real = window.fetch.bind(window); let n = 0;
    window.fetch = async (u, o) => {
      if (mode && String(u).includes('/grievances/submit') && n++ === 0) {
        if (mode === 'lost') { await real(u, o); throw new TypeError('Failed to fetch'); }
        return new Response(JSON.stringify({ detail: 'raw server text ' + mode }), { status: +mode, headers: { 'Content-Type': 'application/json' } });
      }
      return real(u, o);
    };
  }, tok, mode || '');
  await p.goto(base + '/', { waitUntil: 'networkidle0' }); await wait(800);
  await p.evaluate(() => openQF());
  const w = Math.random().toString(36).slice(2, 8); await p.type('#qd', 'Garbage heap blocking lane ' + w + ' since many days, ' + w + ' smell'); await p.type('#ql', 'Lane ' + w);
  await p.evaluate(() => { document.getElementById('qc').checked = true; }); return p;
}
// The similar-complaint card may appear before sending (other test users filed similar text): choose "new complaint" like a person would.
async function tap(p) {
  await p.evaluate(() => document.getElementById('qs').click()); await wait(2500);
  if (await p.evaluate(() => { const n = document.querySelector('#qres .nw'); if (n) { n.click(); return true; } return false; })) await wait(3500); else await wait(1500);
}
// 1. five rapid taps
{ const tok = await fresh(); const p = await page(tok); let posts = 0; p.on('request', r => { if (r.url().includes('/grievances/submit')) posts++; });
  await p.evaluate(() => { const b = document.getElementById('qs'); for (let i = 0; i < 5; i++) b.click(); }); await wait(4000);
  out.rapid_taps = { submit_requests: posts, complaints_in_db: total(await count(tok)) }; await p.close(); }
// 2. response lost: the server created the complaint, the browser never saw the answer; then the user taps again
{ const tok = await fresh(); const p = await page(tok, 'lost');
  await tap(p);
  out.lost_after_first = { send_button_disabled: await p.$eval('#qs', e => e.disabled), message_shown: await p.$eval('#qfE', e => e.textContent), result_text: (await p.$eval('#qres', e => e.textContent)).slice(0, 90),
    pending_in_queue: await p.evaluate(() => JSON.parse(localStorage.getItem('ss_pend:' + uid()) || '[]').length), complaints_in_db: total(await count(tok)) };
  await p.evaluate(() => { document.getElementById('qs').disabled = false; }); await tap(p);          // user taps again (button forced on only if it was stuck)
  out.lost_after_second_tap = { complaints_in_db: total(await count(tok)) }; await p.close(); }
// 3. server errors: is the Send button usable afterwards, and what does the person read?
for (const code of [422, 429, 500]) {
  const tok = await fresh(); const p = await page(tok, String(code));
  await tap(p);
  out['after_' + code] = { send_button_disabled: await p.$eval('#qs', e => e.disabled), message_shown: await p.$eval('#qfE', e => e.textContent), complaints_in_db: total(await count(tok)) }; await p.close();
}
await browser.close(); console.log(JSON.stringify(out, null, 1));
