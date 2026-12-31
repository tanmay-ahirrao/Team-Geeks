// Offline check: after one visit, the app must open with the network off, and the cache must hold every css/js file of index.html.
//   node scripts/track1_offline.mjs http://127.0.0.1:8765
import puppeteer from 'puppeteer-core';
const base = process.argv[2] || 'http://127.0.0.1:8765';
const b = await puppeteer.launch({ executablePath: process.env.CHROME_PATH || '/tmp/chromium', args: ['--no-sandbox', '--disable-gpu'], headless: 'shell' });
const p = await b.newPage(); const wait = ms => new Promise(r => setTimeout(r, ms));
await p.goto(base + '/', { waitUntil: 'networkidle0' });
await p.evaluate(() => navigator.serviceWorker.ready); await wait(2500);
const r = await p.evaluate(async () => {
  const html = await (await fetch('/')).text();
  const wanted = [...html.matchAll(/(?:href|src)="(\/static\/app\/(?:css|js)\/[^"]+)"/g)].map(m => m[1]);
  const keys = (await (await caches.open((await caches.keys())[0])).keys()).map(k => new URL(k.url).pathname + new URL(k.url).search);
  return { cacheName: (await caches.keys()).join(), wanted: wanted.length, missing: wanted.filter(u => !keys.includes(u)) };
});
await p.setOfflineMode(true);
await p.reload({ waitUntil: 'load' }); await wait(1500);
r.opens_offline = await p.evaluate(() => typeof render === 'function' && !!document.querySelector('#nav button') && document.getElementById('fileT').textContent.length > 0);
console.log(JSON.stringify(r)); await b.close();
