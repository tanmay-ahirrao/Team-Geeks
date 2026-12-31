# v27.8: Tracks 5, 7 and 8 merged

Merged three builds that all started from v27.6 (v27.5 = Tracks 1-4, plus Track 13 security): **Track 5 (complaint filing, supplied as v27.7)**, **Track 7 (My complaints)** and
**Track 8 (information and error pages)**. Per-track notes: `CHANGES_V27_7_TRACK5.md`, `docs/track7/REPORT.md`, `CHANGES_V27_6_TRACK_8.md`. File map: `docs/V27_8_FILE_MAP.md`.

## How
v27.6 itself was not supplied, so its content was recovered by comparing the three builds: every file but two had been changed by exactly one track, and that track's version was taken.
`index.html` and `sw.js` were changed by all three and were merged by hand: Track 5's dialogs, Track 7's case-detail container, Track 8's Settings help card and welcome-screen links; `sw.js` is Track 8's
(it caches the info pages and the offline page) with the combined file lists. No two tracks edited the same markup line.

## Changed for the merge
- Version `27.8`, cache `shikayat-sarathi-shell-v8` everywhere (app, `staff.html`, info pages, `offline.html`).
- `tests/test_track5_static.py`: the service worker order is checked by order instead of by adjacency. `tests/test_track8_pages.py`: the service worker version must equal the app's, instead of "not bumped".
  `tests/test_citizen_structure.py`, `tests/test_track_e.py`: cache name `shell-v8`.

## Checked on the merged tree
- Python tests: **2,251 passed, 91 skipped, 0 failed** (main files 1,109, agents and security 1,142).
- Browser: Track 2 48/48; Track 4 389/389; Track 3 (jsdom) 29/29; Track 7 flows 104 checks, 0 failed; Track 8 pages: layout 1,620, accessibility 1,134, behaviour 65, print 36, no-JavaScript 16, all 0 failed;
  Track 13 browser check (CSP and XSS, citizen, officer and admin): 0 CSP violations, 0 page errors, no payload fired, payloads shown as text; smoke test passes with no script errors;
  offline: all 37 css/js files cached and the app opens offline.
- **Track 5 flows: 84 pass, 2 fail** (photo review shows a thumbnail; photo add script error). The same two fail on Track 5's own v27.7 tree in the same sandbox, so the merge did not cause them;
  Track 5 reported 88 of 88 on its side. Not explained (suspect the headless Chromium used here). Real photo upload on a phone is untested.

## Not checked
Real phones, Safari, Firefox, screen readers; the Hindi and Marathi wording of Tracks 5, 7 and 8; screenshots of the merged screens (not compared by eye after the merge).
Still open from the track reports: Track 7's backend list (`docs/track7/BACKEND_NEEDED.md`: stages 2 and 4 can never show as current), Track 8's placeholders (`docs/track8/PLACEHOLDERS.md`), Track 13's open items (`docs/SECURITY_TRACK13.md`).
