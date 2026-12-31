const $ = id => document.getElementById(id);
const esc = s => String(s ?? '').replace(/[&<>"']/g, c => ({'&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;',"'":'&#39;'}[c]));
const when = iso => iso ? new Date(/Z|\+/.test(iso) ? iso : iso + 'Z').toLocaleString() : '—';
// Which sign-in page this is. The server sets data-portal; each portal keeps its own session.
const PORTAL = document.body.dataset.portal || 'junior';
const PORTAL_ROLE = { junior: 'JUNIOR', senior: 'SENIOR', admin: 'ADMIN' }[PORTAL];
const TOKEN_KEY = 'gr_staff_token_' + PORTAL;
let TOKEN = sessionStorage.getItem(TOKEN_KEY) || '';
let ME = null;
let DEPTS = [];

async function api(path, opts = {}) {
  const h = opts.headers || {};
  if (TOKEN) h['Authorization'] = 'Bearer ' + TOKEN;
  if (opts.json !== undefined) { h['Content-Type'] = 'application/json'; opts.body = JSON.stringify(opts.json); }
  const r = await fetch('/api' + path, { ...opts, headers: h });
  const d = await r.json().catch(() => ({}));
  if (!r.ok) {
    if (r.status === 401) { logout(); }
    const er = new Error(typeof d.detail === 'string' ? d.detail : 'Request failed'); er.status = r.status; throw er;
  }
  return d;
}

function toast(msg, type = 'success') {
  const el = document.createElement('div');
  el.className = `toast align-items-center text-bg-${type} border-0 show`;
  el.innerHTML = `<div class="d-flex"><div class="toast-body small">${esc(msg)}</div><button class="btn-close btn-close-white me-2 m-auto" data-click="actCloseToast"></button></div>`;
  $('toasts').appendChild(el);
  setTimeout(() => el.remove(), 4000);
}

const act = fn => fn().catch(e => toast(e.message, 'danger'));

const MFA_MSG = {
  invalid_or_expired_code: 'That code is wrong or has expired.',
  too_many_attempts: 'Too many wrong codes. Ask for a new code.',
  wait: 'Please wait a minute before asking for another code.',
  too_many: 'Too many codes were requested for this address. Try again in an hour.',
  email_send_failed: 'The email could not be sent. Please contact the administrator.',
  mfa_email_not_set: 'Two-step sign-in is required but no email is set for your account. Ask the administrator to add it.',
  mfa_session_expired: 'This sign-in expired. Please start again.'
};
let MFA = null;
const authMsg = e => MFA_MSG[e.message] || e.message;
function authShow(msg) { $('authErr').textContent = msg; $('authErr').classList.remove('d-none'); }
function finishLogin(res) {
  TOKEN = res.access_token;
  sessionStorage.setItem(TOKEN_KEY, TOKEN);
  ME = res.user; MFA = null;
  bootApp();
}
function showMfa(res) {
  MFA = res;
  ['rowUser', 'rowPass', 'signBtn'].forEach(i => $(i).classList.add('d-none'));
  $('mfaBox').classList.remove('d-none');
  $('mfaHelp').textContent = `We emailed a 6-digit code to ${res.email_masked}. It is valid for ${Math.round(res.expires_in / 60)} minutes.`;
  $('inCode').value = ''; $('inCode').focus();
}
function cancelMfa() {
  MFA = null; $('inPass').value = '';
  ['rowUser', 'rowPass', 'signBtn'].forEach(i => $(i).classList.remove('d-none'));
  $('mfaBox').classList.add('d-none'); $('authErr').classList.add('d-none');
}
async function doLogin() {
  $('authErr').classList.add('d-none');
  try {
    const res = await api('/auth/login', { method: 'POST', json: { username: $('inUser').value.trim(), password: $('inPass').value, portal: PORTAL } });
    if (res.mfa_required) { showMfa(res); return; }
    finishLogin(res);
  } catch (e) { authShow(authMsg(e)); }
}
async function doMfaVerify() {
  $('authErr').classList.add('d-none');
  try { finishLogin(await api('/auth/login/verify', { method: 'POST', json: { mfa_token: MFA.mfa_token, code: $('inCode').value.trim(), portal: PORTAL } })); }
  catch (e) { authShow(authMsg(e)); if (e.message === 'mfa_session_expired') cancelMfa(); }
}
async function doMfaResend() {
  $('authErr').classList.add('d-none');
  try { const r = await api('/auth/login/resend', { method: 'POST', json: { mfa_token: MFA.mfa_token, portal: PORTAL } }); $('mfaHelp').textContent = `A new code was sent to ${r.email_masked}.`; }
  catch (e) { authShow(authMsg(e)); }
}

function logout() {
  // v27.4: end the session on the server too (fire and forget); a 401 here just means it was already over.
  if (TOKEN) { try { fetch('/api/auth/logout', { method: 'POST', headers: { Authorization: 'Bearer ' + TOKEN }, keepalive: true }).catch(() => {}); } catch (e) {} }
  TOKEN = ''; ME = null;
  sessionStorage.removeItem(TOKEN_KEY);
  $('appPane').classList.add('d-none');
  $('userBar').classList.add('d-none');
  $('authCard').classList.remove('d-none');
}

// A senior sees no complaint data until group scoping is built.
async function seniorHome() {
  const card = document.createElement('div');
  card.className = 'card-gov p-4';
  card.textContent = 'You are signed in. Complaint views for senior officers are not available yet.';
  $('mainPane').replaceChildren(card);
}

const TABS = {
  SENIOR: [['attention', 'flag', 'Needs attention', staffAttention],
    ['desk', 'person-badge', 'My desk', seniorHome],
    ['esc', 'arrow-up-circle', 'Escalations', staffEscalations],
    ['wflags', 'person-exclamation', 'Worker flags', staffWorkerFlags],
    ['field', 'tools', 'Field Work', () => FieldUI.tab()],
    ['dups', 'collection', 'Merges', staffDups],
    ['approvals', 'check2-square', 'Approvals', staffApprovals]],
  JUNIOR: [
    ['queue', 'inbox', 'Sector Queue (By Urgency)', staffQueue],
    ['field', 'tools', 'Field Work', () => FieldUI.tab()],
    ['bydept', 'diagram-3', 'By Department', () => CaseViewUI.tab()],
    ['dups', 'collection', 'Duplicate Clusters', staffDups],
    ['hotspots', 'geo-alt', 'Hotspots', staffHotspots],
    ['heat', 'fire', 'Heat map', staffHeat],
    ['approvals', 'check2-square', 'Approvals', staffApprovals],
    ['sla', 'exclamation-triangle', 'SLA Alerts', staffSla],
  ],
  ADMIN: [
    ['over', 'speedometer2', 'Overview', adminOverview],
    ['queue', 'inbox', 'All Grievances', staffQueue],
    ['esc', 'arrow-up-circle', 'Escalations', staffEscalations],
    ['attention', 'flag', 'Needs attention', staffAttention],
    ['wflags', 'person-exclamation', 'Worker flags', staffWorkerFlags],
    ['field', 'tools', 'Field Work', () => FieldUI.tab()],
    ['bydept', 'diagram-3', 'By Department', () => CaseViewUI.tab()],
    ['dups', 'collection', 'Duplicates', staffDups],
    ['hotspots', 'list-ol', 'Hotspots', staffHotspots],
    ['geo', 'geo-alt', 'Map & Equity', adminGeo],
    ['approvals', 'check2-square', 'Approvals', staffApprovals],
    ['sla', 'exclamation-triangle', 'SLA & Bottlenecks', adminSla],
    ['users', 'people', 'Users', adminUsers],
    ['quality', 'clipboard-data', 'Quality & Privacy', adminQuality],
    ['notices', 'megaphone', 'Notices', adminNotices],
    ['demo', 'play-circle', 'Demo console', adminDemo],
    ['audit', 'journal-text', 'Audit Log', adminAudit],
  ],
};

async function bootApp() {
  if (!ME) ME = await api('/auth/me');
  if (ME.role !== PORTAL_ROLE) { logout(); return; }      // the account's role changed since this tab signed in
  api('/departments').then(d => { DEPTS = d; }).catch(() => {});
  $('authCard').classList.add('d-none');
  $('userBar').classList.remove('d-none');
  $('userBar').classList.add('d-flex');
  $('whoBadge').setAttribute('translate', 'no');
  $('whoBadge').textContent = `${ME.full_name || ME.username} · ${ME.role}${ME.department_id ? ' (' + ME.department_id + ')' : ''}`;
  $('appPane').classList.remove('d-none');
  const tabs = TABS[ME.role] || TABS.SENIOR;
  $('mainTabs').innerHTML = tabs.map(t => `<li class="nav-item"><button class="nav-link text-nowrap" id="tab-${t[0]}" data-click="openTab" data-a0="${t[0]}"><i class="bi bi-${t[1]} me-1"></i>${t[2]}</button></li>`).join('');
  openTab(tabs[0][0]);
}

function openTab(key) {
  const tabs = TABS[ME.role] || TABS.SENIOR;
  const t = tabs.find(x => x[0] === key) || tabs[0];
  document.querySelectorAll('#mainTabs .nav-link').forEach(b => b.classList.remove('active'));
  $('tab-' + t[0]).classList.add('active');
  const pane = $('mainPane');
  pane.innerHTML = '<div class="text-center py-5" role="status"><div class="spinner-border" aria-hidden="true"></div><div class="small mt-2">Loading…</div></div>';
  t[3]().catch(e => {
    if (!$('tab-' + t[0]).classList.contains('active')) return;      // the officer has moved on
    pane.innerHTML = `<div class="card-gov p-3 small" role="alert"><p class="text-danger mb-2">Could not load: ${esc(e.message)}</p><button class="btn btn-sm btn-outline-secondary" data-click="openTab" data-a0="${esc(t[0])}">Retry</button></div>`;
  });
}

const QS = { tab: 'active', counts: {}, q: '', status: '', overdue: false, sort: '', off: 0, items: [], total: 0, sel: null, t: null };
const STATUSES = ['RECEIVED','TRIAGED','SENSITIVE_HOLD','DISPATCHED','IN_PROGRESS','ESCALATED','RESOLVED','CITIZEN_SATISFIED','CLOSED','DISPUTED_REOPENED'];
const CLOSED = ['RESOLVED', 'CITIZEN_SATISFIED', 'CLOSED'];
const LEVEL_NAMES = {L1:'Minimal', L2:'Low', L3:'Moderate', L4:'High', L5:'Severe', L6:'Emergency'};
const levelName = p => LEVEL_NAMES[p] ? `${p} ${LEVEL_NAMES[p]}` : p;
// only real safety doubt is highlighted; "factors not scored yet" is not
const doubtBadge = g => g.safety_doubt ? '<span class="badge bg-warning text-dark">⚠ Safety check</span>' : '';
const dueBadge = g => {
  if (!g.due_date || CLOSED.includes(g.status)) return '';
  const d = (new Date(/Z|\+/.test(g.due_date) ? g.due_date : g.due_date + 'Z') - Date.now()) / 864e5;
  return d < 0 ? `<span class="badge bg-danger">Overdue ${Math.ceil(-d)}d</span>` : `<span class="badge bg-light text-dark border">Due in ${Math.ceil(d)}d</span>`;
};
async function staffQueue() {
  $('mainPane').innerHTML = `
    <div class="row g-3">
      <div class="col-lg-5">
        <div class="card-gov p-3">
          <div class="d-flex justify-content-between align-items-center mb-2">
            <h6 class="fw-bold mb-0" id="qHead">Complaints</h6>
            <div class="d-flex gap-1">
              <button class="btn btn-sm btn-outline-secondary" data-click="exportCsv" title="Export CSV"><i class="bi bi-download"></i> CSV</button>
              <button class="btn btn-sm btn-outline-secondary" data-click="qLoad" data-j0="true" aria-label="Refresh"><i class="bi bi-arrow-clockwise"></i></button>
            </div>
          </div>
          <div class="d-flex flex-wrap gap-1 mb-2" id="qTabs"></div>
          <div class="d-flex flex-wrap gap-2 mb-2">
            <input id="qSearch" type="search" class="form-control form-control-sm" style="min-width:140px;flex:1" placeholder="Search reference, text, place" value="${esc(QS.q)}" aria-label="Search">
            <select id="qStatus" class="form-select form-select-sm" style="width:auto" aria-label="Status"><option value="">All statuses</option>${STATUSES.map(s => `<option value="${s}" ${QS.status === s ? 'selected' : ''}>${s.replace(/_/g, ' ')}</option>`).join('')}</select>
            <select id="qSort" class="form-select form-select-sm" style="width:auto" aria-label="Sort"><option value="">By urgency</option><option value="due" ${QS.sort === 'due' ? 'selected' : ''}>Due soonest</option><option value="newest" ${QS.sort === 'newest' ? 'selected' : ''}>Newest</option></select>
            <div class="form-check form-switch ms-1 d-flex align-items-center gap-1"><input class="form-check-input" type="checkbox" id="qOver" ${QS.overdue ? 'checked' : ''}><label class="form-check-label small" for="qOver">Overdue</label></div>
          </div>
          <div class="list-scroll d-flex flex-column gap-2" id="qList"></div>
          <div id="qMore" class="text-center mt-2"></div>
        </div>
      </div>
      <div class="col-lg-7">
        <div class="card-gov p-3" id="detailPanel">
          <div class="text-center py-5 text-muted">
            <i class="bi bi-hand-index-thumb fs-1 d-block mb-2"></i>Select a complaint to view description, photos, report count, recurrence, and delay prediction.
          </div>
        </div>
      </div>
    </div>`;
  $('qSearch').oninput = e => { clearTimeout(QS.t); QS.t = setTimeout(() => { QS.q = e.target.value.trim(); qLoad(true); }, 350); };
  $('qStatus').onchange = e => { QS.status = e.target.value; qLoad(true); };
  $('qSort').onchange = e => { QS.sort = e.target.value; qLoad(true); };
  $('qOver').onchange = e => { QS.overdue = e.target.checked; qLoad(true); };
  await qLoad(true);
  if (QS.sel) loadDetail(QS.sel);
}
async function qLoad(reset) {
  if (!$('qList')) return;
  if (reset) QS.off = 0;
  const p = new URLSearchParams({ limit: 50, offset: QS.off, tab: QS.tab });
  if (QS.q) p.set('q', QS.q);
  if (QS.status) p.set('status', QS.status);
  if (QS.sort) p.set('sort', QS.sort);
  if (QS.overdue) p.set('overdue', 'true');
  try {
    const r = await api('/grievances?' + p);
    QS.items = reset ? r.items : QS.items.concat(r.items);
    QS.total = r.total;
    QS.counts = r.counts || {};
    qRender();
  } catch (e) { $('qList').innerHTML = `<p class="text-danger small mb-0">${esc(e.message)}</p>`; }
}
function qRender() {
  if (!$('qList')) return;
  $('qHead').textContent = `Complaints (${QS.total})`;
  $('qTabs').innerHTML = [['active', 'Active'], ['awaiting', 'Awaiting verification'], ['escalated', 'Escalated'], ['resolved', 'Resolved'], ['closed', 'Closed']]
    .map(([k, label]) => `<button class="btn btn-sm ${QS.tab === k ? 'btn-primary' : 'btn-outline-primary'}" data-click="actQTab" data-a0="${k}"><span>${label}</span> <span translate="no">${QS.counts[k] ?? 0}</span></button>`).join('');
  $('qList').innerHTML = QS.items.length ? QS.items.map(g => `
    <div class="queue-item p-2 ${g.reference_no === QS.sel ? 'selected' : ''}" tabindex="0" role="button" data-click="loadDetail" data-a0="${esc(g.reference_no)}" data-self="1" data-enter="click">
      <div class="d-flex justify-content-between align-items-center mb-1">
        <code class="small fw-bold">${g.policy_verdict === 'SENSITIVE_HOLD' ? '🔒 ' : ''}${esc(g.reference_no)}</code>
        <span>${doubtBadge(g)} <span class="badge badge-${esc(g.priority)}">${esc(levelName(g.priority))}</span></span>
      </div>
      ${g.incident_token ? `<div class="small mb-1"><code>${esc(g.incident_token)}</code></div>` : ''}
      <div class="small text-truncate mb-1" translate="no">${esc(g.raw_text)}</div>
      ${g.match_reason ? `<div class="small fst-italic mb-1">${g.match === 'exact' ? 'Exact' : 'Possibly related'}: ${esc(g.match_reason)}</div>` : ''}
      <div class="d-flex flex-wrap gap-1 align-items-center" style="font-size:11px">
        <span class="badge bg-light text-dark border">${esc(g.status)}</span>
        ${g.transfer_pending ? '<span class="badge bg-warning text-dark">Transfer pending</span>' : ''}
        ${(g.waiting_for || []).length ? `<span class="badge bg-info text-dark">Waiting for ${esc(g.waiting_for.join(', '))}</span>` : ''}
        <span class="badge bg-light text-dark border">${esc(g.department_id || 'Pending')}${g.secondary_department_id ? ' + ' + esc(g.secondary_department_id) : ''}</span>
        ${g.sentiment ? `<span class="badge ${g.sentiment === 'NEGATIVE' ? 'bg-danger-subtle text-danger border border-danger-subtle' : (g.sentiment === 'POSITIVE' ? 'bg-success-subtle text-success border border-success-subtle' : 'bg-light text-secondary border')}">${esc(g.sentiment)}</span>` : ''}
        ${dueBadge(g)}
        ${g.resolution ? `<div class="w-100"><span>Resolved by</span> <span translate="no">${esc(g.resolution.by)}, ${esc(new Date(g.resolution.at).toLocaleString())}</span> · <span>Days taken</span> ${g.resolution.days}${g.resolution.on_time === null ? '' : ` · <span>${g.resolution.on_time ? 'On time' : 'Late'}</span>`}${g.resolution.photo_id ? ' · <span>Proof photo attached</span>' : ''}</div>` : ''}
        ${g.recurrence_verified ? '<span class="badge bg-warning text-dark">Verified Recurring</span>' : (g.citizen_flagged_recurring ? '<span class="badge bg-secondary">Citizen Flagged Recurring</span>' : '')}
      </div>
    </div>`).join('') : '<p class="text-muted small mb-0">No complaints match.</p>';
  $('qMore').innerHTML = QS.items.length < QS.total ? `<button class="btn btn-sm btn-outline-primary" data-click="actQMore">Load more (${QS.total - QS.items.length} left)</button>` : '';
}

function backToList() { const l = $('qList') || $('pqList'), c = l && l.closest('.card-gov'); if (c) c.scrollIntoView({ behavior: 'smooth', block: 'start' }); }
async function loadDetail(ref, el) {
  QS.sel = ref;
  if (el !== undefined || $('qList')) qRender();
  let d;
  try { d = await api('/grievances/' + encodeURIComponent(ref)); }
  catch (e) {
    if (e.status !== 428) throw e;                       // confidential case: the server wants a reason on record
    const why = (window.prompt('This is a confidential case. Why are you opening it? (recorded in the access log)') || '').trim();
    if (!why) throw new Error('Reason required to open a confidential case');
    d = await api('/grievances/' + encodeURIComponent(ref), { headers: { 'X-Access-Reason': why } });
  }
  const g = d.grievance, closed = g.status === 'CITIZEN_SATISFIED' || g.status === 'CLOSED', sens = g.policy_verdict === 'SENSITIVE_HOLD', cat = d.category || {}, pred = d.delay_prediction, prec = d.precedents, rec = d.recurrence_hint;
  const photos = d.photos || [];
  const reassign = ME.role === 'ADMIN' ? `<button class="btn btn-sm btn-outline-primary" data-click="actToggleReBox"><i class="bi bi-signpost-split"></i> Re-route</button>` : '';
  const wrongDept = `<button class="btn btn-sm btn-outline-warning" data-click="flagWrongDept" data-a0="${esc(ref)}"><i class="bi bi-flag"></i> Wrong Dept</button>`;
  const wrongCat = `<button class="btn btn-sm btn-outline-warning" data-click="corrCat" data-a0="${esc(ref)}"><i class="bi bi-tags"></i> Wrong Category</button>`;
  const extSla = `<button class="btn btn-sm btn-outline-secondary" data-click="reqSlaExt" data-a0="${esc(ref)}"><i class="bi bi-calendar-plus"></i> +SLA</button>`;
  const printBtn = `<button class="btn btn-sm btn-outline-secondary" data-click="actPrint"><i class="bi bi-printer"></i> Print</button>`;

  $('detailPanel').innerHTML = `
    <button class="btn btn-sm btn-outline-secondary d-lg-none mb-2" data-click="backToList"><i class="bi bi-arrow-left"></i> Back to list</button>
    <div class="d-flex flex-wrap justify-content-between align-items-start gap-2 mb-2">
      <div>
        <h6 class="fw-bold mb-0">${esc(g.reference_no)} <span class="badge badge-${esc(g.priority)} ms-1">${esc(levelName(g.priority))}</span> ${doubtBadge(g)}</h6>
        <div class="small text-muted">${esc(cat.category)} · ${esc(cat.subcategory)} · ${esc(g.locality)}, ${esc(g.taluka)}</div>
      </div>
      <div class="d-flex flex-wrap gap-1">${printBtn} ${extSla} ${wrongDept} ${wrongCat} ${reassign}</div><div id="ccBox" class="mt-2"></div>
    </div>

    ${g.incident_token ? `<div class="mb-2 small"><strong>Token:</strong> <code>${esc(g.incident_token)}</code> · <strong>Geohash:</strong> <code>${esc(g.geohash || '—')}</code> · <strong>Reports in incident:</strong> ${esc(String(g.incident_report_count || 1))}</div>` : ''}
    <div id="locBox"></div>
    <div id="nearBox"></div>
    ${sens ? `<div class="alert alert-danger py-2 px-2 small mb-2"><strong>Sensitive case.</strong> The citizen's identity is protected. Handle through human review and do not share details outside this case.</div>` : ''}
    ${ME.role === 'ADMIN' ? `<div id="reBox" class="d-none border rounded-3 p-2 mb-2 small"><div class="row g-2"><div class="col-sm-6"><select id="reDept" class="form-select form-select-sm" aria-label="Department">${DEPTS.map(x => `<option value="${esc(x.department_id)}" ${x.department_id === g.department_id ? 'selected' : ''}>${esc(x.department_id)} · ${esc(x.department_name)}</option>`).join('')}</select></div><div class="col-sm-6"><input id="reWho" class="form-control form-control-sm" placeholder="Assignee" value="${esc(g.assigned_to || '')}" maxlength="150" aria-label="Assignee"></div></div><button class="btn btn-sm btn-trust mt-2" data-click="reassign" data-a0="${esc(ref)}">Confirm re-route</button></div>` : ''}
    ${departmentBox(ref, d)}
    ${g.secondary_department_id && !d.tasks ? `<div class="alert alert-info py-1.5 px-2 small mb-2">Mixed-department issue: both <strong>${esc(g.department_id)}</strong> and <strong>${esc(g.secondary_department_id)}</strong> notified.</div>` : ''}

    <div class="p-2.5 p-2 rounded-3 mb-3" style="background:var(--ice)">
      ${d.citizen_original ? `<div class="small fw-semibold mb-1">Citizen's own words</div>
      <div class="small mb-2" style="white-space:pre-wrap" translate="no">${esc(d.citizen_original)}</div>
      <div class="small fw-semibold mb-1">Summary the citizen confirmed</div>` : '<div class="small fw-semibold mb-1">Complaint as written</div>'}
      <div class="small" translate="no">${esc(g.raw_text)}</div>
      ${g.language !== I18N.name() ? `<div class="mt-1"><button class="btn btn-sm btn-outline-secondary py-0" data-click="trCase" data-a0="${esc(ref)}"><i class="bi bi-translate me-1"></i>Translate complaint</button><div id="trOut" class="small mt-1 text-body-secondary"></div></div>` : ''}
      <div class="small text-muted mt-1">Complainant: <code>${esc(g.citizen_id)}</code> · Verdict: <strong>${esc(g.policy_verdict)}</strong> (${Math.round((g.confidence || 0)*100)}%)</div>
    </div>

    <div id="urgBox" class="mb-3"></div>
    ${d.sla ? `<div class="small mb-2">${slaLine(d.sla)}</div>` : ''}

    <div class="row g-2 mb-3">
      <div class="col-md-6">
        <div class="p-2 rounded-3 border h-100 small">
          <div class="fw-semibold mb-1"><i class="bi bi-people me-1"></i>Reports &amp; Recurrence</div>
          <div>People reporting this issue: <strong>${g.report_count || 1}</strong></div>
          ${g.recurrence_note ? `<div class="mt-1 ${g.recurrence_verified ? 'text-danger fw-semibold' : 'text-muted'}">${esc(g.recurrence_note)}</div>` : ''}
          ${rec && rec.possible_recurrence ? `<div class="mt-1 text-warning-emphasis">${esc(rec.note)}</div>` : ''}
        </div>
      </div>
      <div class="col-md-6">
        <div class="p-2 rounded-3 border h-100 small">
          <div class="fw-semibold mb-1"><i class="bi bi-clock-history me-1"></i>Delay Prediction</div>
          ${pred ? `<div>Est. Total: <strong>${pred.predicted_total_days}d</strong> (SLA ${pred.sla_days}d) · Breach risk: <strong>${Math.round(pred.breach_probability*100)}%</strong></div>
          <ul class="mb-0 ps-3 mt-1 text-muted">${(pred.factors || []).map(f => `<li>${esc(f)}</li>`).join('')}</ul>` : '—'}
        </div>
      </div>
    </div>

    ${photos.length ? `
      <div class="mb-3">
        <div class="small fw-semibold mb-1"><i class="bi bi-camera me-1"></i>Attached Photos (${photos.length})</div>
        <div class="d-flex flex-wrap gap-2" id="photoBox"></div>
      </div>` : ''}

    ${prec && prec.suggested_resolution_note ? `
      <div class="p-2 rounded-3 mb-3 small" style="background:var(--mint)">
        <div class="fw-semibold text-success mb-1"><i class="bi bi-lightbulb me-1"></i>What Worked (Case Memory)</div>
        <div>${esc(prec.suggested_resolution_note)}</div>
      </div>` : ''}

    ${closed ? `<div class="alert alert-success py-2 px-2 small mb-3">${g.status === 'CLOSED' ? 'Closed: the review period ended.' : 'Closed: the citizen confirmed the resolution.'}</div>` : `<div class="d-flex flex-wrap gap-2 align-items-center mb-2">
      <input id="resNote" class="form-control form-control-sm flex-grow-1" style="min-width:180px" placeholder="Resolution / progress note" maxlength="1000" aria-label="Note">
      ${g.language && g.language !== 'English' ? `<button class="btn btn-sm btn-outline-secondary" title="Translate this note into the citizen's language (${esc(g.language)}); review before saving" data-click="trNote" data-a0="${esc(ref)}"><i class="bi bi-translate"></i></button>` : ''}
      <button class="btn btn-sm btn-outline-primary" data-click="setStatus" data-a0="${esc(ref)}" data-a1="IN_PROGRESS">In Progress</button>
      ${ME.role !== 'JUNIOR' ? `<button class="btn btn-sm btn-action" data-click="setStatus" data-a0="${esc(ref)}" data-a1="RESOLVED">Resolve without proof</button>` : ''}
    </div>
    <div class="d-flex align-items-center gap-2 mb-3 small">
      <label class="text-muted mb-0">After-fix photo:</label>
      <input type="file" accept="image/*" capture="environment" class="form-control form-control-sm" style="max-width:240px" data-change="uploadAfterPhoto" data-a0="${esc(ref)}" data-self="1"${d.photo_evidence ? ' data-loc="1"' : ''}>
    </div>`}
    ${photoCheckHtml(d)}

    <div class="small fw-semibold mb-1">Timeline</div>
    <ul class="list-unstyled small mb-0">
      ${(d.status_history || []).map(h => `<li class="border-bottom py-1"><span class="text-muted">${when(h.timestamp)}</span> · <strong>${esc(h.to_status)}</strong> (${esc(h.actor)})${h.note ? ': <span translate="no">' + esc(h.note) + '</span>' : ''}</li>`).join('')}
    </ul>`;
  // On a phone the detail stacks under the list: bring it into view (field officers work one-handed).
  if (window.matchMedia('(max-width: 991.98px)').matches) $('detailPanel').scrollIntoView({ behavior: 'smooth', block: 'start' });

  loadLoc(ref);
  loadTopDupSuggestions(ref, g, $('detailPanel'));
  if (window.FieldUI) FieldUI.caseView(ref);
  if (window.UrgencyUI) UrgencyUI.caseView(d, ref);
  if (window.EvidenceUI) EvidenceUI.caseView(ref, $('detailPanel'));
  if (window.DupAiUI) DupAiUI.caseView(ref, $('detailPanel'));
  if (Number.isFinite(g.latitude)) loadNear(ref);
  if (photos.length) {
    const box = $('photoBox');
    for (const p of photos) {
      fetch('/api/photos/' + p.id, { headers: { Authorization: 'Bearer ' + TOKEN } })
        .then(r => r.blob())
        .then(b => {
          const wrap = document.createElement('div');
          const img = document.createElement('img');
          img.src = URL.createObjectURL(b);
          img.className = 'photo-thumb d-block'; img.style.cursor = 'zoom-in'; img.onclick = () => openLb(img.src);
          const meta = document.createElement('div');
          meta.className = 'text-muted mt-1';
          meta.style.fontSize = '11px';
          meta.textContent = p.kind === 'RESOLUTION' ? 'After (work done)' : 'Before (from citizen)';
          wrap.appendChild(img); wrap.appendChild(meta); box.appendChild(wrap);
        }).catch(() => {});
    }
  }
}

async function loadTopDupSuggestions(ref, g, panel) {
  if (!g || g.status === 'SENSITIVE_HOLD' || g.identity_mask || $('topDupSugBox')) return;
  try {
    const r = await api(`/grievances/${encodeURIComponent(ref)}/duplicate-suggestions`);
    if (QS.sel !== ref || $('topDupSugBox')) return;
    if (!r.suggestions || !r.suggestions.length) return;
    const box = document.createElement('div');
    box.id = 'topDupSugBox';
    box.className = 'border rounded-3 p-2 mb-3 small';
    const hdr = document.createElement('div');
    hdr.className = 'fw-semibold mb-1';
    hdr.textContent = `Top Duplicate Suggestions (${r.suggestions.length}) · ${r.ordered_by === 'e5_pattern' ? 'e5 pattern order' : 'current order'}`;
    box.appendChild(hdr);
    for (const s of r.suggestions.slice(0, 3)) {
      const row = document.createElement('div');
      row.className = 'border-top pt-2 mt-2';
      const title = document.createElement('div');
      title.textContent = `${s.reference_no} · sim ${s.similarity} · ${s.priority || ''} · ${s.locality || ''}`;
      const txt = document.createElement('div');
      txt.className = 'text-muted my-1';
      txt.setAttribute('translate', 'no');
      txt.textContent = s.raw_text || '';
      const btns = document.createElement('div');
      btns.className = 'd-flex gap-2';
      const mkBtn = (label, cls, approve) => {
        const b = document.createElement('button');
        b.type = 'button';
        b.className = 'btn btn-sm ' + cls;
        b.textContent = label;
        b.onclick = () => act(async () => {
          await api(`/grievances/${encodeURIComponent(ref)}/duplicate-suggestions/decide`, {
            method: 'POST',
            json: { other_ref: s.reference_no, approve },
          });
          toast(approve ? `Approved duplicate ${s.reference_no}` : `Rejected duplicate ${s.reference_no}`);
          loadDetail(ref);
          qLoad(true);
        });
        return b;
      };
      btns.append(mkBtn('Approve', 'btn-action', true), mkBtn('Reject', 'btn-outline-danger', false));
      row.append(title, txt, btns);
      box.appendChild(row);
    }
    panel.prepend(box);
  } catch (e) {}
}

/* Two-department complaints: own task in full, the other department's status only. */
function departmentBox(ref, d) {
  const mine = d.tasks || [], other = d.other_tasks || [];
  const add = ME.role === 'JUNIOR' && !['RESOLVED', 'CITIZEN_SATISFIED', 'CLOSED'].includes(d.grievance.status)
    ? `<button class="btn btn-sm btn-outline-secondary py-0 mt-1" data-click="addDept" data-a0="${esc(ref)}">Request another department</button>` : '';
  if (mine.length + other.length < 2) return add ? `<div class="mb-2">${add}</div>` : '';
  const line = (t, own) => `<div><strong>${esc(t.department_id || 'Pending')}</strong>${t.primary ? ' (primary)' : ''} · ${esc(t.status)}${own && t.blocked ? ' · waiting for the other department to finish first' : ''}${own ? '' : ' · other department'}</div>`;
  return `<div class="alert alert-info py-2 px-2 small mb-2">${mine.map(t => line(t, true)).join('')}${other.map(t => line(t, false)).join('')}
    ${(d.waiting_for || []).length ? `<div class="fw-semibold mt-1">Waiting for the other department: ${esc(d.waiting_for.join(', '))}</div>` : ''}${add}</div>`;
}
const addDept = ref => act(async () => {
  const value = (window.prompt('Which department should be added? Enter its ID, for example D002.') || '').trim().toUpperCase();
  if (!value) return;
  const reason = (window.prompt('Why is this department needed?') || '').trim();
  if (!reason) return;
  await api('/approval-requests', { method: 'POST', json: { reference_no: ref, action_type: 'add_department', value, reason } });
  toast('Sent to your senior'); loadDetail(ref);
});
/* Senior and admin: order of work, each task's deadline, removing the second department. */
const planLoad = () => act(async () => {
  const ref = $('plRef').value.trim();
  const d = await api(`/grievances/${encodeURIComponent(ref)}/departments`);
  const all = d.tasks;
  $('plOut').innerHTML = (all.length ? all.map(t => `<div class="border-top py-2">
      <div><strong>${esc(t.department_id || 'Pending')}</strong>${t.department_id === d.primary ? ' (primary)' : ''} · ${esc(t.status)} · due ${t.due_date ? esc(new Date(t.due_date + 'Z').toLocaleString()) : '—'}${t.blocked ? ' · blocked' : ''}</div>
      <div class="row g-1 mt-1"><div class="col-md-4"><select class="form-select form-select-sm" id="plAfter${t.id}" aria-label="Start after"><option value="">Can start now</option>${all.filter(x => x.id !== t.id).map(x => `<option value="${x.id}" ${x.id === t.depends_on_task_id ? 'selected' : ''}>After ${esc(x.department_id)}</option>`).join('')}</select></div>
      <div class="col-md-4"><input type="datetime-local" class="form-control form-control-sm" id="plDue${t.id}" aria-label="New deadline"></div>
      <div class="col-md-4 d-flex gap-1"><button class="btn btn-sm btn-action" data-click="planSave" data-j0="${t.id}">Save</button>
      ${t.department_id !== d.primary ? `<button class="btn btn-sm btn-outline-danger" data-click="planRemove" data-a0="${esc(t.department_id)}">Remove</button>` : ''}</div></div></div>`).join('') : '<p class="text-muted mb-0">No tasks you can change.</p>')
    + d.other_tasks.map(t => `<div class="border-top py-1">${esc(t.department_id)} · ${esc(t.status)} · other department</div>`).join('');
});
const planSave = id => act(async () => {
  const reason = (window.prompt('Reason for this change') || '').trim();
  if (!reason) return;
  const json = { after_task_id: Number($('plAfter' + id).value) || null, reason };
  if ($('plDue' + id).value) json.due_date = new Date($('plDue' + id).value).toISOString();
  await api(`/tasks/${id}/plan`, { method: 'POST', json });
  toast('Saved'); planLoad();
});
const planRemove = dept => act(async () => {
  const reason = (window.prompt(`Why remove ${dept}?`) || '').trim();
  if (!reason) return;
  await api(`/grievances/${encodeURIComponent($('plRef').value.trim())}/departments/${encodeURIComponent(dept)}/remove`, { method: 'POST', json: { reason } });
  toast('Department removed'); planLoad();
});

const setStatus = (ref, st) => act(async () => {
  const r = await api(`/grievances/${encodeURIComponent(ref)}/status`, { method: 'PATCH', json: { status: st, note: $('resNote').value.trim() || undefined } });
  toast(`Updated ${ref} -> ${r.new_status}` + (r.waiting_for.length ? `. Waiting for: ${r.waiting_for.join(', ')}` : '')); loadDetail(ref); qLoad(true);
});
const flagWrongDept = ref => act(async () => {
  const path = `/grievances/${encodeURIComponent(ref)}`;
  const [depts, hint] = await Promise.all([api('/departments'), api(`${path}/department-suggestion`)]);
  $('ccBox').innerHTML = `<div class="border rounded-3 p-2 small">
    <select id="wdDept" class="form-select form-select-sm mb-1" aria-label="Correct department"><option value="">Choose the correct department</option>${depts.map(d => `<option value="${esc(d.department_id)}">${esc(d.department_id)} · ${esc(d.department_name)}</option>`).join('')}</select>
    ${hint.department_id ? `<div class="text-muted mb-1">Suggestion: ${esc(hint.department_id)}</div>` : ''}
    <input id="wdReason" class="form-control form-control-sm mb-1" maxlength="400" placeholder="Reason (required)" aria-label="Reason">
    <button class="btn btn-sm btn-trust" data-click="sendWrongDept" data-a0="${esc(ref)}">${ME.role === 'ADMIN' ? 'Move' : 'Send to senior'}</button></div>`;
});
const sendWrongDept = ref => act(async () => {
  const department_id = $('wdDept').value, reason = $('wdReason').value.trim();
  if (!department_id || reason.length < 5) { toast('Choose a department and give a reason'); return; }
  const r = await api(`/grievances/${encodeURIComponent(ref)}/flag-wrong-dept`, { method: 'POST', json: { department_id, reason } });
  toast(r.status === 'PENDING_APPROVAL' ? 'Transfer pending senior approval' : r.status === 'ALREADY_PENDING' ? 'A transfer is already pending' : 'Department changed');
  $('ccBox').textContent = '';
  qLoad(true);
});
const corrCat = ref => act(async () => {
  const cats = await api('/categories');
  $('ccBox').innerHTML = `<div class="input-group input-group-sm"><select class="form-select" id="ccSel">${cats.map(c => `<option value="${esc(c.category_id)}">${esc(c.category_id)} · ${esc(c.subcategory)}</option>`).join('')}</select>
    <input class="form-control" id="ccWhy" maxlength="200" placeholder="Why? (optional)"><button class="btn btn-warning" id="ccGo">Record</button></div>
    <div class="form-text">Recorded for AI quality review. The case itself is not changed.</div>`;
  $('ccGo').onclick = () => act(async () => {
    await api(`/grievances/${encodeURIComponent(ref)}/correct-category`, { method: 'POST', json: { category_id: $('ccSel').value, reason: $('ccWhy').value.trim() } });
    $('ccBox').textContent = ''; toast('Correction recorded');
  });
});
const reassign = ref => act(async () => {
  const dept = $('reDept').value, who = $('reWho').value.trim() || 'Unassigned';
  await api(`/grievances/${encodeURIComponent(ref)}/assign`, { method: 'PATCH', json: { department_id: dept, assignee: who } });
  toast(`Re-routed ${ref} to ${dept}`); loadDetail(ref); qLoad(true);
});

async function staffDups() {
  const incs = ME.role === 'SENIOR' ? [] : await api('/incidents');
  const merges = ME.role === 'JUNIOR' ? null : await api('/merges');
  const review = merges === null ? '' : `<div class="card-gov p-3 mb-2 small"><h6 class="fw-bold mb-2">Merges to review</h6>
    ${merges.length ? merges.map(g => `<div class="border rounded-3 p-2 mb-2">
      <div class="d-flex justify-content-between align-items-center"><strong>Incident #${g.incident_id} · parent <code>${esc(g.parent || 'hidden')}</code></strong>
      ${g.can_undo ? `<button class="btn btn-sm btn-outline-danger py-0" data-click="undoMerge" data-j0="${g.incident_id}">Undo whole group</button>` : '<span class="text-muted">Admin must undo</span>'}</div>
      ${g.members.map(m => `<div class="d-flex justify-content-between align-items-center border-top mt-1 py-1">
        <span><code>${esc(m.grievance_id)}</code> (sim ${m.similarity}) · by <span translate="no">${esc(m.merged_by || '—')}</span> · ${m.merged_at ? esc(new Date(m.merged_at + 'Z').toLocaleString()) : '—'}</span>
        ${g.can_undo ? `<button class="btn btn-sm btn-outline-danger py-0" data-click="undoMerge" data-j0="${g.incident_id}" data-j1="${m.member_id}">Remove</button>` : ''}</div>`).join('')}
    </div>`).join('') : '<p class="text-muted mb-0">No merges to review.</p>'}</div>`;
  $('mainPane').innerHTML = ME.role === 'SENIOR' ? review : review + `<div class="card-gov p-3"><h6 class="fw-bold mb-2">Suggested &amp; Confirmed Duplicate Clusters</h6>
    <p class="small text-muted">Every citizen keeps their own ticket; confirming creates one consolidated work order and notifies each member.</p>
    ${incs.length ? incs.map(i => `
      <div class="border rounded-3 p-2.5 p-2 mb-2 small">
        <div class="d-flex justify-content-between"><strong>Incident #${i.incident_id} · ${esc(i.locality)}, ${esc(i.taluka)}</strong><span class="badge bg-light text-dark border">${esc(i.status)}</span></div>
        <div class="mt-1">${(i.members||[]).map(m => `
          <div class="d-flex justify-content-between align-items-center py-1 border-top mt-1">
            <span><code>${esc(m.grievance_id)}</code> (sim ${m.similarity}) · ${esc(m.status)}${m.ai_found ? ' <span class="badge bg-info text-dark" title="Urgency rises when you confirm this report, not before">Waiting for confirmation</span>' : ''}${m.location_verdict === 'UNCERTAIN' ? ' <span class="badge bg-warning text-dark" title="' + esc(m.match_reason || '') + '">Same place? You decide</span>' : m.location_verdict === 'LIKELY' ? ' <span class="badge bg-light text-dark border" title="' + esc(m.match_reason || '') + '">Same place</span>' : ''}${m.ai_says_different && m.status !== 'REJECTED' ? ' <span class="badge bg-secondary">AI says different</span>' : ''}</span>
            ${m.status === 'SUGGESTED' ? `<span>${m.can_confirm === false ? '<span class="text-muted me-1">Admin must confirm</span>' : `<button class="btn btn-xs btn-sm btn-action py-0 me-1" data-click="dupAct" data-j0="${m.member_id}" data-a1="confirm">Confirm</button>`}<button class="btn btn-xs btn-sm btn-outline-danger py-0" data-click="dupAct" data-j0="${m.member_id}" data-a1="reject">Reject</button></span>` : (m.ai_says_different && m.status === 'CONFIRMED' && ME.role !== 'JUNIOR' ? `<button class="btn btn-sm btn-outline-danger py-0" data-click="dupAct" data-j0="${m.member_id}" data-a1="reject">Remove</button>` : '')}
          </div>`).join('')}</div>
      </div>`).join('') : '<p class="text-muted small mb-0">No duplicate clusters yet.</p>'}</div>`;
}
function openLb(src) { const l = $('lb'); l.querySelector('img').src = src; l.style.display = 'flex'; }
document.addEventListener('keydown', e => { if (e.key === 'Escape') $('lb').style.display = 'none'; });
const undoMerge = (incidentId, memberId) => act(async () => {
  const reason = (prompt('Reason for undoing this merge') || '').trim();
  if (!reason) return;
  const r = await api(`/incidents/${incidentId}/undo`, { method: 'POST', json: { reason, member_id: memberId ?? null } });
  toast(`Removed ${r.removed.length}, reopened ${r.reopened.length}` + (r.still_closed.length ? `. Already closed: ${r.still_closed.join(', ')}` : ''));
  staffDups();
});
const dupAct = (id, a) => act(async () => { await api(`/incidents/members/${id}/${a}`, { method: 'POST' }); toast(`Cluster member ${a}ed`); staffDups(); });

const slaLine = s => `Days used: ${s.days_used} of ${s.deadline_day} · ${s.days_left < 0 ? 'Overdue' : 'Days left: ' + s.days_left} · Can still be extended by ${s.can_extend_by} (limit ${s.max_days})`;
async function staffWorkerFlags() {
  const rows = await api('/worker-flags');
  $('mainPane').innerHTML = `<div class="card-gov p-3 small"><h6 class="fw-bold mb-2">Worker flags (${rows.length})</h6>
    ${rows.length ? rows.map(f => `<div class="border-top py-2 d-flex justify-content-between align-items-center flex-wrap gap-2">
      <span><span translate="no">${esc(f.worker)}</span> · <code>${esc(f.reference_no)}</code> · ${esc(f.reason)} · ${esc(when(f.at))}</span>
      <button class="btn btn-sm btn-outline-secondary py-0" data-click="flagClear" data-j0="${f.id}">Clear</button></div>`).join('') : '<p class="text-muted mb-0">No open flags.</p>'}</div>`;
}
const flagClear = id => act(async () => {
  const reason = (prompt('Reason for clearing this flag') || '').trim();
  if (!reason) return;
  await api(`/worker-flags/${id}/clear`, { method: 'POST', json: { reason } });
  toast('Flag cleared');
  staffWorkerFlags();
});

async function staffEscalations() {
  const rows = await api('/escalations');
  $('mainPane').innerHTML = `<div class="card-gov p-3 small"><h6 class="fw-bold mb-2">Escalations (${rows.length})</h6>
    <p class="text-muted">To close one with a worker's proof, use Field Work. Otherwise resolve or reject it here.</p>
    ${rows.length ? rows.map(r => `<div class="border rounded-3 p-2 mb-2">
      <div class="d-flex justify-content-between flex-wrap gap-2"><span><code>${esc(r.reference_no)}</code> · ${esc(r.level)}</span>
        <span class="${r.overdue ? 'text-danger' : 'text-muted'}">Review by ${esc(when(r.review_due))}</span></div>
      <div translate="no" style="white-space:pre-wrap">${esc(r.reason)}</div>
      <button class="btn btn-sm btn-outline-secondary py-0 my-1" data-click="attRead" data-j0="${r.id}" data-a1="${esc(r.reference_no)}">Read complaint</button>
      <div id="attText${r.id}" class="mb-1" style="white-space:pre-wrap" translate="no"></div>
      <div class="row g-2">
        <div class="col-md-6"><input id="escNote${r.id}" class="form-control form-control-sm" placeholder="Reason (required, the citizen sees a rejection reason)" maxlength="500" aria-label="Reason"></div>
        <div class="col-md-3"><button class="btn btn-sm btn-action w-100" data-click="escResolve" data-j0="${r.id}" data-a1="${esc(r.reference_no)}">Resolve</button></div>
        <div class="col-md-3"><button class="btn btn-sm btn-outline-danger w-100" data-click="escReject" data-j0="${r.id}">Reject</button></div>
      </div></div>`).join('') : '<p class="text-muted mb-0">No open escalations.</p>'}</div>`;
}
const escResolve = (id, ref) => act(async () => {
  const note = $('escNote' + id).value.trim();
  if (note.length < 3) throw new Error('Write the reason first.');
  await api(`/grievances/${encodeURIComponent(ref)}/status`, { method: 'PATCH', json: { status: 'RESOLVED', note } });
  toast('Resolved');
  staffEscalations();
});
const escReject = id => act(async () => {
  const reason = $('escNote' + id).value.trim();
  if (reason.length < 5) throw new Error('Write the reason first.');
  await api(`/escalations/${id}/reject`, { method: 'POST', json: { reason } });
  toast('Escalation rejected');
  staffEscalations();
});

let ATT_OWNERS = [];
async function staffAttention() {
  const [data, depts] = await Promise.all([api('/attention'), api('/departments')]);
  ATT_OWNERS = data.owners;
  $('mainPane').innerHTML = `<div class="card-gov p-3 small"><h6 class="fw-bold mb-2">Needs attention (${data.items.length})</h6>
    ${data.items.length ? data.items.map(f => `<div class="border rounded-3 p-2 mb-2">
      <div class="d-flex justify-content-between flex-wrap gap-2"><span><span class="badge ${f.type === 'SENSITIVE' ? 'bg-danger' : 'bg-warning text-dark'}">${esc(f.type)}</span>
        <code>${esc(f.reference_no)}</code> · ${esc(f.department_id || 'No department')} · moves: ${f.moves}</span>
        <span class="${f.overdue ? 'text-danger' : 'text-muted'}">Since ${esc(when(f.since))}</span></div>
      <button class="btn btn-sm btn-outline-secondary py-0 my-1" data-click="attRead" data-j0="${f.id}" data-a1="${esc(f.reference_no)}">Read complaint</button>
      <div id="attText${f.id}" class="mb-1" style="white-space:pre-wrap" translate="no"></div>
      <div class="row g-2">
        <div class="col-md-4"><select id="attDept${f.id}" class="form-select form-select-sm" aria-label="Department">${optionList([['', 'Choose a department']].concat(depts.map(d => [d.department_id, `${d.department_id} · ${d.department_name}`])), f.department_id)}</select></div>
        <div class="col-md-3"><select id="attOwner${f.id}" class="form-select form-select-sm" aria-label="Owner">${optionList([['', 'Choose an owner']].concat(ATT_OWNERS.map(o => [o.id, o.department_id ? `${o.name} (${o.department_id})` : o.name])), '')}</select></div>
        <div class="col-md-3"><input id="attNote${f.id}" class="form-control form-control-sm" placeholder="Note (required)" maxlength="300" aria-label="Note"></div>
        <div class="col-md-2"><button class="btn btn-sm btn-action w-100" data-click="attClear" data-j0="${f.id}">Clear flag</button></div>
      </div></div>`).join('') : '<p class="text-muted mb-0">Nothing needs attention.</p>'}</div>`;
}
const attRead = (id, ref) => act(async () => {
  const path = '/grievances/' + encodeURIComponent(ref);
  let d;
  try { d = await api(path); }
  catch (e) {
    if (e.status !== 428) throw e;
    const why = (window.prompt('This is a confidential case. Why are you opening it? (recorded in the access log)') || '').trim();
    if (!why) return;
    d = await api(path, { headers: { 'X-Access-Reason': why } });
  }
  $('attText' + id).textContent = d.grievance.raw_text;
});
const attClear = id => act(async () => {
  const json = { department_id: $('attDept' + id).value, owner_user_id: Number($('attOwner' + id).value), note: $('attNote' + id).value.trim() };
  if (!json.department_id || !json.owner_user_id || json.note.length < 5) throw new Error('Choose a department and an owner, and write a note.');
  await api(`/attention/${id}/clear`, { method: 'POST', json });
  toast('Flag cleared');
  staffAttention();
});

async function staffApprovals() {
  const [rows, depts, moved] = await Promise.all([api('/autonomy/approvals?status=ALL'), api('/departments'), api('/transfers')]);
  const decider = ME.role !== 'JUNIOR';
  const show = (p, key) => esc(String(p[key] ?? '—'));
  $('mainPane').innerHTML = `<div class="card-gov p-3 mb-2 small"><h6 class="fw-bold mb-2">${decider ? 'Make a change' : 'New request'}</h6>
    <div class="row g-2"><div class="col-md-3"><input id="apRef" class="form-control form-control-sm" placeholder="Complaint number" aria-label="Complaint number"></div>
    <div class="col-md-3"><select id="apType" class="form-select form-select-sm" aria-label="Request type"><option value="reroute_department">Change department</option><option value="add_department">Add second department</option><option value="extend_sla">Change deadline</option>${decider ? '<option value="take_over">Take over (value = correct department)</option>' : ''}</select></div>
    <div class="col-md-6"><input id="apValue" class="form-control form-control-sm" list="apDepts" placeholder="Department ID, or days such as 3 or -2" aria-label="New value">
    <datalist id="apDepts">${depts.map(d => `<option value="${esc(d.department_id)}">${esc(d.department_name)}</option>`).join('')}</datalist></div>
    <div class="col-md-9"><input id="apReason" class="form-control form-control-sm" placeholder="Reason (required)" maxlength="400" aria-label="Reason"></div>
    <div class="col-md-3"><button class="btn btn-sm btn-action w-100" data-click="appNew">${decider ? 'Apply' : 'Send to senior'}</button></div></div></div>
    ${decider ? `<div class="card-gov p-3 mb-2 small"><h6 class="fw-bold mb-2">Two-department complaint</h6>
      <div class="d-flex gap-2"><input id="plRef" class="form-control form-control-sm" placeholder="Complaint number" aria-label="Complaint number"><button class="btn btn-sm btn-outline-primary" data-click="planLoad">Show tasks</button></div><div id="plOut" class="mt-2"></div></div>` : ''}
    <div class="card-gov p-3"><h6 class="fw-bold mb-2">Requests</h6>
    ${rows.length ? rows.map(r => `<div class="border rounded-3 p-2 mb-2 small d-flex justify-content-between align-items-center gap-2 flex-wrap">
      <div><strong>${esc(r.action_type)}</strong> on <code>${esc(r.grievance_id)}</code> · ${esc(r.status)}
        <div>${show(r.payload, 'old_value')} → ${show(r.payload, 'new_value')}</div>
        ${r.sla ? `<div>${slaLine(r.sla)}</div>` : ''}
        <div class="text-muted" translate="no">${esc(r.requested_by || '')}: ${esc(r.reason)}${r.decision_note ? ' · Note: ' + esc(r.decision_note) : ''}</div></div>
      ${r.status !== 'PENDING_APPROVAL' ? '' : `<div class="d-flex gap-1">${decider ? `<button class="btn btn-sm btn-action" data-click="appAct" data-j0="${r.id}" data-a1="approve">Approve</button><button class="btn btn-sm btn-outline-secondary" data-click="appAct" data-j0="${r.id}" data-a1="change">Change value</button><button class="btn btn-sm btn-outline-danger" data-click="appAct" data-j0="${r.id}" data-a1="reject">Reject</button>` : r.mine ? `<button class="btn btn-sm btn-outline-danger" data-click="appAct" data-j0="${r.id}" data-a1="withdraw">Withdraw</button>` : ''}</div>`}
    </div>`).join('') : '<p class="text-muted small mb-0">No requests.</p>'}</div>
    <div class="card-gov p-3 mt-2 small"><h6 class="fw-bold mb-2">Transfers</h6>
    ${moved.length ? moved.map(t => `<div class="border-top py-1 d-flex justify-content-between align-items-center"><span><code>${esc(t.reference_no)}</code> moved to ${esc(t.moved_to)} (from ${esc(t.from || '—')})</span>
      ${t.can_send_back ? `<button class="btn btn-sm btn-outline-danger py-0" data-click="sendTransferBack" data-j0="${t.id}">Send back</button>` : ''}</div>`).join('') : '<p class="text-muted mb-0">No transfers.</p>'}</div>`;
}
const appNew = () => act(async () => {
  const ref = $('apRef').value.trim(), type = $('apType').value, value = $('apValue').value.trim(), reason = $('apReason').value.trim();
  if (type === 'take_over') {
    await api(`/grievances/${encodeURIComponent(ref)}/take-over`, { method: 'POST', json: { department_id: value, reason } });
    toast('You now own this case. Change the worker from Field Work.');
    staffApprovals();
    return;
  }
  const r = await api('/approval-requests', { method: 'POST', json: { reference_no: ref, action_type: type, value, reason } });
  toast(r.status === 'ALREADY_PENDING' ? 'A request of this type is already pending' : `Request ${r.status.toLowerCase()}`);
  staffApprovals();
});
const appAct = (id, a) => act(async () => {
  const json = {};
  if (a === 'change') {
    json.value = (prompt('New value (department ID or number of days)') || '').trim();
    if (!json.value) return;
  }
  if (a === 'reject') {
    json.note = (prompt('Reason for rejecting') || '').trim();
    if (!json.note) return;
  }
  const path = a === 'change' ? 'approve' : a;
  const r = await api(`/autonomy/approvals/${id}/${path}`, { method: 'POST', json });
  toast(r.hours_left < 48 ? 'Approved. Less than 48 hours left: you may extend under Change deadline.' : `Request ${r.status.toLowerCase()}`);
  staffApprovals();
});
const sendTransferBack = id => act(async () => {
  const reason = (prompt('Reason for sending this back') || '').trim();
  if (!reason) return;
  await api(`/transfers/${id}/send-back`, { method: 'POST', json: { reason } });
  toast('Transfer sent back');
  staffApprovals();
});

async function staffHotspots() {
  const rows = await api('/analytics/hotspots');
  $('mainPane').innerHTML = `<div class="card-gov p-3"><h6 class="fw-bold mb-2">Taluka &amp; Locality Hotspots (${rows.length})</h6>
    <div class="table-responsive"><table class="table table-sm small mb-0">
      <thead><tr><th>Taluka</th><th>Locality</th><th>Dept</th><th>Total</th><th>Open</th><th>Recurring</th><th>L4+</th></tr></thead>
      <tbody>${rows.map(r => `<tr><td>${esc(r.taluka)}</td><td>${esc(r.locality)}</td><td><code>${esc(r.department_id)}</code></td><td><strong>${r.total_reports}</strong></td><td>${r.open_count}</td><td>${r.recurring_count}</td><td>${r.critical_count}</td></tr>`).join('') || '<tr><td colspan="7" class="text-muted">No data yet</td></tr>'}</tbody>
    </table></div></div>`;
}

function dlCsv(path, name) {
  fetch('/api' + path, { headers: { Authorization: 'Bearer ' + TOKEN } })
    .then(async r => { if (!r.ok) throw new Error((await r.json().catch(() => ({}))).detail || 'Export failed'); return r.blob(); })
    .then(b => {
      const a = document.createElement('a'); a.href = URL.createObjectURL(b); a.download = name;
      document.body.appendChild(a); a.click(); a.remove(); setTimeout(() => URL.revokeObjectURL(a.href), 4000);
    }).catch(e => toast(e.message || 'Export failed', 'danger'));
}
function exportCsv() {
  const p = new URLSearchParams();          // the file holds what the list shows
  if (QS.q) p.set('q', QS.q);
  if (QS.status) p.set('status', QS.status);
  if (QS.overdue) p.set('overdue', 'true');
  dlCsv('/export/grievances.csv' + (p.toString() ? '?' + p : ''), 'grievances_export.csv');
}

const reqSlaExt = ref => act(async () => {
  const d = prompt('Extra SLA days (1-14):', '3'); if (!d) return;
  const reason = prompt('Reason for SLA extension:', 'Awaiting site material / inspection'); if (!reason) return;
  await api(`/grievances/${encodeURIComponent(ref)}/request-sla-extension`, { method: 'POST', json: { extra_days: parseInt(d, 10) || 3, reason } });
  toast('SLA extension request queued for approval');
});

// Asked only when the server's photo checks are on. A refusal is sent as such; the upload still goes through.
function photoLocation(fd, wanted) {
  if (!wanted || !navigator.geolocation) return Promise.resolve();
  return new Promise(done => navigator.geolocation.getCurrentPosition(
    p => { fd.append('lat', p.coords.latitude); fd.append('lon', p.coords.longitude); fd.append('accuracy', p.coords.accuracy); done(); },
    e => { if (e.code === 1) fd.append('location_denied', 'true'); done(); },
    { enableHighAccuracy: true, timeout: 10000, maximumAge: 60000 }));
}

function photoCheckHtml(d) {
  const items = (d.photo_evidence && d.photo_evidence.items) || [];
  const tone = { MATCHED: 'success', SUSPICIOUS: 'danger', UNCERTAIN: 'warning' };
  const where = f => f.match === 'HIDDEN' ? ' (another case you cannot see; an admin can)'
    : f.match === 'OTHER_CASE' ? ' (case ' + esc(f.reference_no) + ')' : f.match === 'REMOVED' ? ' (since removed)' : '';
  return items.map((it, i) => `<div class="alert alert-${tone[it.verdict]} py-2 px-2 small mb-2">
    <div class="fw-semibold">Photo check${items.length > 1 ? ' ' + (i + 1) : ''}: ${esc(it.verdict.toLowerCase())}</div>
    ${it.findings.map(f => `<div>${esc(f.text)}${where(f)}</div>`).join('')}
    ${it.ask_for.map(a => `<div class="text-muted">Ask for: ${esc(a)}</div>`).join('')}
    <div class="text-muted">Compared with ${esc(String(it.compared))} of ${esc(String(it.earlier_photos))} earlier photos. A person decides.</div></div>`).join('');
}

function uploadAfterPhoto(ref, input) {
  const f = input.files && input.files[0]; if (!f) return;
  const fd = new FormData(); fd.append('file', f);
  photoLocation(fd, input.dataset.loc === '1').then(() => fetch(`/api/grievances/${encodeURIComponent(ref)}/resolution-photo`, {
    method: 'POST', headers: { Authorization: 'Bearer ' + TOKEN }, body: fd
  })).then(async r => {
    const d = await r.json().catch(() => ({}));
    if (!r.ok) throw new Error(d.detail || 'Upload failed');
    toast(d.evidence ? 'After-fix photo uploaded: see the photo check' : 'Verified after-fix photo uploaded'); loadDetail(ref);
  }).catch(e => toast(e.message, 'danger')).finally(() => { input.value = ''; });
}

async function staffSla() {
  const alerts = await api('/sla/alerts');
  $('mainPane').innerHTML = `<div class="card-gov p-3"><h6 class="fw-bold mb-2">Pre-emptive SLA Breach Alerts (${alerts.length})</h6>
    ${alerts.length ? alerts.map(a => `<div class="border rounded-3 p-2 mb-2 small"><strong><code>${esc(a.grievance_id)}</code></strong> · Risk <strong>${Math.round(a.breach_probability*100)}%</strong><div class="text-muted">${esc(a.reason)}</div></div>`).join('') : '<p class="text-muted small mb-0">No active SLA alerts.</p>'}</div>`;
}

async function adminOverview() {
  const s = await api('/admin/stats');
  $('mainPane').innerHTML = `
    <div class="row g-3 mb-3">
      <div class="col-md-3"><div class="card-gov p-3"><div class="small text-muted">Total Grievances</div><div class="fs-3 fw-bold">${s.total_grievances}</div></div></div>
      <div class="col-md-3"><div class="card-gov p-3"><div class="small text-muted">Active SLA Alerts</div><div class="fs-3 fw-bold text-danger">${s.active_sla_alerts}</div></div></div>
      <div class="col-md-3"><div class="card-gov p-3"><div class="small text-muted">Pending Duplicates</div><div class="fs-3 fw-bold text-primary">${s.pending_duplicate_suggestions}</div></div></div>
      <div class="col-md-3"><div class="card-gov p-3"><div class="small text-muted">Pending Approvals</div><div class="fs-3 fw-bold text-warning">${s.pending_approvals || 0}</div></div></div>
    </div>
    <div class="card-gov p-3 d-flex justify-content-between align-items-center">
      <div><strong>Autonomous Scheduler</strong><div class="small text-muted">Runs periodic SLA scans, escalation ladder, and notification outbox.</div></div>
      <button class="btn btn-trust btn-sm" data-click="runAutoNow">Run Autonomy Cycle Now</button>
    </div>`;
}
const runAutoNow = () => act(async () => { const r = await api('/autonomy/run-now', { method: 'POST' }); toast(`Scanned ${r.scanned} cases, ${r.actions_triggered} actions, ${r.outbox.sent} sent`); adminOverview(); });

async function adminSla() {
  const [alerts, bots] = await Promise.all([api('/sla/alerts'), api('/analytics/bottlenecks')]);
  $('mainPane').innerHTML = `
    <div class="d-flex justify-content-end mb-2"><button class="btn btn-sm btn-trust" data-click="runScan">Scan SLA Now</button></div>
    <div class="row g-3">
      <div class="col-lg-5"><div class="card-gov p-3"><h6 class="fw-bold">Active SLA Alerts (${alerts.length})</h6>
        ${alerts.map(a => `<div class="border-bottom py-1 small"><code>${esc(a.grievance_id)}</code> · <strong>${Math.round(a.breach_probability*100)}%</strong><div class="text-muted">${esc(a.reason)}</div></div>`).join('') || '<p class="small text-muted mb-0">None</p>'}
      </div></div>
      <div class="col-lg-7"><div class="card-gov p-3"><h6 class="fw-bold">Department Bottlenecks (Real Turnaround)</h6>
        <div class="table-responsive"><table class="table table-sm small mb-0">
          <thead><tr><th>Department</th><th>Backlog</th><th>Med Days</th><th>Breach Rate</th><th>Risk</th></tr></thead>
          <tbody>${bots.map(b => `<tr><td>${esc(b.department_name)}</td><td>${b.active_backlog}</td><td>${b.median_turnaround_days ?? '—'}</td><td>${b.historical_breach_rate !== null ? Math.round(b.historical_breach_rate*100)+'%' : '—'}</td><td><span class="badge bg-light text-dark border">${esc(b.risk_level)}</span></td></tr>`).join('')}</tbody>
        </table></div>
      </div></div>
    </div>`;
}
const runScan = () => act(async () => { const r = await api('/sla/scan', { method: 'POST' }); toast(`Scanned ${r.scanned_count} cases, ${r.alerts_raised.length} new alerts`); adminSla(); });

const ROLE_NAMES = { JUNIOR: 'Junior officer', SENIOR: 'Senior officer', WORKER: 'Field worker', ADMIN: 'Administrator' };
let USERS = [], SENIORS = [];
const optionList = (rows, chosen) => rows.map(([v, label]) => `<option value="${esc(v)}" ${String(v) === String(chosen ?? '') ? 'selected' : ''}>${esc(label)}</option>`).join('');
const roleOptions = chosen => optionList(Object.entries(ROLE_NAMES), chosen);
const deptOptions = chosen => optionList([['', 'No department']].concat(DEPTS.map(d => [d.department_id, `${d.department_id} · ${d.department_name}`])), chosen);
const seniorOptions = chosen => optionList([['', 'Choose a senior']].concat(SENIORS.filter(s => s.is_active).map(s => [s.id, s.full_name || s.username])), chosen);
const userName = id => { const u = SENIORS.find(s => s.id === id); return u ? (u.full_name || u.username) : '—'; };

async function adminUsers() {
  const [users, seniors, depts] = await Promise.all([api('/admin/users?limit=500'), api('/admin/users?role=SENIOR&limit=500'), api('/departments')]);
  USERS = users; SENIORS = seniors; DEPTS = depts;
  $('mainPane').innerHTML = `<div class="row g-3">
    <div class="col-lg-4"><div class="card-gov p-3"><h6 class="fw-bold">Create staff account</h6>
      <input id="nuUser" class="form-control form-control-sm mb-2" placeholder="Government ID / username">
      <input id="nuName" class="form-control form-control-sm mb-2" placeholder="Full name">
      <input id="nuPass" type="password" class="form-control form-control-sm mb-2" placeholder="Password (8+ chars)">
      <label class="small fw-semibold" for="nuRole">Role</label><select id="nuRole" class="form-select form-select-sm mb-2">${roleOptions('JUNIOR')}</select>
      <label class="small fw-semibold" for="nuDept">Department (junior, worker)</label><select id="nuDept" class="form-select form-select-sm mb-2">${deptOptions('')}</select>
      <label class="small fw-semibold" for="nuSenior">Reports to (junior)</label><select id="nuSenior" class="form-select form-select-sm mb-2">${seniorOptions('')}</select>
      <button class="btn btn-trust btn-sm w-100" data-click="createUser">Create Account</button>
    </div><div id="editBox"></div></div>
    <div class="col-lg-8"><div class="card-gov p-3"><h6 class="fw-bold">Accounts (${users.length})</h6>
      <div class="table-responsive list-scroll"><table class="table table-sm small mb-0">
        <thead><tr><th>ID / User</th><th>Role</th><th>Dept</th><th>Reports to</th><th>Status</th><th>Actions</th></tr></thead>
        <tbody>${users.map(u => `<tr><td><code>${esc(u.username)}</code></td><td>${esc(u.role)}</td><td>${esc(u.department_id || '—')}</td><td translate="no">${esc(u.role === 'JUNIOR' ? userName(u.reports_to) : '—')}</td><td>${u.is_active ? 'Active' : 'Disabled'}</td>
          <td class="text-nowrap">${u.role === 'CITIZEN' ? '' : `<button class="btn btn-sm btn-outline-primary py-0" data-click="editUser" data-j0="${u.id}">Edit</button>
          <button class="btn btn-sm btn-outline-secondary py-0" data-click="toggleUser" data-j0="${u.id}">${u.is_active ? 'Disable' : 'Enable'}</button>`}</td></tr>`).join('')}</tbody>
      </table></div>
    </div></div></div>`;
}
const createUser = () => act(async () => {
  const role = $('nuRole').value;
  await api('/admin/users', { method: 'POST', json: { username: $('nuUser').value.trim(), full_name: $('nuName').value.trim(), password: $('nuPass').value, role,
    department_id: ['JUNIOR', 'WORKER'].includes(role) ? $('nuDept').value || null : null,
    reports_to: role === 'JUNIOR' ? Number($('nuSenior').value) || null : null } });
  toast('Account created'); adminUsers();
});
function editUser(id) {
  const u = USERS.find(x => x.id === id);
  if (!u) return;
  $('editBox').innerHTML = `<div class="card-gov p-3 mt-3"><h6 class="fw-bold">Edit <code>${esc(u.username)}</code></h6>
    <label class="small fw-semibold" for="edRole">Role</label><select id="edRole" class="form-select form-select-sm mb-2">${roleOptions(u.role)}</select>
    <label class="small fw-semibold" for="edDept">Department (junior, worker)</label><select id="edDept" class="form-select form-select-sm mb-2">${deptOptions(u.department_id)}</select>
    <label class="small fw-semibold" for="edSenior">Reports to (junior)</label><select id="edSenior" class="form-select form-select-sm mb-2">${seniorOptions(u.reports_to)}</select>
    <label class="small fw-semibold" for="edPass">New password (leave empty to keep)</label><input id="edPass" type="password" autocomplete="new-password" class="form-control form-control-sm mb-2">
    <button class="btn btn-trust btn-sm w-100" data-click="saveUser" data-j0="${u.id}">Save changes</button></div>`;
}
const saveUser = id => act(async () => {
  const u = USERS.find(x => x.id === id), role = $('edRole').value, dept = $('edDept').value, senior = Number($('edSenior').value) || null;
  const body = {};                    // only what changed is sent
  if (role !== u.role) body.role = role;
  if (['JUNIOR', 'WORKER'].includes(role) && dept !== (u.department_id || '')) body.department_id = dept;
  if (role === 'JUNIOR' && senior && senior !== u.reports_to) body.reports_to = senior;
  if ($('edPass').value) body.password = $('edPass').value;
  await api('/admin/users/' + id, { method: 'PATCH', json: body });
  toast('Account updated'); adminUsers();
});
const toggleUser = id => act(async () => {
  const u = USERS.find(x => x.id === id);
  await api('/admin/users/' + id, { method: 'PATCH', json: { is_active: !u.is_active } });
  toast('Account updated'); adminUsers();
});

async function adminQuality() {
  const [ov, sat, acc] = await Promise.all([api('/analytics/overrides?days=90'), api('/analytics/satisfaction'), api('/admin/sensitive-access?limit=50')]);
  const pct = v => v === null || v === undefined ? '—' : v + '%';
  $('mainPane').innerHTML = `
  <div class="row g-3">
   <div class="col-lg-6"><div class="card-gov p-3"><h6 class="fw-bold mb-1">Where officers disagree with the AI (90 days)</h6>
     <div class="small text-muted mb-2">${ov.corrections} correction(s) on ${ov.cases} case(s) · overall ${pct(ov.overall_override_rate_pct)}. ${esc(ov.note)}</div>
     <div class="table-responsive list-scroll"><table class="table table-sm small mb-2"><thead><tr><th>AI category</th><th>Cases</th><th>Corrections</th><th>Rate</th></tr></thead>
     <tbody>${ov.by_category.map(c => `<tr><td>${esc(c.category_id)}</td><td>${c.cases}</td><td>${c.corrections} <span class="text-muted">(dept ${c.department} / cat ${c.category})</span></td><td>${pct(c.override_rate_pct)}</td></tr>`).join('') || '<tr><td colspan="4" class="text-muted">No corrections yet.</td></tr>'}</tbody></table></div>
     <div class="small fw-bold">Most common confusions</div><ul class="small mb-2">${ov.top_confusions.map(x => `<li><code>${esc(x.pair)}</code> × ${x.count}</li>`).join('') || '<li class="text-muted">None</li>'}</ul>
     <a class="btn btn-sm btn-outline-secondary" href="#" data-click="dlCorrections" data-prevent="1"><i class="bi bi-download"></i> Export confirmed corrections (CSV)</a></div></div>
   <div class="col-lg-6"><div class="card-gov p-3 mb-3"><h6 class="fw-bold mb-1">Citizen satisfaction by department</h6>
     <table class="table table-sm small mb-0"><thead><tr><th>Department</th><th>Ratings</th><th>Average</th><th>1–2 stars</th></tr></thead>
     <tbody>${sat.by_department.map(d => `<tr><td>${esc(d.department_id)}</td><td>${d.ratings}</td><td>${d.average}</td><td>${d.low_ratings_1_2}</td></tr>`).join('') || '<tr><td colspan="4" class="text-muted">No ratings yet.</td></tr>'}</tbody></table></div>
     <div class="card-gov p-3"><h6 class="fw-bold mb-1">Confidential-case access log (latest 50)</h6>
     <div class="table-responsive list-scroll"><table class="table table-sm small mb-0"><thead><tr><th>When</th><th>Who</th><th>Case</th><th>Reason</th></tr></thead>
     <tbody>${acc.map(a => `<tr><td class="text-nowrap">${when(a.at)}</td><td>${esc(a.staff)}</td><td>${esc(a.reference_no)}</td><td translate="no">${esc(a.reason)}</td></tr>`).join('') || '<tr><td colspan="4" class="text-muted">No access yet.</td></tr>'}</tbody></table></div></div></div>
  </div>`;
}
async function dlCorrections() {
  const r = await fetch('/api/analytics/corrections.csv', { headers: { Authorization: 'Bearer ' + TOKEN } });
  if (!r.ok) return toast('Export failed', 'danger');
  const a = document.createElement('a'); a.href = URL.createObjectURL(await r.blob()); a.download = 'officer_corrections.csv'; a.click();
}
async function adminAudit() {
  const logs = await api('/audit-logs?limit=150');
  $('mainPane').innerHTML = `<div class="card-gov p-3"><h6 class="fw-bold mb-2">Audit Log (Latest 150)</h6>
    <div class="table-responsive list-scroll"><table class="table table-sm small mb-0">
      <thead><tr><th>Time</th><th>Actor</th><th>Action</th><th>Record</th><th>Summary</th></tr></thead>
      <tbody>${logs.map(l => `<tr><td class="text-nowrap">${when(l.timestamp)}</td><td><code>${esc(l.actor)}</code></td><td>${esc(l.tool_action)}</td><td>${esc(l.affected_record)}</td><td translate="no">${esc(l.summary)}</td></tr>`).join('')}</tbody>
    </table></div></div>`;
}

// ---------- officer tools: translate + nearby cases ----------
async function trCase(ref) {
  const out = $('trOut'); out.textContent = 'Translating…';
  try { I18N.showTranslation(out, await api('/grievances/' + encodeURIComponent(ref) + '/translate', { method: 'POST', json: { target: I18N.lang } })); }
  catch (e) { out.textContent = ''; toast(e.message, 'danger'); }
}
async function trNote(ref) {
  const el = $('resNote'), t = (el.value || '').trim();
  if (!t) { toast('Type the note in English first, then translate it for the citizen.', 'warning'); return; }
  try { const r = await api('/grievances/' + encodeURIComponent(ref) + '/translate', { method: 'POST', json: { text: t } }); el.value = r.translated_text || t; toast('Translated to ' + r.citizen_language + '. Review before saving.'); }
  catch (e) { toast(e.message, 'danger'); }
}
async function loadNear(ref) {
  const box = $('nearBox'); if (!box) return;
  try {
    const r = await api('/grievances/' + encodeURIComponent(ref) + '/nearby?radius_m=500');
    if (!r.cases.length) { box.textContent = ''; return; }
    box.innerHTML = `<div class="alert alert-info py-2 px-2 small mb-2"><strong><i class="bi bi-pin-map me-1"></i>${r.cases.length} other open case${r.cases.length > 1 ? 's' : ''} within ${r.radius_m} m</strong> (one trip could clear them):<ul class="mb-0 ps-3 mt-1">${r.cases.map(c => `<li><code>${esc(c.reference_no)}</code> · ${esc(c.category)} · ${esc(c.status)} · ${c.distance_m} m${c.same_category ? ' <span class="badge bg-warning text-dark">same issue</span>' : ''}</li>`).join('')}</ul></div>`;
  } catch (e) { box.textContent = ''; }
}

// ---------- officer location map: pin, accuracy, source, review flag, directions, on-site correction ----------
let LOCMAP = null;
const LOC_SRC = { GPS: 'GPS reading', MANUAL_PIN: 'Pin placed by the citizen', PHOTO_EXIF: 'Taken from a photo', OFFICER_PIN: 'Pin placed by an officer' };
const locSrc = s => { const raw = String(s || ''), base = raw.replace('_COARSE', ''); return (LOC_SRC[base] || base || 'Unknown') + (raw.endsWith('_COARSE') ? ' (approximate area)' : ''); };
async function loadLoc(ref) {
  const box = $('locBox'); if (!box) return;
  try { renderLoc(ref, await api('/grievances/' + encodeURIComponent(ref) + '/location')); }
  catch (e) { box.textContent = ''; }
}
function renderLoc(ref, d) {
  const box = $('locBox'); if (!box) return;
  if (LOCMAP) { LOCMAP.remove(); LOCMAP = null; }
  const c = d.current, p = d.place, num = Number.isFinite, dec = d.protected ? 2 : 5;
  const state = d.reviewed_by ? `<span class="badge bg-success">Checked by ${esc(d.reviewed_by)}</span>`
    : d.needs_review ? '<span class="badge bg-warning text-dark">Location needs review</span>' : '<span class="badge bg-light text-dark border">Location looks reliable</span>';
  const row = (k, v) => v ? `<div><span class="text-muted">${k}:</span> ${v}</div>` : '';
  const asset = p.asset_number ? `${esc(p.asset_number)} <span class="badge ${p.asset_verified ? 'bg-success' : 'bg-secondary'}">${p.asset_verified ? 'verified in asset register' : 'reported by citizen, not verified'}</span>` : '';
  box.innerHTML = `<div class="border rounded-3 p-2 mb-2" id="locCard">
    <div class="d-flex flex-wrap justify-content-between align-items-center gap-2 mb-1"><strong><i class="bi bi-geo-alt me-1"></i>Location</strong>${state}</div>
    ${d.protected ? '<div class="alert alert-danger py-1 px-2 small mb-2">Protected case: only the approximate area (about 1 km) is kept. Directions lead to the approximate area, not the exact spot.</div>' : ''}
    ${d.review_reasons.length ? `<ul class="small text-warning-emphasis mb-2 ps-3">${d.review_reasons.map(r => `<li>${esc(r)}</li>`).join('')}</ul>` : ''}
    <div class="small mb-2">
      ${num(c.latitude) ? row('Position', `${c.latitude.toFixed(dec)}, ${c.longitude.toFixed(dec)}`) : '<div class="text-muted">No position was shared.</div>'}
      ${num(c.latitude) ? row('Source', esc(locSrc(c.source))) : ''}
      ${num(c.latitude) ? row('Accuracy', num(c.accuracy_m) ? '±' + Math.round(c.accuracy_m) + ' m' : 'not measured') : ''}
      ${row('Confirmed by', c.confirmed_by ? esc(c.confirmed_by.toLowerCase()) : '')}
      ${row('Captured', d.captured_at ? esc(when(d.captured_at)) : '')}
      ${row('Citizen landmark', d.citizen_landmark ? esc(d.citizen_landmark) : '')}
      ${row('Ward / village', p.ward_or_village ? esc(p.ward_or_village) : '')}
      ${row('Nearby landmark', p.nearby_landmark ? `${esc(p.nearby_landmark)} (about ${Math.round(p.nearby_landmark_m)} m)` : '')}
      ${row('Pole / asset number', asset)}
      ${d.original ? row('Citizen\u2019s original pin', num(d.original.latitude) ? `${d.original.latitude.toFixed(dec)}, ${d.original.longitude.toFixed(dec)} (${esc(locSrc(d.original.source))}${num(d.original.accuracy_m) ? ', ±' + Math.round(d.original.accuracy_m) + ' m' : ''})` : 'none') : ''}
    </div>
    <div id="locMap" style="height:230px;border-radius:10px;border:1px solid #e2e8f0" role="img" aria-label="Map showing the complaint location"></div>
    <div class="d-flex flex-wrap gap-1 mt-2">
      ${d.directions_url ? `<a class="btn btn-sm btn-action" href="${esc(d.directions_url)}" target="_blank" rel="noopener"><i class="bi bi-sign-turn-right me-1"></i>Directions</a>` : ''}
      <button class="btn btn-sm btn-outline-primary" id="locMove" type="button"><i class="bi bi-pin-map me-1"></i>${num(c.latitude) ? 'Move pin' : 'Place pin'}</button>
      ${num(c.latitude) ? '<button class="btn btn-sm btn-outline-success" id="locOk" type="button"><i class="bi bi-check2-circle me-1"></i>Confirm as is</button>' : ''}
      <button class="btn btn-sm btn-outline-secondary d-none" id="locSat" type="button">Satellite</button>
    </div>
    <div id="locForm" class="d-none mt-2">
      <label class="form-label small mb-1" for="locNote">What did you find on site? (required, kept in the history)</label>
      <textarea id="locNote" class="form-control form-control-sm" rows="2" maxlength="300"></textarea>
      <div class="d-flex flex-wrap align-items-center gap-2 mt-2">
        <button class="btn btn-sm btn-action" id="locSave" type="button">Save</button>
        <button class="btn btn-sm btn-outline-secondary" id="locCancel" type="button">Cancel</button>
        <span class="small text-muted" id="locHint"></span>
      </div>
    </div>
    <details class="small mt-2"><summary>History (${d.history.length})</summary>
      ${d.history.length ? `<ul class="list-unstyled mb-0 mt-1">${d.history.map(h => `<li class="border-bottom py-1"><span class="text-muted">${esc(when(h.at))}</span> · <strong>${esc(h.kind.replace('_', ' ').toLowerCase())}</strong> (${esc(h.actor)}) ${h.latitude.toFixed(dec)}, ${h.longitude.toFixed(dec)}${num(h.accuracy_m) ? ' ±' + Math.round(h.accuracy_m) + ' m' : ''}${h.note ? ': ' + esc(h.note) : ''}</li>`).join('')}</ul>` : '<div class="text-muted">Nothing recorded yet.</div>'}
    </details></div>`;
  drawLocMap(ref, d);
}
function drawLocMap(ref, d) {
  const el = $('locMap'), c = d.current;
  if (typeof L === 'undefined') { el.className = 'p-3 text-muted small'; el.textContent = 'The map could not be loaded. The position and directions above still work.'; return; }
  const has = Number.isFinite(c.latitude), start = has ? [c.latitude, c.longitude] : [19.15, 77.31];
  const map = LOCMAP = L.map(el, { scrollWheelZoom: false }).setView(start, has ? (d.protected ? 13 : 17) : 9);
  const street = L.tileLayer('https://tile.openstreetmap.org/{z}/{x}/{y}.png', { maxZoom: 19, referrerPolicy: 'strict-origin-when-cross-origin', attribution: '&copy; OpenStreetMap contributors' }).addTo(map);
  let pin = null, mode = null, pending = null;
  if (has) {
    pin = L.marker(start, { draggable: false }).addTo(map);
    if (Number.isFinite(c.accuracy_m)) L.circle(start, { radius: c.accuracy_m, weight: 1, interactive: false }).addTo(map);
    else if (d.protected) L.circle(start, { radius: 700, weight: 1, dashArray: '4 4', fill: false, interactive: false }).addTo(map);
  }
  if (d.original && Number.isFinite(d.original.latitude)) {
    const o = [d.original.latitude, d.original.longitude];
    L.circleMarker(o, { radius: 6, color: '#64748b', fillColor: '#94a3b8', fillOpacity: .9 }).bindTooltip('Citizen\u2019s original pin').addTo(map);
    L.polyline([o, start], { color: '#64748b', weight: 1, dashArray: '4 4' }).addTo(map);
  }
  setTimeout(() => map.invalidateSize(), 200);
  api('/geo/map-config').then(cfg => {
    if (!cfg.satellite_url) return;
    const sat = L.tileLayer(cfg.satellite_url, { maxZoom: 19, attribution: cfg.satellite_attribution || '' }); let on = false; const b = $('locSat'); if (!b) return;
    b.classList.remove('d-none'); b.onclick = () => { on = !on; map.removeLayer(on ? street : sat); (on ? sat : street).addTo(map); b.textContent = on ? 'Street' : 'Satellite'; };
  }).catch(() => {});
  const place = ll => { pending = { lat: ll.lat, lon: ll.lng }; if (pin) pin.setLatLng(ll); else pin = L.marker(ll, { draggable: true }).addTo(map); };
  const open = (m) => {
    mode = m; $('locForm').classList.remove('d-none'); $('locNote').focus();
    $('locHint').textContent = m === 'move' ? (d.protected ? 'Tap the map or drag the pin. Only the approximate area is saved.' : 'Tap the map or drag the pin to the exact spot.') : 'The pin stays where it is.';
    if (m === 'move') { if (pin) { pin.dragging.enable(); pin.on('dragend', () => place(pin.getLatLng())); } map.on('click', e => place(e.latlng)); }
  };
  $('locMove').onclick = () => open('move');
  if ($('locOk')) $('locOk').onclick = () => open('confirm');
  $('locCancel').onclick = () => renderLoc(ref, d);
  $('locSave').onclick = () => act(async () => {
    const note = ($('locNote').value || '').trim(), body = { note };
    if (note.length < 5) { toast('Add a note of at least 5 characters about what you found.', 'warning'); return; }
    if (mode === 'move') { if (!pending) { toast('Tap the map or drag the pin first.', 'warning'); return; } body.latitude = pending.lat; body.longitude = pending.lon; }
    const r = await api('/grievances/' + encodeURIComponent(ref) + '/location/correct', { method: 'POST', json: body });
    toast(mode === 'move' ? 'Pin moved. The citizen\u2019s original pin is kept in the history.' : 'Location confirmed.');
    renderLoc(ref, r.location); if (typeof loadNear === 'function') loadNear(ref);
  });
}

let GEOMAP = null, MAPSEQ = 0, MAPHOTS = [];
const MAP_PERIODS = `<option value="30">30 days</option><option value="90" selected>90 days</option><option value="365">365 days</option>`;
const MAP_KEY = `<div class="d-flex flex-wrap align-items-center gap-3 small mt-2">${[['g', '5-6 complaints'], ['y', '7-9 complaints'], ['r', '10 or more complaints']]
  .map(b => `<span class="d-inline-flex align-items-center gap-1"><span class="band band-${b[0]}" aria-hidden="true"></span><span>${b[1]}</span></span>`).join('')}</div>
  <div class="small text-muted">Each circle is 100 m round a complaint. Circles that overlap are counted together.</div>`;

// The map card and the hotspot list, the same for officer and admin. An officer has no department picker.
function mapPanel(title, icon, csv) {
  return `
    <div class="col-lg-8">
      <div class="card-gov p-3">
        <div class="d-flex flex-wrap justify-content-between align-items-center gap-2 mb-2">
          <h6 class="fw-bold mb-0"><i class="bi bi-${icon} me-1"></i>${title}</h6>
          <div class="d-flex flex-wrap align-items-center gap-2 small">
            ${ME.role === 'ADMIN' ? '<label for="mapDept" class="text-muted">Department</label><select id="mapDept" class="form-select form-select-sm w-auto mw-100"><option value="">All departments</option></select>' : ''}
            <label for="mapDays" class="text-muted">Period</label>
            <select id="mapDays" class="form-select form-select-sm w-auto">${MAP_PERIODS}</select>
            <div class="form-check form-switch mb-0"><input id="mapEach" class="form-check-input" type="checkbox" role="switch"><label class="form-check-label" for="mapEach">Each complaint</label></div>
          </div>
        </div>
        <div id="mapHint" class="small text-muted"></div>
        <div id="mapMsg" class="small text-muted mb-1" role="status"></div>
        <div id="staffMap" class="heat-map" role="region" aria-label="Map of complaints"></div>
        <div id="mapKey">${MAP_KEY}</div>
        <div class="small text-muted mt-1" id="mapNoLoc"></div>
      </div>
    </div>
    <div class="col-lg-4">
      <div class="card-gov p-3"><div class="d-flex justify-content-between align-items-center mb-2"><h6 class="fw-bold mb-0"><i class="bi bi-fire me-1"></i>Hotspots</h6>${csv ? '<button class="btn btn-sm btn-outline-secondary py-0" data-click="actDlHotspots"><i class="bi bi-download"></i> CSV</button>' : ''}</div><div id="mapHot" class="small list-scroll">Loading…</div></div>
    </div>`;
}
const mapDeptId = () => ME.role === 'ADMIN' ? $('mapDept').value : (ME.department_id || '');
function mapFit(places) {
  if (places.length) GEOMAP.fitBounds(places.map(p => [p.lat, p.lon]), { padding: [40, 40], maxZoom: 17, animate: false });
}
async function startMap() {
  if (GEOMAP) { GEOMAP.remove(); GEOMAP = null; }
  if (typeof L === 'undefined' || typeof MapView === 'undefined') { $('mapMsg').textContent = 'The map could not be shown.'; $('mapHot').textContent = ''; return; }
  GEOMAP = L.map('staffMap', { scrollWheelZoom: true }).setView([19.15, 77.32], 8);
  L.tileLayer('https://tile.openstreetmap.org/{z}/{x}/{y}.png', { maxZoom: 18, referrerPolicy: 'strict-origin-when-cross-origin', attribution: '&copy; OpenStreetMap contributors' }).addTo(GEOMAP);
  const reload = () => loadMap().catch(e => toast(e.message, 'danger'));
  $('mapDays').onchange = $('mapEach').onchange = reload;
  if (ME.role === 'ADMIN') {
    const sel = $('mapDept');
    sel.onchange = reload;
    if (!DEPTS.length) api('/departments').then(d => { DEPTS = d; fill(); }).catch(e => toast(e.message, 'danger'));
    else fill();
    function fill() { DEPTS.forEach(d => sel.add(new Option(d.department_name, d.department_id))); }
  }
  await loadMap();
}
// Loads the groups and hotspots, or every unresolved complaint. `pick` is a hotspot to highlight afterwards.
async function loadMap(pick) {
  const map = GEOMAP, seq = ++MAPSEQ;
  const stale = () => seq !== MAPSEQ || map !== GEOMAP || !map.getContainer().isConnected;
  const dept = mapDeptId(), box = $('mapEach');
  box.disabled = !dept;                       // this mode needs one department
  if (!dept) box.checked = false;
  const each = box.checked;
  $('mapHint').textContent = !dept ? 'Choose a department to see each complaint.' : each ? 'Unresolved complaints of any age.' : '';
  $('mapDays').disabled = each;
  $('mapKey').hidden = each;
  MapView.clear(map);                         // never leave the previous choice on the map
  $('mapNoLoc').textContent = '';
  $('mapMsg').textContent = 'Loading…';
  if (!each) { MAPHOTS = []; $('mapHot').textContent = 'Loading…'; }
  const q = dept ? 'department_id=' + encodeURIComponent(dept) : '';
  let d;
  try { d = await api(each ? '/analytics/map/points?' + q : '/analytics/map/clusters?days=' + $('mapDays').value + (q && '&' + q)); }
  catch (e) {
    if (!stale()) { $('mapMsg').textContent = 'The map could not be loaded.'; if (!each) $('mapHot').textContent = ''; }
    throw e;
  }
  if (stale()) return;                        // another choice or screen came first
  $('mapNoLoc').textContent = d.without_location === 1 ? '1 complaint without a location is not on the map.' : `${d.without_location} complaints without a location are not on the map.`;
  if (each) {
    $('mapMsg').textContent = d.points.length ? '' : 'No unresolved complaints to show on the map.';
    mapFit(d.points);
    MapView.drawPoints(map, d.points, mapOpen);
    return;
  }
  $('mapMsg').textContent = d.groups.length ? '' : 'No place has 5 or more complaints close together.';
  mapFit(d.groups.flatMap(g => g.circles));
  MapView.drawGroups(map, d.groups);
  MAPHOTS = d.hotspots;
  drawHotspots();
  const hit = pick && MAPHOTS.find(h => mapHotKey(h) === pick);
  if (hit) showHotspot(hit);
}
function drawHotspots() {
  $('mapHot').innerHTML = MAPHOTS.length ? MAPHOTS.map((h, i) => `
    <div class="border rounded-3 p-2 mb-2" style="cursor:pointer" data-click="mapPick" data-j0="${i}" data-enter="click" tabindex="0" role="button">
      <div class="fw-semibold"><span>${esc(h.department_name)}</span> <span class="badge ${h.count >= 10 ? 'bg-danger' : h.count >= 7 ? 'bg-warning text-dark' : 'bg-success'}">${h.count}</span></div>
      <div class="text-muted"><span>${h.open} open</span> · <span>${esc(h.top_category)}</span></div>
    </div>`).join('') : '<span class="text-muted">No hotspots in this period.</span>';
}
const mapHotKey = h => JSON.stringify([h.department_id, h.circles]);
function showHotspot(h) { mapFit(h.circles); MapView.highlight(GEOMAP, h.circles); }
function mapPick(i) {
  const h = MAPHOTS[i];
  if (!h || !GEOMAP) return;
  if (!$('mapEach').checked) { showHotspot(h); return; }
  $('mapEach').checked = false;               // circles are hidden in this mode, so go back to them first
  loadMap(mapHotKey(h)).catch(e => toast(e.message, 'danger'));
}
function mapOpen(ref) { openTab('queue'); loadDetail(ref); }

// ---------- Officer: heat map ----------
async function staffHeat() {
  $('mainPane').innerHTML = `<div class="row g-3">${mapPanel('Heat map', 'fire', false)}</div>`;
  await startMap();
}

// ---------- Admin: Map & Equity ----------
async function adminGeo() {
  $('mainPane').innerHTML = `
    <div class="row g-3">${mapPanel('Complaint map', 'geo-alt', true)}
      <div class="col-12">
        <div class="card-gov p-3"><div class="d-flex justify-content-between align-items-center mb-2"><h6 class="fw-bold mb-0"><i class="bi bi-bar-chart me-1"></i>Taluka equity (last 90 days)</h6><button class="btn btn-sm btn-outline-secondary py-0" data-click="actDlEquity"><i class="bi bi-download"></i> CSV</button></div><div id="geoEq" class="small">Loading…</div></div>
      </div>
    </div>`;
  api('/analytics/equity?days=90').then(drawEquity).catch(e => { $('geoEq').textContent = e.message; });
  await startMap();
}
function drawEquity(e) {
  if (!e.talukas.length) { $('geoEq').className = 'text-muted'; $('geoEq').textContent = 'No data yet.'; return; }
  const maxOpen = Math.max(1, ...e.talukas.map(t => t.open));
  $('geoEq').innerHTML = `<div class="table-responsive"><table class="table table-sm align-middle mb-1"><thead><tr><th>Taluka</th><th>Total</th><th>Open</th><th>Overdue</th><th>Resolved</th><th>Avg. resolution</th><th></th></tr></thead><tbody>${e.talukas.map(t => `
    <tr><td class="fw-semibold">${esc(t.taluka)}</td><td>${t.total}</td>
    <td style="min-width:110px"><div class="d-flex align-items-center gap-2"><div style="height:8px;border-radius:4px;background:#3b82f6;width:${Math.round(70 * t.open / maxOpen)}px"></div>${t.open}</div></td>
    <td class="${t.overdue_open ? 'text-danger fw-semibold' : ''}">${t.overdue_open}</td><td>${t.resolved}</td>
    <td>${t.avg_resolution_hours == null ? '—' : t.avg_resolution_hours + ' h'}</td>
    <td>${t.slow ? '<span class="badge bg-danger">SLOW</span>' : ''}</td></tr>`).join('')}</tbody></table></div>
    <div class="text-muted">District median resolution: ${e.district_median_hours == null ? '—' : e.district_median_hours + ' h'}. ${esc(e.rule)}.</div>`;
}

if (TOKEN) { bootApp().catch(() => logout()); }


// ---------- v14: area notices (admin) ----------
async function adminNotices() {
  const [list, cats] = await Promise.all([api('/admin/announcements'), api('/categories')]);
  $('mainPane').innerHTML = `
  <div class="row g-3">
   <div class="col-lg-5"><div class="card-gov p-3">
     <h6 class="fw-bold mb-1">Publish an area notice</h6>
     <div class="small text-muted mb-2">Citizens see it on their home screen in their own language. Fill at least one language. Leave area fields empty to show it everywhere.</div>
     <div class="row g-2">
       <div class="col-12"><input id="nTe" class="form-control form-control-sm" placeholder="Title (English)" maxlength="200"></div>
       <div class="col-12"><textarea id="nBe" class="form-control form-control-sm" rows="2" placeholder="Message (English)"></textarea></div>
       <div class="col-12"><input id="nTm" class="form-control form-control-sm" placeholder="शीर्षक (मराठी)" maxlength="200"></div>
       <div class="col-12"><textarea id="nBm" class="form-control form-control-sm" rows="2" placeholder="संदेश (मराठी)"></textarea></div>
       <div class="col-12"><input id="nTh" class="form-control form-control-sm" placeholder="शीर्षक (हिन्दी)" maxlength="200"></div>
       <div class="col-12"><textarea id="nBh" class="form-control form-control-sm" rows="2" placeholder="संदेश (हिन्दी)"></textarea></div>
       <div class="col-6"><input id="nTal" class="form-control form-control-sm" placeholder="Taluka (optional)"></div>
       <div class="col-6"><input id="nLoc" class="form-control form-control-sm" placeholder="Locality (optional)"></div>
       <div class="col-12"><select id="nCat" class="form-select form-select-sm"><option value="">Any category</option>${cats.map(c => `<option value="${esc(c.category_id)}">${esc(c.category_id)} · ${esc(c.subcategory)}</option>`).join('')}</select></div>
       <div class="col-6"><label class="small text-muted">Starts (optional)</label><input id="nS" type="datetime-local" class="form-control form-control-sm"></div>
       <div class="col-6"><label class="small text-muted">Ends (optional)</label><input id="nE" type="datetime-local" class="form-control form-control-sm"></div>
       <div class="col-12"><button class="btn btn-sm btn-success" data-click="createNotice"><i class="bi bi-megaphone"></i> Publish notice</button></div>
     </div></div></div>
   <div class="col-lg-7"><div class="card-gov p-3"><h6 class="fw-bold mb-2">All notices</h6>
     <div class="table-responsive list-scroll"><table class="table table-sm small mb-0"><thead><tr><th>Title</th><th>Area</th><th>Window</th><th></th></tr></thead><tbody>
     ${list.map(n => `<tr class="${n.active ? '' : 'text-muted'}"><td><b>${esc(n.title.en || n.title.mr || n.title.hi)}</b><div class="text-muted">${esc((n.body.en || n.body.mr || n.body.hi).slice(0, 90))}</div></td>
       <td>${esc(n.taluka || 'All')} / ${esc(n.locality || 'All')}${n.category_id ? ' / ' + esc(n.category_id) : ''}</td>
       <td class="text-nowrap">${n.starts_at ? when(n.starts_at) : 'now'} → ${n.ends_at ? when(n.ends_at) : 'open'}</td>
       <td><button class="btn btn-sm btn-outline-secondary" data-click="toggleNotice" data-j0="${n.id}" data-j1="${!n.active}">${n.active ? 'Hide' : 'Show'}</button></td></tr>`).join('') || '<tr><td colspan="4" class="text-muted">No notices yet</td></tr>'}
     </tbody></table></div></div></div>
  </div>`;
}
async function createNotice() {
  const v = id => ($(id).value || '').trim();
  const iso = id => v(id) ? new Date(v(id)).toISOString() : null;
  try {
    await api('/admin/announcements', { method: 'POST', json: {
      title_en: v('nTe'), body_en: v('nBe'), title_mr: v('nTm'), body_mr: v('nBm'), title_hi: v('nTh'), body_hi: v('nBh'),
      taluka: v('nTal') || null, locality: v('nLoc') || null, category_id: v('nCat') || null, starts_at: iso('nS'), ends_at: iso('nE') } });
    toast('Notice published', 'success'); adminNotices();
  } catch (e) { toast(e.message || 'Could not publish', 'danger'); }
}
async function toggleNotice(id, active) {
  try { await api('/admin/announcements/' + id, { method: 'PATCH', json: { active } }); adminNotices(); }
  catch (e) { toast(e.message || 'Failed', 'danger'); }
}

// ---------- v14: judge demo console (admin) ----------
async function adminDemo() {
  const st = await api('/admin/demo/status');
  $('mainPane').innerHTML = `
  <div class="row g-3">
   <div class="col-lg-5"><div class="card-gov p-3">
     <h6 class="fw-bold mb-1">Demo console</h6>
     <div class="small text-muted mb-2">Files the three required scenarios through the real system as a dedicated demo citizen. Only these demo cases are ever removed by Reset; real complaints are never touched.</div>
     <div class="mb-2">Demo cases now: <b id="demoCount">${st.demo_cases}</b></div>
     <button class="btn btn-sm btn-success me-1" data-click="demoLoad"><i class="bi bi-play-fill"></i> Load demo scenarios</button>
     <button class="btn btn-sm btn-outline-danger" data-click="demoReset"><i class="bi bi-arrow-counterclockwise"></i> Reset demo data</button>
     <hr><div class="small fw-bold">Judge checklist</div>
     <ol class="small mb-2"><li>Routine case → shows as auto-handled with a trace link</li><li>Sensitive case → held for a human officer, never auto-closed</li><li>Two similar reports → suggested duplicate group (see Duplicates tab)</li></ol>
     <a class="btn btn-sm btn-outline-secondary" href="/" target="_blank"><i class="bi bi-phone"></i> Open citizen app</a>
   </div></div>
   <div class="col-lg-7"><div class="card-gov p-3"><h6 class="fw-bold mb-2">Result</h6><div id="demoOut" class="small text-muted">Nothing loaded in this session yet.</div></div></div>
  </div>`;
}
async function demoLoad() {
  $('demoOut').textContent = 'Loading…';
  try {
    const r = await api('/admin/demo/load', { method: 'POST' });
    $('demoCount').textContent = r.demo_cases;
    if (r.already_loaded) { $('demoOut').innerHTML = `Already loaded (${r.demo_cases} cases): ${r.reference_numbers.map(x => `<code>${esc(x)}</code>`).join(', ')}. Press Reset first to start over.`; return; }
    $('demoOut').innerHTML = `<table class="table table-sm small mb-0"><thead><tr><th>Scenario</th><th>Reference</th><th>Verdict</th><th>Trace</th></tr></thead><tbody>` +
      r.items.map(i => i.error ? `<tr><td>${esc(i.scenario)}</td><td colspan="3" class="text-danger">${esc(i.error)}</td></tr>` :
        `<tr><td>${esc(i.scenario)}</td><td><code>${esc(i.reference_no)}</code></td><td><span class="badge text-bg-${i.verdict === 'SENSITIVE_HOLD' ? 'danger' : i.verdict === 'AUTO_HANDLE' ? 'success' : 'warning'}">${esc(i.verdict || '')}</span>${i.duplicate_group_suggested ? ' <span class="badge text-bg-primary">duplicate group suggested</span>' : ''}</td><td>${i.trace_link ? `<a href="${esc(i.trace_link)}" target="_blank" rel="noopener">open</a>` : '<span class="text-muted">none (tracing off or private)</span>'}</td></tr>`).join('') + `</tbody></table>`;
    toast('Demo scenarios loaded', 'success');
  } catch (e) { $('demoOut').textContent = e.message || 'Could not load'; toast(e.message || 'Failed', 'danger'); }
}
async function demoReset() {
  if (!confirm('Remove all demo cases? Real complaints are not affected.')) return;
  try { const r = await api('/admin/demo/reset', { method: 'POST' }); $('demoCount').textContent = '0'; $('demoOut').textContent = `Removed ${r.deleted_cases} demo case(s).`; toast('Demo data reset', 'success'); }
  catch (e) { toast(e.message || 'Failed', 'danger'); }
}


/* ---- Event wiring (v27.2): the inline onclick/onchange/onkeydown attributes were replaced by data-* attributes so the
   page can run under a Content-Security-Policy without 'unsafe-inline' scripts. Each data-click="name" calls the
   global function `name` with data-a0.. (strings), data-j0.. (JSON: numbers/booleans) and, when data-self is set,
   the element itself as the last argument. Only functions that already exist on window can be called. ---- */
function actPrint() { window.print(); }
function actHideSelf() { this.style.display = 'none'; }
function actCloseToast() { const t = this.closest('.toast'); if (t) t.remove(); }
function actQTab(tab) { QS.tab = tab; QS.status = ''; if ($('qStatus')) $('qStatus').value = ''; qLoad(true); }
function actQMore() { QS.off = QS.items.length; qLoad(false); }
function actToggleReBox() { $('reBox').classList.toggle('d-none'); }
function actDlHotspots() { dlCsv('/export/hotspots.csv?days=' + $('mapDays').value, 'hotspots.csv'); }
function actDlEquity() { dlCsv('/export/equity.csv?days=90', 'taluka_equity.csv'); }
(function wireEvents() {
  function run(el, name, e, kind) {
    const fn = window[name];
    const args = [];
    for (let i = 0; ; i++) {
      if (('a' + i) in el.dataset) args.push(el.dataset['a' + i]);
      else if (('j' + i) in el.dataset) { try { args.push(JSON.parse(el.dataset['j' + i])); } catch (_) { args.push(undefined); } }
      else break;
    }
    if (el.dataset.self) args.push(el);
    if (el.dataset.prevent) e.preventDefault();
    if (typeof fn === 'function') fn.apply(el, args);
  }
  function walk(e, attr, kind) {
    for (let el = e.target; el && el !== document; el = el.parentElement) {
      if (el.dataset && el.dataset[attr]) run(el, el.dataset[attr], e, kind);
    }
  }
  document.addEventListener('click', e => walk(e, 'click', 'click'));
  document.addEventListener('change', e => walk(e, 'change', 'change'));
  document.addEventListener('keydown', e => {
    if (e.key !== 'Enter') return;
    for (let el = e.target; el && el !== document; el = el.parentElement) {
      const n = el.dataset && el.dataset.enter;
      if (!n) continue;
      if (n === 'click') el.click(); else if (typeof window[n] === 'function') window[n]();
    }
  });
})();

Object.assign(window, { escResolve, escReject, flagClear, attRead, attClear, appAct, appNew, sendWrongDept, sendTransferBack, corrCat, createUser, editUser, saveUser, toggleUser, dupAct, undoMerge, flagWrongDept, reassign, reqSlaExt, runAutoNow, runScan, setStatus, actQTab, addDept, planLoad, planSave, planRemove });
