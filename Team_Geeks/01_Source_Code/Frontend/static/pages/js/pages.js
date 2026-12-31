/* Information, error and offline pages. The HTML already holds the text in one language (so it reads with JavaScript off);
   this file only switches the language, the title and the description, and fills the placeholders from site-config.js.
   Text is only ever written with textContent / setAttribute, never as HTML. */
(function () {
  var d = document, h = d.documentElement, C = window.PAGES_CONTENT, CFG = window.SITE_CONFIG || {}, LANGS = ['mr', 'hi', 'en'], lang = h.lang;
  function done() { h.classList.remove('pg-swap'); }
  if (!C || !C.strings) { done(); return; }
  function ok(l) { return LANGS.indexOf(l) > -1; }
  function t(k) { var s = C.strings[lang]; return s && s[k] !== undefined ? s[k] : (C.strings.en[k] || ''); }
  function cfg(key) {
    var v = CFG[key];
    if (v && typeof v === 'object') v = v[lang] || v.en || v.mr || '';
    return typeof v === 'string' ? v.trim() : '';
  }
  function each(sel, fn) { var n = d.querySelectorAll(sel); for (var i = 0; i < n.length; i++) fn(n[i]); }
  function fillCfg() {
    each('[data-cfg]', function (e) {
      var v = cfg(e.getAttribute('data-cfg')), pre = e.getAttribute('data-href');
      if (v) {
        e.textContent = v; e.classList.remove('ph');
        if (pre) e.setAttribute('href', pre + (pre === 'tel:' ? v.replace(/[^0-9+]/g, '') : v.replace(/\s/g, '')));
      } else {
        e.textContent = t('tbs'); e.classList.add('ph'); e.removeAttribute('href');
      }
    });
  }
  function apply(l, announce) {
    lang = l; h.lang = l;
    var b = d.body, tk = b.getAttribute('data-tk'), dk = b.getAttribute('data-dk');
    if (tk) d.title = t(tk);
    var m = d.querySelector('meta[name=description]'); if (m && dk) m.setAttribute('content', t(dk));
    each('[data-k]', function (e) { e.textContent = t(e.getAttribute('data-k')); });
    each('[data-ka]', function (e) {
      e.getAttribute('data-ka').split(';').forEach(function (p) { var i = p.indexOf(':'); if (i > 0) e.setAttribute(p.slice(0, i), t(p.slice(i + 1))); });
    });
    each('[data-l]', function (e) {
      var on = e.getAttribute('data-l') === l;
      if (e.tagName === 'A') { if (on) e.setAttribute('aria-current', 'true'); else e.removeAttribute('aria-current'); }
      else e.setAttribute('aria-pressed', String(on));
    });
    fillCfg();
    if (announce) { var lv = d.getElementById('live'); if (lv) { lv.textContent = ''; setTimeout(function () { lv.textContent = t('langset'); }, 30); } }
  }
  function store(l) { try { localStorage.setItem('ss_lang', l); } catch (e) {} }
  function saved() { try { return localStorage.getItem('ss_lang'); } catch (e) { return null; } }
  var q = /[?&]lang=(mr|hi|en)(?:&|$)/.exec(location.search), first = q ? q[1] : saved();
  if (q) store(q[1]);
  apply(ok(first) ? first : (ok(lang) ? lang : 'mr'), false);
  done();
  each('[data-l]', function (e) {
    e.addEventListener('click', function (ev) {
      ev.preventDefault();
      var l = e.getAttribute('data-l'); if (!ok(l)) return;
      store(l); apply(l, true);
      if (history.replaceState && location.search) { try { history.replaceState(null, '', location.pathname + location.hash); } catch (x) {} }
    });
  });
  each('[data-js]', function (e) { e.removeAttribute('hidden'); });
  each('[data-retry]', function (e) { e.addEventListener('click', function () { location.reload(); }); });
  /* printing: open every answer, then put them back */
  var was = [];
  addEventListener('beforeprint', function () { was = []; each('details', function (e) { was.push([e, e.open]); e.open = true; }); });
  addEventListener('afterprint', function () { was.forEach(function (x) { x[0].open = x[1]; }); });
})();
