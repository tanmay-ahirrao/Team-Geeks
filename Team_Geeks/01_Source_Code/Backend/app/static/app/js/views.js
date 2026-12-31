/* v5: count cards, report charts and the settings side menu. */
(function () {
  var d = document, $id = function (i) { return d.getElementById(i); };
  var W = { en: { mc: 'My Complaints', mcs: 'Follow each complaint from filing to resolution.', total: 'Total filed', prog: 'In progress', res: 'Resolved', rep: 'Reports & Analytics', reps: 'District-wide figures. No personal or sensitive details.', all: 'Complaints', rate: 'Resolution rate', hist: 'Historical records', sample: 'Sample data', trend: 'Monthly complaint trends', filed: 'Filed', cat: 'Complaints by category', other: 'Other', none: 'Not enough data yet.', set: 'Account Settings', sets: 'Manage your profile, preferences and security.', menu: ['Preferences', 'Profile', 'Security', 'Help & information'] },
    hi: { mc: 'मेरी शिकायतें', mcs: 'हर शिकायत को दर्ज होने से समाधान तक देखें।', total: 'कुल दर्ज', prog: 'प्रगति पर', res: 'हल हुई', rep: 'रिपोर्ट और विश्लेषण', reps: 'ज़िले के आँकड़े। कोई निजी या संवेदनशील जानकारी नहीं।', all: 'शिकायतें', rate: 'समाधान दर', hist: 'पुराने रिकॉर्ड', sample: 'नमूना डेटा', trend: 'मासिक शिकायत रुझान', filed: 'दर्ज', cat: 'श्रेणी के अनुसार शिकायतें', other: 'अन्य', none: 'अभी पर्याप्त डेटा नहीं है।', set: 'खाता सेटिंग्स', sets: 'प्रोफ़ाइल, पसंद और सुरक्षा संभालें।', menu: ['पसंद', 'प्रोफ़ाइल', 'सुरक्षा', 'सहायता और जानकारी'] },
    mr: { mc: 'माझ्या तक्रारी', mcs: 'प्रत्येक तक्रार नोंदीपासून निवारणापर्यंत पाहा.', total: 'एकूण नोंद', prog: 'प्रगतीत', res: 'निवारण झालेल्या', rep: 'अहवाल आणि विश्लेषण', reps: 'जिल्ह्याची आकडेवारी. वैयक्तिक किंवा संवेदनशील माहिती नाही.', all: 'तक्रारी', rate: 'निवारण दर', hist: 'जुन्या नोंदी', sample: 'नमुना डेटा', trend: 'मासिक तक्रार कल', filed: 'नोंद', cat: 'प्रकारानुसार तक्रारी', other: 'इतर', none: 'अजून पुरेसा डेटा नाही.', set: 'खाते सेटिंग्ज', sets: 'प्रोफाइल, पसंती आणि सुरक्षा सांभाळा.', menu: ['पसंती', 'प्रोफाइल', 'सुरक्षा', 'मदत आणि माहिती'] } };
  var COL = ['#4f83ee', '#9cc0f7', '#2fa37f', '#c9a85c', '#9aa6c0'], charts = null;
  var t = function () { return W[d.documentElement.lang] || W.mr; };
  function el(tag, cls) { var e = d.createElement(tag); e.className = cls; return e; }
  var p1 = d.querySelector('#v1 .pad'), p2 = d.querySelector('#v2 .pad'), p3 = d.querySelector('#v3 .pad');
  var sub1 = el('p', 'vw-sub'), st1 = el('div', 'vw-stats'); $id('hiT').after(sub1, st1);
  var sub2 = el('p', 'vw-sub'), st2 = el('div', 'vw-stats'), ch = el('div', 'vw-charts'); $id('repT').after(sub2, st2, ch);
  var title = el('h2', 'vw-title'), sub3 = el('p', 'vw-sub'), menu = el('div', 'vw-card vw-menu'); p3.prepend(title, sub3, menu);
  [$id('setT').closest('.card'), $id('prCard'), $id('seCard'), $id('infCard')].forEach(function (card) { var b = d.createElement('button'); b.type = 'button'; b.onclick = function () { card.scrollIntoView({ behavior: 'smooth', block: 'center' }); }; menu.appendChild(b); });
  var card = function (label, value, note) { return '<div class="vw-card">' + label + '<b>' + value + '</b><small>' + (note || '') + '</small></div>'; };
  var esc = function (s) { return String(s).replace(/[&<>"]/g, function (c) { return '&#' + c.charCodeAt(0) + ';'; }); };
  function mine() {
    var list = typeof L !== 'undefined' ? L : [], done = list.filter(function (g) { return g.status === 'RESOLVED' || g.status === 'CITIZEN_SATISFIED' || g.status === 'CLOSED'; }).length, x = t();
    var known = list.length > 0 || typeof SY === 'undefined' || SY === 'ok';
    var h = card(x.total, known ? list.length : '—') + card(x.prog, known ? list.length - done : '—') + card(x.res, known ? done : '—');
    if (st1.innerHTML !== h) st1.innerHTML = h;
  }
  function reports() {
    var x = t(), P = typeof PUB !== 'undefined' ? PUB : null, v = function (k) { return P && P[k] != null ? esc(P[k]) : '—'; };
    st2.innerHTML = card(x.all, v('live_total')) + card(x.res, v('live_resolved')) + card(x.rate, v('overall_resolution_rate_pct') + (P ? '%' : '')) + card(x.hist, v('historical_total'), x.sample);
    var m = charts ? charts.months : [], max = Math.max.apply(null, [1].concat(m.map(function (r) { return Math.max(r.filed, r.resolved); })));
    var bars = m.map(function (r, i) {
      var left = 34 + i * 47, y = function (n) { return 190 - n / max * 165; };
      return [r.filed, r.resolved].map(function (n, k) { return '<rect x="' + (left + k * 15) + '" y="' + y(n) + '" width="13" height="' + (190 - y(n)) + '" fill="' + COL[k] + '"><title>' + r.month + ': ' + n + '</title></rect>'; }).join('') + '<text x="' + (left + 14) + '" y="208" text-anchor="middle">' + r.month.slice(5) + '/' + r.month.slice(2, 4) + '</text>';
    }).join('');
    var key = function (items) { return '<ul class="vw-key">' + items.map(function (it, i) { return '<li><svg viewBox="0 0 10 10"><circle cx="5" cy="5" r="5" fill="' + COL[i] + '"/></svg>' + it + '</li>'; }).join('') + '</ul>'; };
    var cats = charts ? charts.categories : [], sum = cats.reduce(function (a, c) { return a + c.count; }, 0), at = 25;
    var ring = cats.map(function (c, i) { var share = c.count / sum * 100, s = '<circle cx="21" cy="21" r="15.915" fill="none" stroke="' + COL[i] + '" stroke-width="7" stroke-dasharray="' + share + ' ' + (100 - share) + '" stroke-dashoffset="' + at + '"/>'; at -= share; return s; }).join('');
    ch.innerHTML = '<div class="vw-card"><h3>' + x.trend + '</h3>' + (sum || m.some(function (r) { return r.filed; }) ? '<svg viewBox="0 0 600 214" role="img" aria-label="' + x.trend + '"><text x="4" y="28">' + max + '</text><text x="4" y="192">0</text>' + bars + '</svg>' + key([x.filed, x.res]) : '<p>' + x.none + '</p>') + '</div>'
      + '<div class="vw-card"><h3>' + x.cat + '</h3>' + (sum ? '<svg class="vw-donut" viewBox="0 0 42 42" role="img" aria-label="' + x.cat + '">' + ring + '</svg>' + key(cats.map(function (c) { return esc(c.name || x.other) + ' (' + c.count + ')'; })) : '<p>' + x.none + '</p>') + '</div>';
  }
  function load() { fetch('/api/public/charts').then(function (r) { return r.ok ? r.json() : null; }).then(function (j) { if (j && j.months) charts = j; reports(); }).catch(function () {}); if (typeof loadPub === 'function') Promise.resolve(loadPub()).then(reports); }
  function paint() {
    var x = t(); $id('hiT').textContent = x.mc; sub1.textContent = x.mcs; $id('repT').textContent = x.rep; sub2.textContent = x.reps; title.textContent = x.set; sub3.textContent = x.sets;
    menu.querySelectorAll('button').forEach(function (b, i) { b.textContent = x.menu[i]; }); mine(); reports();
  }
  new MutationObserver(function () { setTimeout(paint, 0); }).observe(d.documentElement, { attributes: true, attributeFilter: ['lang'] });
  new MutationObserver(function () { if ($id('v2').classList.contains('on')) load(); paint(); }).observe($id('v2'), { attributes: true, attributeFilter: ['class'] });
  new MutationObserver(paint).observe($id('v1'), { attributes: true, attributeFilter: ['class'] });
  new MutationObserver(mine).observe($id('lst'), { childList: true, subtree: true });
  paint(); setTimeout(paint, 800);
})();
