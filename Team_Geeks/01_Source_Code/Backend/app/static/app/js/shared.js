/* Shared parts for the citizen app, staff and worker pages: language slider, footer links and help button. */
(function () {
  var d = document, LANGS = ['mr', 'hi', 'en'], NAMES = ['मराठी', 'हिन्दी', 'English'];
  var T = { mr: ['मदत', 'गोपनीयता', 'अटी', 'मदत हवी आहे?'], hi: ['सहायता', 'गोपनीयता', 'शर्तें', 'मदद चाहिए?'], en: ['Help', 'Privacy', 'Terms', 'Need help?'] };
  var sel = d.getElementById('langSel'), foot = d.createElement('footer'), help = null, seg = null;
  foot.id = 'shFoot';
  ['help', 'privacy', 'terms'].forEach(function (p) { var a = d.createElement('a'); a.href = '/' + p; foot.appendChild(a); });
  d.body.appendChild(foot);
  if (sel) {                                   /* staff and worker: the slider drives the page's own language list */
    seg = d.createElement('div'); seg.className = 'ls'; seg.setAttribute('role', 'group'); seg.setAttribute('aria-label', 'Language / भाषा'); seg.setAttribute('translate', 'no');
    LANGS.forEach(function (l, i) {
      var b = d.createElement('button'); b.type = 'button'; b.lang = l; b.textContent = NAMES[i];
      b.onclick = function () { sel.value = l; sel.dispatchEvent(new Event('change', { bubbles: true })); paint(); };
      seg.appendChild(b);
    });
    sel.parentNode.insertBefore(seg, sel); sel.hidden = true; sel.classList.add('d-none');
  } else if (typeof openChat === 'function') {
    help = d.createElement('button'); help.id = 'shHelp'; help.type = 'button';
    help.innerHTML = '<svg viewBox="0 0 24 24" aria-hidden="true"><rect x="4" y="7" width="16" height="12" rx="5"/><path d="M12 7V4M9 12v1M15 12v1"/></svg>';
    help.onclick = function () { openChat(); };
    d.body.appendChild(help);
  }
  var qf = d.querySelector('#qf .ch');          /* the quick form covers the header, so it gets its own slider */
  if (qf && typeof setL === 'function') {
    var q = d.createElement('div'); q.className = 'ls'; q.id = 'qfLang'; q.setAttribute('role', 'group'); q.setAttribute('aria-label', 'Language / भाषा');
    LANGS.forEach(function (l, i) { var b = d.createElement('button'); b.type = 'button'; b.lang = l; b.textContent = NAMES[i]; b.onclick = function () { setL(l); d.querySelectorAll('#qf textarea').forEach(function (e) { e.dispatchEvent(new Event('input', { bubbles: true })); }); }; q.appendChild(b); });
    qf.insertBefore(q, qf.lastElementChild);
  }
  function current() {
    var v = sel ? sel.value : null;
    if (!v) { try { v = localStorage.getItem('ss_lang'); } catch (e) {} }
    return LANGS.indexOf(v) > -1 ? v : 'mr';
  }
  function paint() {
    var l = current(), a = foot.querySelectorAll('a');
    for (var i = 0; i < 3; i++) { a[i].textContent = T[l][i]; a[i].href = a[i].pathname + '?lang=' + l; }
    if (help) { help.setAttribute('aria-label', T[l][3]); help.title = T[l][3]; }
    d.querySelectorAll('#qfLang button').forEach(function (b) { b.setAttribute('aria-pressed', String(b.lang === l)); });
    if (seg) seg.querySelectorAll('button').forEach(function (b) { b.setAttribute('aria-pressed', String(b.lang === l)); });
  }
  paint();
  d.addEventListener('click', function () { setTimeout(paint, 0); });
  new MutationObserver(paint).observe(d.documentElement, { attributes: true, attributeFilter: ['lang'] });
  setTimeout(paint, 800);
})();
