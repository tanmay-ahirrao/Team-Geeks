/* Track 5: filing a complaint.
   One send pipeline (content-bound idempotency key, one request at a time, plain-words errors, offline queue),
   a review screen, a success screen, dialog behaviour (focus trap, Esc, Back button, inert background),
   line icons, voice states, draft banner, pending list.
   Plain script, no modules. All user text goes in through textContent; the only markup parsed is the escaped
   similar-complaint card produced by similar.js (parsed with DOMParser, not assigned as markup). */
const FILE = (() => {
  const MAX_DESC = 3000, MAX_REC_S = 30;
  const F = (k, v) => {
    let s = (FL[lang] && FL[lang][k]) || FL.en[k] || k;
    if (v) Object.keys(v).forEach(n => { s = s.split('{' + n + '}').join(v[n]); });
    return s;
  };
  const h = (tag, p, ...kids) => {
    const e = document.createElement(tag);
    if (p) Object.keys(p).forEach(k => {
      if (k === 'text') e.textContent = p[k];
      else if (k === 'class') e.className = p[k];
      else if (k.slice(0, 2) === 'on') e.addEventListener(k.slice(2), p[k]);
      else e.setAttribute(k, p[k]);
    });
    kids.flat().forEach(c => { if (c != null) e.appendChild(typeof c === 'string' ? document.createTextNode(c) : c); });
    return e;
  };
  const say = m => { const l = $('live'); if (l) { l.textContent = ''; setTimeout(() => { l.textContent = m; }, 30); } };

  /* ---------- line icons (one style: 24px grid, 2px round stroke, same as the tab icons) ---------- */
  const P = {
    cam: '<path d="M4 8h3l2-3h6l2 3h3v11H4z"/><circle cx="12" cy="13" r="3.5"/>',
    pin: '<path d="M12 21s7-6.2 7-11a7 7 0 10-14 0c0 4.8 7 11 7 11z"/><circle cx="12" cy="10" r="2.5"/>',
    mic: '<rect x="9" y="3" width="6" height="11" rx="3"/><path d="M5 11a7 7 0 0014 0M12 18v3"/>',
    stop: '<rect x="6" y="6" width="12" height="12" rx="2"/>',
    spk: '<path d="M4 9h4l5-4v14l-5-4H4zM16.5 8.5a5 5 0 010 7M19 6a8.5 8.5 0 010 12"/>',
    check: '<path d="M5 12.5l4.5 4.5L19 7"/>',
    copy: '<rect x="9" y="9" width="11" height="11" rx="2"/><path d="M5 15V5a1 1 0 011-1h10"/>',
    back: '<path d="M15 5l-7 7 7 7"/>',
    trash: '<path d="M4 7h16M9 7V4h6v3M6 7l1 13h10l1-13"/>',
    retry: '<path d="M20 11a8 8 0 10-2.3 6M20 4v7h-7"/>',
    close: '<path d="M6 6l12 12M18 6L6 18"/>'
  };
  const ico = (n, sz) => {
    const d = new DOMParser().parseFromString('<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true" focusable="false" width="' + (sz || 20) + '" height="' + (sz || 20) + '">' + P[n] + '</svg>', 'image/svg+xml');
    return document.importNode(d.documentElement, true);
  };
  const setIco = (b, n, label, txt) => {
    b.textContent = ''; b.appendChild(ico(n));
    if (txt) b.appendChild(h('span', { text: ' ' + txt }));
    if (label) b.setAttribute('aria-label', label);
  };
  function icons() {
    setIco($('cam'), 'cam', F('aCam')); setIco($('gps'), 'pin', F('aPin'));
    if (!$('mic').classList.contains('rec')) setIco($('mic'), 'mic', F('aMic'));
    ['chX', 'qfX', 'frX', 'fsX'].forEach(i => { const b = $(i); if (b) setIco(b, 'close', F('aClose')); });
  }

  /* ---------- one idempotency key per pending complaint, bound to its content ---------- */
  const rnd = () => { const a = new Uint8Array(16); (window.crypto || {}).getRandomValues ? crypto.getRandomValues(a) : a.forEach((_, i) => { a[i] = Math.random() * 256; }); return Array.from(a, b => b.toString(16).padStart(2, '0')).join(''); };
  const KK = () => 'ss_idk2:' + uid();
  const sig = o => [o.description || '', o.taluka || '', o.locality || '', o.additional_info || ''].join('\u241f');
  function keyFor(o) {
    let v = null; try { v = JSON.parse(LS.g(KK()) || 'null'); } catch (e) {}
    const s = sig(o);
    if (v && v.k && v.s === s) return v.k;            // same complaint (or a retry of it): same key
    const k = rnd(); LS.s(KK(), JSON.stringify({ s, k })); return k;   // edited into something else, or a new complaint: new key
  }
  function release(k) { let v = null; try { v = JSON.parse(LS.g(KK()) || 'null'); } catch (e) {} if (!v || !k || v.k === k) LS.s(KK(), 'null'); }

  /* ---------- the request, and the queue of unsent reports (one list per account) ---------- */
  const SENT = ['description', 'taluka', 'locality', 'language', 'category_id', 'urgency', 'pincode', 'additional_info', 'is_recurring', 'original'];
  function buildFields(f, join) {
    const o = {};
    if (join) o.join_handle = join;
    o.consent = 'true';
    SENT.forEach(k => { if (f[k] != null && f[k] !== '') o[k] = String(f[k]); });
    return Object.assign(o, locFields());
  }
  function formOf(fields, key, photo) {
    const fd = new FormData();
    Object.keys(fields).forEach(k => fd.append(k, fields[k]));
    fd.append('idempotency_key', key);
    if (photo) fd.append('photo', photo, 'photo.jpg');
    return fd;
  }
  const toData = blob => new Promise((ok, no) => { const r = new FileReader(); r.onload = () => ok(r.result); r.onerror = () => no(r.error); r.readAsDataURL(blob); });
  function fromData(s) {
    const i = s.indexOf(','), bin = atob(s.slice(i + 1)), a = new Uint8Array(bin.length);
    for (let n = 0; n < bin.length; n++) a[n] = bin.charCodeAt(n);
    return new Blob([a], { type: s.slice(5, s.indexOf(';')) });
  }
  /* Reports queued by the earlier version are flat objects. They are converted when read, with every field kept. */
  function upgrade(it, i) {
    if (it.v === 2) return it;
    const { idk, err, ...fields } = it;
    return { v: 2, id: 'old-' + (idk || i), idk: idk || rnd(), fields, photo: null, after: [], state: '' };
  }
  function loadQ(key) {
    try { const q = JSON.parse(localStorage.getItem(key) || '[]'); if (Array.isArray(q)) return { ok: true, list: q.map(upgrade) }; } catch (e) {}
    return { ok: false, list: [] };                    // unreadable or blocked: never write over it
  }
  function saveQ(key, list) {
    try { const s = JSON.stringify(list); localStorage.setItem(key, s); return localStorage.getItem(key) === s; } catch (e) { return false; }
  }
  const readQueue = key => loadQ(key || PK()).list;
  function putItem(key, it) { const q = loadQ(key); const i = q.list.findIndex(x => x.id === it.id); if (!q.ok || i < 0) return false; q.list[i] = it; return saveQ(key, q.list); }
  function dropItem(key, id) { const q = loadQ(key); return q.ok && saveQ(key, q.list.filter(x => x.id !== id)); }
  const clearQueue = key => { try { localStorage.removeItem(key); } catch (e) {} };
  /* Save one report with its photos. Returns false if it could not be stored completely; nothing partial is kept. */
  async function keep(fields, idk, photo, after, ref) {
    if (!tk || uid() === 'anon') return false;         // without an account there is no safe place to put it
    let item;
    try { item = { v: 2, id: rnd(), idk, fields, photo: photo ? await toData(photo) : null, after: await Promise.all((after || []).map(toData)), state: '' }; if (ref) item.ref = ref; }
    catch (e) { return false; }
    const key = PK(), q = loadQ(key);
    if (!q.ok) return false;
    const twin = q.list.find(x => x.idk === idk);
    if (twin) {
      if (JSON.stringify([twin.fields, twin.photo, twin.after]) === JSON.stringify([item.fields, item.photo, item.after])) return true;
      item.idk = rnd();
    }
    q.list.push(item);
    return saveQ(key, q.list);
  }
  function stateFor(status, body, it) {
    const det = body && typeof body.detail === 'string' ? body.detail : '';
    if (status === 409 && det === 'idempotency_key_conflict') return 'conflict';
    if (it.fields.join_handle && [404, 409, 422].includes(status)) return 'join';
    return 'failed';
  }

  /* ---------- sending ---------- */
  let inflight = false;
  const LANGN = { mr: 'Marathi', hi: 'Hindi', en: 'English' };
  async function submit(o) {
    if (inflight) return { kind: 'busy' };
    inflight = true;
    try {
      const f = o.fields, key = keyFor(f), sent = buildFields(f, o.join), fd = formOf(sent, key, o.photo);
      const ctl = new AbortController(), to = setTimeout(() => ctl.abort(), 35000);
      let r;
      try { r = await fetch('/api/grievances/submit', { method: 'POST', headers: { Authorization: 'Bearer ' + tk }, body: fd, signal: ctl.signal }); }
      catch (e) { clearTimeout(to); return { kind: e && e.name === 'AbortError' ? 'timeout' : 'net', key, sent }; }
      clearTimeout(to);
      let j = null; try { j = await r.json(); } catch (e) {}
      if (r.ok) { release(key); return { kind: 'ok', data: j || {} }; }
      const det = j && typeof j.detail === 'string' ? j.detail : '';
      if (r.status === 401) return { kind: 'auth' };
      if (r.status === 429) return { kind: 'wait', secs: Math.max(1, Math.min(300, parseInt(r.headers.get('Retry-After'), 10) || 30)) };
      if (r.status === 413 || r.status === 415) return { kind: 'photo' };
      if (r.status === 409 && det === 'idempotency_key_conflict') { release(key); return { kind: 'conflict' }; }
      if (o.join && [404, 409, 422].includes(r.status)) return { kind: 'join' };
      if (r.status === 422) return { kind: 'invalid', tip: phTip(det) };
      return { kind: 'server' };
    } finally { inflight = false; }
  }
  const errText = r => ({ photo: F('errPhoto'), invalid: r.tip || F('errInvalid'), conflict: F('errConflict'), join: F('joinGone'), server: F('errServer'), net: F('errOffline'), timeout: F('errTimeout'), wait: F('errWait', { s: r.secs }) }[r.kind] || F('errServer'));

  /* ---------- dialogs: focus, trap, Esc, Back button, inert background ---------- */
  const DL = ['chat', 'qf', 'fr', 'fs'], CLOSE = { chat: 'chX', qf: 'qfX', fr: 'frX', fs: 'fsX' };
  const stack = [], opener = {}, open = {};
  let viaPop = false;
  const behind = () => ['main', 'top', 'nav', 'bg'].map(i => $(i)).filter(Boolean);
  const focusables = d => Array.from(d.querySelectorAll('a[href],button,input,select,textarea,[tabindex]:not([tabindex="-1"])')).filter(e => !e.disabled && e.offsetParent !== null);
  function onOpen(d) {
    opener[d.id] = document.activeElement; stack.push(d.id);
    document.body.classList.add('fdlg');
    behind().forEach(e => { try { e.inert = true; } catch (x) {} e.setAttribute('aria-hidden', 'true'); });
    try { history.pushState({ ssd: d.id }, ''); } catch (e) {}
    icons();
    if (d.id === 'qf') { let st = null; try { st = JSON.parse(LS.g(QFK()) || 'null'); } catch (e) {} if (st && !QFI.some(i => i !== 'qt' && $(i).value.trim())) { qfRestore(); const c = $('qd')._fcUp; if (c) c(); } }
    if (d.id === 'chat' || d.id === 'qf') draftBanner(d.id);
    setTimeout(() => { if (!d.contains(document.activeElement)) { const t = d.querySelector('[data-first]') || focusables(d)[0]; if (t) t.focus(); } }, 120);
  }
  function onClose(d) {
    const i = stack.indexOf(d.id); if (i >= 0) stack.splice(i, 1);
    if (d.id === 'fr') ['qf', 'chat'].forEach(x => $(x).classList.remove('hold'));
    if (!stack.length) {
      document.body.classList.remove('fdlg');
      behind().forEach(e => { try { e.inert = false; } catch (x) {} e.removeAttribute('aria-hidden'); });
    }
    const o = opener[d.id]; opener[d.id] = null;
    if (!viaPop && history.state && history.state.ssd === d.id) { viaPop = true; try { history.back(); } catch (e) {} setTimeout(() => { viaPop = false; }, 80); }
    if (o && document.contains(o) && !o.disabled) setTimeout(() => { try { o.focus(); } catch (e) {} }, 60);
  }
  function watch() {
    const mo = new MutationObserver(() => DL.forEach(id => {
      const d = $(id); if (!d) return; const on = d.classList.contains('on');
      if (on && !open[id]) { open[id] = true; onOpen(d); } else if (!on && open[id]) { open[id] = false; onClose(d); }
    }));
    DL.forEach(id => { const d = $(id); if (d) mo.observe(d, { attributes: true, attributeFilter: ['class'] }); });
    addEventListener('popstate', () => {
      if (viaPop) { viaPop = false; return; }
      const top = stack[stack.length - 1]; if (!top) return;
      viaPop = true; const b = $(CLOSE[top]); if (b) b.click(); setTimeout(() => { viaPop = false; }, 80);
    });
    document.addEventListener('keydown', e => {
      const top = stack[stack.length - 1]; if (!top) return;
      const d = $(top);
      if (e.key === 'Escape') {
        if (['lp', 'np', 'auth'].some(i => $(i) && $(i).classList.contains('on'))) return;
        e.preventDefault(); const b = $(CLOSE[top]); if (b) b.click(); return;
      }
      if (e.key === 'Tab' && d.contains(document.activeElement)) {
        const f = focusables(d); if (!f.length) return;
        const first = f[0], last = f[f.length - 1];
        if (e.shiftKey && document.activeElement === first) { e.preventDefault(); last.focus(); }
        else if (!e.shiftKey && document.activeElement === last) { e.preventDefault(); first.focus(); }
      }
    });
    const vv = window.visualViewport;
    const setVh = () => document.documentElement.style.setProperty('--vvh', (vv ? vv.height : innerHeight) + 'px');
    setVh(); if (vv) { vv.addEventListener('resize', setVh); vv.addEventListener('scroll', setVh); } addEventListener('resize', setVh);
  }

  /* ---------- counter, draft banner, pending list ---------- */
  function counter(ta) {
    if (!ta || ta.dataset.fc) return; ta.dataset.fc = '1';
    const p = h('p', { class: 'fct', 'aria-live': 'off' }); ta.parentNode.appendChild(p);
    let over = false;
    const up = () => {
      const n = ta.value.length, o = n > MAX_DESC;
      p.textContent = o ? F('counterOver', { n, max: MAX_DESC }) : F('counter', { n, max: MAX_DESC });
      p.classList.toggle('over', o);
      if (o && !over) say(F('counterOver', { n, max: MAX_DESC })); over = o;
    };
    ta.addEventListener('input', up); up(); ta._fcUp = up;
  }
  const draftSeen = id => id === 'chat'
    ? (MSG.some(m => m.c === 'me') || !!(draft && (draft.tx || draft.description)))
    : QFI.some(i => i !== 'qt' && $(i).value.trim());
  let qfT = null;
  const qfAuto = () => { clearTimeout(qfT); qfT = setTimeout(() => { if ($('qf').classList.contains('on')) qfSave(); }, 500); };   // keeps the quick form text across a reload
  function draftBanner(id) {
    const d = $(id), old = d.querySelector('.fbn'); if (old) old.remove();
    const q = readQueue(); const kids = [];
    if (draftSeen(id)) {
      kids.push(h('div', { class: 'fkeep', role: 'status' }, h('p', { text: F('kept') }), h('p', { class: 'fsm', text: F('photoAgain') }),
        h('button', { type: 'button', class: 'sm', text: F('again'), onclick: () => { startAgain(id); d.querySelector('.fbn') && d.querySelector('.fbn').remove(); draftBanner(id); } })));
    }
    if (q.length) kids.push(pendingBox());
    if (!kids.length) return;
    const box = h('div', { class: 'fbn' }, kids);
    const after = d.querySelector('.ch'); after.parentNode.insertBefore(box, after.nextSibling);
  }
  function startAgain(id) {
    if (id === 'chat') { chatClear(); draft = { tx: '', lc: '' }; hist = []; step = 0; photos = []; chatLang(); }
    else { qfClear(); QFI.forEach(i => { if (i !== 'qt') $(i).value = ''; }); $('qr').checked = false; $('qc').checked = false; qphoto = null; $('qres').textContent = ''; qfR(); $('qd')._fcUp && $('qd')._fcUp(); }
    say(F('again'));
  }
  function goMine() { ['fs', 'fr', 'qf', 'chat'].forEach(i => $(i).classList.remove('on')); go(1); Promise.resolve(sync()).then(render, () => {}); }
  function pendingBox() {
    const key = PK(), box = h('div', { class: 'fpend' }, h('b', { text: F('pendT') }));
    readQueue(key).forEach(it => {
      const desc = it.fields.description || '';
      const btn = (label, fn, extra) => h('button', Object.assign({ type: 'button', class: 'sm', text: F(label), onclick: fn }, extra || {}));
      const again = change => async e => { e.target.disabled = true; change(); it.state = ''; delete it.err; putItem(key, it); await flushPending(); refreshPending(); };
      const note = { conflict: F('stConflict'), join: F('stJoin'), failed: F('stFailed', { n: it.err || '' }) }[it.state] || (it.ref ? F('stPhoto', { ref: it.ref }) : '');
      const acts = [];
      if (it.state === 'conflict') acts.push(btn('checkMine', goMine), btn('sendNew', again(() => { it.idk = rnd(); })));
      else if (it.state === 'join') acts.push(btn('sendAlone', again(() => { delete it.fields.join_handle; })));
      else acts.push(btn('pendRetry', again(() => {})));
      acts.push(btn('pendDel', () => { dropItem(key, it.id); release(it.idk); say(F('pendGone')); refreshPending(); }, { 'aria-label': F('pendDel') + ': ' + desc.slice(0, 30) }));
      box.appendChild(h('div', { class: 'fpi' }, h('span', { class: 'fps', text: desc.slice(0, 90) }), note ? h('span', { class: 'fps ferr', text: note }) : null, acts));
    });
    return box;
  }
  /* A report needs the citizen: show the list now if nothing else is open, else a short notice. */
  function attention() {
    refreshPending(); say(F('qAttention'));
    if (DL.some(i => $(i).classList.contains('on'))) { if (typeof toast === 'function') toast(F('qAttention')); return; }
    const b = $('fsB'); b.textContent = ''; $('fsT').textContent = F('pendT');
    b.append(h('p', { class: 'fsub', role: 'status', 'data-first': '1', tabindex: '-1', text: F('qAttention') }), h('div', { id: 'fsPend' }, pendingBox()));
    $('fs').classList.add('on');
  }
  /* Log out with unsent reports: resolves to 'keep', 'discard' or null (stay signed in). */
  function askLogout(n) {
    return new Promise(done => {
      const prev = document.activeElement;
      const end = v => { wrap.remove(); if (prev && prev.focus) prev.focus(); done(v); };
      const keepB = h('button', { type: 'button', class: 'btn b1', id: 'loKeep', text: F('loKeep'), onclick: () => end('keep') });
      const wrap = h('div', { class: 'fask', onkeydown: e => { if (e.key === 'Escape') { e.stopPropagation(); end(null); } } },
        h('div', { class: 'fcard', role: 'alertdialog', 'aria-modal': 'true', 'aria-labelledby': 'loT' },
          h('p', { id: 'loT', text: F('loAsk', { n }) }), keepB,
          h('button', { type: 'button', class: 'btn', id: 'loDiscard', text: F('loDiscard'), onclick: () => end('discard') }),
          h('button', { type: 'button', class: 'btn', id: 'loStay', text: F('loStay'), onclick: () => end(null) })));
      document.body.appendChild(wrap); keepB.focus();
    });
  }
  function refreshPending() { ['chat', 'qf'].forEach(id => { if ($(id).classList.contains('on')) draftBanner(id); }); const p = $('fsPend'); if (p) { p.textContent = ''; if (readQueue().length) p.appendChild(pendingBox()); } }
  function sent(ref) { const m = F('pendSent') + ' ' + ref; say(m); if (typeof toast === 'function') toast(m); refreshPending(); }

  /* ---------- voice states ---------- */
  let micT = null, micAt = 0;
  function micState(st) {
    const m = $('mic'); let s = $('micS');
    if (!s) { s = h('div', { id: 'micS', class: 'fmic', role: 'status', 'aria-live': 'off' }); $('chat').insertBefore(s, $('chat').querySelector('.cin')); }
    clearInterval(micT);
    if (st === 'rec') {
      m.classList.add('rec'); setIco(m, 'stop', F('micStop')); micAt = Date.now();
      const up = () => { s.textContent = F('micRec', { s: Math.min(MAX_REC_S, Math.floor((Date.now() - micAt) / 1000)), max: MAX_REC_S }); };
      up(); micT = setInterval(up, 1000); say(F('micRec', { s: 0, max: MAX_REC_S }) + ' ' + F('micMax', { max: MAX_REC_S }));
    } else {
      m.classList.remove('rec'); setIco(m, 'mic', F('aMic'));
      const msg = { ask: F('micAsk'), proc: F('micProc'), done: F('micDone'), denied: F('micDenied'), fail: F('micFail'), idle: '' }[st] || '';
      s.textContent = msg; s.classList.toggle('err', st === 'denied' || st === 'fail'); if (msg) say(msg);
    }
  }

  /* ---------- review ---------- */
  function review(spec) {
    const body = $('frB'); body.textContent = ''; $('frT').textContent = F('revT');
    const f = spec.fields; let consent = spec.consent;
    const photos = () => spec.photos() || [];
    const err = h('p', { class: 'ferr', role: 'alert', id: 'frErr' }), sim = h('div', { id: 'frSim' });
    const sendB = h('button', { type: 'button', class: 'btn b1', id: 'frSend', text: F('send') }), backB = h('button', { type: 'button', class: 'btn', id: 'frBack', text: F('edit') });
    const n = f.description.length, over = n > MAX_DESC;
    const locNote = () => !gps ? (f.locality && f.locality !== 'General Area' ? F('locText') : F('locNone')) : (gacc != null && gacc <= LP_WEAK_M && gsrc !== 'MANUAL_PIN' ? F('locGps', { n: Math.round(gacc) }) : F('locWeak'));
    const phWrap = h('div', { class: 'fph' });
    const drawPh = () => {
      phWrap.textContent = ''; const ps = photos();
      if (!ps.length) { phWrap.appendChild(h('p', { class: 'fsm', text: F('revNoPh') })); return; }
      ps.forEach((b, i) => { const im = h('img', { src: URL.createObjectURL(b), alt: F('photoAlt', { n: i + 1 }) }); im.addEventListener('load', () => URL.revokeObjectURL(im.src), { once: true });
        phWrap.appendChild(h('div', { class: 'fth' }, im, h('button', { type: 'button', class: 'sm', 'aria-label': F('rmPhoto', { n: i + 1 }), onclick: () => { spec.removePhoto(i); drawPh(); say(F('rmPhoto', { n: i + 1 })); } }, ico('trash')))); });
    };
    const ck = h('input', { type: 'checkbox', id: 'frCk' }); ck.checked = !!consent;
    ck.addEventListener('change', () => { consent = ck.checked; sendB.disabled = !consent || over; });
    sendB.disabled = !consent || over;
    body.append(
      h('p', { class: 'fsub', text: F('revSub') }),
      h('section', { class: 'fcard' }, h('h3', { text: F('revDesc') }), h('p', { class: 'fdesc', lang: lang, text: f.description }),
        h('p', { class: over ? 'fct over' : 'fct', text: over ? F('counterOver', { n, max: MAX_DESC }) : F('counter', { n, max: MAX_DESC }) })),
      h('section', { class: 'fcard' }, h('h3', { text: F('revLoc') }), h('p', { text: [f.locality, f.taluka].filter(Boolean).join(', ') }), h('p', { class: 'fsm', text: locNote() })),
      h('section', { class: 'fcard' }, h('h3', { text: F('revPh') }), phWrap),
      h('label', { class: 'ck' }, ck, h('span', { text: CT[lang].cons })),
      sim, err, h('div', { class: 'fact' }, backB, sendB));
    drawPh();
    let tm = null;
    const unlock = () => { sendB.disabled = !consent || over; sendB.textContent = F('send'); sendB.removeAttribute('aria-busy'); backB.disabled = false; };
    backB.onclick = () => { clearInterval(tm); $('frX').click(); };
    sendB.onclick = async () => {
      if (sendB.disabled || inflight) return;
      sendB.disabled = true; backB.disabled = true; sendB.textContent = F('sending'); sendB.setAttribute('aria-busy', 'true'); err.textContent = ''; say(F('sending'));
      let join = '';
      try { join = await simCheck(f.description, f.taluka, f.locality, f.category_id, html => { const nd = new DOMParser().parseFromString(html, 'text/html').body.firstElementChild; const c = document.importNode(nd, true); sim.textContent = ''; sim.appendChild(c); sim.appendChild(h('button', { type: 'button', class: 'sm fsimback', text: F('simBack'), onclick: () => { sim.textContent = ''; join = null; unlock(); backB.click(); } })); return c; }); } catch (e) { join = ''; }
      sim.textContent = '';
      if (join === null) return;
      const res = await submit({ fields: f, join, photo: spec.qphoto ? spec.qphoto() : null });
      if (res.kind === 'busy') return;
      if (res.kind === 'ok') { await done(res.data, spec); return; }
      if (res.kind === 'auth') { unlock(); $('fr').classList.remove('on'); sessionEnded(); return; }
      if (res.kind === 'net' || res.kind === 'timeout') {
        const after = spec.from === 'chat' ? photos().slice() : [];
        if (await keep(res.sent, res.key, spec.qphoto ? spec.qphoto() : null, after)) { gclr(); if (after.length) spec.after = null; await offlineDone(spec, res.kind); return; }
        unlock(); sendB.textContent = F('retry'); err.textContent = F('noSave'); say(err.textContent); return;
      }
      err.textContent = errText(res); say(err.textContent);
      if (res.kind === 'conflict') err.appendChild(h('button', { type: 'button', class: 'sm', id: 'frMine', text: F('checkMine'), onclick: goMine }));
      if (res.kind === 'wait') {
        let s = res.secs; sendB.disabled = true; clearInterval(tm);
        tm = setInterval(() => { s -= 1; if (s <= 0) { clearInterval(tm); err.textContent = ''; unlock(); } else err.textContent = F('errWait', { s }); }, 1000);
        backB.disabled = false; sendB.textContent = F('send'); sendB.removeAttribute('aria-busy');
      } else { unlock(); sendB.textContent = F('retry'); if (res.kind === 'photo') phWrap.querySelector('button') && phWrap.querySelector('button').focus(); }
    };
    $(spec.from === 'qf' ? 'qf' : 'chat').classList.add('hold');   // the form stays open underneath, but is not drawn on top of the review
    $('fr').classList.add('on'); setTimeout(() => sendB.focus({ preventScroll: true }), 150);
  }
  /* ---------- success ---------- */
  function clearAfter(spec) {
    if (spec.from === 'qf') { qfClear(); QFI.forEach(i => { if (i !== 'qt') $(i).value = ''; }); $('qr').checked = false; $('qc').checked = false; qphoto = null; $('qres').textContent = ''; if ($('qd')._fcUp) $('qd')._fcUp(); }
    else { chatClear(); draft = { tx: '', lc: '' }; hist = []; step = 0; photos = []; chatLang(); }
  }
  function leave(spec) { $('frX').click(); const src = spec.from === 'qf' ? 'qfX' : 'chX'; setTimeout(() => { if ($(spec.from === 'qf' ? 'qf' : 'chat').classList.contains('on')) $(src).click(); }, 0); }
  async function done(e, spec) {
    const ref = e.reference_no || '';
    if (spec.after) await spec.after(ref);        // sel is set only by "Track this complaint", so My complaints still opens on the list
    try { await sync(); render(); } catch (x) {} gclr();
    const x = XT[lang], notes = [];
    if (e.photo_analysis && !e.photo_analysis.ok) { const tp = phTip((e.photo_analysis.reasons || []).join(' ')); if (tp) notes.push(tp); }
    if (e.urgency_escalated) notes.push(x.esc);
    if (e.recurrence_evaluation) notes.push(e.recurrence_evaluation.raised ? x.recY : x.recN);
    if (e.duplicate_grouping) notes.push(e.duplicate_grouping.joined ? SJ[lang].joined : x.dup);
    clearAfter(spec); leave(spec);
    const b = $('fsB'); b.textContent = ''; $('fsT').textContent = F('okT');
    const refEl = h('div', { class: 'fref mono', id: 'fsRef', 'data-first': '1', tabindex: '-1', text: ref || C.ref });
    const cp = h('button', { type: 'button', class: 'sm', id: 'fsCopy' }, ico('copy'), h('span', { text: ' ' + F('copy') }));
    cp.onclick = async () => {
      const t = refEl.textContent; let ok = false;
      try { await navigator.clipboard.writeText(t); ok = true; } catch (er) { try { const r = document.createRange(); r.selectNodeContents(refEl); const s = getSelection(); s.removeAllRanges(); s.addRange(r); ok = document.execCommand('copy'); } catch (e2) {} }
      cp.lastChild.textContent = ' ' + (ok ? F('copied') : F('copyFail')); say(ok ? F('copied') : F('copyFail')); if (ok) setTimeout(() => { cp.lastChild.textContent = ' ' + F('copy'); }, 2500);
    };
    const tr = h('button', { type: 'button', class: 'btn b1', id: 'fsTrack', text: F('track') }), an = h('button', { type: 'button', class: 'btn', text: F('another') }), hm = h('button', { type: 'button', class: 'btn', text: F('home') });
    tr.onclick = async () => { $('fsX').click(); sel = ref || sel; go(1); await sync(); render(); };
    an.onclick = () => { $('fsX').click(); spec.from === 'qf' ? openQF() : openChat(); };
    hm.onclick = () => { $('fsX').click(); go(0); };
    const parts = [h('div', { class: 'fok' }, ico('check', 28)), h('div', { class: 'flab', text: F('refL') }), refEl, cp,
      e.status_message ? h('p', { class: 'fsm', role: 'status', text: e.status_message }) : null,
      e.incident_token ? h('p', { class: 'fsm' }, F('tokL') + ': ', h('span', { class: 'mono', text: e.incident_token })) : null,
      C.sens ? h('p', { class: 'fsm', text: T[lang].sens }) : null,
      ...notes.map(m => h('p', { class: 'fsm', text: m })),
      h('h3', { text: F('nextT') }), h('p', { class: 'fsm', text: F('nextB') }), h('ol', { class: 'fnext' }, T[lang].stages.map(s => h('li', { text: String(s).replace(/<[^>]+>/g, '') }))),
      h('div', { class: 'fact col' }, tr, an, hm)];
    parts.filter(Boolean).forEach(n => b.appendChild(n));
    $('fs').classList.add('on'); say(F('okT') + '. ' + F('refL') + ' ' + (ref || ''));
  }
  async function offlineDone(spec, why) {
    clearAfter(spec); leave(spec);
    const b = $('fsB'); b.textContent = ''; $('fsT').textContent = F('offT');
    const an = h('button', { type: 'button', class: 'btn', text: F('another') }), hm = h('button', { type: 'button', class: 'btn b1', text: F('home') });
    an.onclick = () => { $('fsX').click(); spec.from === 'qf' ? openQF() : openChat(); }; hm.onclick = () => { $('fsX').click(); go(0); };
    b.append(h('div', { class: 'fok off', 'data-first': '1', tabindex: '-1' }, ico('retry', 28)), h('p', { class: 'fsub', role: 'status', text: why === 'timeout' ? F('errTimeout') : F('errOffline') }), h('p', { class: 'fsm', text: F('offB') }),
      h('div', { id: 'fsPend' }, pendingBox()), h('div', { class: 'fact col' }, hm, an));
    $('fs').classList.add('on'); say(F('offT'));
  }

  function init() {
    $('frX').onclick = () => $('fr').classList.remove('on'); $('fsX').onclick = () => $('fs').classList.remove('on');
    new MutationObserver(() => { if (document.body.classList.contains('wel')) { $('fr').classList.remove('on'); $('fs').classList.remove('on'); } }).observe(document.body, { attributes: true, attributeFilter: ['class'] });
    QFI.forEach(i => $(i).addEventListener('input', qfAuto)); $('qr').addEventListener('change', qfAuto);
    watch(); icons();
    counter($('qd')); setInterval(() => { document.querySelectorAll('#msgs textarea.cx').forEach(counter); }, 800);
    document.addEventListener('visibilitychange', () => { if (!document.hidden) icons(); });
    const lp = $('pill3'); if (lp) lp.addEventListener('click', () => setTimeout(icons, 50));
  }
  return { F, h, ico, setIco, keyFor, release, submit, review, micState, sent, init, refreshPending, keep, formOf, fromData, readQueue, putItem, dropItem, clearQueue, stateFor, attention, askLogout };
})();
if (document.readyState === 'loading') addEventListener('DOMContentLoaded', FILE.init); else FILE.init();
