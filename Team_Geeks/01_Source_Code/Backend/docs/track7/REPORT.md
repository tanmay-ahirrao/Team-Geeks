# Track 7 report: My complaints and tracking (built on v27.6)

Note: the brief says v27.5; the uploaded file was v27.6, so the work is on v27.6. `?v=` and the cache name were not changed.

## 1. What a citizen sees
- List: card per complaint (reference with copy button, category, one-line summary, status badge with icon and word, "Stage n of 6", filed date, last update where known, next action), filters All / Open / In progress / Resolved with counts, search, three sorts, 20 per page with "Showing 20 of N" and Show more, Refresh, loading / empty / error / offline states. Sensitive cases show "Sensitive complaint" and "Details are kept private".
- Detail (phone: a screen that Back closes; 900px and up: right pane): header, what happens next (a target date only when the API gives one), six-stage timeline with dates and one sentence per stage, photos with lightbox and add-photo (max 3, progress and retry per file), assessor questions, confirm resolution, dispute with a confirmation step, rating, copy reference, share status (text only).
- The bell notice opens its case. Other people's references show "This complaint is not available".

## 2. Files
Added: `js/case-detail.js`, `js/i18n-cases.js`, `css/cases.css`, `tests/test_track7_static.py`, `scripts/track7_flows.mjs`, `scripts/track7_shots.mjs`, `docs/track7/*`.
Rewritten: `js/complaints.js` (data side), `js/questions.js`.
Shared-file edits: `index.html` (`<div id="cd" hidden>` in #v1, one css line, two script lines), `sw.js` (3 names), `js/core.js` (one `IC.push` line, 21 icons), `js/account.js` (one `casesReset()` in wipeApp), `js/settings.js` (one `casesReset()` in endSession). Not touched: notifications.js (the bell hook is in case-detail.js), home.js, session.js, i18n.js, backend.
Old `#tlCard`, `#qz`, `#disp` are hidden by CSS but still filled by `core.js` render(); remove in a cleanup.

## 3. Case fields: see CASE_FIELDS.md.

## 4. Checks run
- `scripts/track7_flows.mjs`: 104 checks, 0 failed (headless Chromium, two real citizens, 110 complaints, staff API for stages). Re-run at the end: see the line at the bottom.
- `tests/test_track7_static.py`: 15 passed.
- Whole suite `pytest -n 4`: 2076 passed, 96 skipped, 0 failed.
- `track4_check.mjs`: 389 checks, 0 failed. `track2_check.mjs`: passes (needs RATE_LIMIT_REGISTER_PER_MIN and RATE_LIMIT_LOGIN_PER_MIN raised; it failed once on the default limits). `track1_smoke.mjs`, `track1_offline.mjs`: pass. `track3_settings_e2e.js`: 29 of 29.
- 82 screenshots in `docs/track7/screens/`. Questions and the "received" stage are mocked (`*-mock-*`).

## 5. Not tested
Real phones, screen readers, native speakers, real volumes, a server with the agents feature on (questions were mocked), the share sheet on a real phone (stubbed), real clipboard permissions. Stages 2 and 4 cannot be shown as current (see BACKEND_NEEDED.md 6). Screenshots at stage "received" are rewritten responses.

## 6. Backend needed: see BACKEND_NEEDED.md.
## 7. Native review: see NATIVE_REVIEW.md (all Hindi and Marathi, unreviewed).

## 8. Privacy
Saved on the phone: see the end of CASE_FIELDS.md (key `ss_cases:<user id>`, 7 days, no photos, no detail, no text of private cases). Cleared by log-out, log-out everywhere and a different person logging in. The list tells the person this in a small note under it.

## 9. For the merger
Do one `?v=` bump and one CACHE bump. Order: `i18n-cases.js` right after `i18n.js`; `case-detail.js` after `complaints.js` and `home.js`; `cases.css` after `welcome.css`, before `accessibility.css`; the same names are in `sw.js`. Test servers for the scripts need RATE_LIMIT_PER_MIN, RATE_LIMIT_AI_PER_MIN (submit is limited to 20 a minute per user), RATE_LIMIT_LOGIN_PER_MIN and RATE_LIMIT_REGISTER_PER_MIN raised and an ADMIN_PASSWORD set.

Final run on the delivered code: `track7_flows.mjs` 104 checks, 0 failed (one earlier run failed on a fixed 1-second wait after opening a case; the script now waits for the case to load).
