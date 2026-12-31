# v27.5: Track 4 (citizen home and navigation)

Built on v27.1 (Track 1). Phones keep the same screens; Home gains two cards. From 900px the app has a top bar and a wide layout.

## What changed
- **Home (phone):** existing cards keep their order. New "Recent complaints" card (3 newest, each opens that case in My complaints, plus "View all complaints (N)") and a public-figures card.
- **Recent complaints states:** signed out (Log in button), loading, error with Try again, offline, empty, filled. The status card is hidden when signed out.
- **Public figures:** shown on Home and Reports from `/api/public/stats` only. "—" while the server has no data, a message if the request fails. No hard-coded numbers.
- **900px and up:** blue top bar (logo, the same four navigation items, language switch, bell), content up to 1200px, Home in two columns, My complaints as list + timeline, Reports in three tiles, Settings 720px.
- **600–899px:** same single column, 720px wide.
- **Also:** "Skip to main content" link (first Tab stop); closed bottom sheets no longer cast a shadow at the screen edge (all sizes).
- **Files:** new `css/layout.css`, `js/home.js`; changed `index.html`, `sw.js` (cache `shell-v4`, 25 files, `V` = 27.5), `core.js`, `complaints.js`, `reports.js`, `i18n.js` (11 new strings in mr/hi/en), `components.css`, `screens.css`, `accessibility.css`. Files carry `?v=27.5`.

## Checked
- `scripts/track4_check.mjs`: 569 checks, 0 failed (4 widths, 3 languages, light/dark, signed in/out; sideways scroll, script errors, clipped or overlapping nav, every nav item and Home button, skip link, loading/error/retry/offline states, figures equal the server's).
- `scripts/track1_offline.mjs`: 25 of 25 files cached, opens offline.
- Tests: 1,231; all pass in a parallel run except 2 that do not depend on this change: `test_audit_logs_recorded` (also fails alone on v27.1, passes in file order) and `test_reverse_geocode_...` (failed only because my local `.env` turned geocoding off).
- New: `tests/test_citizen_home.py` (7 tests). `shell-v3` checks updated to `shell-v4`.

## Not checked
- Real phones, Firefox, Safari (Chromium only). No pixel diff against the Track 1 screenshots.
- **Hindi and Marathi wording of the 11 new strings is a draft and needs review.**

## Things you should know
- Run the browser check with `RATE_LIMIT_PER_MIN=100000` set on the app.
- Release step unchanged: change `?v=` in `index.html` and `V` in `sw.js` together.
- Dialogs are still bottom sheets on desktop (560px wide); Track 5 can make them dialogs.
- Not touched: emoji icons in the chat, the title "Final v1", footer and info pages (Track 8).
