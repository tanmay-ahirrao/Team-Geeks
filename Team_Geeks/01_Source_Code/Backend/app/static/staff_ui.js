/* v7: theme, officer overview and the "Why this decision?" box. Server data is escaped before display. */
(function () {
  'use strict';
  var mq = matchMedia('(prefers-color-scheme: dark)');
  function theme() { var m; try { m = localStorage.getItem('ss_theme'); } catch (e) {} document.documentElement.setAttribute('data-bs-theme', m === 'dark' || (m !== 'light' && mq.matches) ? 'dark' : 'light'); }
  theme(); if (mq.addEventListener) mq.addEventListener('change', theme);
  var W = { en: ['Overview', 'Open cases', 'Overdue', 'Sensitive, held for review', 'Escalated', 'Monthly filed and resolved', 'By category', 'Most urgent cases', 'Why this decision?', 'Category', 'Urgency', 'Confidence', 'Policy result', 'Safety check', 'Needed', 'No concern flagged', 'Not available', 'Other', 'No data yet', 'Total'],
    hi: ['सारांश', 'खुले मामले', 'समय सीमा पार', 'संवेदनशील, समीक्षा हेतु', 'आगे बढ़ाए गए', 'मासिक दर्ज और हल', 'श्रेणी अनुसार', 'सबसे ज़रूरी मामले', 'यह निर्णय क्यों?', 'श्रेणी', 'तात्कालिकता', 'विश्वास स्तर', 'नीति परिणाम', 'सुरक्षा जाँच', 'ज़रूरी', 'कोई चिंता चिह्नित नहीं', 'उपलब्ध नहीं', 'अन्य', 'अभी डेटा नहीं', 'कुल'],
    mr: ['आढावा', 'खुली प्रकरणे', 'मुदत संपलेली', 'संवेदनशील, तपासणीसाठी', 'वरिष्ठांकडे', 'मासिक नोंद आणि निवारण', 'प्रकारानुसार', 'सर्वात तातडीची प्रकरणे', 'हा निर्णय का?', 'प्रकार', 'तातडी', 'खात्री पातळी', 'धोरण निकाल', 'सुरक्षा तपासणी', 'आवश्यक', 'चिंता नोंदलेली नाही', 'उपलब्ध नाही', 'इतर', 'अजून डेटा नाही', 'एकूण'] };
  var el = function (i) { return document.getElementById(i); };
  var x = function () { var s = el('langSel'); return W[s && s.value] || W.en; };
  var e = function (v) { return String(v == null ? '' : v).replace(/[&<>"']/g, function (c) { return '&#' + c.charCodeAt(0) + ';'; }); };
  var last = null, base = api;
  api = async function (path, opts) {           /* keep the opened case, so it is not fetched (and access-logged) twice */
    var r = await base(path, opts);
    if (/^\/grievances\/[^/?]+$/.test(path) && r && r.grievance) last = r;
    return r;
  };
  async function overview() {
    var pane = el('mainPane'), t = x();
    pane.innerHTML = '<div class="text-center py-5">…</div>';
    var q = function (s) { return api('/grievances?' + s); };
    var r = await Promise.all([q('limit=5'), q('limit=1&overdue=true'), q('limit=1&status=SENSITIVE_HOLD'), q('limit=1&status=ESCALATED'), q('limit=1&status=RESOLVED'), q('limit=1&status=CITIZEN_SATISFIED'), api('/staff/charts')]);
    var ch = r[6], max = Math.max.apply(null, [1].concat(ch.months.map(function (m) { return Math.max(m.filed, m.resolved); })));
    var bars = ch.months.map(function (m, i) { return [m.filed, m.resolved].map(function (n, k) { var h = n / max * 150; return '<rect x="' + (10 + i * 49 + k * 17) + '" y="' + (165 - h) + '" width="15" height="' + h + '" fill="' + ['#4f83ee', '#9cc0f7'][k] + '"><title>' + e(m.month) + ': ' + n + '</title></rect>'; }).join('') + '<text x="' + (26 + i * 49) + '" y="182" text-anchor="middle">' + e(m.month.slice(5)) + '</text>'; }).join('');
    var cats = ch.categories.map(function (c) { return '<div class="d-flex justify-content-between border-top py-2"><span>' + e(c.name || t[17]) + '</span><strong>' + c.count + '</strong></div>'; }).join('') || e(t[18]);
    var card = function (l, n) { return '<div class="card-gov">' + l + '<b>' + n + '</b></div>'; };
    pane.innerHTML = '<div translate="no"><div class="sf-stats">' + card(t[1], Math.max(0, r[0].total - r[4].total - r[5].total)) + card(t[2], r[1].total) + card(t[3], r[2].total) + card(t[4], r[3].total) + '</div>'
      + '<div class="sf-grid"><div class="card-gov"><h6 class="fw-bold">' + t[5] + '</h6><svg viewBox="0 0 600 190">' + bars + '</svg></div><div class="card-gov"><h6 class="fw-bold">' + t[6] + '</h6>' + cats + '</div></div>'
      + '<div class="card-gov p-3 sf-top"><h6 class="fw-bold">' + t[7] + '</h6>' + r[0].items.map(function (g) { return '<button type="button" data-ref="' + e(g.reference_no) + '"><span>' + e(g.reference_no) + ' · ' + e(g.locality || g.taluka || '') + '</span><strong>' + e(g.priority) + '</strong></button>'; }).join('') + '</div></div>';
    pane.querySelectorAll('[data-ref]').forEach(function (b) { b.onclick = function () { QS.sel = b.getAttribute('data-ref'); openTab('queue'); }; });
  }
  var A = { en: ['Analysis', 'By status', 'By urgency', 'Deadlines', 'On time', 'Due within 48 hours', 'Overdue', 'By taluka', 'By department', 'Complaint map (last 90 days)', 'Open full map'],
    hi: ['विश्लेषण', 'स्थिति के अनुसार', 'तात्कालिकता के अनुसार', 'समय-सीमा', 'समय पर', '48 घंटे में देय', 'समय सीमा पार', 'तालुका के अनुसार', 'विभाग के अनुसार', 'शिकायत नक्शा (पिछले 90 दिन)', 'पूरा नक्शा खोलें'],
    mr: ['विश्लेषण', 'स्थितीनुसार', 'निकडीनुसार', 'मुदत', 'वेळेत', '48 तासांत देय', 'मुदत संपलेली', 'तालुक्यानुसार', 'विभागानुसार', 'तक्रार नकाशा (मागील 90 दिवस)', 'पूर्ण नकाशा उघडा'] };
  var a = function () { var s = el('langSel'); return A[s && s.value] || A.en; };
  function table(title, rows) {
    var max = Math.max.apply(null, [1].concat(rows.map(function (r) { return r[1]; })));
    return '<div class="card-gov p-3"><h6 class="fw-bold">' + title + '</h6>' + (rows.map(function (r) { return '<div class="d-flex justify-content-between small mt-2"><span>' + e(String(r[0]).replace(/_/g, ' ')) + '</span><strong>' + r[1] + '</strong></div><svg viewBox="0 0 100 4" preserveAspectRatio="none" height="6"><rect width="' + (r[1] / max * 100) + '" height="4" fill="#4f83ee"/></svg>'; }).join('') || e(x()[18])) + '</div>';
  }
  async function analysis() {
    var pane = el('mainPane'), t = a(), c = await api('/staff/charts'), s = c.sla;
    pane.innerHTML = '<div translate="no" class="sf-an">' + table(t[1], c.status) + table(t[2], c.urgency) + table(t[3], [[t[4], s.ontime], [t[5], s.soon], [t[6], s.overdue]]) + table(t[7], c.talukas) + (c.departments.length ? table(t[8], c.departments) : '') + '</div>';
  }
  var small = null;
  async function miniMap() {
    if (ME.role !== 'ADMIN' || !window.L) return;
    var t = a(), g = await api('/analytics/geo?days=90'), box = document.createElement('div');
    box.className = 'card-gov p-3 mb-3'; box.setAttribute('translate', 'no');
    box.innerHTML = '<div class="d-flex justify-content-between align-items-center mb-2"><h6 class="fw-bold m-0">' + t[9] + '</h6><button type="button" class="btn btn-sm btn-outline-secondary">' + t[10] + '</button></div><div class="sf-map"></div>';
    var grid = el('mainPane').querySelector('.sf-grid'); if (!grid) return; grid.after(box);
    box.querySelector('button').onclick = function () { openTab('geo'); };
    if (small) small.remove();
    small = L.map(box.querySelector('.sf-map'), { scrollWheelZoom: false }).setView([19.15, 77.32], 8);
    L.tileLayer('https://tile.openstreetmap.org/{z}/{x}/{y}.png', { maxZoom: 18, referrerPolicy: 'strict-origin-when-cross-origin', attribution: '&copy; OpenStreetMap contributors' }).addTo(small);
    (g.cells || []).forEach(function (p) { L.circleMarker([p.lat, p.lon], { radius: 7, color: p.overdue > 0 ? '#dc2626' : p.open > 0 ? '#f59e0b' : '#16a34a', fillOpacity: .6 }).bindTooltip(String(p.count)).addTo(small); });
  }
  async function home() { await overview(); await miniMap(); }
  TABS.ADMIN.forEach(function (tab) { if (tab[0] === 'over') tab[2] = 'District Stats'; });
  ['JUNIOR', 'ADMIN'].forEach(function (role) {
    TABS[role].unshift(['home', 'speedometer2', 'Overview', home]);
    TABS[role].splice(1, 0, ['analysis', 'bar-chart', 'Analysis', analysis]);
  });
  function why() {
    var panel = el('detailPanel');
    if (!panel || !last || panel.querySelector('.sf-why') || panel.textContent.indexOf(last.grievance.reference_no) < 0) return;
    var g = last.grievance, t = x(), c = g.confidence, box = document.createElement('div');
    box.className = 'sf-why'; box.setAttribute('translate', 'no');
    var rows = [[t[9], (last.category || {}).category], [t[10], g.priority], [t[11], c == null || (!c && !g.policy_verdict) ? t[16] : Math.round(c <= 1 ? c * 100 : c) + '%'], [t[12], String(g.policy_verdict || t[16]).replace(/_/g, ' ')], [t[13], g.safety_doubt ? t[14] : t[15]]];
    box.innerHTML = '<strong>' + t[8] + '</strong><dl>' + rows.map(function (r) { return '<dt>' + r[0] + '</dt><dd>' + e(r[1] || t[16]) + '</dd>'; }).join('') + '</dl>';
    var P = { en: ['Similar past cases', 'No close past case found.', 'match', 'days', 'No action recorded'], hi: ['पिछले मिलते-जुलते मामले', 'कोई मिलता-जुलता पुराना मामला नहीं मिला।', 'मिलान', 'दिन', 'कोई कार्रवाई दर्ज नहीं'], mr: ['मागील समान प्रकरणे', 'मिळतेजुळते जुने प्रकरण आढळले नाही.', 'जुळणी', 'दिवस', 'कार्यवाही नोंदलेली नाही'] };
    var p = P[el('langSel').value] || P.en, near = ((last.precedents || {}).similar_precedents || []).slice(0, 3);
    box.insertAdjacentHTML('beforeend', '<strong>' + p[0] + '</strong>' + (near.length ? '<ul class="sf-near">' + near.map(function (n) {
      var s = n.similarity <= 1 ? Math.round(n.similarity * 100) : Math.round(n.similarity);
      return '<li><b>' + e(n.grievance_id) + '</b> · ' + e(n.subcategory) + ' · ' + s + '% ' + p[2] + (n.days_to_resolve != null ? ' · ' + e(n.days_to_resolve) + ' ' + p[3] : '') + '<br>' + e(n.resolution_summary || p[4]) + '</li>'; }).join('') + '</ul>' : '<div>' + p[1] + '</div>'));
    var head = panel.querySelector('h6'); if (head) head.closest('.d-flex').after(box);
  }
  new MutationObserver(why).observe(el('mainPane'), { childList: true, subtree: true });
  new MutationObserver(function () { document.body.classList.toggle('sf-in', !el('userBar').classList.contains('d-none')); }).observe(el('userBar'), { attributes: true });
  el('langSel').addEventListener('change', function () { setTimeout(function () { var a = el('tab-home'); if (a && a.classList.contains('active')) openTab('home'); }, 50); });
})();
