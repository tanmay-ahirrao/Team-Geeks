// Track 7 flows: My complaints (list, filters, detail, photos, questions, dispute, confirm, offline, two citizens).
// Usage: ADMIN_PASSWORD=... node scripts/track7_flows.mjs http://127.0.0.1:8765 [--shots]
// Start the app with RATE_LIMIT_PER_MIN=100000, a fresh SQLite DATABASE_URL, DEMO_MODE=true ENV=dev and ADMIN_PASSWORD set.
// Needs puppeteer-core and a Chromium binary (CHROME_PATH, default /tmp/chromium). Exit code 1 if any check fails.
import puppeteer from 'puppeteer-core';
import fs from 'node:fs';
const base = process.argv[2] || 'http://127.0.0.1:8765', shots = process.argv.includes('--shots');
const exe = process.env.CHROME_PATH || '/tmp/chromium', APW = process.env.ADMIN_PASSWORD || 'Adm1n#Track7pw!';
const fails = []; let checks = 0;
const ok = (c, m) => { checks++; if (!c) { fails.push(m); console.log('FAIL', m); } };
const sleep = ms => new Promise(r => setTimeout(r, ms));
const J = async (m, p, body, tok) => { const r = await fetch(base + p, { method: m, headers: { 'Content-Type': 'application/json', ...(tok ? { Authorization: 'Bearer ' + tok } : {}) }, body: body ? JSON.stringify(body) : undefined }); let d = null; try { d = await r.json(); } catch (e) {} return { s: r.status, d }; };
const sub = async (tok, text, loc = 'Vazirabad') => { for (let t = 0; t < 4; t++) { const r = await sub1(tok, text, loc); if (r) return r; await sleep(300); } return null; };
const sub1 = async (tok, text, loc) => { const f = new FormData(); f.append('description', text); f.append('taluka', 'Nanded'); f.append('locality', loc); f.append('consent', 'true'); f.append('language', 'en'); const r = await fetch(base + '/api/grievances/submit', { method: 'POST', headers: { Authorization: 'Bearer ' + tok }, body: f }); if (r.status !== 200) return null; return (await r.json()).reference_no; };
const rnd = () => Math.random().toString(36).slice(2, 8);
const reg = async n => (await J('POST', '/api/auth/register', { username: n + rnd(), password: 'Track7#2026xy', full_name: 'Citizen ' + n })).d.access_token;
const admin = (await J('POST', '/api/auth/login', { username: 'admin', password: APW, portal: 'admin' })).d.access_token;
const setSt = (ref, st) => J('PATCH', '/api/grievances/' + ref + '/status', { status: st, note: 'track7' }, admin);

// ---------- seed through the real API ----------
const A = await reg('A'), B = await reg('B'), Z = await reg('Zero');
const long500 = 'Broken drain near the school gate. '.repeat(15).slice(0, 500);
const refs = {};
refs.flow = await sub(A, 'Water supply stopped in our lane for three days');
refs.dispute = await sub(A, 'Street light is not working near the school');
refs.normal = await sub(A, 'Garbage is not collected near the market');
refs.long = await sub(A, long500, 'X'.repeat(60));
refs.unbroken = await sub(A, 'Z'.repeat(60) + ' pothole');
refs.sens = await sub(A, 'My supervisor sexually harassed me at work and threatened me if I tell anyone');
for (let i = 0; i < 104; i += 4) await Promise.all([0, 1, 2, 3].map(k => sub(A, 'Pothole number ' + (i + k) + ' on the road near the bus stand').catch(() => null)));   // small batches: SQLite is the test database
refs.b = await sub(B, 'Drain overflow near the temple in my street');
const myA = (await J('GET', '/api/my/grievances?limit=100', null, A)).d;
console.log('seeded A total', myA.total, 'sensitive status', (await J('GET', '/api/grievances/' + refs.sens, null, A)).d.grievance.status, 'ref in list', !!myA.items.find(i => i.reference_no === refs.sens)?.status);
const stOf = async (ref, tok) => (await J('GET', '/api/grievances/' + ref, null, tok)).d.grievance.status;
await setSt(refs.flow, 'TRIAGED'); await setSt(refs.dispute, 'IN_PROGRESS'); await setSt(refs.dispute, 'RESOLVED');

const browser = await puppeteer.launch({ executablePath: exe, args: ['--no-sandbox', '--disable-gpu'], headless: 'shell' });
const reqs = [];
async function open(tok, o = {}) {
  const { w = 390, h = 844, lang = 'en', theme = '', dark = false, hook, signed = true } = o;
  const page = await browser.newPage(); page.errs = [];
  await page.setViewport({ width: w, height: h });
  await page.emulateMediaFeatures([{ name: 'prefers-reduced-motion', value: 'reduce' }, { name: 'prefers-color-scheme', value: dark ? 'dark' : 'light' }]);
  await page.evaluateOnNewDocument((l, t, s, th) => { localStorage.setItem('ss_lang', l); if (s) localStorage.setItem('ss_tok', t); if (th) localStorage.setItem('ss_theme', th); else localStorage.removeItem('ss_theme'); }, lang, tok, signed, theme);
  await page.setBypassServiceWorker(true); await page.setRequestInterception(true);
  page.on('request', r => { reqs.push(r.method() + ' ' + r.url()); if (/fonts\.(googleapis|gstatic)/.test(r.url())) return r.abort(); if (hook && hook(r)) return; r.continue(); });
  page.on('pageerror', e => page.errs.push(String(e)));
  await page.goto(base + '/', { waitUntil: 'networkidle0' }); await sleep(300);
  return page;
}
const tab1 = async p => { await p.evaluate(() => go(1)); await p.waitForFunction(() => SY === 'ok' || SY === 'err', { timeout: 15000 }); await sleep(400); };
const txt = (p, s) => p.$eval(s, e => e.innerText).catch(() => '');
const count = (p, s) => p.$$eval(s, e => e.length);
const png = (p, n) => shots ? p.screenshot({ path: `docs/track7/screens/${n}.png` }) : null;
const openRef = async (p, ref) => { await p.evaluate(r => cdOpenCase(r), ref); await p.waitForFunction(r => C.ref === r && !CS.loading, { timeout: 15000 }, ref).catch(() => {}); await sleep(500); };

// ---------- 1. list, pages, filters, search, sort ----------
{ const p = await open(A, { lang: 'en' }); await tab1(p);
  ok(p.errs.length === 0, 'list: script errors ' + p.errs.join('|'));
  ok(await count(p, '#cdls .cdc') === 20, 'list: first page should show 20 cards');
  ok(/Showing 20 of 110/.test(await txt(p, '#cdmo')), 'list: "Showing 20 of 110" missing: ' + await txt(p, '#cdmo'));
  await p.click('#cdmore'); await sleep(200);
  ok(await count(p, '#cdls .cdc') === 40, 'list: Show more should add 20');
  ok(await p.evaluate(() => document.activeElement.classList.contains('cdo')), 'list: focus should move to the first new card after Show more');
  ok(await p.evaluate(() => L.length === 110 && CS.total === 110), 'list: all 110 loaded through limit/offset');
  ok(await p.evaluate(() => L.slice(0, 3).every((g, i, a) => !i || +a[i - 1].created >= +g.created)), 'list: newest three first for Home');
  await p.click('.cdch[data-f=done]'); await p.type('#cdsearch', 'zzzzqq'); await sleep(200);
  ok(await count(p, '#cdls .cdc') === 0 && /No complaints match/.test(await txt(p, '#cdst')), 'filter: empty filter message and Clear button');
  await p.evaluate(() => document.querySelector('#cdst .sm').click()); await sleep(150);
  ok(await p.evaluate(() => CS.filter === 'all' && CS.q === '' && $('cdsearch').value === ''), 'filter: Clear filter resets filter and search');
  await p.click('.cdch[data-f=prog]'); await sleep(150);
  const prog = await p.evaluate(() => L.filter(g => g.stage >= 2 && g.stage <= 4).length);
  ok(Number((await txt(p, '.cdch[data-f=prog] .cdcn'))) === prog && prog >= 1, 'filter: In progress count matches STAGE mapping ' + prog);
  await p.evaluate(() => { go(0); }); await p.evaluate(() => { go(1); setL('hi'); }); await sleep(300);
  ok(await p.evaluate(() => CS.filter === 'prog') && await p.$eval('.cdch[data-f=prog]', e => e.getAttribute('aria-pressed') === 'true'), 'filter: survives tab and language change');
  await p.evaluate(() => { setL('en'); CS.filter = 'all'; cdList(); });
  await p.type('#cdsearch', refs.normal.slice(-6)); await sleep(250);
  ok(await count(p, '#cdls .cdc') === 1 && (await txt(p, '#cdls')).includes(refs.normal), 'search: by reference tail');
  await p.evaluate(() => { $('cdsearch').value = ''; CS.q = 'garbage'; cdList(); }); ok(await count(p, '#cdls .cdc') === 1, 'search: by words in the summary');
  await sleep(500); ok(/Complaints shown: 1/.test(await txt(p, '#cdlv')), 'search: result count announced');
  await p.evaluate(() => { CS.q = ''; CS.sort = 'old'; cdList(); });
  ok(await p.$eval('#cdls .cdc .cdr', e => e.innerText) === await p.evaluate(() => L[L.length - 1].ref), 'sort: oldest first');
  await p.close(); }

// ---------- 2. detail, back button, timeline per stage, copy ----------
{ const p = await open(A, { lang: 'en' }); await tab1(p);
  await p.evaluate(() => { CS.q = ''; CS.sort = 'new'; cdList(); });
  await p.evaluate(r => { CS.q = r; cdList(); }, refs.flow); await sleep(200);
  await p.click('#cdls .cdo'); await p.waitForFunction(r => C.ref === r && !CS.loading && C.full, { timeout: 15000 }, refs.flow); await sleep(300);
  ok(await p.evaluate(() => $('v1').classList.contains('cd-open')), 'detail: phone shows the detail screen');
  ok((await txt(p, '#cdRef')) === refs.flow, 'detail: header shows the reference');
  ok(!(await p.evaluate(() => $('lst').offsetParent !== null)), 'detail: list is hidden on the phone detail screen');
  ok(await p.$eval('#cdt .st.c h4', e => e.innerText) === 'Reviewed', 'timeline: TRIAGED shows Reviewed as current');
  ok(/Current step/.test(await txt(p, '#cdt .st.c')) && await p.$eval('#cdt .st.c i svg', e => !!e), 'timeline: current stage has text and icon');
  ok(await count(p, '#cdt .st') === 6, 'timeline: six stages');
  ok(await p.evaluate(() => history.state && history.state.ssCase), 'detail: history entry pushed for the phone Back button');
  await p.goBack(); await sleep(400);
  ok(await p.evaluate(() => !$('v1').classList.contains('cd-open')), 'detail: phone Back closes the detail');
  ok(await p.evaluate(() => $('lst').offsetParent !== null), 'detail: list visible again after Back');
  await p.evaluate(r => cdOpenCase(r), refs.flow); await sleep(800);
  await p.evaluate(() => navigator.clipboard.writeText = async t => { window.__copied = t; });
  await p.click('.cdcp2'); await sleep(200); ok(await p.evaluate(r => window.__copied === r, refs.flow), 'copy: reference copied');
  ok(/Reference copied/.test(await txt(p, '#toast')), 'copy: success message shown');
  await p.evaluate(() => { navigator.share = async d => { window.__shared = d; }; });
  await p.evaluate(() => [...document.querySelectorAll('#cdh .cdrow button')][0].click()); await sleep(200);
  const sh = await p.evaluate(() => window.__shared);
  ok(sh && Object.keys(sh).join() === 'text' && sh.text.includes(refs.flow) && !/Vazirabad|Water supply|Nanded/.test(sh.text), 'share: text only, reference and stage, no place or description: ' + JSON.stringify(sh));
  // every stage by the staff API
  for (const [st, name] of [['IN_PROGRESS', 'Under investigation'], ['RESOLVED', 'Resolved']]) {
    await setSt(refs.flow, st); await p.evaluate(() => sync().then(render)); await sleep(1500);
    ok(await p.$eval('#cdt .st.c h4', e => e.innerText).catch(() => '') === name, 'timeline: ' + st + ' shows ' + name);
    ok(await p.evaluate(() => [...document.querySelectorAll('#cdt .st')].filter(e => e.classList.contains('d')).length) === (st === 'RESOLVED' ? 5 : 3), 'timeline: done stages for ' + st);
    ok(/Stage (4|6) of 6/.test(await txt(p, '#cdh .cdsr')), 'detail: stage number for ' + st); }
  ok(await p.evaluate(() => C.status === 'RESOLVED') && (await txt(p, '#cda')).includes('Was your problem solved?'), 'confirm: question shown for RESOLVED');
  await p.close(); }

// ---------- 3. confirm resolution ----------
{ const p = await open(A, { lang: 'en' }); await tab1(p); await openRef(p, refs.flow);
  const dis = await p.$eval('#cda .cdcf button', e => e.disabled); ok(!dis, 'confirm: Yes button enabled online');
  const yes = await p.evaluate(() => [...document.querySelectorAll('#cda .cdcf button')].map(b => b.innerText));
  ok(yes[0].includes('Yes, it is solved') && yes[1].includes('No, it is not solved') && /closes the complaint/.test(await txt(p, '#cda')) && /reopened/.test(await txt(p, '#cda')), 'confirm: both choices say what they do');
  await p.evaluate(() => document.querySelectorAll('#cda .cdcf button')[0].click()); await sleep(200);
  ok(/Confirm that your problem is solved/.test(await txt(p, '#cda')), 'confirm: confirmation sentence');
  let posts = 0; p.on('request', r => { if (/confirm-resolution/.test(r.url())) posts++; });
  await p.evaluate(() => { const b = $('cdgo'); b.click(); b.click(); }); await sleep(1800);
  ok(posts === 1, 'confirm: a double tap sends once (' + posts + ')');
  ok(await stOf(refs.flow, A) === 'CITIZEN_SATISFIED', 'confirm: server status is CITIZEN_SATISFIED');
  ok(/Solved, you confirmed/.test(await txt(p, '#cdh')) && /Thank you. We have closed/.test(await txt(p, '#cda')), 'confirm: success shown in text');
  await p.close(); }

// ---------- 4. dispute ----------
{ const p = await open(A, { lang: 'en' }); await tab1(p); await openRef(p, refs.dispute);
  let posts = 0; p.on('request', r => { if (/\/dispute$/.test(r.url())) posts++; });
  await p.evaluate(() => document.querySelectorAll('#cda .cdcf button')[1].click()); await sleep(200);
  await p.click('#cdnext'); await sleep(100); ok(/at least 3/.test(await txt(p, '#cdsh')), 'dispute: reason is required');
  await p.type('#cdwhy', 'It broke again the next day'); ok(/\d+ characters left/.test(await txt(p, '#cdcnt')), 'dispute: characters left shown');
  await p.evaluate(() => { CS.off = true; cdActs(); }); await sleep(100);
  ok(await p.$eval('#cdnext', e => e.disabled) && /internet/.test(await txt(p, '#cda')), 'dispute: disabled with a reason while offline');
  ok(await p.$eval('#cdwhy', e => e.value) === 'It broke again the next day', 'dispute: input kept');
  await p.evaluate(() => { CS.off = false; cdActs(); });
  await p.click('#cdnext'); await sleep(150); ok(/Reopen this complaint/.test(await txt(p, '#cda')), 'dispute: confirmation step');
  await p.evaluate(() => { const b = $('cdgo'); b.click(); b.click(); }); await sleep(2000);
  ok(posts === 1, 'dispute: a double tap sends once (' + posts + ')');
  ok(await stOf(refs.dispute, A) === 'DISPUTED_REOPENED', 'dispute: server status DISPUTED_REOPENED');
  ok(/Disputed, reopened/.test(await txt(p, '#cdh')) && await p.$eval('#cdh .cdbad svg', e => !!e), 'dispute: case shows Disputed in text and icon');
  ok(/reopened and sent to senior officers/.test(await txt(p, '#cda')), 'dispute: success state');
  // failure keeps the input
  const p2 = await open(A, { lang: 'en', hook: r => { if (/\/dispute$/.test(r.url())) { r.respond({ status: 500, contentType: 'application/json', body: '{"detail":"x"}' }); return true; } return false; } });
  await setSt(refs.dispute, 'RESOLVED'); await tab1(p2); await openRef(p2, refs.dispute);
  await p2.evaluate(() => document.querySelectorAll('#cda .cdcf button')[1].click()); await sleep(150); await p2.type('#cdwhy', 'Still not fixed at all');
  await p2.click('#cdnext'); await sleep(150); await p2.evaluate(() => $('cdgo').click()); await sleep(1000);
  ok(/could not reopen/.test(await txt(p2, '#cda')) && await p2.$eval('#cdwhy', e => e.value) === 'Still not fixed at all', 'dispute: failure message and the typed reason is kept');
  await p2.close(); await p.close(); }

// ---------- 5. photos and lightbox ----------
const imgFn = () => { const c = document.createElement('canvas'); c.width = 320; c.height = 240; const x = c.getContext('2d'); for (let i = 0; i < 4000; i++) { x.fillStyle = `rgb(${Math.random() * 255 | 0},${Math.random() * 255 | 0},${Math.random() * 255 | 0})`; x.fillRect(Math.random() * 320, Math.random() * 240, 20, 20); } return new Promise(r => c.toBlob(b => r(new File([b], 'a.png', { type: 'image/png' })), 'image/png')); };
{ const p = await open(A, { lang: 'en' }); await tab1(p); await openRef(p, refs.normal);
  ok(await count(p, '#cdp .cdpb') === 0 && /No photos/.test(await txt(p, '#cdp')), 'photos: empty state');
  await p.evaluate(async f => { const file = await f(); const dt = new DataTransfer(); dt.items.add(file); const i = $('cdfile'); i.files = dt.files; i.dispatchEvent(new Event('change')); }, `${imgFn}`.length ? undefined : undefined).catch(() => {});
  await p.evaluate(`(async()=>{const f=(${imgFn.toString()});const file=await f();const dt=new DataTransfer();dt.items.add(file);const i=$('cdfile');i.files=dt.files;i.dispatchEvent(new Event('change'))})()`);
  await sleep(2500);
  ok(await count(p, '#cdp .cdpb') === 1, 'photos: uploaded photo appears (' + (await txt(p, '#cdp')).replace(/\n/g, ' ') + ')');
  ok(await p.$eval('#cdp .cdpb img', e => e.alt.length > 3), 'photos: alt text');
  await p.click('#cdp .cdpb'); await sleep(500);
  ok(await count(p, '.cdlb') === 1 && await p.evaluate(() => document.querySelector('.cdlb').getAttribute('aria-modal') === 'true'), 'lightbox: opens as a modal dialog');
  ok(await p.evaluate(() => document.querySelector('.cdlb').contains(document.activeElement)), 'lightbox: focus inside');
  await p.keyboard.press('Tab'); await p.keyboard.press('Tab'); ok(await p.evaluate(() => document.querySelector('.cdlb').contains(document.activeElement)), 'lightbox: focus is trapped');
  await p.keyboard.press('Escape'); await sleep(200);
  ok(await count(p, '.cdlb') === 0 && await p.evaluate(() => document.activeElement.classList.contains('cdpb')), 'lightbox: Esc closes and focus returns to the photo');
  ok(await p.evaluate(() => !JSON.stringify(Object.keys(localStorage)).includes('photo') && !Object.keys(localStorage).some(k => /exif|gps/i.test(k))), 'photos: nothing about photos in localStorage');
  await p.close(); }

// ---------- 6. questions (the server has the agents off, so the answers are mocked) ----------
{ const Q = [{ factor: 'danger', text: 'Can this hurt someone right now? Please describe the danger.' }, { factor: 'people_affected', text: 'About how many homes or people are affected?' }, { factor: 'duration', text: 'Since when has this problem been there?' }];
  let posted = null;
  const hook = r => { const u = r.url(); if (/assessor\/.*\/questions/.test(u)) { r.respond({ status: 200, contentType: 'application/json', body: JSON.stringify({ questions: Q }) }); return true; }
    if (/assessor\/.*\/answers/.test(u)) { posted = JSON.parse(r.postData()); r.respond({ status: 200, contentType: 'application/json', body: '{"received":true,"urgent_help":null}' }); return true; } return false; };
  const p = await open(A, { lang: 'en', hook }); await tab1(p); await openRef(p, refs.normal); await sleep(500);
  ok(await count(p, '#cdq .cdqq') === 3 && /0 of 3 answered/.test(await txt(p, '#cdq')), 'questions: three questions, 0 of 3 answered');
  ok(await p.$eval('#cdq1', e => e.tagName === 'INPUT' && e.getAttribute('inputmode') === 'numeric') && await count(p, '#cdq .cdyn') === 1, 'questions: input type follows the question (yes/no, number, text)');
  await p.evaluate(() => document.querySelector('#cdq .cdyb').click()); await p.type('#cdq1', '20'); await sleep(100);
  ok(/2 of 3 answered/.test(await txt(p, '#cdq')), 'questions: 2 of 3 answered');
  await p.evaluate(() => [...document.querySelectorAll('#cdq button')].find(b => b.innerText === 'Skip for now').click()); await sleep(100);
  ok(/skipped/.test(await txt(p, '#cdq')), 'questions: skip'); await p.evaluate(() => [...document.querySelectorAll('#cdq button')][0].click());
  await p.evaluate(() => { QZ.val = {}; QZ.yn = {}; qzBox().dataset.sig = ''; qzDraw(); [...document.querySelectorAll('#cdq .btn')][0].click(); }); await sleep(200);
  ok(/at least one question/.test(await txt(p, '#cdq')), 'questions: at least one answer is required');
  await p.type('#cdq2', 'Two days'); await p.evaluate(() => [...document.querySelectorAll('#cdq .btn')][0].click()); await sleep(600);
  ok(posted && posted.answers.duration === 'Two days' && Object.keys(posted.answers).length === 1, 'questions: only answered questions are sent: ' + JSON.stringify(posted));
  ok(/Thank you. Your answers were received/.test(await txt(p, '#cdq')) && /Two days/.test(await txt(p, '#cdq .cdro')), 'questions: answered ones read-only after sending');
  await p.close(); }

// ---------- 7. sensitive case ----------
{ const p = await open(A, { lang: 'en' }); await tab1(p);
  const sensRow = await p.evaluate(r => { const g = L.find(x => x.ref === r); return g && { priv: g.priv, sum: g.sum, sens: g.sens, st: g.status }; }, refs.sens);
  ok(sensRow && sensRow.priv && sensRow.sum === '', 'sensitive: no summary text kept in memory: ' + JSON.stringify(sensRow));
  await p.evaluate(r => { CS.q = r; cdList(); }, refs.sens); await sleep(150);
  const card = await txt(p, '#cdls .cdc'); ok(/Sensitive complaint/.test(card) && /Details are kept private/.test(card) && !/harass|supervisor/i.test(card), 'sensitive: neutral lines in the list');
  const stored = await p.evaluate(() => Object.keys(localStorage).filter(k => k.startsWith('ss_cases:')).map(k => localStorage.getItem(k)).join(''));
  ok(stored.length > 100 && !/harass|supervisor|sexual/i.test(stored), 'sensitive: nothing of its text in the offline copy');
  await openRef(p, refs.sens);
  const d = await txt(p, '#cd'); ok(!/harass|supervisor|Vazirabad|Nanded|Target date|Department/i.test(d) && /kept private/.test(d), 'sensitive: detail shows no text, place, department or target date');
  await p.close(); }

// ---------- 8. offline ----------
{ const p = await open(A, { lang: 'en' }); await tab1(p); await openRef(p, refs.normal);
  await p.setOfflineMode(true); await p.evaluate(() => dispatchEvent(new Event('offline'))); await sleep(300);
  ok(await p.$eval('#cdadd', e => e.disabled) && /internet/.test(await txt(p, '#cdp')), 'offline: Add photo disabled with a reason');
  await p.evaluate(() => { L = []; C = { ...EMPTY }; live = false; CS.open = false; sync().then(render); }); await sleep(1200);
  ok(await count(p, '#cdls .cdc') > 0 && /You are offline/.test(await txt(p, '#cdst')) && /Last updated .*offline/.test(await txt(p, '#cdupd')), 'offline: saved list shown with "Last updated, you are offline"');
  await png(p, '390x844-en-list-offline');
  await p.setOfflineMode(false); await p.close(); }

// ---------- 9. bell notice opens its case while a filter and a search are on ----------
{ const p = await open(A, { lang: 'en' }); await tab1(p);
  await p.evaluate(() => { CS.filter = 'open'; CS.q = 'zzzz'; cdList(); });
  await p.click('#bell'); await sleep(300);
  const target = await p.evaluate(() => { const n = document.querySelector('#nl .nt[data-r]'); return n ? n.dataset.r : ''; });
  ok(!!target, 'bell: notices are made clickable'); await p.evaluate(() => document.querySelector('#nl .nt[data-r]').click()); await sleep(1200);
  ok(await p.evaluate(r => C.ref === r && $('v1').classList.contains('cd-open') && $('cdRef').innerText === r, target), 'bell: tapped notice opens that case although a filter and search hide it');
  await p.close(); }

// ---------- 10. Home contract, the "-" 404, nothing to ask on an empty account ----------
{ reqs.length = 0; const p = await open(Z, { lang: 'en' }); await tab1(p); await sleep(800);
  ok(!reqs.some(r => /assessor/.test(r)), 'questions: no request on an account with no complaints');
  ok(/no complaints yet/.test((await txt(p, '#cdst')).toLowerCase()) && await count(p, '#cdst .btn') === 1, 'empty: explains and offers File a complaint');
  await p.close();
  const q = await open(A, { lang: 'en' }); await q.evaluate(r => { sel = r; go(1); return sync().then(render); }, refs.normal); await sleep(800);
  ok(await q.evaluate(r => C.ref === r && $('v1').classList.contains('cd-open') && !DK, refs.normal), 'contract: sel=ref; go(1); sync(); render() opens the case on a phone');
  await q.close(); }

// ---------- 11. never someone else's case ----------
{ reqs.length = 0; const p = await open(B, { lang: 'en' }); await tab1(p);
  const mine = await count(p, '#cdls .cdc'); ok(mine === 1 && !(await p.evaluate(() => document.body.innerText)).includes(refs.normal), 'two citizens: B sees only own complaint');
  await p.evaluate(r => { sel = r; go(1); return sync().then(render); }, refs.normal); await sleep(800);
  ok(/This complaint is not available/.test(await txt(p, '#cdx')) && !(await txt(p, '#cd')).includes('Garbage'), 'two citizens: A\'s reference shows "not available" for B');
  ok(!reqs.some(r => r.includes('/api/grievances/' + refs.normal)), 'two citizens: B never requested A\'s case from the server');
  ok((await J('GET', '/api/grievances/' + refs.normal, null, B)).s === 404 && (await J('GET', '/api/grievances/' + refs.normal + '/photos', null, B)).s === 404, 'two citizens: the server answers 404 to B');
  await p.evaluate(r => { CS.q = r; cdList(); }, refs.normal); ok(await count(p, '#cdls .cdc') === 0, 'two citizens: a typed foreign reference is matched against the own list only');
  await p.close(); }

// ---------- 12. log-out clears everything, a second person never sees it ----------
{ const p = await open(A, { lang: 'en' }); await tab1(p); await openRef(p, refs.normal);
  await p.evaluate(() => { CS.q = 'abc'; $('cdsearch').value = 'abc'; });
  ok(await p.evaluate(() => Object.keys(localStorage).some(k => k.startsWith('ss_cases:' + uid()))), 'privacy: offline copy is stored under a key with the user id');
  await p.evaluate(() => endSession()); await sleep(500);
  const st = await p.evaluate(() => ({ L: L.length, ls: Object.keys(localStorage).filter(k => k.startsWith('ss_cases:')).length, q: CS.q, ls2: $('cdls').children.length, pu: Object.keys(PU).length, txt: [...$('cd').children].filter(c => c.id !== 'cdbk').map(c => c.innerText).join('').length, open: CS.open }));
  ok(st.L === 0 && st.ls === 0 && st.q === '' && st.ls2 === 0 && st.pu === 0 && st.txt === 0 && !st.open, 'privacy: log-out clears list, open case, cache, search and photos ' + JSON.stringify(st));
  await p.close(); }

// ---------- 13. 360px: long text, Devanagari, large text ----------
for (const lang of ['en', 'hi', 'mr']) {
  const p = await open(A, { w: 360, h: 640, lang }); await tab1(p);
  ok(await p.evaluate(() => document.documentElement.scrollWidth <= innerWidth), `360 ${lang}: list scrolls sideways`);
  for (const r of [refs.long, refs.unbroken]) { await openRef(p, r); ok(await p.evaluate(() => document.documentElement.scrollWidth <= innerWidth), `360 ${lang}: detail of long text scrolls sideways`); await p.evaluate(() => cdCloseNow()); }
  await p.evaluate(() => { document.documentElement.classList.add('a-big', 'a-hc'); }); ok(await p.evaluate(() => document.documentElement.scrollWidth <= innerWidth + 1), `360 ${lang}: large text and high contrast`);
  ok(p.errs.length === 0, `360 ${lang}: errors ${p.errs}`);
  await p.close(); }
{ const p = await open(A, { w: 360, h: 640, lang: 'en' }); await tab1(p); await openRef(p, refs.long);
  ok((await txt(p, '#cdh')).includes('Read more') && await p.$eval('#cdtxt', e => e.classList.contains('clip')), 'long text: 500 characters are cut with Read more'); await p.click('#cdh .cdwrote .sm'); await sleep(150);
  ok(await p.$eval('#cdtxt', e => !e.classList.contains('clip') && e.innerText.length >= 450), 'long text: Read more shows the whole text'); await p.close(); }

// ---------- 14. two-pane desktop ----------
{ const p = await open(A, { w: 1280, h: 800, lang: 'en' }); await tab1(p);
  ok(await p.evaluate(() => { const a = $('lst').getBoundingClientRect(), b = $('cd').getBoundingClientRect(); return a.right <= b.left + 1 && b.width > 400 && a.width > 0; }), 'desktop: list left, detail right');
  await p.click('#cdls .cdo'); await sleep(900); ok(await p.evaluate(() => $('lst').offsetParent !== null && $('cdh').offsetParent !== null), 'desktop: both panes visible after selecting');
  ok(await p.evaluate(() => !history.state || !history.state.ssCase), 'desktop: no history entry (no Back screen)');
  ok(p.errs.length === 0, 'desktop: errors ' + p.errs); await p.close(); }

await browser.close();
console.log(`${checks} checks, ${fails.length} failed`);
process.exit(fails.length ? 1 : 0);
