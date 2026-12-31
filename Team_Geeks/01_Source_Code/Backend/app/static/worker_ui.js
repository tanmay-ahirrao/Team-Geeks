(function () { var mq = matchMedia('(prefers-color-scheme: dark)');
  function theme() { var m; try { m = localStorage.getItem('ss_theme'); } catch (e) {} document.documentElement.setAttribute('data-bs-theme', m === 'dark' || (m !== 'light' && mq.matches) ? 'dark' : 'light'); }
  theme(); if (mq.addEventListener) mq.addEventListener('change', theme); })();
