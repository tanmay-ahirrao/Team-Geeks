// Behaviour smoke test of the citizen page through the real UI: register, file a complaint with the quick form, see it listed,
// switch language, large text / high contrast (kept after reload), open the chat, log out. Prints one JSON line of results.
//   node scripts/track1_smoke.mjs http://127.0.0.1:8765
import puppeteer from 'puppeteer-core';
const base = process.argv[2] || 'http://127.0.0.1:8765';
const b = await puppeteer.launch({ executablePath: process.env.CHROME_PATH || '/tmp/chromium', args: ['--no-sandbox', '--disable-gpu'], headless: 'shell' });
const p = await b.newPage(); await p.setViewport({ width: 390, height: 844 });
const errors = []; p.on('pageerror', e => errors.push(String(e)));
const wait = ms => new Promise(r => setTimeout(r, ms));
const R = {};
await p.evaluateOnNewDocument(() => { if (!sessionStorage.getItem('init')) { localStorage.clear(); localStorage.setItem('ss_lang', 'en'); sessionStorage.setItem('init', '1'); } });
await p.goto(base + '/', { waitUntil: 'networkidle0' }); await wait(800);
R.scripts_ran = await p.evaluate(() => typeof render === 'function' && typeof openLocation === 'function' && typeof extras === 'function' && typeof T === 'object' && typeof LT === 'object');

// register on the welcome screen (v27.3; v27.1 used a sign-in dialog)
await p.evaluate(() => showAuth()); await wait(500);
await p.click('[data-m=reg]');
const u = 'smoke_' + Math.random().toString(36).slice(2, 8);
await p.type('#wlU', u); await p.type('#wlPw', 'Smoke#Test2026x'); await p.type('#wlN', 'Smoke Tester');
await p.click('#wlGo'); await wait(1500);
R.signed_in = await p.evaluate(() => !!tk && !document.body.classList.contains('wel'));

// quick form: needs a second press because the location is unknown (by design)
await p.evaluate(() => openQF()); await wait(400);
await p.type('#qd', 'Water pipe is broken near the main market for two days');
await p.type('#ql', 'Main market road');
await p.click('#qc'); await p.click('#qs'); await wait(1500);
await p.evaluate(() => { if (!document.getElementById('fr').classList.contains('on')) document.getElementById('qs').click(); }); await wait(800);
await p.evaluate(() => document.getElementById('frSend').click()); await wait(3500);   // v27.7: the review screen sits between the form and the send
const saved = await p.evaluate(() => ((document.getElementById('fsRef') || {}).innerText || $('qres').innerText));
const ref = (saved.match(/[A-Z]{2,6}-\d{4}-[A-Z0-9]+/) || [''])[0];
R.complaint_filed = !!ref;
await p.evaluate(() => { const x = document.getElementById('fsX'); x && x.click(); $('qf').classList.remove('on'); go(1); }); await wait(2500);
R.listed_in_my_complaints = !!ref && (await p.evaluate(() => $('lst').innerText)).includes(ref);

// language switch
await p.evaluate(() => go(0)); const enTitle = await p.evaluate(() => $('fileT').textContent);
await p.click('#pill button[data-l="hi"]'); await wait(500);
R.hindi = await p.evaluate(t => document.documentElement.lang === 'hi' && LS.g('ss_lang') === 'hi' && $('fileT').textContent !== t && $('fileT').textContent.length > 0, enTitle);
await p.click('#pill button[data-l="en"]'); await wait(300);

// accessibility toggles survive a reload
await p.evaluate(() => go(3)); await wait(300);
await p.click('#a11yHc'); await p.click('#a11yBig');
await p.reload({ waitUntil: 'networkidle0' }); await wait(800);
R.a11y_kept = await p.evaluate(() => document.documentElement.classList.contains('a-hc') && document.documentElement.classList.contains('a-big'));

// chat opens with the greeting, then log out
await p.evaluate(() => openChat()); await wait(600);
R.chat_greets = await p.evaluate(() => $('msgs').children.length > 0);
await p.evaluate(() => $('chat').classList.remove('on')); await p.evaluate(() => go(3)); await wait(300);
await p.click('#outHere'); await wait(700);
R.logged_out = await p.evaluate(() => !tk && !LS.g('ss_tok'));
R.js_errors = errors;
console.log(JSON.stringify(R));
await b.close();
