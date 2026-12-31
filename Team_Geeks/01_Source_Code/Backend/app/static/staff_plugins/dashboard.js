/* PRD v6 Track 13: role dashboards, notifications, account tree and the admin's edit form.
   All server data is escaped. Uses the staff page's $, esc, api, toast, act, TABS, ME, QS and openTab. */
(function () {
  'use strict';
  const LABELS = { new: 'New', assigned: 'Assigned', awaiting: 'Awaiting verification', due_today: 'Due today',
    overdue: 'Overdue', resolved: 'Resolved', approvals: 'Approvals waiting', escalations: 'Escalations',
    attention: 'Needs attention', merges: 'Merges to review' };
  const OPENS = { new: 'queue', assigned: 'queue', awaiting: 'queue', due_today: 'queue', overdue: 'queue', resolved: 'queue',
    approvals: 'approvals', escalations: 'esc', attention: 'attention', merges: 'dups' };
  const filter = { junior: '', department: '' };
  const box = (title, body) => `<div class="card-gov p-3 mb-3 small"><h6 class="fw-bold mb-2">${title}</h6>${body}</div>`;
  const none = text => `<p class="text-muted mb-0">${text}</p>`;
  const table = (heads, rows, empty) => rows.length
    ? `<div class="table-responsive"><table class="table table-sm small mb-0"><thead><tr>${heads.map(h => `<th>${h}</th>`).join('')}</tr></thead><tbody>${rows.map(r => `<tr>${r.map(c => `<td>${c}</td>`).join('')}</tr>`).join('')}</tbody></table></div>`
    : none(empty);
  const cards = values => `<div class="row g-2 mb-3">${Object.keys(values).map(k =>
    `<div class="col-6 col-md-4 col-xl-2"><button type="button" class="card-gov p-2 w-100 text-start" data-card="${k}"><span class="small d-block">${LABELS[k]}</span><span class="fs-4 fw-bold">${values[k]}</span></button></div>`).join('')}</div>`;
  const has = key => TABS[ME.role].some(t => t[0] === key);

  function openCase(ref) {
    if (!ref) return;
    if (has('queue')) { QS.sel = ref; openTab('queue'); return; }
    act(async () => {                                   // a senior has no queue tab: show the case here
      const path = '/grievances/' + encodeURIComponent(ref);
      let d;
      try { d = await api(path); }
      catch (e) {
        if (e.status !== 428) throw e;
        const why = (prompt('This is a confidential case. Why are you opening it? (recorded in the access log)') || '').trim();
        if (!why) return;
        d = await api(path, { headers: { 'X-Access-Reason': why } });
      }
      const g = d.grievance, out = $('dbCase');
      if (!out) return;
      out.innerHTML = box(esc(g.reference_no), `<div>${esc(g.status)} · ${esc(g.department_id || 'No department')} · ${esc(g.priority)}</div>
        <div class="mt-2" style="white-space:pre-wrap" translate="no">${esc(g.raw_text)}</div>`);
      out.scrollIntoView({ behavior: 'smooth' });
    });
  }

  function wire(pane) {
    pane.querySelectorAll('[data-card]').forEach(b => { b.onclick = () => {
      const k = b.dataset.card, tab = OPENS[k];
      if (!has(tab)) { const w = $('dbWork'); if (w) w.scrollIntoView({ behavior: 'smooth' }); return; }
      if (tab === 'queue') {
        QS.tab = k === 'awaiting' ? 'awaiting' : k === 'resolved' ? 'resolved' : 'active';
        QS.overdue = k === 'overdue'; QS.sort = k === 'due_today' ? 'due' : ''; QS.q = ''; QS.status = ''; QS.sel = null;
      }
      openTab(tab);
    }; });
    pane.querySelectorAll('[data-case]').forEach(b => { b.onclick = () => openCase(b.dataset.case); });
  }

  const caseLink = ref => `<button type="button" class="btn btn-link btn-sm p-0" data-case="${esc(ref)}"><code>${esc(ref)}</code></button>`;
  const workList = d => `<div id="dbWork">${box('Do these first', table(['Complaint', 'Stage', 'Department', 'Due'],
    d.work.map(w => [caseLink(w.reference_no), esc(LABELS[w.stage] || w.stage), esc(w.department_id || '—'),
      `<span class="${w.overdue ? 'text-danger fw-bold' : ''}">${esc(when(w.due))}</span>`]), 'No open work.'))}</div><div id="dbCase"></div>`;

  function juniorHtml(d) {
    return cards(d.counts) + workList(d)
      + box('My workers', table(['Worker', 'Open', 'Overdue', 'Flags'],
        d.workers.map(w => [`<span translate="no">${esc(w.name)}</span>`, w.open, w.overdue, w.flags]), 'No field workers in your department.'))
      + box('My requests', table(['Complaint', 'Request', 'Status', 'Note'],
        d.requests.map(r => [caseLink(r.reference_no), esc(r.type.replace(/_/g, ' ')), esc(r.status.replace(/_/g, ' ')), esc(r.note || '')]), 'You have not made any request.'));
  }

  function seniorHtml(d) {
    const opts = (rows, chosen, all) => `<option value="">${all}</option>` + rows.map(([v, l]) =>
      `<option value="${esc(v)}" ${String(v) === chosen ? 'selected' : ''}>${esc(l)}</option>`).join('');
    return `<div class="d-flex flex-wrap gap-2 mb-3">
        <select id="dbJunior" class="form-select form-select-sm w-auto" aria-label="Junior officer">${opts(d.filters.juniors.map(j => [j.id, j.name]), filter.junior, 'All juniors')}</select>
        <select id="dbDept" class="form-select form-select-sm w-auto" aria-label="Department">${opts(d.filters.departments.map(x => [x, x]), filter.department, 'All departments')}</select></div>`
      + cards(d.waiting) + cards(d.counts)
      + box('My juniors', table(['Junior', 'Department', 'Open', 'Overdue', 'Average days', 'Sent back'],
        d.juniors.map(j => [`<span translate="no">${esc(j.name)}</span>`, esc(j.department_id), j.open, j.overdue, j.average_days ?? '—', j.sent_back]), 'No junior officer matches.'))
      + workList(d);
  }

  function adminHtml(d) {
    return cards(d.waiting) + cards(d.counts)
      + box('Find any complaint', `<div class="d-flex flex-wrap gap-2"><input id="dbFind" class="form-control form-control-sm" style="max-width:320px" placeholder="Reference, text or place" aria-label="Search"><button type="button" class="btn btn-sm btn-trust" id="dbFindBtn">Search</button><button type="button" class="btn btn-sm btn-outline-secondary" id="dbTreeBtn">Account tree</button><button type="button" class="btn btn-sm btn-outline-secondary" id="dbAuditBtn">Audit log</button></div>`)
      + `<div id="dbTree"></div>`
      + box('All departments', table(['Department', 'Open', 'Overdue', 'Resolved'],
        d.departments.map(x => [esc((x.department_id ? x.department_id + ' · ' : '') + x.name), x.open, x.overdue, x.resolved]), 'No departments.'))
      + workList(d)
      + box('Correct a complaint', `<div class="d-flex gap-2"><input id="edRef" class="form-control form-control-sm" style="max-width:320px" placeholder="Complaint number" aria-label="Complaint number"><button type="button" class="btn btn-sm btn-outline-secondary" id="edLoad">Edit</button></div><div id="edOut" class="mt-2"></div>`);
  }

  async function showTree() {
    const t = await api('/admin/account-tree');
    const who = u => `<span translate="no">${esc(u.name)}</span> <code>${esc(u.username)}</code>${u.department_id ? ' · ' + esc(u.department_id) : ''}${u.active ? '' : ' · disabled'}`;
    const juniors = list => list.length ? `<ul>${list.map(j => `<li>${who(j)}${j.workers.length ? `<ul>${j.workers.map(w => `<li>${who(w)}</li>`).join('')}</ul>` : ''}</li>`).join('')}</ul>` : none('No juniors.');
    $('dbTree').innerHTML = box('Account tree', `<div class="mb-2">Admins: ${t.admins.map(who).join(', ')}</div>`
      + t.seniors.map(s => `<details><summary>${who(s)}</summary>${juniors(s.juniors)}</details>`).join('')
      + (t.unassigned_juniors.length ? `<details><summary>Juniors without a senior</summary>${juniors(t.unassigned_juniors)}</details>` : ''));
  }

  async function loadEdit() {
    const ref = $('edRef').value.trim();
    if (!ref) throw new Error('Enter the complaint number.');
    const [f, depts] = await Promise.all([api(`/admin/grievances/${encodeURIComponent(ref)}/edit`), api('/departments')]);
    const sel = (id, label, rows, chosen) => `<div class="col-md-4"><label class="small fw-semibold" for="${id}">${label}</label><select id="${id}" class="form-select form-select-sm"><option value="">No change</option>${rows.map(([v, l]) => `<option value="${esc(v)}">${esc(l)}${String(v) === String(chosen) ? ' (now)' : ''}</option>`).join('')}</select></div>`;
    const person = u => [u.id, `${u.name} · ${u.role}${u.department_id ? ' · ' + u.department_id : ''}`];
    $('edOut').innerHTML = `<div class="mb-2">${esc(f.reference_no)} · ${esc(f.status)} · due ${esc(when(f.due_date))} · latest allowed ${esc(when(f.latest_due))}</div><div class="row g-2">
      ${sel('edDept2', 'Department', depts.map(d => [d.department_id, `${d.department_id} · ${d.department_name}`]), f.department_id)}
      ${sel('edOwner', 'Owner', f.owners.map(person), f.owner_user_id)}
      ${sel('edWorker', 'Worker', f.workers.map(person), f.worker_id)}
      ${sel('edState', 'State', f.states.map(s => [s, s === 'INVALID' ? 'Close as invalid' : s.replace(/_/g, ' ')]), f.status)}
      ${sel('edUrg', 'Urgency', ['L1', 'L2', 'L3', 'L4', 'L5', 'L6'].map(l => [l, l]), f.urgency)}
      <div class="col-md-4"><label class="small fw-semibold" for="edDue">New deadline</label><input type="datetime-local" id="edDue" class="form-control form-control-sm"></div>
      <div class="col-md-9"><input id="edWhy" class="form-control form-control-sm" placeholder="Reason (required)" maxlength="500" aria-label="Reason"></div>
      <div class="col-md-3"><button type="button" class="btn btn-sm btn-action w-100" id="edSave">Save</button></div></div>`;
    $('edSave').onclick = () => act(async () => {
      const json = { reason: $('edWhy').value.trim() };
      if (json.reason.length < 5) throw new Error('Write the reason first.');
      const put = (key, id, convert) => { const v = $(id).value; if (v) json[key] = convert ? convert(v) : v; };
      put('department_id', 'edDept2'); put('owner_user_id', 'edOwner', Number); put('worker_id', 'edWorker', Number);
      put('state', 'edState'); put('urgency', 'edUrg'); put('due_date', 'edDue', v => new Date(v).toISOString());
      $('edSave').disabled = true;
      try {
        const r = await api(`/admin/grievances/${encodeURIComponent(f.reference_no)}/edit`, { method: 'POST', json });
        toast('Saved: ' + r.changes.join('; '));
        await loadEdit();
      } finally { const b = $('edSave'); if (b) b.disabled = false; }
    });
  }

  async function dashboard() {
    const p = new URLSearchParams();
    if (ME.role === 'SENIOR') {
      if (filter.junior) p.set('junior_id', filter.junior);
      if (filter.department) p.set('department_id', filter.department);
    }
    const d = await api('/dashboard' + (p.toString() ? '?' + p : ''));
    if (!$('tab-dash').classList.contains('active')) return;
    const pane = $('mainPane');
    pane.innerHTML = ME.role === 'ADMIN' ? adminHtml(d) : ME.role === 'SENIOR' ? seniorHtml(d) : juniorHtml(d);
    wire(pane);
    if (ME.role === 'SENIOR') {
      $('dbJunior').onchange = e => { filter.junior = e.target.value; openTab('dash'); };
      $('dbDept').onchange = e => { filter.department = e.target.value; openTab('dash'); };
    }
    if (ME.role === 'ADMIN') {
      const find = () => { QS.q = $('dbFind').value.trim(); QS.tab = 'active'; QS.status = ''; QS.overdue = false; QS.sel = null; openTab('queue'); };
      $('dbFindBtn').onclick = find;
      $('dbFind').onkeydown = e => { if (e.key === 'Enter') find(); };
      $('dbTreeBtn').onclick = () => act(showTree);
      $('dbAuditBtn').onclick = () => openTab('audit');
      $('edLoad').onclick = () => act(loadEdit);
    }
  }

  async function inbox() {
    const d = await api('/notifications');
    if (!$('tab-inbox').classList.contains('active')) return;
    badge(d.unread);
    $('mainPane').innerHTML = box(`Notifications (${d.unread} unread)`,
      (d.unread ? '<button type="button" class="btn btn-sm btn-outline-secondary mb-2" id="nAll">Mark all read</button>' : '')
      + (d.items.length ? d.items.map(n => `<div class="border-top py-2 ${n.read ? 'text-muted' : 'fw-semibold'}">
          <div>${esc(n.message)}</div><div class="d-flex gap-2 align-items-center"><span class="small">${esc(when(n.at))}</span>
          ${n.reference_no ? `<button type="button" class="btn btn-sm btn-link p-0" data-open="${esc(n.reference_no)}" data-id="${n.id}">Open</button>` : ''}
          ${n.read ? '' : `<button type="button" class="btn btn-sm btn-link p-0" data-read="${n.id}">Mark read</button>`}</div></div>`).join('') : none('No notifications yet.')))
      + '<div id="dbCase"></div>';
    const read = async ids => badge((await api('/notifications/read', { method: 'POST', json: { ids } })).unread);
    const all = $('nAll');
    if (all) all.onclick = () => act(async () => { await read(null); openTab('inbox'); });
    $('mainPane').querySelectorAll('[data-read]').forEach(b => { b.onclick = () => act(async () => { await read([Number(b.dataset.read)]); openTab('inbox'); }); });
    $('mainPane').querySelectorAll('[data-open]').forEach(b => { b.onclick = () => act(async () => { await read([Number(b.dataset.id)]); openCase(b.dataset.open); }); });
  }

  function badge(n) {
    const tab = $('tab-inbox');
    if (!tab) return;
    let mark = tab.querySelector('.badge');
    if (!mark) { mark = document.createElement('span'); mark.className = 'badge bg-danger ms-1'; mark.setAttribute('translate', 'no'); tab.appendChild(mark); }
    mark.textContent = n > 99 ? '99+' : n;
    mark.classList.toggle('d-none', !n);
  }
  const poll = () => { if (TOKEN && ME && !document.hidden) api('/notifications').then(d => badge(d.unread)).catch(() => {}); };
  setInterval(poll, 60000);
  new MutationObserver(() => setTimeout(poll, 0)).observe($('mainTabs'), { childList: true });

  TABS.SENIOR = TABS.SENIOR.filter(t => t[0] !== 'desk');      // the empty placeholder
  Object.keys(TABS).forEach(role => {
    TABS[role].unshift(['dash', 'house', 'My work', dashboard], ['inbox', 'bell', 'Notifications', inbox]);
  });
})();
