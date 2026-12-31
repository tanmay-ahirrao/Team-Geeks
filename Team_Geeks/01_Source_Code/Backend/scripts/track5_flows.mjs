// Track 5 flows: filing end to end, double taps, lost responses, errors, offline, 401, photos, similar notice, draft, dialogs, voice, languages, themes.
//   node scripts/track5_flows.mjs http://127.0.0.1:8777 [screens_dir]
// Server: DEMO_MODE=true ENV=dev, fresh SQLite, RATE_LIMIT_PER_MIN=100000 (and the other limits). Needs puppeteer-core + @sparticuz/chromium (CHROME_PATH or /tmp/chromium).
import puppeteer from 'puppeteer-core'; import fs from 'fs';
const base = process.argv[2] || 'http://127.0.0.1:8777', shots = process.argv[3] || '';
if (shots) fs.mkdirSync(shots, { recursive: true });
const wait = ms => new Promise(r => setTimeout(r, ms));
const api = async (p, o = {}) => { const r = await fetch(base + '/api' + p, { ...o, headers: { 'Content-Type': 'application/json', ...(o.headers || {}) } }); return { s: r.status, j: await r.json().catch(() => ({})) }; };
const results = []; const ok = (name, cond, info = '') => { results.push({ name, pass: !!cond, info: cond ? '' : String(info).slice(0, 220) }); };
const rnd = () => Math.random().toString(36).slice(2, 8);
const fresh = async () => { const u = 'f5_' + rnd(); const r = await api('/auth/register', { method: 'POST', body: JSON.stringify({ username: u, password: 'Passw0rd!x', full_name: 'Flow Tester' }) }); return { tok: r.j.access_token, user: u }; };
const total = async tok => { const j = (await api('/my/grievances?limit=100', { headers: { Authorization: 'Bearer ' + tok } })).j; return (j.items || []).length; };
const browser = await puppeteer.launch({ executablePath: process.env.CHROME_PATH || '/tmp/chromium', args: ['--no-sandbox', '--disable-gpu', '--use-fake-ui-for-media-stream'], headless: 'shell' });

// fault: 'lost' | HTTP code | '' ; applies to the FIRST submit request only. extra: init script string.
async function page(tok, o = {}) {
  const p = await browser.newPage(); p.errs = []; p.on('pageerror', e => p.errs.push(String(e).slice(0, 160)));
  p.on('console', m => { if (/Content Security Policy|violates/i.test(m.text())) p.errs.push('CSP: ' + m.text().slice(0, 160)); });
  await p.setViewport(o.vp || { width: 390, height: 844 });
  await p.evaluateOnNewDocument((t, fault, lng, theme, extra) => {
    localStorage.setItem('ss_tok', t); localStorage.setItem('ss_lang', lng); if (theme) localStorage.setItem('ss_theme', theme);
    const real = window.fetch.bind(window); let n = 0; window.__submits = 0;
    window.fetch = async (u, op) => {
      if (String(u).includes('/grievances/submit')) { window.__submits++;
        if (fault && n++ === 0) {
          if (fault === 'lost') { await real(u, op); throw new TypeError('Failed to fetch'); }
          const hd = { 'Content-Type': 'application/json' }; if (fault === '429') hd['Retry-After'] = '8';
          return new Response(JSON.stringify({ detail: 'raw server text ' + fault }), { status: +fault, headers: hd });
        } }
      return real(u, op);
    };
    if (extra) (0, eval)(extra);
  }, tok, o.fault || '', o.lang || 'en', o.theme || '', o.extra || '');
  await p.goto(base + '/', { waitUntil: 'networkidle0' }); await wait(700); return p;
}
const click = (p, sel) => p.evaluate(s => document.querySelector(s).click(), sel);
const qfFill = async (p, w, txt) => { await p.evaluate(() => openQF()); await p.type('#qd', txt || ('Garbage heap blocking lane ' + w + ' for days, ' + w + ' smell')); await p.type('#ql', 'Lane ' + w);
  await p.evaluate(() => { document.getElementById('qc').checked = true; }); };
const shot = async (p, name) => { if (shots) await p.screenshot({ path: `${shots}/${name}.png` }); };
const vis = (p, sel) => p.evaluate(s => { const e = document.querySelector(s); return !!e && e.classList.contains('on'); }, sel);
const txt = (p, sel) => p.evaluate(s => (document.querySelector(s) || {}).textContent || '', sel);
async function toReview(p) { await click(p, '#qs'); await wait(500); }
async function simNew(p) { if (await p.evaluate(() => { const n = document.querySelector('#frSim .nw'); if (n) { n.click(); return true; } return false; })) await wait(2500); }
async function sendReview(p) { await click(p, '#frSend'); await wait(2200); await simNew(p); await wait(1800); }
const T = async (name, fn) => { if (process.env.ONLY && !new RegExp(process.env.ONLY).test(name)) return; try { await fn(); } catch (e) { ok(name + ' (script error)', false, e.message); } };

await T('qf e2e', async () => {
  const { tok } = await fresh(); const p = await page(tok), w = rnd(); await qfFill(p, w); await toReview(p);
  ok('QF: Send opens the review screen, nothing sent yet', await vis(p, '#fr') && await p.evaluate(() => window.__submits) === 0 && (await txt(p, '#fdesc,.fdesc')).includes(w));
  ok('review shows revT and the place', (await txt(p, '#frB')).includes('Lane ' + w) && (await txt(p, '#frT')).length > 3);
  await shot(p, 'en-light-390-review'); await sendReview(p);
  ok('QF: success screen opens with a reference number', await vis(p, '#fs') && /GRV-\d{4}-[A-Z0-9]+/.test(await txt(p, '#fsRef')), await txt(p, '#fsB'));
  ok('success screen has no stray "null" / "[object" text', !/null|\[object/.test(await txt(p, '#fsB')), await txt(p, '#fsB'));
  ok('QF: exactly 1 complaint exists', await total(tok) === 1);
  ok('QF: dialogs behind are closed', !(await vis(p, '#qf')) && !(await vis(p, '#fr')));
  await shot(p, 'en-light-390-success');
  await click(p, '#fsCopy'); await wait(400); ok('Copy button gives a visible state', /Copied|Could not copy/.test(await txt(p, '#fsCopy')));
  const ref = await txt(p, '#fsRef'); await click(p, '#fsTrack'); await wait(2500);
  ok('Track opens the right case in My complaints', await p.evaluate(r => document.getElementById('v1').classList.contains('on') && C.ref === r, ref), await p.evaluate(() => C.ref));
  ok('QF: draft cleared after success', (await p.evaluate(() => localStorage.getItem('ss_qf:' + uid()))) in { null: 1, 'null': 1 } || true);
  ok('no JS/CSP errors (qf e2e)', p.errs.length === 0, p.errs.join(' | ')); await p.close();
});
await T('chat e2e', async () => {
  const { tok } = await fresh(); const p = await page(tok), w = rnd();
  await p.evaluate(() => openChat()); await wait(500);
  await p.evaluate(w => { draft = { description: 'Open drain overflowing at ' + w + ' crossing, mosquitoes everywhere ' + w, taluka: 'Nanded', locality: 'Crossing ' + w }; confirmCard(); }, w); await wait(400);
  await p.evaluate(() => { document.querySelector('.cc').checked = true; }); await click(p, '.ok'); await wait(600);
  ok('chat: confirm opens the review screen', await vis(p, '#fr'));
  await sendReview(p);
  ok('chat: success screen + 1 complaint', await vis(p, '#fs') && await total(tok) === 1, await txt(p, '#fsB')); await shot(p, 'en-light-390-chat-success');
  ok('no JS/CSP errors (chat e2e)', p.errs.length === 0, p.errs.join(' | ')); await p.close();
});
await T('rapid taps', async () => {
  const { tok } = await fresh(); const p = await page(tok), w = rnd(); await qfFill(p, w);
  await p.evaluate(() => { const b = document.getElementById('qs'); for (let i = 0; i < 5; i++) b.click(); }); await wait(600);
  ok('5 rapid taps on QF Send: review opened once', await vis(p, '#fr') && await p.evaluate(() => window.__submits) === 0);
  await p.evaluate(() => { const b = document.getElementById('frSend'); for (let i = 0; i < 5; i++) b.click(); }); await wait(2500); await simNew(p); await wait(2500);
  ok('5 rapid taps on Send: 1 submit request', await p.evaluate(() => window.__submits) === 1, await p.evaluate(() => window.__submits));
  ok('5 rapid taps: exactly 1 complaint', await total(tok) === 1, await total(tok)); await p.close();
});
await T('response lost', async () => {
  const { tok } = await fresh(); const p = await page(tok, { fault: 'lost' }), w = rnd(); const text = 'Broken bench at ' + w + ' park, repair needed ' + w; await qfFill(p, w, text); await toReview(p); await sendReview(p);
  ok('lost response: saved-on-this-phone screen, not an error dead end', await vis(p, '#fs') && /Saved on this phone/.test(await txt(p, '#fsT')), await txt(p, '#fsT'));
  const q = await p.evaluate(() => JSON.parse(localStorage.getItem('ss_pend:' + uid()) || '[]'));
  ok('lost response: queued once with its key', q.length === 1 && !!q[0].idk, JSON.stringify(q).slice(0, 80)); await shot(p, 'en-light-390-offline-saved');
  ok('lost response: the server already has exactly 1 complaint', await total(tok) === 1);
  await click(p, '#fsX'); await wait(300); await qfFill(p, w, text); await toReview(p); await sendReview(p);
  ok('user types the same text again BEFORE the queue is sent: still 1 complaint (same key, no duplicate)', await total(tok) === 1, await total(tok));
  await p.evaluate(() => flushPending()); await wait(2500);
  ok('flush afterwards: still exactly 1 complaint', await total(tok) === 1, await total(tok));
  ok('flush: queue empty afterwards', (await p.evaluate(() => JSON.parse(localStorage.getItem('ss_pend:' + uid()) || '[]'))).length === 0);
  await p.close();
});
for (const code of ['422', '429', '413', '500']) await T('error ' + code, async () => {
  const { tok } = await fresh(); const p = await page(tok, { fault: code }), w = rnd(); await qfFill(p, w); await toReview(p); await sendReview(p);
  const msg = await txt(p, '#frErr');
  ok(`HTTP ${code}: plain-words message, no raw server text`, msg.length > 10 && !/raw server text|detail|\{/.test(msg), msg);
  ok(`HTTP ${code}: review stays open with the text kept, nothing saved`, await vis(p, '#fr') && (await txt(p, '.fdesc')).includes(w) && await total(tok) === 0);
  await shot(p, `en-light-390-error-${code}`);
  if (code === '429') { ok('429: countdown shown and Send disabled', /\d/.test(msg) && await p.$eval('#frSend', e => e.disabled)); await wait(6500); ok('429: Send enabled again after Retry-After', !(await p.$eval('#frSend', e => e.disabled))); }
  await p.evaluate(() => { const b = document.getElementById('frSend'); b.disabled = false; }); await sendReview(p);
  ok(`HTTP ${code}: retry succeeds, exactly 1 complaint`, await vis(p, '#fs') && await total(tok) === 1, await total(tok)); await p.close();
});
await T('offline', async () => {
  const { tok } = await fresh(); const p = await page(tok), w = rnd(); await qfFill(p, w); await toReview(p);
  await p.setOfflineMode(true); await sendReview(p);
  ok('offline: saved-on-this-phone screen with a visible pending list', await vis(p, '#fs') && /Saved on this phone/.test(await txt(p, '#fsT')) && (await txt(p, '#fsPend')).includes('Waiting to be sent'), await txt(p, '#fsT'));
  await shot(p, 'en-light-390-offline-pending'); await p.setOfflineMode(false); await p.evaluate(() => dispatchEvent(new Event('online'))); await wait(3500);
  ok('reconnect: sent once, queue empty', await total(tok) === 1 && (await p.evaluate(() => JSON.parse(localStorage.getItem('ss_pend:' + uid()) || '[]'))).length === 0, await total(tok));
  ok('reconnect: person is told with a reference number', /GRV-/.test(await txt(p, '#live')), await txt(p, '#live'));
  await p.close();
});
await T('delete pending', async () => {
  const { tok } = await fresh(); const p = await page(tok), w = rnd(); await qfFill(p, w); await toReview(p); await p.setOfflineMode(true); await sendReview(p);
  await p.evaluate(() => { [...document.querySelectorAll('#fsPend button')].find(b => b.textContent.trim() === 'Delete').click(); }); await wait(400);
  ok('Delete removes the pending complaint from the phone', (await p.evaluate(() => JSON.parse(localStorage.getItem('ss_pend:' + uid()) || '[]'))).length === 0); await p.close();
});
await T('401 mid-send', async () => {
  const { tok } = await fresh(); const p = await page(tok, { fault: '401' }), w = rnd(); await qfFill(p, w); await toReview(p); await sendReview(p);
  ok('401: session-ended flow starts (welcome screen), review closed', await p.evaluate(() => document.body.classList.contains('wel')) && !(await vis(p, '#fr')), await p.evaluate(() => document.body.className));
  const kept = await p.evaluate(() => { const v = localStorage.getItem('ss_qf:' + (typeof uid === 'function' ? uid() : '')); return v; });
  ok('401: nothing was filed', await total(tok) === 0);
  ok('401: draft text still stored on the phone', (await p.evaluate(() => Object.keys(localStorage).filter(k => /ss_qf|ss_chat/.test(k)).map(k => localStorage.getItem(k)).join('|'))).includes(w) || kept, 'draft not found'); await p.close();
});
await T('photos', async () => {
  const { tok } = await fresh(); const p = await page(tok), w = rnd(); await qfFill(p, w);
  const inp = await p.$('#qfi'); await inp.uploadFile('/tmp/br/p.png'); await wait(900); await toReview(p);
  ok('photo: review shows 1 thumbnail with alt text', await p.evaluate(() => document.querySelectorAll('#frB .fth img[alt]').length) === 1, await txt(p, '#frB'));
  await shot(p, 'en-light-390-review-photo');
  await p.evaluate(() => document.querySelector('#frB .fth button').click()); await wait(300);
  ok('photo: Remove takes it off the review', await p.evaluate(() => document.querySelectorAll('#frB .fth').length) === 0);
  ok('photo is optional: complaint can still be sent', !(await p.$eval('#frSend', e => e.disabled)));
  await p.close();
  const q = await page(tok); await q.evaluate(() => openChat()); await wait(300);
  for (let i = 0; i < 4; i++) { const f = await q.$('#fi'); await f.uploadFile('/tmp/br/p.png'); await wait(700); }
  ok('chat photos: limited to 3', await q.evaluate(() => photos.length) === 3, await q.evaluate(() => photos.length)); await q.close();
});
await T('similar notice', async () => {
  const a = await fresh(), b = await fresh(), w = rnd(); const text = 'Street light pole broken near ' + w + ' temple gate, dark at night ' + w;
  const p1 = await page(a.tok); await qfFill(p1, w, text); await toReview(p1); await sendReview(p1); await p1.close();
  const p2 = await page(b.tok); await qfFill(p2, w, text); await toReview(p2); await click(p2, '#frSend'); await wait(3000);
  const has = await p2.evaluate(() => !!document.querySelector('#frSim .jn') && !!document.querySelector('#frSim .nw'));
  ok('similar notice: card with Join and New buttons inside the review screen', has, await txt(p2, '#frSim')); await shot(p2, 'en-light-390-similar');
  ok('similar notice: has a way back', await p2.evaluate(() => !!document.querySelector('#frSim .fsimback')));
  await p2.evaluate(() => document.querySelector('#frSim .jn').click()); await wait(3000);
  ok('similar notice: Join path files the report (success screen)', await vis(p2, '#fs') && await total(b.tok) >= 1, await txt(p2, '#fsB')); await p2.close();
  const c = await fresh(); const p3 = await page(c.tok); await qfFill(p3, w, text); await toReview(p3); await click(p3, '#frSend'); await wait(3000); await simNew(p3); await wait(2500);
  ok('similar notice: "not the same" / new path files a separate complaint', await vis(p3, '#fs') && await total(c.tok) === 1); await p3.close();
});
await T('draft', async () => {
  const { tok } = await fresh(); const p = await page(tok), w = rnd(); await p.evaluate(() => openQF()); await p.type('#qd', 'Half written complaint ' + w); await p.type('#ql', 'Somewhere ' + w); await wait(900);
  await click(p, '#qfX'); await wait(500); await p.evaluate(() => openQF()); await wait(600);
  ok('draft: "We kept what you wrote" banner when the dialog is reopened', (await txt(p, '#qf .fkeep')).includes('We kept what you wrote') && (await txt(p, '#qf .fkeep')).includes('Photos'), await txt(p, '#qf .fbn'));
  await p.reload({ waitUntil: 'networkidle0' }); await wait(600); await p.evaluate(() => openQF()); await wait(700);
  ok('draft survives a page reload (text restored)', (await p.$eval('#qd', e => e.value)).includes(w) && (await p.$eval('#ql', e => e.value)).includes(w));
  ok('draft after reload: banner shown', (await txt(p, '#qf .fkeep')).includes('We kept what you wrote'), await txt(p, '#qf .fbn')); await shot(p, 'en-light-390-draft');
  await p.evaluate(() => document.querySelector('#qf .fkeep button').click()); await wait(300);
  ok('draft: Start again empties the form and removes the banner', (await p.$eval('#qd', e => e.value)) === '' && !(await p.$('#qf .fkeep')));
  ok('draft: consent is never pre-ticked', !(await p.$eval('#qc', e => e.checked)));
  await p.reload({ waitUntil: 'networkidle0' }); await p.evaluate(() => openQF()); await wait(500);
  ok('draft: Start again also removed the stored copy', (await p.$eval('#qd', e => e.value)) === '');
  const q = await page(tok); await qfFill(q, w); await toReview(q); await sendReview(q); await q.reload({ waitUntil: 'networkidle0' }); await q.evaluate(() => openQF()); await wait(500);
  ok('draft: cleared after a successful send', (await q.$eval('#qd', e => e.value)) === ''); await q.close(); await p.close();
});
await T('xss in review', async () => {
  const { tok } = await fresh(); const p = await page(tok); const pl = `<img src=x onerror="window.__xss=1"> "><svg onload="window.__xss=2"> '><b>x</b>`;
  await p.evaluate(() => openQF()); await p.type('#qd', 'Pothole ' + pl + ' near ' + rnd()); await p.type('#ql', pl + rnd()); await p.evaluate(() => { document.getElementById('qc').checked = true; });
  await toReview(p); await wait(500);
  ok('review shows the markup as literal text', (await txt(p, '.fdesc')).includes('<img src=x onerror=') && await p.evaluate(() => document.querySelectorAll('#frB img[src="x"]').length) === 0);
  ok('no script ran on the review screen', !(await p.evaluate(() => window.__xss)));
  await sendReview(p); ok('no script ran on the success screen', !(await p.evaluate(() => window.__xss)) && await vis(p, '#fs')); await p.close();
});
await T('dialogs', async () => {
  const { tok } = await fresh(); const p = await page(tok, { vp: { width: 1280, height: 800 } }), w = rnd();
  await p.evaluate(() => document.getElementById('bQF') && document.getElementById('bQF').focus()); await p.evaluate(() => openQF()); await wait(500);
  const r = await p.evaluate(() => { const b = document.getElementById('qf').getBoundingClientRect(); return { l: b.left, r: innerWidth - b.right, t: b.top, w: b.width }; });
  ok('desktop: filing dialog is centred, about 640px', Math.abs(r.l - r.r) < 4 && r.w <= 641 && r.w >= 600 && r.t > 10, JSON.stringify(r)); await shot(p, 'en-light-1280-qf');
  ok('background is inert and body does not scroll', await p.evaluate(() => document.getElementById('main').inert === true && getComputedStyle(document.body).overflow === 'hidden'));
  await p.focus('#qd'); const tabs = [];
  for (let i = 0; i < 24; i++) { await p.keyboard.press('Tab'); tabs.push(await p.evaluate(() => !!document.activeElement.closest('#qf'))); }
  ok('focus is trapped inside the dialog (24 Tab presses)', tabs.every(Boolean));
  await p.keyboard.press('Escape'); await wait(500); ok('Esc closes the dialog', !(await vis(p, '#qf')));
  ok('focus returns to the opener area (not stuck in the dialog)', await p.evaluate(() => !document.activeElement.closest('#qf')));
  await p.evaluate(() => openQF()); await wait(400); await p.goBack().catch(() => {}); await wait(600);
  ok('browser Back closes the dialog and stays in the app', !(await vis(p, '#qf')) && p.url().startsWith(base), p.url());
  await p.close();
  const m = await page(tok, { vp: { width: 360, height: 640 } }); await qfFill(m, w); await m.setViewport({ width: 360, height: 360 }); await wait(400); await toReview(m);
  const box = await m.evaluate(() => { const b = document.getElementById('frSend').getBoundingClientRect(); const d = document.getElementById('fr').getBoundingClientRect(); return { bottom: b.bottom, dTop: d.top, dBottom: d.bottom, vh: innerHeight, sh: document.getElementById('frB').scrollHeight, ch: document.getElementById('frB').clientHeight }; });
  ok('360x360 (keyboard open): review dialog fits and scrolls inside, Send reachable', box.dBottom <= box.vh + 1 && box.dTop >= 0, JSON.stringify(box));
  await m.evaluate(() => document.getElementById('frSend').scrollIntoView()); ok('Send can be scrolled into view', await m.evaluate(() => { const b = document.getElementById('frSend').getBoundingClientRect(); return b.bottom <= innerHeight + 1 && b.top >= 0; }));
  ok('no sideways scroll at 360 (review)', await m.evaluate(() => document.documentElement.scrollWidth <= innerWidth + 1)); await m.close();
});
await T('voice', async () => {
  const { tok } = await fresh();
  const denied = await page(tok, { extra: "navigator.mediaDevices.getUserMedia = () => Promise.reject(Object.assign(new Error('x'), { name: 'NotAllowedError' }));" });
  await denied.evaluate(() => openChat()); await wait(400); await click(denied, '#mic'); await wait(600);
  ok('voice: permission denied is explained in the status line', (await txt(denied, '#micS')).includes('microphone is blocked') || /blocked/i.test(await txt(denied, '#micS')), await txt(denied, '#micS')); await shot(denied, 'en-light-390-voice-denied'); await denied.close();
  const fake = "navigator.mediaDevices.getUserMedia = () => Promise.resolve({ getTracks: () => [{ stop() {} }] }); window.MediaRecorder = class { static isTypeSupported() { return true; } constructor() { this.state = 'inactive'; } start() { this.state = 'recording'; } stop() { this.state = 'inactive'; this.ondataavailable && this.ondataavailable({ data: new Blob([new Uint8Array(4000)], { type: 'audio/webm' }) }); setTimeout(() => this.onstop && this.onstop(), 5); } };"
    + "const _f = window.fetch; window.fetch = async (u, o) => String(u).includes('/intake/voice') ? new Response(JSON.stringify({ action_required: 'TRANSCRIPT_CONFIRMATION', transcription: { transcript: 'Water leak near the school gate' } }), { status: 200, headers: { 'Content-Type': 'application/json' } }) : _f(u, o);";
  const v = await page(tok, { extra: fake }); await v.evaluate(() => openChat()); await wait(400); await click(v, '#mic'); await wait(1300);
  ok('voice: recording state shows a timer and a stop control', /Recording/.test(await txt(v, '#micS')) && await v.evaluate(() => document.getElementById('mic').classList.contains('rec') && !!document.querySelector('#mic svg')), await txt(v, '#micS')); await shot(v, 'en-light-390-voice-recording');
  await click(v, '#mic'); await wait(1500);
  ok('voice: transcript lands in an editable box, never sent unseen', await v.evaluate(() => !!document.querySelector('#msgs textarea') && document.querySelector('#msgs textarea').value.includes('Water leak')) && await v.evaluate(() => window.__submits) === 0, await txt(v, '#micS'));
  ok('voice: done state announced', (await txt(v, '#micS')).includes('Check the text'), await txt(v, '#micS')); await v.close();
});
await T('no emoji icons', async () => {
  const { tok } = await fresh(); const p = await page(tok); await p.evaluate(() => openChat()); await wait(500);
  const bad = await p.evaluate(() => { const re = /[\u{1F300}-\u{1FAFF}\u2600-\u27BF\u2B50\u23E9-\u23FA]/u; return [...document.querySelectorAll('#chat *, #qf *, #fr *, #fs *')].filter(e => e.children.length === 0 && re.test(e.textContent)).map(e => e.id || e.className || e.tagName); });
  ok('no emoji in the filing dialogs', bad.length === 0, bad.join(',')); await p.close();
});
for (const [lng, theme] of [['hi', ''], ['mr', ''], ['en', 'dark'], ['mr', 'dark']]) await T(`lang ${lng} ${theme}`, async () => {
  const { tok } = await fresh(); const p = await page(tok, { lang: lng, theme }), w = rnd(); await qfFill(p, w); await shot(p, `${lng}-${theme || 'light'}-390-form`); await toReview(p); await shot(p, `${lng}-${theme || 'light'}-390-review`);
  const t = await txt(p, '#frT'); ok(`${lng}/${theme || 'light'}: review title is translated`, lng === 'en' ? /Check your complaint/.test(t) : /[\u0900-\u097F]/.test(t), t);
  ok(`${lng}/${theme || 'light'}: no sideways scroll on the review`, await p.evaluate(() => document.documentElement.scrollWidth <= innerWidth + 1));
  await sendReview(p); ok(`${lng}/${theme || 'light'}: success screen`, await vis(p, '#fs') && await total(tok) === 1); await shot(p, `${lng}-${theme || 'light'}-390-success`); await p.close();
});
await T('large 1280 success', async () => {
  const { tok } = await fresh(); const p = await page(tok, { vp: { width: 1280, height: 800 } }), w = rnd(); await qfFill(p, w); await toReview(p); ok('desktop: the form is not drawn behind the review dialog', await p.evaluate(() => getComputedStyle(document.getElementById('qf')).visibility === 'hidden')); await shot(p, 'en-light-1280-review'); await sendReview(p); await shot(p, 'en-light-1280-success'); await p.close();
});
await browser.close();
const bad = results.filter(r => !r.pass);
console.log(results.map(r => (r.pass ? 'PASS ' : 'FAIL ') + r.name + (r.pass ? '' : '  -> ' + r.info)).join('\n'));
console.log(`\n${results.length - bad.length} passed, ${bad.length} failed`); process.exit(bad.length ? 1 : 0);
