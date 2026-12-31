/* Track E: priority queue and urgency case view. All data is written with textContent, never as HTML.
   Uses the staff page's api(), toast(), $, ME, TABS, QS, loadDetail() and existing Bootstrap styles. */
(function () {
  "use strict";
  const LEVELS = ['L1', 'L2', 'L3', 'L4', 'L5', 'L6'];
  const name = l => LEVEL_NAMES[l] ? `${l} ${LEVEL_NAMES[l]}` : (l || '—');
  const FACTORS = { danger: ['Danger to life or safety', 40], people_affected: ['People affected', 20],
    vulnerable: ['Vulnerable people at risk', 15], duration: ['Duration', 15], essential_service: ['Essential service disrupted', 10] };
  const FLAGS = { SAFETY_DOUBT: 'Possible safety risk', FACTORS_NOT_SCORED: 'Some factors are not scored yet',
    LOW_CONF: 'Low confidence in the assessment', DANGER_WORD: 'Danger words in the complaint',
    CONFLICT: 'Evidence disagrees', AI_DOWN: 'AI was unavailable', DUP_CHECK: 'Possible duplicate to check' };
  const SOURCES = { category: 'Category minimum', safety_guard: 'Safety rule', safety_model: 'Safety model',
    score: 'Factor scores', duplicate: 'Matching report', dispute: 'Citizen dispute', sla: 'Deadline risk',
    reviewer: 'Reviewer agent', assessor_danger: 'Assessor: threat to life', officer: 'Raised by an officer' };

  function h(tag, cls, text, ...kids) {
    const el = document.createElement(tag);
    if (cls) el.className = cls;
    if (text !== undefined && text !== null) el.textContent = String(text);
    kids.filter(Boolean).forEach(k => el.appendChild(k));
    return el;
  }
  function button(text, cls, onclick) {
    const b = h('button', 'btn btn-sm ' + cls, text);
    b.type = 'button';
    b.onclick = async () => {
      b.disabled = true;
      try { await onclick(); } catch (e) { toast(e.message, 'danger'); }
      b.disabled = false;
    };
    return b;
  }
  const badge = level => h('span', 'badge badge-' + (LEVELS.includes(level) ? level : 'L1'), name(level));
  const muted = text => h('div', 'small text-muted', text);
  function failed(box, e, retry) {
    box.replaceChildren(h('div', 'alert alert-danger py-2 px-2 small mb-0', 'Could not load: ' + e.message + ' ',
      button('Retry', 'btn-outline-danger ms-2', retry)));
  }

  /* ---------- queue ---------- */
  function reason(item) {
    const bits = [];
    for (const r of item.reasons || []) {
      if (r.code === 'SEVERITY') bits.push(`severity ${r.points}`);
      else if (r.code === 'WAITING' && r.points) bits.push(`waiting ${item.waiting_days} day(s) (+${r.points})`);
      else if (r.code === 'EXTRA_CITIZENS' && r.points) bits.push(`${item.extra_citizens} more citizen(s) (+${r.points})`);
      else if (r.code === 'EMERGENCY') bits.push('emergency, so listed first');
      else if (r.code === 'CONFIRMED_INCIDENT') bits.push('confirmed incident');
      else if (r.code === 'OFFICER_OVERRIDE') bits.push('level set by an officer');
      else if (r.code === 'DEADLINE_MISSED') bits.push('deadline missed');
      else if (r.code === 'FACTORS_UNKNOWN') bits.push('some factors unknown');
    }
    return `${name(item.level)}: ${bits.join(', ')}. Rank score ${item.rank_score}.`;
  }

  let shown = [];
  function row(item) {
    const card = h('div', 'queue-item p-2' + (item.reference_nos.includes(QS.sel) ? ' selected' : ''));
    card.tabIndex = 0; card.setAttribute('role', 'button');
    const open = () => {
      document.querySelectorAll('#pqList .queue-item').forEach(x => x.classList.remove('selected'));
      card.classList.add('selected');
      loadDetail(item.reference_no).catch(e => toast(e.message, 'danger'));
    };
    card.onclick = open; card.onkeydown = e => { if (e.key === 'Enter') open(); };
    card.append(
      h('div', 'd-flex justify-content-between align-items-center gap-2', null,
        h('span', 'small fw-bold text-break', `#${item.position} ${item.sensitive ? '🔒 ' : ''}${item.reference_no}`), badge(item.level)),
      h('div', 'small', reason(item)));
    if (!item.sensitive) card.append(muted([item.category, item.locality, item.taluka].filter(Boolean).join(' · ')));
    if (item.reference_nos.length > 1) card.append(muted(`${item.reference_nos.length} reports: ${item.reference_nos.join(', ')}`));
    const flags = (item.review_reasons || []).filter(c => c !== 'FACTORS_NOT_SCORED');
    if (flags.length) card.append(h('div', 'd-flex flex-wrap gap-1 mt-1', null,
      ...flags.map(c => h('span', 'badge bg-warning text-dark', '⚠ ' + (FLAGS[c] || c)))));
    return card;
  }

  async function load(reset) {
    const list = $('pqList'); if (!list) return;
    if (reset) { shown = []; list.replaceChildren(muted('Loading the queue…')); }
    let r;
    try { r = await api(`/queue?limit=50&offset=${shown.length}`); }
    catch (e) {
      if (e.status === 404) return list.replaceChildren(muted('The priority queue is turned off. Use the other queue tab.'));
      return failed(list, e, () => load(true));
    }
    shown = shown.concat(r.items);
    $('pqHead').textContent = `Priority queue (${r.total})`;
    list.replaceChildren(...(shown.length ? shown.map(row) : [muted('No open complaints.')]));
    $('pqMore').replaceChildren(...(shown.length < r.total ? [button(`Load more (${r.total - shown.length} left)`, 'btn-outline-primary', () => load(false))] : []));
    try {
      const a = await api('/queue/alerts?limit=100');
      const live = a.items.filter(x => x.still_applies);
      $('pqAlerts').replaceChildren(...(live.length ? [h('div', 'alert alert-danger py-2 px-2 small mb-2',
        `${live.filter(x => x.kind === 'L6').length} emergency and ${live.filter(x => x.kind === 'DEADLINE').length} missed-deadline alert(s).`)] : []));
    } catch (e) { $('pqAlerts').replaceChildren(muted('Alerts could not be loaded.')); }
  }

  async function view() {
    const panel = h('div', 'card-gov p-3', null, muted('Select a complaint to see why it has this level.'));
    panel.id = 'detailPanel';
    const list = h('div', 'list-scroll d-flex flex-column gap-2'); list.id = 'pqList';
    const head = h('h6', 'fw-bold mb-0', 'Priority queue'); head.id = 'pqHead';
    const alerts = h('div'); alerts.id = 'pqAlerts';
    const more = h('div', 'text-center mt-2'); more.id = 'pqMore';
    $('mainPane').replaceChildren(h('div', 'row g-3', null,
      h('div', 'col-lg-5', null, h('div', 'card-gov p-3', null,
        h('div', 'd-flex justify-content-between align-items-center mb-2', null, head, button('Refresh', 'btn-outline-secondary', () => load(true))),
        alerts, list, more)),
      h('div', 'col-lg-7', null, panel)));
    await load(true);
  }

  /* ---------- case view ---------- */
  function section(title) {
    const body = h('div');
    return [h('div', 'border rounded-3 p-2 mb-2 small', null, h('div', 'fw-semibold mb-1', title), body), body];
  }
  function noteBox(label, rows) {
    const t = h('textarea', 'form-control form-control-sm');
    t.rows = rows || 2; t.maxLength = 1000; t.placeholder = label; t.setAttribute('aria-label', label);
    return t;
  }

  async function caseView(d, ref) {
    const box = $('urgBox'); if (!box) return;
    const g = d.grievance, a = g.urgency_assessment; if (!a) return;
    const url = encodeURIComponent(ref);
    const sensitive = !!(g.identity_mask || g.policy_verdict === 'SENSITIVE_HOLD' || (d.category || {}).sensitive);
    const current = () => QS.sel === ref && box.isConnected;
    const reload = async () => { await loadDetail(ref); if ($('pqList')) await load(true); else if ($('qList')) await qLoad(true); };

    const [whyCard, why] = section('Why this level');
    why.append(badge(a.level), h('ul', 'mb-0 mt-1 ps-3', null, ...(a.evidence.length
      ? a.evidence.filter(e => e.level).map(e => h('li', null, `${SOURCES[e.source] || e.source}: at least ${name(e.level)}`))
      : [h('li', null, 'No recorded evidence (filed before six-level scoring).')])));

    const [facCard, fac] = section('Factor scores');
    const quotes = h('div');
    fac.append(h('div', 'table-responsive', null, h('table', 'table table-sm mb-1', null, h('tbody', null, null,
      ...Object.entries(FACTORS).map(([key, [label, max]]) => h('tr', null, null, h('td', null, label),
        h('td', 'text-end', a.factor_scores[key] === 'unknown' ? 'unknown' : `${a.factor_scores[key]} / ${max}`)))))), quotes);

    const [flagCard, flags] = section('Review flags');
    if (!a.review_reason.length) flags.append(muted('Nothing to review.'));
    for (const code of a.review_reason) {
      const line = h('div', 'border-top py-1', null, h('div', code === 'FACTORS_NOT_SCORED' ? 'text-muted' : 'fw-semibold', FLAGS[code] || code));
      if (code !== 'FACTORS_NOT_SCORED') {
        const note = noteBox('Note (required) to mark reviewed', 1);
        line.append(h('div', 'd-flex flex-wrap gap-2 mt-1', null, h('div', 'flex-grow-1', null, note),
          button('Mark reviewed', 'btn-outline-secondary', async () => {
            if (note.value.trim().length < 3) return toast('A note is required.', 'danger');
            await api(`/grievances/${url}/review/reviewed`, { method: 'POST', json: { code, note: note.value.trim() } });
            toast('Marked reviewed'); await reload();
          })));
      }
      flags.append(line);
    }

    const [ovCard, ov] = section('Override the level');
    const now = LEVELS.indexOf(a.level);
    const options = LEVELS.filter((l, i) => i > now || (i < now && ME.role === 'JUNIOR'));
    if (options.length) {
      const sel = h('select', 'form-select form-select-sm mb-1', null,
        ...[''].concat(options).map(l => { const o = h('option', null, l ? name(l) : 'Choose a new level'); o.value = l; return o; }));
      sel.setAttribute('aria-label', 'New level');
      const note = noteBox('Why are you changing it? (required)');
      ov.append(sel, note, button('Change level', 'btn-action mt-1', async () => {
        if (!sel.value || note.value.trim().length < 3) return toast('Choose a level and write a note.', 'danger');
        const way = LEVELS.indexOf(sel.value) > now ? 'raise' : 'lower';
        await api(`/grievances/${url}/urgency/${way}`, { method: 'POST', json: { level: sel.value, note: note.value.trim() } });
        toast('Level changed'); await reload();
      }));
    } else ov.append(muted('No other level is available to you.'));

    const [runCard, runs] = section('Agent actions');
    box.replaceChildren(whyCard, facCard, flagCard, ovCard, runCard);
    loadQuotes(quotes, url, sensitive, current);
    loadRuns(runs, url, current);
  }

  async function loadQuotes(box, url, sensitive, current) {
    if (sensitive) return box.replaceChildren(muted('Quotes are not shown for confidential cases.'));
    box.replaceChildren(muted('Loading quotes…'));
    try {
      const r = await api(`/agents/assessor/${url}`);
      if (!current()) return;
      const lines = [];
      for (const q of r.quotes) for (const [k, v] of Object.entries(q.factors)) {
        lines.push(h('li', 'text-break', `${(FACTORS[k] || [k])[0]} (${v.points}): “${v.quote}”`));
      }
      box.replaceChildren(lines.length ? h('ul', 'mb-0 ps-3', null, ...lines) : muted('No quotes recorded.'));
    } catch (e) {
      if (e.status === 404) box.replaceChildren(muted('Quotes are unavailable (assessor turned off).'));
      else failed(box, e, () => loadQuotes(box, url, sensitive, current));
    }
  }

  async function loadDuplicates(box, ref, url, sensitive, current, reload) {
    if (sensitive) return box.replaceChildren(muted('Confidential cases are not grouped.'));
    box.replaceChildren(muted('Loading…'));
    try {
      const out = [];
      const groups = (await api('/incidents?limit=200')).filter(i => i.members.some(m => m.grievance_id === ref));
      for (const inc of groups) {
        let verdicts = [];
        try { verdicts = (await api(`/agents/duplicate/incidents/${inc.incident_id}`)).members; } catch (e) { if (e.status !== 404) throw e; }
        for (const m of inc.members) {
          const v = verdicts.find(x => x.member_id === m.member_id);
          const line = h('div', 'border-top py-1', null, h('div', 'text-break',
            `${m.grievance_id} · ${m.status}${m.grievance_id === inc.root_grievance_id ? ' · first report' : ''}${v && v.label ? ' · ' + v.label : ''}`));
          for (const [r, q] of Object.entries((v && v.quotes) || {})) if (q) line.append(muted(`${r}: “${q}”`));
          if (m.status === 'SUGGESTED' && m.grievance_id !== inc.root_grievance_id) {
            const act = what => async () => {
              await api(`/incidents/members/${m.member_id}/${what}`, { method: 'POST' });
              toast(what === 'confirm' ? 'Duplicate confirmed' : 'Duplicate rejected'); await reload();
            };
            line.append(h('div', 'd-flex gap-2', null, button('Confirm', 'btn-action', act('confirm')), button('Reject', 'btn-outline-danger', act('reject'))));
          }
          out.push(line);
        }
      }
      try {
        for (const p of (await api(`/agents/duplicate/cases/${url}`)).pairs.filter(p => p.verdict === 'unsure')) {
          out.push(h('div', 'text-break', `${p.label} about ${p.other}.`));
        }
      } catch (e) { if (e.status !== 404) throw e; }
      if (current()) box.replaceChildren(...(out.length ? out : [muted('No duplicate group for this case.')]));
    } catch (e) { failed(box, e, () => loadDuplicates(box, ref, url, sensitive, current, reload)); }
  }

  async function loadRuns(box, url, current) {
    box.replaceChildren(muted('Loading…'));
    try {
      const r = await api(`/agents/runtime/runs?reference_no=${url}&limit=50`);
      if (!current()) return;
      box.replaceChildren(...(r.runs.length ? r.runs.map(run => h('div', 'border-top py-1 text-break', null,
        h('div', 'fw-semibold', `${run.agent} · ${run.outcome} · ${when(run.started_at)}`), h('div', null, run.summary || ''),
        ...run.actions.map(x => muted(`${x.tool}: ${x.outcome}${x.why ? ' — ' + x.why : ''}`)))) : [muted('No agent actions on this case.')]));
    } catch (e) {
      if (e.status === 404) box.replaceChildren(muted('Agent records are unavailable.'));
      else failed(box, e, () => loadRuns(box, url, current));
    }
  }

  window.UrgencyUI = { caseView };
  for (const role of ['JUNIOR', 'ADMIN']) TABS[role].splice(TABS[role].findIndex(t => t[0] === 'queue') + 1, 0, ['pq', 'sort-down', 'Priority Queue', view]);
})();
