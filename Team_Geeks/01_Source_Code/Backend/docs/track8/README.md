# Track 8: information and error pages

Built on the v27.6 tree that was uploaded (v27.5 + the Track 13 security merge). The brief named v27.5; see REPORT.md, item 0.

## What is where
| Thing | File |
|---|---|
| All text (mr/hi/en) and page structure, the single source | `scripts/track8_content.py` |
| Generator (template, static HTML, `pages-content.js`, `i18n-info.js`, PLACEHOLDERS.md, NATIVE_REVIEW.md) | `scripts/track8_build_pages.py` (`--check` fails if the output is stale; a test runs it) |
| Generated pages (7 pages + 4 error pages, x 3 languages) and the offline page | `app/static/pages/html/*.html`, `app/static/pages/offline.html` |
| Page styles, scripts | `app/static/pages/css/pages.css`, `js/pages-boot.js` (head), `js/pages.js`, `js/pages-content.js` (generated) |
| Everything the team must supply | `app/static/pages/js/site-config.js` (hand-edited; the generator never overwrites it) |
| Routes, error handling | `app/web_pages.py` (+ 3 lines in `app/main.py`) |
| The two rows in the citizen app | `app/static/app/js/i18n-info.js` (generated), `app/static/app/css/info.css`, markup in `index.html` |
| Tests | `tests/test_track8_pages.py`, `_errors.py`, `_placeholders.py`, `tests/track8_util.py`; browser: `scripts/track8_pages.mjs` |

## Change a text
Edit `scripts/track8_content.py`, run `python scripts/track8_build_pages.py`, run the tests. Never edit generated files.
Fill a placeholder: edit `site-config.js` only (empty = "To be supplied by the team" on the page).

## Behaviour of unknown paths
Browser navigation (Accept prefers text/html; path not under /api or /static): HTML error page with the real status, `noindex`, `no-store`.
Everything else (`curl`, `fetch`, /api, /static, any other Accept): the JSON `{"detail": ...}` of v27.6, byte for byte.
`?lang=mr|hi|en` selects the language of a page, also an error page, with JavaScript off. Without it: Marathi, then `pages.js` applies the language saved by the app (`ss_lang`).

## Browser check
```
npm i puppeteer-core @sparticuz/chromium axe-core jsdom          # outside the repo is fine; then NODE_PATH=<that>/node_modules
RATE_LIMIT_PER_MIN=100000 DATABASE_URL=sqlite:////tmp/t8.db DEMO_MODE=true ENV=dev uvicorn app.main:app --port 8766
CHROME_PATH=/tmp/chromium node scripts/track8_pages.mjs http://127.0.0.1:8766 all        # parts: layout a11y behaviour print nojs axe shots; ONLY_LANG=en splits the long ones
SERVER_PID=<uvicorn pid> node scripts/track8_pages.mjs http://127.0.0.1:8766 offline     # stops the server on purpose
```
On a single-CPU machine run the parts one at a time (each call stays under about 5 minutes).
