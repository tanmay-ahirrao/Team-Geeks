(() => {
  const $ = id => document.getElementById(id);
  let token = sessionStorage.getItem('workerToken');
  const el = (tag, cls, text) => { const e = document.createElement(tag); if (cls) e.className = cls; if (text) e.textContent = text; return e; };
  const free = e => { e.setAttribute('translate', 'no'); return e; };   // people's own words: never run through the UI dictionary
  let canTranslate = false;
  let sendLocation = false;
  function translateButton(t, what, label) {
    const box = el('div', 'mb-2'), out = el('div', 'mt-1');
    const b = el('button', 'btn btn-sm btn-outline-secondary', label); b.type = 'button';
    b.onclick = async () => {
      say(''); b.disabled = true;
      try { I18N.showTranslation(out, await (await call(`/field/tasks/${t.id}/translate`, { method: 'POST', headers: { 'Content-Type': 'application/json' }, body: JSON.stringify({ what, target: I18N.lang }) })).json()); }
      catch (e) { say(e.message); }
      b.disabled = false;
    };
    box.append(b, out);
    return box;
  }
  const say = text => { $('msg').textContent = text || ''; $('msg').classList.toggle('d-none', !text); };

  async function call(path, opts = {}) {
    const headers = { ...(opts.headers || {}) };
    if (token) headers.Authorization = 'Bearer ' + token;
    const r = await fetch('/api' + path, { ...opts, headers });
    if (r.status === 401) { token = null; sessionStorage.removeItem('workerToken'); $('login').classList.remove('d-none'); $('list').replaceChildren(); }
    if (!r.ok) { const b = await r.json().catch(() => ({})); throw new Error(typeof b.detail === 'string' ? b.detail : 'Could not do that. Check your entry and try again.'); }
    return r;
  }
  const act = fn => async () => { say(''); try { await fn(); await load(); } catch (e) { say(e.message); } };

  async function load() {
    const { items, translate, photo_location } = await (await call('/field/tasks')).json();
    canTranslate = translate;
    sendLocation = photo_location;
    $('login').classList.add('d-none');
    $('list').replaceChildren(...(items.length ? items.map(card) : [el('p', 'text-muted', 'No tasks right now.')]));
  }

  // Asked only when the server's photo checks are on. A refusal is sent as such; the upload still goes through.
  function addLocation(f) {
    if (!sendLocation) return Promise.resolve();
    return new Promise(done => {
      if (!navigator.geolocation) return done();
      navigator.geolocation.getCurrentPosition(
        p => { f.append('lat', p.coords.latitude); f.append('lon', p.coords.longitude); f.append('accuracy', p.coords.accuracy); done(); },
        e => { if (e.code === 1) f.append('location_denied', 'true'); done(); },
        { enableHighAccuracy: true, timeout: 10000, maximumAge: 60000 });
    });
  }

  function card(t) {
    const c = el('div', 'card p-3 mb-3');
    c.append(el('div', 'fw-bold', t.token || t.reference_no), el('div', 'small text-muted', `${t.category || ''} · ${t.locality || ''}, ${t.taluka || ''} · due ${new Date(t.due_at).toLocaleDateString()}`),
      free(el('p', 'mt-2 mb-2 text-break', t.complaint)));
    if (canTranslate) c.append(translateButton(t, 'complaint', 'Translate complaint'));
    if (t.dispute) {
      const d = el('div', 'alert alert-warning py-2');
      d.append(el('div', 'fw-bold', 'The citizen disputed this job'), el('div', 'small', new Date(t.dispute.at).toLocaleString()),
        t.dispute.reason ? free(el('div', 'text-break', t.dispute.reason)) : el('div', '', 'The reason is not shown. Ask your officer.'));
      if (canTranslate && t.dispute.reason) d.append(translateButton(t, 'dispute', 'Translate reason'));
      c.append(d);
    }
    if (t.note && (t.status === 'SENT_BACK' || t.status === 'DONE')) {
      const n = el('div', 'alert py-2 ' + (t.status === 'SENT_BACK' ? 'alert-danger' : 'alert-secondary'));
      n.append(el('div', 'fw-bold', t.status === 'SENT_BACK' ? 'Sent back' : 'Your note'), free(el('div', 'text-break', t.note)));
      if (canTranslate) n.append(translateButton(t, 'note', 'Translate note'));
      c.append(n);
    }
    for (const p of t.photos) {
      const img = el('img', 'img-fluid rounded mb-1'); img.alt = p.kind === 'AFTER' ? 'After photo' : 'Photo from citizen';
      call(`/field/tasks/${t.id}/photos/${p.id}`).then(r => r.blob()).then(b => { img.src = URL.createObjectURL(b); }).catch(() => {});
      c.append(el('div', 'small', img.alt), img);
    }
    if (t.status === 'ASSIGNED' || t.status === 'SENT_BACK') {
      const b = el('button', 'btn btn-primary', 'Start work'); b.onclick = act(() => call(`/field/tasks/${t.id}/start`, { method: 'POST' })); c.append(b);
    } else if (t.status === 'STARTED') {
      const note = el('textarea', 'form-control mb-2'); note.placeholder = 'What did you do?'; note.setAttribute('aria-label', 'Work done');
      const file = el('input', 'form-control mb-2'); file.type = 'file'; file.accept = 'image/*'; file.setAttribute('capture', 'environment'); file.setAttribute('aria-label', 'Photo of the finished work');
      const b = el('button', 'btn btn-success', 'Submit for approval');
      b.onclick = act(() => { if (!file.files[0] || note.value.trim().length < 3) throw new Error('Add a note and a photo.');
        const f = new FormData(); f.append('note', note.value.trim()); f.append('file', file.files[0]);
        return addLocation(f).then(() => call(`/field/tasks/${t.id}/done`, { method: 'POST', body: f })); });
      c.append(note, file, b);
    } else c.append(el('div', 'alert alert-info py-2 mb-0', 'Waiting for the officer to approve.'));
    if (t.status !== 'DONE') {
      const why = el('textarea', 'form-control mt-3 mb-2'); why.maxLength = 500; why.placeholder = 'Why can you not do this job?'; why.setAttribute('aria-label', 'Reason');
      const no = el('button', 'btn btn-outline-danger', 'Cannot complete');
      no.onclick = act(() => { if (why.value.trim().length < 3) throw new Error('Write a reason first.');
        return call(`/field/tasks/${t.id}/cannot-complete`, { method: 'POST', headers: { 'Content-Type': 'application/json' }, body: JSON.stringify({ reason: why.value.trim() }) }); });
      c.append(why, no);
    }
    return c;
  }

  $('login').addEventListener('submit', async e => {
    e.preventDefault(); say('');
    try {
      const r = await (await call('/auth/login', { method: 'POST', headers: { 'Content-Type': 'application/json' }, body: JSON.stringify({ username: $('u').value.trim(), portal: 'worker', password: $('p').value }) })).json();
      token = r.access_token; sessionStorage.setItem('workerToken', token); $('p').value = ''; await load();
    } catch (err) { say(err.message); }
  });
  if (token) load().catch(e => say(e.message));
})();
