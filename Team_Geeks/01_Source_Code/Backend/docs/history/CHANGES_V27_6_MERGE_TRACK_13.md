# v27.6 - Track 13 Security hardening, merged into v27.5 (Tracks 2, 3, 4)

## What a legitimate user sees
Intended: nothing. Checked: citizen page 31/31 screenshots pixel-identical to v27.1, 56 style states with 0 differences, smoke test same result, offline cache complete (23/23, cache name shell-v4). Staff page: 19 of 21 screenshots identical; 2 differ by 7 and 10 pixels (one of them also differs between two runs of v27.2, so it is probably timing noise; the other was not re-run). One behaviour change: after 5 wrong passwords for one username, sign-in for that username answers 429 with Retry-After (1 s, doubling, max 5 min, resets after 15 min or a correct sign-in).

## Changed
- app/core/security.py (prod validator, JWT claims), config.py (new settings), ratelimit.py (TRUSTED_PROXIES, Redis option, login delay), main.py (headers, CSP, body limit), workers.py (no Server header), api/endpoints.py (login), api/quality.py + services/csv_safe.py (CSV guard), services/demo_repair.py + db/session.py (demo accounts), services/email_sender.py (no codes in prod logs).
- Citizen JS: chat.js esc(), email.js, complaints.js, core.js; versions 27.1 -> 27.2 in index.html and sw.js, cache shell-v3 -> shell-v4.
- /staff: inline script moved to `static/staff_app.js`; 43 inline handlers became data-* attributes.
- Scripts: demo passwords removed (env vars instead); new scripts/disable_demo_accounts.py, security_check.py, security_browser.mjs. DEPLOY.md, RUN_LOCAL.md, README.md, requirements.txt (redis), .dockerignore, .github/workflows/ci.yml (security job; "Page scripts parse" step updated), .secrets.baseline.
- Existing tests edited: two validator tests (new required settings), two `shell-v3` -> `shell-v4` assertions, tests/conftest.py (login delay off in tests).
- Added: tests/security/ (779 tests + 70 skipped), docs/security/*, docs/SECURITY_TRACK13.md.

## Checked (counts)
tests/test_*.py 874 tests: 873 pass, 1 fails under -n 2 (test_not_the_same_issue_hides_it_for_that_citizen; passes alone, as before). tests/agents 349 pass. tests/security 779 pass, 70 skipped. The suite was run in parts (one CPU core). test_api_flow.py passes as a whole file; `test_audit_logs_recorded` still fails if run completely alone (order dependence, also on v27.1).
Browser: 0 CSP violations and 0 page errors on citizen page and on /staff as officer and admin; 5 XSS payloads in 5 complaint fields did not execute.
Live server: scripts/security_check.py 38 passed, 0 failed (dev server, DEMO_MODE off).

## Not checked
See "Not tested / not done" in docs/security/FINDINGS.md. Notably: Redis against a real server, multi-worker behaviour, Langfuse/Sarvam payloads for sensitive cases, voice limits, HSTS behind a real proxy, full-suite run in a single `-n 4` command, failing-on-v27.1 output for each new test.

## Open items
Admin reads sensitive text (design); token in localStorage; `style-src 'unsafe-inline'`; Track 3 (token version), Track 8 (error pages), Track 9, Track 11 dependencies; pin requirements.

## What you must do
Set the production variables in DEPLOY.md; run `python -m scripts.disable_demo_accounts` on any database used in demo mode; run security_check.py against your real URL; decide on the two design questions above; review the personal-data table list in docs/SECURITY_TRACK13.md.


## Merge into v27.5 (done after the v27.2 work)
- Base v27.1, mine v27.2, theirs v27.5. 12 files changed on both sides; 8 Python/JS merged cleanly by three-way merge, 4 conflicts (index.html x2, sw.js, 2 test assertions) taken from v27.5. `staff.html` was re-done from v27.5. Versions bumped to 27.6, cache `shikayat-sarathi-shell-v6`.
- New: tests/security/test_session_routes.py; route matrix has 4 more routes; XSS allow-list raised for 4 reviewed lines from Tracks 2 and 4.
- Checked on the merged tree: tests/test_*.py 924 tests: 923 pass, 1 known flaky (passes alone); tests/agents 349 pass; tests/security 793 pass, 91 skipped; v27.5's own track tests pass. Browser: 0 CSP violations, 0 page errors, 5 XSS payloads not executed; Track 2 check ALL PASSED; Track 4 check 389 checks, 0 failed. Citizen screenshots vs v27.5: 25 of 31 identical, the other 6 differ only by the random username that the snapshot script registers and shows on Settings.
- Not re-run on the merged tree: scripts/security_check.py is below; style dump/diff, offline script, and the staff-page screenshot comparison were not repeated.
