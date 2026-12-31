/* v4: header, language slider, footer links and form group titles for the chatbot and quick form. */
(function () {
  var d = document, $id = function (i) { return d.getElementById(i); };
  var W = { en: ['Sarathi Assistant', 'Online', 'Problem', 'Location', 'Finish', 'Help', 'Privacy', 'Terms'],
    hi: ['सारथी सहायक', 'ऑनलाइन', 'समस्या', 'स्थान', 'अंतिम विवरण', 'सहायता', 'गोपनीयता', 'शर्तें'],
    mr: ['सारथी सहाय्यक', 'ऑनलाइन', 'समस्या', 'ठिकाण', 'शेवटचा तपशील', 'मदत', 'गोपनीयता', 'अटी'] };
  function el(tag, cls, html) { var e = d.createElement(tag); e.className = cls; if (html) e.innerHTML = html; return e; }
  var brand = '<img alt="" src="/static/app/icons/icon-192.png"><span>Shikayat Sarathi</span>';
  ['chat', 'qf'].forEach(function (id) {
    var box = $id(id), head = box.querySelector('.ch');
    head.insertBefore(el('div', 'cu-brand', brand), head.firstChild);
    var ft = el('div', 'cu-ft');
    ['help', 'privacy', 'terms'].forEach(function (p) { var a = d.createElement('a'); a.href = '/' + p; ft.appendChild(a); });
    (id === 'chat' ? box : $id('qfB')).appendChild(ft);
  });
  var status = el('span', 'cu-status'), chHead = $id('chat').querySelector('.ch');
  chHead.insertBefore(status, chHead.children[1]);
  var ls = el('div', 'ls'); ls.id = 'chLang'; ls.setAttribute('role', 'group'); ls.setAttribute('aria-label', 'Language / भाषा');
  [['mr', 'मराठी'], ['hi', 'हिन्दी'], ['en', 'English']].forEach(function (x) { var b = d.createElement('button'); b.type = 'button'; b.lang = x[0]; b.textContent = x[1]; b.onclick = function () { setL(x[0]); }; ls.appendChild(b); });
  chHead.insertBefore(ls, $id('chX').parentNode);
  var heads = ['qd', 'qt', 'qe'].map(function (field) { var h = el('h3', 'cu-h'), lab = $id(field).closest('label'); lab.parentNode.insertBefore(h, lab); return h; });
  var up = false;                              /* "Online" only when the server answers */
  function ping() { fetch('/api/health').then(function (r) { up = r.ok; paint(); }, function () { up = false; paint(); }); }
  new MutationObserver(function () { if ($id('chat').classList.contains('on')) ping(); }).observe($id('chat'), { attributes: true, attributeFilter: ['class'] });
  function paint() {
    var l = d.documentElement.lang, t = W[l] || W.mr, on = up && navigator.onLine !== false;
    status.textContent = t[0] + (on ? ' • ' + t[1] : ''); status.classList.toggle('on', on);
    heads.forEach(function (h, i) { h.textContent = t[2 + i]; });
    d.querySelectorAll('.cu-ft').forEach(function (f) { f.querySelectorAll('a').forEach(function (a, i) { a.textContent = t[5 + i]; a.href = a.pathname + '?lang=' + l; }); });
    ls.querySelectorAll('button').forEach(function (b) { b.setAttribute('aria-pressed', String(b.lang === l)); });
  }
  new MutationObserver(paint).observe(d.documentElement, { attributes: true, attributeFilter: ['lang'] });
  addEventListener('online', paint); addEventListener('offline', paint);
  paint();
})();
/* attach, location and mic sit inside the rounded message box, as in the picture */
(function () {
  var i = function (x) { return document.getElementById(x); }, inp = i('inp'), pill = document.createElement('div');
  pill.className = 'cu-pill'; inp.parentNode.insertBefore(pill, inp);
  [i('cam'), inp, i('gps'), i('mic')].forEach(function (e) { pill.appendChild(e); });
})();
