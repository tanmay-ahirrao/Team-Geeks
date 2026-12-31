// node eval/audit/phone.js tokens.json outdir   (server on :8765). Reports content wider than a 390px phone.
const { chromium } = require('playwright'); const fs = require('fs');
const [tokens, out] = [JSON.parse(fs.readFileSync(process.argv[2], 'utf8').trim().split('\n').pop()), process.argv[3]];
const measure = () => {
  const w = 390, clipped = e => { for (let p = e.parentElement; p; p = p.parentElement) if (/(auto|scroll|hidden)/.test(getComputedStyle(p).overflowX) && p !== document.body) return true; return false; };
  const bad = [...document.querySelectorAll('body *')].filter(e => { const r = e.getBoundingClientRect(); return r.width && r.right > w + 1 && !clipped(e); });
  return { wide: document.documentElement.scrollWidth > 391 ? [...document.querySelectorAll("#appPane *")].filter(e => e.scrollWidth > 391 || e.getBoundingClientRect().width > 391).slice(-6).map(e => `${e.tagName}#${e.id}.${String(e.className).slice(0, 50)} w=${Math.round(e.getBoundingClientRect().width)}/${e.scrollWidth} ${e.textContent.trim().slice(0, 30)}`) : undefined, page: document.documentElement.scrollWidth, screen: w, offenders: bad.slice(0, 4).map(e => `${e.tagName}#${e.id}.${String(e.className).slice(0, 40)} right=${Math.round(e.getBoundingClientRect().right)}`) };
};
(async () => {
  const b = await chromium.launch();
  for (const who of ['officer', 'admin', 'worker']) {
    const ctx = await b.newContext({ viewport: { width: 390, height: 844 }, isMobile: true, hasTouch: true });
    await ctx.addInitScript(([k, v]) => sessionStorage.setItem(k, v), [who === 'worker' ? 'workerToken' : 'gr_staff_token', tokens[who]]);
    const p = await ctx.newPage(), errors = [];
    p.on('pageerror', e => errors.push(e.message));
    await p.goto(`http://127.0.0.1:8765/static/${who === 'worker' ? 'worker' : 'staff'}.html`);
    await p.waitForTimeout(1500);
    const shot = async name => { console.log(who, name, JSON.stringify(await p.evaluate(measure))); await p.screenshot({ path: `${out}/${who}_${name}.png` }); };
    if (who === 'worker') await shot('tasks');
    else {
      for (const id of await p.$$eval('#mainTabs .nav-link', n => n.map(x => x.id))) {
        await p.evaluate(i => document.getElementById(i).click(), id); await p.waitForTimeout(1200); await shot(id);
      }
      await p.evaluate(() => { openTab("queue"); }); await p.waitForTimeout(800);
      await p.evaluate(() => loadDetail('GRV-2026-PHONE0001')); await p.waitForTimeout(1500);
      await p.evaluate(() => document.getElementById('detailPanel') && document.getElementById('detailPanel').scrollIntoView()); await shot('case');
    }
    console.log(who, 'js errors:', JSON.stringify(errors));
    await ctx.close();
  }
  await b.close();
})();
