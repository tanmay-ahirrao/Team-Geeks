/* Runs from <head>, before the first paint (theme.js, from the app, does the same for Auto/Light/Dark).
   1. Large text and high contrast: the same localStorage key (ss_a11y) and the same html classes (a-big, a-hc) as the app.
   2. If the saved language differs from the language this file was written in, hide the body for a moment so the text
      is never shown in the wrong language; pages.js shows it again right after switching (and a timer does it if pages.js fails). */
(function () {
  var d = document.documentElement;
  try {
    var a = JSON.parse(localStorage.getItem('ss_a11y') || '{}') || {};
    d.classList.toggle('a-big', !!a.big);
    d.classList.toggle('a-hc', !!a.hc);
  } catch (e) {}
  try {
    var q = /[?&]lang=(mr|hi|en)(?:&|$)/.exec(location.search), v = q ? q[1] : localStorage.getItem('ss_lang');
    if ((v === 'mr' || v === 'hi' || v === 'en') && v !== d.lang) {
      d.classList.add('pg-swap');
      setTimeout(function () { d.classList.remove('pg-swap'); }, 1500);
    }
  } catch (e) {}
})();
