# Track 8 report: information and error pages

## 0. Problems first
1. **Base version.** The brief says v27.5; the zip uploaded is `shikayat_sarathi_v27_6.zip` = v27.5 + the Track 13 security merge (version 27.6, cache `shikayat-sarathi-shell-v6`, a CSP, guard middleware). I built on what was uploaded. The deliverable is therefore named `shikayat_sarathi_v27.6_track8.zip`, not `..._v27.5_track8.zip`. I did not run it on a real v27.5 tree.
2. **`guard()` turns every exception into JSON 500**, so an ordinary exception handler can never show an HTML 500. To meet "500 page, no technical detail" I added a small ASGI wrapper in `app/web_pages.py` that replaces only that JSON 500, only for browser navigations. It is a new middleware (the brief said not to touch middleware: I changed none of the existing ones, but I did add one). Remove it and 500 stays JSON.
3. **The new routes had no CSP** (`csp_for()` in main.py covers only /, /staff, /static, sw.js, manifest). `web_pages.py` sets its own CSP and three other headers on its own responses (`script-src 'self'`, no inline style). That is a security header decision inside my module; the hardening track should look at it.
4. **I did not read the Track 1, 2 and 4 docs in full** (only the file map and the merge note). I read the code they describe instead.
5. **Hindi and Marathi were written by me.** None of it is reviewed (see 8). Privacy and Terms are drafts and not legal advice.
6. **The Privacy page cannot say which outside services are actually on**, nor whether sensitive complaint text reaches an outside AI service (the security notes list that as not checked). Both are visible placeholders.
7. **Findings in the product itself (not fixed, outside this track):** two of the six stages ("Forwarded to department", "Resolution in progress") are never the current stage for any status; reference numbers are built as `GRV-2026-...` with the year typed in the code; administrators can read the text of sensitive complaints; in v27.6 work orders go to a mock webhook and department emails are demo values; closed app panels are reachable with Tab; see `ACCESSIBILITY_TESTS.md`.

## 1. What a visitor sees
Seven pages in Marathi (default), Hindi and English with a blue header (logo, name, language switch, "Back to the app"), a footer with all page links, the staff sign-in and "Emergency: call 112". Contact has a large 112 block; every other contact detail shows "To be supplied by the team". Privacy and Terms carry the draft banner. Unknown addresses open a friendly 404 with links to the app, Help and Contact. When the network fails, a visited page opens from the phone's copy; a never-visited page shows the offline page. The app got a "Help and information" card at the end of Settings and a Help - Privacy - Terms row on the welcome screen.

## 2. Routes and behaviour
`/about /how-it-works /help /contact /privacy /terms /accessibility` (with or without `/`, GET and HEAD, `?lang=mr|hi|en`).
Unknown path, Accept prefers text/html, not under /api or /static: HTML 404 (403, 405, other statuses: same template; 500: via the wrapper), `noindex`, `no-store`, real status, `Allow` kept on 405. Everything else, including `/api/*`, `/static/*`, curl, fetch: exactly the v27.6 JSON (`{"detail":"Not Found"}`, bytes compared in tests). `/staff` unchanged; `/staff/x` is an HTML 404 for a browser.

## 3. Files
New: `app/web_pages.py`, `app/static/pages/**` (css, js, 33 generated html, offline.html, site-config.js), `app/static/app/css/info.css`, `app/static/app/js/i18n-info.js`, `scripts/track8_*`, `tests/test_track8_*.py`, `tests/track8_util.py`, `docs/track8/**`, `CHANGES_V27_6_TRACK_8.md`.
Shared lines touched:
- `app/main.py`: +3 lines before `if __name__` (comment, import, `install_web_pages(app)`).
- `app/static/app/sw.js`: `'info'` added to CSS; `'i18n-info'` added to JS (before `main`); new block `PV`, `OFFLINE`, `PAGES` (8 lines); install uses `SHELL.concat(PAGES)`; the fetch fallback now returns the same page without `?lang`, else the offline page, for page navigations other than `/`; `/` keeps the old fallback. `V` and `CACHE` are NOT bumped.
- `app/static/app/index.html`: one `<link>` (info.css, after welcome.css, before accessibility.css), one `<script>` (i18n-info.js, right before main.js), the Settings card (end of `#v3`), the `<ul id="wlInfo">` row inside the welcome footer. These carry `?v=27.6` (an existing test requires one version in the file).
- `tests/security/route_matrix.py`: 14 route entries appended (the test is fail-closed; this is what it asks for, nothing was loosened).
- Not touched: js/welcome.js and css/welcome.css (the welcome row is in index.html and styled from info.css; the brief named welcome.js, but the markup lives in index.html), core.js, middleware, headers, API routes.
- Colours: tokens only. Literal values: white text on the blue header and green button (`--on-blue`, declared once in `pages.css`) and black/white in the print block. No `prefers-color-scheme` rule outside tokens.css.

## 4. Sources
`SOURCES.md` lists every claim and the file read. Not verified at run time: anything that depends on deployment.

## 5. Placeholders
`PLACEHOLDERS.md` (generated): entity, phone, email, address, hours, officerName, officerRole, helplines, responseTimes, privacyContact, rightsContact, retention, processors, sensitiveProcessors, governingLaw, minAge, termsContact, accessibilityContact, lastReviewed, hosting. All empty in `site-config.js`. Proposed helpline numbers are in `HELPLINES_TO_VERIFY.md` only.

## 6. Checks run (counts)
- Track 8 pytest: pages 129, errors 24, placeholders 6 = **159 passed**.
- Whole suite, 2,316 tests, run in three chunks because one call is limited to 5 minutes on this machine (1 CPU, `-n 4`): agents+security 1,142 passed / 91 skipped; the rest 1,082 passed / **1 failed**. The failure is `tests/test_api_flow.py::test_audit_logs_recorded`: it depends on earlier tests of its file and **fails alone on the untouched upload too**; it passes in file order and in `-n 4` on that file.
  Two existing-test consequences of my change: `tests/security/route_matrix.py` needed my routes (above); my own error test first added a route to the shared app and broke that test in a combined run, so it now exists only inside a fixture. I did not run all 2,316 in one command.
- `scripts/track8_pages.mjs` (Chromium 158): layout 1,620 checks (9 URLs x 3 languages x {light, OS dark, manual dark} x 360x640, 390x844, 768x1024, 1280x800); a11y matrix 1,134 (7 pages x 3 languages x 3 themes x {large, contrast, both} x 2 sizes); behaviour 65; print 36 (privacy, terms, help x 3 languages; A4 PDFs); JavaScript off 16; offline 22 (server really stopped); axe 96 runs: **0 violations on the pages**; 41 screenshots in `docs/track8/screens/`. All 0 failed.
- Unchanged app: `track4_check` 389 checks 0 failed; `track2_check` 49 PASS 0 FAIL; `track1_smoke` all true; `track1_offline` 31 files wanted, 0 missing, opens offline; `track3_settings_e2e.js` 29 PASS 0 FAIL.
- Link checker: inside `test_track8_pages.py` (all internal links and anchors, tel:112 on Contact, footer, 404).

## 7. Not tested
Real phones; real offline conditions beyond a stopped local server; screen readers; browsers other than Chromium (large text uses CSS `zoom`); forced-colours mode; 400 % zoom; real users; Marathi/Hindi quality; legal content; the deployed hosting (HEAD behaviour was tested with TestClient only); `?lang` behind a CDN cache (responses carry `Vary: Accept` but not `Vary` on the query).
Pages shown with JavaScript off are in Marathi unless the visitor uses the language link (it works without JavaScript).

## 8. Native review
Everything: `NATIVE_REVIEW.md` (generated, 3 columns, every key). Particular doubt: "संवेदनशील", "निराकरण/समाधान" (copied from the app), "कूटबद्ध", "एआय/एआई", "हॅश/हैश", the Terms and Privacy sentences, the FAQ answer on time ("सामान्य लक्ष्य: लगभग कुछ दिन" is clumsy).

## 9. What the merger must do
1. Bump `?v=` in index.html (all files, including `info.css` and `i18n-info.js`), `V` and `CACHE` in sw.js. Pages carry `?v=1` for their own files (`PV` in sw.js and `PAGES_V` in `scripts/track8_build_pages.py`; change both together if ever).
2. **Re-run `python scripts/track8_build_pages.py`** after the bump: the pages load the app's `theme.js`, `tokens.css`, `accessibility.css` with the app's `?v=`; the service worker caches them under that URL. `test_app_files_borrowed_by_the_pages...` fails until this is done.
3. Order: `info.css` after `welcome.css` and before `accessibility.css` (must stay last); `i18n-info.js` anywhere before `main.js` (it watches `<html lang>`, needs no other file). The `PAGES` block and the fetch fallback in sw.js are separate from the CSS/JS arrays.
4. Keep the 14 entries in `tests/security/route_matrix.py`.
5. If the hardening track changes the CSP or `guard()`, check `PAGE_HEADERS` and `HtmlServerErrorMiddleware` in `app/web_pages.py`.
