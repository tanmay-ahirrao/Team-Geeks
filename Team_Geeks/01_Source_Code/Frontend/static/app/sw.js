// Offline shell for Shikayat Sarathi. API calls are never cached (always live data).
// SHELL is every file the citizen page needs to open offline. V must equal the ?v= in index.html (a test checks this).
// When a file is added to or removed from index.html, change it here too, and change CACHE so old copies are dropped.
const V = '27.10';
const CACHE = 'shikayat-sarathi-shell-v12';
const CSS = ['tokens', 'base', 'components', 'screens', 'layout', 'welcome', 'cases', 'info', 'filing', 'shared', 'homepage', 'chatui', 'views', 'public_map', 'accessibility'];
const JS = [
  'theme', 'i18n', 'i18n-cases', 'i18n-filing', 'email', 'core', 'chat', 'similar', 'chat-media', 'quickform', 'filing', 'session', 'questions', 'api', 'notifications', 'install', 'reports', 'public_map', 'complaints', 'home', 'case-detail', 'account', 'settings', 'accessibility', 'location', 'welcome', 'i18n-info', 'email-login', 'shared', 'homepage', 'chatui', 'views', 'password', 'main'];
const FONTS = ['devanagari', 'latin'].flatMap(s => [400, 600, 700].map(w => `noto-sans-devanagari-${s}-${w}-normal.woff2`));
const SHELL = ['/', '/manifest.webmanifest',
  ...CSS.map(n => `/static/app/css/${n}.css?v=${V}`),
  ...JS.map(n => `/static/app/js/${n}.js?v=${V}`),
  ...FONTS.map(f => `/static/app/fonts/${f}`),
  '/static/vendor/leaflet-heat/leaflet-heat-global.js',
  '/static/app/icons/icon-192.png', '/static/app/icons/icon-512.png', '/static/app/icons/apple-touch-icon.png',
  '/static/app/img/city-light.png', '/static/app/img/city-dark.png'];
// Track 8: information pages. Their own files carry PV (not V) until the merger puts everything on one version. The three app files they
// borrow (theme.js, tokens.css, accessibility.css) are already in SHELL under the same ?v=${V} URL. The pages are cached for offline use;
// OFFLINE is shown when a page navigation fails and nothing is saved for it.
const PV = '1';
const OFFLINE = '/static/pages/offline.html';
const PAGES = ['/about', '/how-it-works', '/help', '/contact', '/privacy', '/terms', '/accessibility', OFFLINE,
  `/static/pages/css/pages.css?v=${PV}`, ...['pages-boot', 'site-config', 'pages-content', 'pages'].map(n => `/static/pages/js/${n}.js?v=${PV}`)];
self.addEventListener('install', e => {
  // One file failing to download must not leave the cache empty: add each on its own, bypassing the browser's HTTP cache.
  e.waitUntil(caches.open(CACHE).then(c => Promise.all(SHELL.concat(PAGES).map(u => c.add(new Request(u, { cache: 'reload' })).catch(() => {})))));
  self.skipWaiting();
});
self.addEventListener('activate', e => {
  e.waitUntil(caches.keys().then(ks => Promise.all(ks.filter(k => k !== CACHE).map(k => caches.delete(k)))).then(() => self.clients.claim()));
});
// sign-in pages for staff are never cached: they must not open from an old copy
const STAFF_PAGES = ['/staff', '/officer', '/junior', '/senior', '/admin', '/worker'];
self.addEventListener('fetch', e => {
  const url = new URL(e.request.url);
  if (e.request.method !== 'GET' || url.pathname.startsWith('/api/') || STAFF_PAGES.includes(url.pathname.replace(/\/+$/, '')) || url.origin !== self.location.origin) return;
  e.respondWith(
    fetch(e.request).then(r => {
      if (r.ok && url.origin === self.location.origin) { const c = r.clone(); caches.open(CACHE).then(x => x.put(e.request, c)).catch(() => {}); }
      return r;
    }).catch(() => caches.match(e.request).then(m => m || (e.request.mode === 'navigate' && url.pathname !== '/'
      // a page navigation: the same page saved under another ?lang=, else the offline page (never the app shell for an information page)
      ? caches.match(e.request, { ignoreSearch: true }).then(p => p || caches.match(OFFLINE))
      : caches.match('/'))))
  );
});
