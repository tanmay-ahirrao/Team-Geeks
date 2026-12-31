// Track 13 browser check: CSP violations + stored-XSS payloads on the citizen page and on /staff (officer and admin).
//   node scripts/security_browser.mjs http://127.0.0.1:8777   (server must run with DEMO_MODE=true, same machine)
// Needs: npm i @sparticuz/chromium puppeteer-core. Demo passwords come from DEMO_ADMIN_PASSWORD / DEMO_OFFICER_PASSWORD.
import puppeteer from 'puppeteer-core';
import chromium from '@sparticuz/chromium';
const base = process.argv[2] || 'http://127.0.0.1:8777';
const wait = ms => new Promise(r => setTimeout(r, ms));
const PAYLOADS = [`<img src=x onerror="window.__xss=1">`, `"><svg onload="window.__xss=2">`, `javascript:window.__xss=3`, `'><script>window.__xss=4</script>`, `' onmouseover='window.__xss=5`];
const api = async (path, opt = {}) => { const r = await fetch(base + '/api' + path, { ...opt, headers: { 'Content-Type': 'application/json', ...(opt.headers || {}) } }); return { s: r.status, j: await r.json().catch(() => ({})) }; };
const out = { csp_violations: [], page_errors: [], xss_fired: [], literal_text_seen: {}, checks: {} };

const reg = await api('/auth/register', { method: 'POST', body: JSON.stringify({ username: 'xss_' + Math.random().toString(36).slice(2, 8), password: 'Passw0rd!x', full_name: PAYLOADS[0] }) });
const tok = reg.j.access_token; const A = { Authorization: 'Bearer ' + tok };
const refs = [];
for (const [i, pl] of PAYLOADS.entries()) {
  const r = await api('/intake/confirm', { method: 'POST', headers: A, body: JSON.stringify({ draft: { category_id: 'C001', description: 'Pothole on road ' + pl, taluka: 'Nanded', locality: pl, landmark: pl, additional_info: pl, urgency: 'MEDIUM', is_ready_for_confirmation: true } }) });
  if (r.j.reference_no) refs.push(r.j.reference_no);
}
out.checks.complaints_filed = refs.length;

const browser = await puppeteer.launch({ executablePath: await chromium.executablePath(), args: [...chromium.args, '--no-sandbox'], headless: 'shell' });
async function newPage(label) {
  const p = await browser.newPage(); await p.setViewport({ width: 1100, height: 900 });
  p.on('console', m => { const t = m.text(); if (/Content Security Policy|violates the following/i.test(t)) out.csp_violations.push(label + ': ' + t.slice(0, 220)); });
  p.on('pageerror', e => out.page_errors.push(label + ': ' + String(e.stack||e).slice(0, 400)));
  p.on('dialog', d => { out.xss_fired.push(label + ' dialog: ' + d.message()); d.dismiss(); });
  await p.setBypassServiceWorker?.(true);
  return p;
}
const xss = p => p.evaluate(() => window.__xss);

// ---- citizen page ----
{
  const p = await newPage('citizen');
  await p.evaluateOnNewDocument(t => { localStorage.setItem('ss_tok', t); localStorage.setItem('ss_lang', 'en'); }, tok);
  await p.goto(base + '/', { waitUntil: 'networkidle0' }); await wait(1000);
  for (const n of [0, 1, 2, 3]) { await p.evaluate(n => { try { go(n); } catch (e) {} }, n); await wait(900); }
  await p.evaluate(() => { try { go(1); } catch (e) {} }); await wait(1200);
  const refSeen = await p.evaluate(r => { const el = document.getElementById('lst'); return el ? el.innerText : ''; }, refs[0]);
  out.literal_text_seen.citizen_list_contains_payload_text = /<img src=x onerror|onmouseover/.test(refSeen);
  for (const r of refs.slice(0, 2)) { await p.evaluate(r => { try { openCase(r); } catch (e) {} }, r).catch(() => {}); await wait(800); }
  const v = await xss(p); if (v) out.xss_fired.push('citizen window.__xss=' + v);
  await p.close();
}
// ---- staff page: officer, then admin ----
for (const [who, user, pw] of [['officer', 'officer', process.env.DEMO_OFFICER_PASSWORD], ['admin', 'admin', process.env.DEMO_ADMIN_PASSWORD]]) {
  const p = await newPage(who);
  await p.goto(base + (user === 'admin' ? '/admin' : '/junior'), { waitUntil: 'networkidle0' });
  await p.type('#inUser', user); await p.type('#inPass', pw || ''); await p.click('#signBtn'); await wait(2500);
  out.checks[who + '_signed_in'] = await p.evaluate(() => !!document.querySelector('#mainTabs .nav-link'));
  const n = await p.evaluate(() => document.querySelectorAll('#mainTabs .nav-link').length);
  for (let i = 0; i < n; i++) { await p.evaluate(i => document.querySelectorAll('#mainTabs .nav-link')[i].click(), i); await wait(1200); }
  for (let i = 0; i < n; i++) {                                                   // the case list tab owns #detailPanel
    await p.evaluate(i => document.querySelectorAll('#mainTabs .nav-link')[i].click(), i); await wait(1200);
    if (await p.evaluate(() => !!document.getElementById('detailPanel'))) break;
  }
  for (const r of refs.slice(0, 3)) { await p.evaluate(r => { try { loadDetail(r, null); } catch (e) {} }, r); await wait(1200); }
  const txt = await p.evaluate(() => document.body.innerText);
  out.literal_text_seen[who + '_shows_payload_as_text'] = /<img src=x onerror|onmouseover/.test(txt);
  const v = await xss(p); if (v) out.xss_fired.push(who + ' window.__xss=' + v);
  // buttons that used inline handlers still work through data-* wiring
  out.checks[who + '_handlers_wired'] = await p.evaluate(() => document.querySelectorAll('[data-click]').length);
  out.checks[who + '_inline_handlers_left'] = await p.evaluate(() => document.querySelectorAll('[onclick],[onchange],[onkeydown]').length);
  await p.close();
}
await browser.close();
console.log(JSON.stringify(out, null, 1));
process.exit(out.csp_violations.length || out.xss_fired.length ? 1 : 0);
