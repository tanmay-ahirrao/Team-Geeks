// Track 2 (v27.3) end-to-end check of the welcome, login and registration screen.
//   node scripts/track2_check.mjs http://127.0.0.1:8765 [docs/track2/screens]
// Needs puppeteer-core and a Chromium (CHROME_PATH, default /tmp/chromium). Prints PASS/FAIL lines; exit code 1 if any fail.
import fs from 'node:fs';
import puppeteer from 'puppeteer-core';
const [base = 'http://127.0.0.1:8765', out = 'docs/track2/screens'] = process.argv.slice(2);
fs.mkdirSync(out, { recursive: true });
const exe = process.env.CHROME_PATH || '/tmp/chromium';
const browser = await puppeteer.launch({ executablePath: exe, args: ['--no-sandbox', '--disable-gpu', '--font-render-hinting=none'], headless: 'shell' });
let fails = 0; const ok = (c, m) => { console.log((c ? 'PASS ' : 'FAIL ') + m); if (!c) fails++; };
const sleep = ms => new Promise(r => setTimeout(r, ms));
const uname = () => 't2_' + Math.random().toString(36).slice(2, 8);
const PW = 'Track2#Pass2026';
const errors = [];

async function open({ w = 390, h = 844, dark = false, lang = 'en', token, user, extra } = {}) {
  const ctx = await browser.createBrowserContext(); const p = await ctx.newPage();
  await p.setViewport({ width: w, height: h });
  await p.emulateMediaFeatures([{ name: 'prefers-color-scheme', value: dark ? 'dark' : 'light' }, { name: 'prefers-reduced-motion', value: 'reduce' }]);
  await p.evaluateOnNewDocument((l, t, u) => { if (!sessionStorage.getItem('_init')) { sessionStorage.setItem('_init', '1'); localStorage.setItem('ss_lang', l); if (t) localStorage.setItem('ss_tok', t); if (u) localStorage.setItem('ss_user', u); } }, lang, token || '', user || '');
  p.routes = []; await p.setRequestInterception(true);
  p.on('request', r => { const m = p.routes.find(x => r.url().includes(x.m)); if (m) r.respond({ status: m.s, contentType: 'application/json', body: JSON.stringify(m.b) }); else r.continue(); });
  p.on('pageerror', e => errors.push(e.message));
  await p.goto(base + '/', { waitUntil: 'networkidle0' });
  return p;
}
const reg = async (u, name = 'T2') => (await (await fetch(base + '/api/auth/register', { method: 'POST', headers: { 'Content-Type': 'application/json' }, body: JSON.stringify({ username: u, password: PW, full_name: name }) })).json());
const vis = (p, sel) => p.$eval(sel, e => !!(e.offsetWidth || e.offsetHeight));
const txt = (p, sel) => p.$eval(sel, e => e.textContent.trim());
const onWelcome = p => p.evaluate(() => document.body.classList.contains('wel') && !document.getElementById('wl').hidden);
const shot = async (p, name, full = true) => { if (full) { const hh = await p.evaluate(() => document.documentElement.scrollHeight), vp = p.viewport(); await p.setViewport({ ...vp, height: Math.max(vp.height, hh) }); await sleep(150); } await p.screenshot({ path: `${out}/${name}.png` }); };
async function login(p, u, pw = PW) { await p.$eval('#wlU', e => e.value = ''); await p.type('#wlU', u); await p.type('#wlPw', pw); await Promise.all([p.waitForFunction(() => !document.body.classList.contains('wel'), { timeout: 15000 }), p.click('#wlGo')]); await sleep(600); }

// 1. Signed-out visitor lands on the welcome screen, nothing of the app is visible
{ const p = await open();
  ok(await onWelcome(p), 'signed out: welcome screen is shown');
  ok(!(await vis(p, 'nav')) && !(await vis(p, '#top')) && !(await vis(p, '#v0')), 'signed out: home, header and bottom navigation are hidden');
  ok((await p.title()) === 'Shikayat Sarathi', 'page title no longer says "Final v1"');
  const labels = await p.evaluate(() => ['wlU', 'wlPw', 'wlN', 'otC'].every(i => document.querySelector(`label[for=${i}]`)));
  ok(labels, 'every field has a visible label');
  const sizes = await p.evaluate(() => [...document.querySelectorAll('#wl button, #wl input, #wl a')].filter(e => e.offsetWidth).map(e => { const r = e.getBoundingClientRect(); return [e.id || e.tagName, Math.round(r.width), Math.round(r.height)]; }).filter(([, w, h]) => h < 44 || w < 44));
  ok(sizes.length === 0, 'all touch targets are at least 44px ' + JSON.stringify(sizes));
  // validation
  await p.click('#wlGo'); ok((await txt(p, '#wlE')).includes('username') && await p.$eval('#wlU', e => e.getAttribute('aria-invalid') === 'true' && document.activeElement === e), 'empty submit: message and focus on username');
  await p.type('#wlU', 'abc'); await p.click('#wlGo'); ok((await txt(p, '#wlE')).includes('password'), 'login without password asks for it');
  await p.click('[data-m=reg]'); await p.$eval('#wlU', e => e.value = ''); await p.type('#wlU', 'a b'); await p.type('#wlPw', 'x'); await p.click('#wlGo');
  ok((await txt(p, '#wlE')).includes('3–40'), 'register: bad username explained');
  await p.$eval('#wlU', e => e.value = ''); await p.type('#wlU', 'valid_name'); await p.click('#wlGo'); ok((await txt(p, '#wlE')).includes('8 characters'), 'register: short password explained');
  ok(await vis(p, '#fN'), 'register shows the name field');
  await p.click('#wlShow'); ok(await p.$eval('#wlPw', e => e.type === 'text'), 'show password reveals it');
  await p.click('#wlShow'); ok(await p.$eval('#wlPw', e => e.type === 'password'), 'hide password hides it again');
  const hs = await p.evaluate(() => document.documentElement.scrollWidth <= innerWidth); ok(hs, 'no sideways scroll on phone');
  await p.close(); }

// 2. Register -> home; reload stays signed in; log out -> welcome; wrong password; login -> home
{ const u = uname(); const p = await open();
  await p.click('[data-m=reg]'); await p.type('#wlN', 'Track Two'); await p.type('#wlU', u); await p.type('#wlPw', PW);
  await Promise.all([p.waitForFunction(() => !document.body.classList.contains('wel'), { timeout: 15000 }), p.click('#wlGo')]); await sleep(600);
  ok(!(await onWelcome(p)) && await vis(p, 'nav') && await vis(p, '#v0'), 'register: lands on home');
  await p.reload({ waitUntil: 'networkidle0' }); ok(!(await onWelcome(p)), 'reload when signed in: stays on home');
  await p.evaluate(() => go(3)); await sleep(200); await p.click('#outHere'); await sleep(400);
  ok(await onWelcome(p) && await p.evaluate(() => !localStorage.getItem('ss_tok')), 'log out: back on the welcome screen, token removed');
  await p.type('#wlU', u); await p.type('#wlPw', 'wrong-password'); await p.click('#wlGo'); await p.waitForFunction(() => document.getElementById('wlE').textContent, { timeout: 8000 });
  ok((await txt(p, '#wlE')).includes('Incorrect'), 'wrong password: plain message'); ok(await p.evaluate(() => !document.getElementById('wlGo').disabled), 'button usable again after a failure');
  await p.$eval('#wlPw', e => e.value = ''); await p.type('#wlPw', PW); await Promise.all([p.waitForFunction(() => !document.body.classList.contains('wel'), { timeout: 15000 }), p.click('#wlGo')]); await sleep(400);
  ok(!(await onWelcome(p)), 'login: lands on home');
  await p.close();
  // duplicate username, in Hindi
  const q = await open({ lang: 'hi' }); await q.click('[data-m=reg]'); await q.type('#wlU', u); await q.type('#wlPw', PW); await q.click('#wlGo'); await q.waitForFunction(() => document.getElementById('wlE').textContent, { timeout: 8000 });
  ok((await txt(q, '#wlE')).includes('पहले से'), 'duplicate username: message in Hindi, not the server English'); await q.close(); }

// 3. Language switch on the welcome screen
{ const p = await open({ lang: 'mr' }); const h1 = await txt(p, '#wlH'); await p.click('#pillW [data-l=en]'); await sleep(200);
  ok((await txt(p, '#wlH')) !== h1 && (await txt(p, '#wlGo')) === 'Log in' && await p.evaluate(() => document.documentElement.lang === 'en' && localStorage.getItem('ss_lang') === 'en'), 'language switch changes all text and is remembered'); await p.close(); }

// 4. Expired token at load -> welcome with a note; no draft claimed
{ const p = await open({ token: 'not.a.valid.token' });
  ok(await onWelcome(p) && !(await p.$eval('#wlBan', e => e.hidden)), 'invalid/expired token at load: welcome with a notice'); ok(!(await txt(p, '#wlBanT')).includes('saved'), 'no draft: notice does not claim one was saved'); await p.close(); }

// 5. Session ends while sending a chat message: text and conversation kept, login resumes the chat
{ const u = uname(), r = await reg(u); const p = await open({ token: r.access_token, user: u });
  await p.evaluate(() => openChat()); await sleep(500);
  p.routes.push({ m: '/api/intake/chat', s: 401, b: { detail: 'Invalid token' } });
  const msg = 'Water pipe is leaking near the school in Nanded'; await p.type('#inp', msg); await p.click('#snd'); await p.waitForFunction(() => document.body.classList.contains('wel'), { timeout: 8000 });
  ok(await onWelcome(p) && (await txt(p, '#wlBanT')).includes('saved'), 'session ended mid-chat: welcome, with a note that the work is saved');
  ok((await p.$eval('#wlU', e => e.value)) === u, 'username is filled in again');
  ok(await p.evaluate(() => !document.getElementById('chat').classList.contains('on')), 'chat sheet closed behind the welcome screen'); await shot(p, 'expired-phone-en-light');
  p.routes.length = 0; await p.reload({ waitUntil: 'networkidle0' });
  ok(await onWelcome(p) && (await txt(p, '#wlBanT')).includes('saved'), 'after a reload the notice is still there');
  await login(p, u);
  await sleep(600);
  ok(await p.evaluate(() => document.getElementById('chat').classList.contains('on')), 'after login the chat opens again');
  ok((await p.$eval('#inp', e => e.value)) === msg, 'the refused message is back in the box');
  ok(await p.evaluate(() => /reopened|पुन्हा उघडली|फिर से/.test(document.getElementById('msgs').textContent) || document.querySelectorAll('#msgs .m').length > 0), 'the conversation is back');
  await p.close(); }

// 6. Session ends while sending the quick form: fields kept, consent not pre-ticked
{ const u = uname(), r = await reg(u); const p = await open({ token: r.access_token });
  await p.evaluate(() => openQF()); await sleep(500); await p.type('#qd', 'Street light not working for a week'); await p.type('#ql', 'Near bus stand'); await p.click('#qc');
  p.routes.push({ m: '/api/grievances/submit', s: 401, b: { detail: 'x' } }); await p.click('#qs'); await sleep(500); await p.evaluate(() => document.getElementById('frSend').click());   // v27.7: Send is on the review screen
  await p.waitForFunction(() => document.body.classList.contains('wel'), { timeout: 8000 });
  ok(await onWelcome(p), 'session ended while sending the form: welcome screen'); p.routes.length = 0;
  await login(p, u); await sleep(500);
  ok(await p.evaluate(() => document.getElementById('qf').classList.contains('on') && document.getElementById('qd').value.startsWith('Street light') && document.getElementById('ql').value === 'Near bus stand'), 'form reopens with the text kept');
  ok(await p.evaluate(() => !document.getElementById('qc').checked), 'consent box is not ticked for the person'); await p.close(); }

// 7. Somebody else logs in after an expiry: nothing of the first person is shown
{ const u1 = uname(), u2 = uname(), r1 = await reg(u1); await reg(u2); const p = await open({ token: r1.access_token });
  await p.evaluate(() => openQF()); await sleep(400); await p.type('#qd', 'Private text of the first person'); p.routes.push({ m: '/api/grievances/submit', s: 401, b: {} });
  await p.evaluate(() => sessionEnded()); await sleep(300); p.routes.length = 0; await p.$eval('#wlU', e => e.value = ''); await login(p, u2); await sleep(500);
  ok(await p.evaluate(() => document.getElementById('qd').value === '' && !document.getElementById('qf').classList.contains('on')), 'different person: no draft carried over'); await p.close(); }

// 8. Two-step staff sign-in (mocked server answers) and hand-off to the staff page
{ const p = await open(); await p.evaluate(() => { const o = Storage.prototype.setItem; Storage.prototype.setItem = function (k, v) { if (k === 'gr_staff_token') window.name = 'handoff:' + v; return o.call(this, k, v); }; });
  p.routes.push({ m: '/api/auth/login/verify', s: 400, b: { detail: 'invalid_or_expired_code' } }, { m: '/api/auth/login/resend', s: 200, b: { sent: true, email_masked: 'a***@g***.com', resend_after: 2 } },
    { m: '/api/auth/login', s: 200, b: { mfa_required: true, mfa_token: 'mt', email_masked: 'a***@g***.com', expires_in: 600, resend_after: 2 } });
  await p.type('#wlU', 'officer1'); await p.type('#wlPw', 'whatever1'); await p.click('#wlGo'); await p.waitForFunction(() => !document.getElementById('wlO').hidden, { timeout: 8000 });
  await sleep(200); ok((await txt(p, '#otP')).includes('a***@g***.com') && (await txt(p, '#otP')).includes('10'), 'code step names the masked address and the 10 minutes');
  ok(await p.$eval('#otC', e => document.activeElement === e && e.autocomplete === 'one-time-code'), 'code field is focused and marked as a one-time code');
  ok(await p.$eval('#otRe', e => e.disabled && /\d/.test(e.textContent)), 'resend is disabled with a countdown'); await shot(p, 'otp-phone-en-light');
  await p.type('#otC', '12'); await p.click('#otGo'); ok((await txt(p, '#otE')).includes('6'), 'short code: asks for 6 digits');
  await p.type('#otC', '3456'); await p.click('#otGo'); await p.waitForFunction(() => document.getElementById('otE').textContent.includes('wrong'), { timeout: 5000 }).catch(() => {});
  ok((await txt(p, '#otE')).includes('wrong or has expired'), 'wrong code: plain message');
  await sleep(2300); ok(await p.$eval('#otRe', e => !e.disabled), 'resend becomes available after the countdown');
  await p.click('#otRe'); await sleep(400); ok(await p.$eval('#otRe', e => e.disabled), 'resend restarts the countdown');
  await p.click('#otBk'); ok(!(await vis(p, '#wlO')) && await vis(p, '#wlForm'), 'back returns to the password step');
  p.routes.length = 0; p.routes.push({ m: '/api/auth/login', s: 200, b: { access_token: 'staff.tok.en', user: { role: 'OFFICER' } } });
  await p.$eval('#wlPw', e => e.value = ''); await p.type('#wlPw', 'whatever1');
  await Promise.all([p.waitForNavigation({ timeout: 8000 }).catch(() => {}), p.click('#wlGo')]); await sleep(600);
  ok(p.url().endsWith('/staff') && await p.evaluate(() => window.name === 'handoff:staff.tok.en') && await p.evaluate(() => !localStorage.getItem('ss_tok')), 'staff account: handed to /staff, no citizen session created'); await p.close(); }

// 9. Offline and server down
{ const p = await open(); await p.setOfflineMode(true); await p.evaluate(() => dispatchEvent(new Event('offline'))); await sleep(200);
  ok(!(await p.$eval('#wlBan', e => e.hidden)) && (await txt(p, '#wlBanT')).includes('offline'), 'offline: notice shown'); await shot(p, 'offline-phone-en-light');
  await p.type('#wlU', 'abc'); await p.type('#wlPw', 'abcdefgh'); await p.click('#wlGo'); ok((await txt(p, '#wlE')).includes('offline'), 'offline: login says so instead of failing silently');
  await p.close();
  const q = await open({ extra: 1 }).catch(() => null); if (q) await q.close();
  const ctx = await browser.createBrowserContext(), d = await ctx.newPage(); await d.setRequestInterception(true); d.on('request', r => r.url().includes('/api/health') ? r.abort() : r.continue());
  await d.goto(base + '/', { waitUntil: 'networkidle0' }); await sleep(300);
  ok(!(await d.$eval('#wlBan', e => e.hidden)) && !(await d.$eval('#wlRetry', e => e.hidden)), 'server unreachable: notice with a Try again button'); await shot(d, 'server-down-phone-en-light'); await d.close(); }

// 10. Narrow phone, large text, no sideways scroll
{ const p = await open({ w: 320, h: 640, lang: 'mr' }); await p.evaluate(() => { A11Y.big = true; applyA11y(); });
  ok(await p.evaluate(() => document.documentElement.scrollWidth <= innerWidth + 1), '320px wide with large text: no sideways scroll'); await shot(p, 'login-320-largetext-mr-light'); await p.close(); }

// 11. Screens
for (const [dev, w, h] of [['phone', 390, 844], ['tablet', 768, 1024], ['desktop', 1280, 800]])
  for (const dark of [false, true]) for (const lang of ['en', 'hi', 'mr']) {
    const p = await open({ w, h, dark, lang }); await shot(p, `login-${dev}-${lang}-${dark ? 'dark' : 'light'}`, dev !== 'desktop');
    if (lang === 'en' && !dark) { await p.click('[data-m=reg]'); await p.click('#wlGo'); await shot(p, `register-error-${dev}-en-light`, dev !== 'desktop'); }
    await p.close(); }
ok(errors.length === 0, 'no JavaScript errors on any screen ' + JSON.stringify(errors.slice(0, 3)));
await browser.close(); console.log(fails ? `${fails} FAILED` : 'ALL PASSED'); process.exit(fails ? 1 : 0);
