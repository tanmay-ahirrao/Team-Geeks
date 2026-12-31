/* Theme: Auto (follow the device), Light or Dark. Loaded in <head> so the page never flashes the wrong colours.
   The choice is kept in this browser only (ss_theme). The colours themselves are in css/tokens.css. */
(function () {
  var K = 'ss_theme', h = document.documentElement, mq = window.matchMedia && matchMedia('(prefers-color-scheme:dark)');
  function get() { try { var v = localStorage.getItem(K); return v === 'light' || v === 'dark' ? v : 'system'; } catch (e) { return 'system'; } }
  function dark(m) { return m === 'dark' || (m === 'system' && !!(mq && mq.matches)); }
  function apply(m) {
    if (m === 'system') h.removeAttribute('data-theme'); else h.setAttribute('data-theme', m);
    var meta = document.querySelector('meta[name=theme-color]');
    if (meta) meta.setAttribute('content', dark(m) ? '#0c2a4a' : '#123B67');
  }
  window.THEME = {
    get: get,
    set: function (m) { m = m === 'light' || m === 'dark' ? m : 'system'; try { localStorage.setItem(K, m); } catch (e) {} apply(m); }
  };
  apply(get());
  if (mq && mq.addEventListener) mq.addEventListener('change', function () { if (get() === 'system') apply('system'); });
})();
