/* Field work: assignment and approval on a case, and the Field Work tab. */
window.FieldUI = (() => {
  const STEP = { ASSIGNED: 'Assigned', STARTED: 'Work in progress', DONE: 'Waiting for your approval',
    SENT_BACK: 'Sent back to worker', VERIFIED: 'Approved', CLOSED: 'Closed',
    RETURNED: 'Worker cannot complete', UNASSIGNED: 'No worker available' };
  const day = s => new Date(s).toLocaleDateString();
  const post = (url, json) => api(url, { method: 'POST', json });

  async function caseView(ref, taskId) {
    const anchor = $('urgBox');
    if (!anchor) return;
    let box = $('fieldBox');
    if (!box) { box = document.createElement('div'); box.id = 'fieldBox'; anchor.before(box); }
    const base = '/field/cases/' + encodeURIComponent(ref);
    let d;
    try { d = await api(base + (taskId ? '?task_id=' + taskId : '')); } catch (e) { box.textContent = e.message; return; }
    const t = d.task;
    box.className = 'border rounded-3 p-2 mb-3 small';
    box.innerHTML = `<div class="fw-semibold mb-1"><i class="bi bi-person-workspace me-1"></i>Field work</div>
      ${d.tasks.length > 1 ? `<select class="form-select form-select-sm mb-1" id="fwTask" aria-label="Department task">${d.tasks.map(x => `<option value="${x.id}" ${x.id === d.task_id ? 'selected' : ''}>${esc(x.department_id || 'Pending')}</option>`).join('')}</select>` : ''}
      <div>${t ? `<strong translate="no">${esc(t.worker)}</strong> · ${esc(STEP[t.status])} · due ${esc(day(t.due_at))}` :
        (d.assignable ? (d.workers.length ? 'Not assigned yet; it is assigned automatically within a minute.' : 'No field worker in this department. Add one in the Field Work tab.') : 'Not sent to field workers (needs your review, sensitive, or already resolved).')}</div>
      ${t && t.note ? `<div class="mt-1">Note: <span translate="no">${esc(t.note)}</span></div>` : ''}
      ${d.translate_note && ME.role !== 'SENIOR' ? '<button class="btn btn-sm btn-outline-secondary py-0 mt-1" id="fwTr">Translate note</button><div id="fwTrOut" class="mt-1"></div>' : ''}
      ${t && t.dispute ? `<div class="alert alert-warning py-1 px-2 mt-2 mb-0">Disputed by the citizen · ${esc(day(t.dispute.at))}</div>` : ''}
      ${t && t.status === 'DONE' ? `<div id="fwPics" class="d-flex flex-wrap gap-2 mt-2"></div><div class="d-flex flex-wrap gap-2 mt-2"><button class="btn btn-sm btn-action" id="fwOk">Mark Resolved</button>
        <input class="form-control form-control-sm flex-grow-1" id="fwWhy" maxlength="500" placeholder="What still needs doing?" aria-label="Reason">
        <button class="btn btn-sm btn-outline-danger" id="fwBack">Send back</button></div>` : ''}
      ${d.assignable && d.workers.length ? `<div class="d-flex gap-2 mt-2"><select class="form-select form-select-sm" id="fwWho" aria-label="Worker" translate="no">${d.workers.map(w => `<option value="${w.id}" ${t && t.worker_id === w.id ? 'selected' : ''}>${esc(w.name)} (${w.open} open, ${w.overdue} overdue)</option>`).join('')}</select>
        <button class="btn btn-sm btn-outline-primary" id="fwMove">${t ? 'Reassign' : 'Assign'}</button></div>` : ''}
      ${t && t.mode === 'MANUAL' ? '<div class="mt-1">Chosen by an officer</div>' : ''}
      ${d.history.length ? `<details class="mt-2"><summary>Assignment history</summary><ul class="mb-0">${d.history.map(h => `<li translate="no">${esc(h.by)}: ${esc(h.what)}</li>`).join('')}</ul></details>` : ''}`;
    const own = d.task_id ? '?task_id=' + d.task_id : '';
    if ($('fwTask')) $('fwTask').onchange = () => caseView(ref, Number($('fwTask').value));
    if ($('fwPics')) {   // citizen photos beside the worker's photos
      for (const kind of ['BEFORE', 'AFTER']) {
        const col = make('div', { className: 'flex-fill' }, make('div', { textContent: kind === 'AFTER' ? 'After (work done)' : 'Before (from citizen)' }));
        col.style.flexBasis = '0';
        const list = d.photos.filter(p => p.kind === kind);
        if (!list.length) col.append(make('div', { className: 'text-muted', textContent: 'No photo' }));
        for (const p of list) {
          const img = make('img', { className: 'img-fluid rounded', alt: kind === 'AFTER' ? 'After photo' : 'Before photo' });
          col.append(img);
          fetch('/api/photos/' + p.id, { headers: { Authorization: 'Bearer ' + TOKEN } })
            .then(r => r.ok ? r.blob() : Promise.reject()).then(b => { img.src = URL.createObjectURL(b); }).catch(() => { img.alt = 'Photo could not be loaded'; });
        }
        $('fwPics').append(col);
      }
    }
    const run = fn => () => act(async () => { await fn(); loadDetail(ref); qLoad(true); if ($('fwRows')) await rows(); });
    if ($('fwTr')) $('fwTr').onclick = () => act(async () => {
      const r = await post(base + '/translate-note', { target: I18N.lang });
      I18N.showTranslation($('fwTrOut'), r);
    });
    if ($('fwOk')) $('fwOk').onclick = run(() => post(base + '/approve' + own));
    if ($('fwBack')) $('fwBack').onclick = run(() => post(base + '/send-back' + own, { reason: $('fwWhy').value.trim() }));
    if ($('fwMove')) $('fwMove').onclick = run(() => post(base + '/assign' + own, { worker_id: Number($('fwWho').value), seen: d.version }));
  }

  // Built with DOM calls and textContent, so case data is never read as HTML.
  const make = (tag, props = {}, ...kids) => { const n = Object.assign(document.createElement(tag), props); n.append(...kids); return n; };
  const own = (tag, text) => { const n = make(tag, { textContent: text }); n.setAttribute('translate', 'no'); return n; };
  const tag = (text, cls) => make('span', { className: 'badge me-1 ' + cls, textContent: text });

  function jobRow(t) {
    const step = t.status === 'DONE' ? tag('Waiting for approval', 'bg-warning text-dark') : make('span', { className: 'me-1', textContent: STEP[t.status] });
    const tr = make('tr', { tabIndex: 0 },
      make('td', {}, own('code', t.token || t.reference_no)), own('td', `${t.locality || ''}, ${t.taluka || ''}`), own('td', t.worker || ''),
      make('td', {}, step, ...(t.overdue ? [tag('Overdue', 'bg-danger')] : []), ...(t.dispute ? [tag('Disputed', 'bg-info text-dark')] : [])),
      make('td', { textContent: day(t.due_at) }));
    tr.dataset.ref = t.reference_no;
    tr.setAttribute('role', 'button');
    tr.style.cursor = 'pointer';
    const open = () => act(() => loadDetail(t.reference_no));
    tr.onclick = open;
    tr.onkeydown = e => { if (e.key === 'Enter' || e.key === ' ') { e.preventDefault(); open(); } };
    return tr;
  }

  async function rows(board) {
    const d = board || await api('/field/board');
    if (!$('fwRows')) return d;
    const n = f => d.tasks.filter(f).length;
    $('fwWait').textContent = n(t => t.status === 'DONE');
    $('fwDoing').textContent = n(t => t.status === 'STARTED');
    $('fwLate').textContent = n(t => t.overdue);
    $('fwRows').replaceChildren(...(d.tasks.length ? d.tasks.map(jobRow)
      : [make('tr', {}, make('td', { colSpan: 5, className: 'text-muted', textContent: 'No field jobs.' }))]));
    return d;
  }

  async function tab() {
    const pane = $('mainPane');
    const d = await api('/field/board');
    const mine = ME.department_id || '';
    pane.innerHTML = `<div class="card-gov p-3 mb-3"><div class="d-flex flex-wrap gap-3">
        <div>Waiting for approval: <strong id="fwWait"></strong></div>
        <div>In progress: <strong id="fwDoing"></strong></div>
        <div>Overdue: <strong id="fwLate"></strong></div></div></div>
      <div class="card-gov p-3 mb-3"><div class="table-responsive"><table class="table table-sm table-hover mb-0 jobs"><thead><tr><th>Token / reference</th><th>Place</th><th>Worker</th><th>Step</th><th>Due</th></tr></thead>
        <tbody id="fwRows"></tbody></table></div></div>
      <div class="card-gov p-3 mb-3" id="detailPanel"><p class="text-muted small mb-0">Select a job to open its case.</p></div>
      <div class="card-gov p-3"><h6>Field workers</h6><ul class="small">${d.workers.map(w => `<li><span translate="no">${esc(w.name)} (${esc(w.department_id)})</span>: <span>${w.open} open, ${w.overdue} overdue</span></li>`).join('') || '<li>None yet</li>'}</ul>
        <div class="row g-2" id="wkForm"><div class="col-md-3"><input id="wkUser" class="form-control form-control-sm" placeholder="Username" aria-label="Username"></div>
        <div class="col-md-3"><input id="wkName" class="form-control form-control-sm" placeholder="Full name" aria-label="Full name"></div>
        <div class="col-md-3"><input id="wkPass" type="password" class="form-control form-control-sm" placeholder="Password (10+)" aria-label="Password" autocomplete="new-password"></div>
        <div class="col-md-2"><input id="wkDept" class="form-control form-control-sm" value="${esc(mine)}" placeholder="D001" aria-label="Department" ${mine ? 'readonly' : ''}></div>
        <div class="col-md-1"><button class="btn btn-sm btn-action" id="wkAdd">Add</button></div></div>
        <div class="form-text">Workers sign in at /worker.</div></div>`;
    $('wkAdd').onclick = () => act(async () => {
      await post('/field/workers', { username: $('wkUser').value.trim(), full_name: $('wkName').value.trim(), password: $('wkPass').value, department_id: $('wkDept').value.trim() });
      toast('Worker added'); tab();
    });
    if (ME.role === 'SENIOR') $('wkForm').remove();
    await rows(d);
  }
  return { caseView, tab };
})();
