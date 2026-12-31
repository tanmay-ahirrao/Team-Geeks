# Findings (v27.1 found, v27.2 status)

Every row says TESTED (what I ran), READ IN CODE, or NOT RUN. No fix has been made. Failing-test evidence per fix is added in Phase B.

| ID | Severity | Problem | Where | Evidence | Proposed fix | Effort |
|---|---|---|---|---|---|---|
| S-01 | medium | Login timing reveals which usernames exist | app/api/endpoints.py:157-163 | TESTED: wrong password for an existing user took ~68 ms, for a non-existent user ~3 ms (best of 3, TestClient). Message text is identical (tested). | Hash a dummy password when the user does not exist or is inactive. | S |
| S-02 | medium | No Content-Security-Policy, HSTS, Permissions-Policy or COOP | app/main.py:84-91 | TESTED: GET / returns only X-Frame-Options; /api/* returns nosniff, X-Frame-Options, Referrer-Policy, Cache-Control only. | Add headers per 4.7 (strict CSP for citizen app, report-only for /staff). | M |
| S-03 | low | CORS allows any origin by default | app/core/config.py:157, app/main.py:64 | TESTED: preflight from https://evil.example gets `access-control-allow-origin: *`. Bearer tokens, no cookies, so not a direct leak. validate_runtime_config refuses only the exact string `*`. | Refuse empty list or a list containing `*` in prod. | S |
| S-04 | medium | Citizen-page esc() does not escape the single quote | app/static/app/js/chat.js:15 | READ IN CODE. Not yet shown exploitable: attribute contexts using `'` not audited. Token sits in localStorage (ss_tok), so any XSS is account takeover. | Fix once, centrally; audit all attribute contexts (XSS_SINKS.md). | S-M |
| S-05 | medium | Demo account repair at startup covers only the admin account | app/db/session.py:235-247 | READ IN CODE, NOT RUN. Seeded officer/citizen accounts keep an active account with a published password in a non-demo database. Login refuses the password when demo is not allowed (endpoints.py:159), so they are locked rather than open; they are not disabled or reported. | Startup repair + scripts/disable_demo_accounts.py (needs your decision 3). | M |
| S-06 | low | Demo passwords are printed in developer docs and scripts | DEPLOY.md:10, RUN_LOCAL.md:30-31, scripts/check_languages.py, check_voice.py, loadtest.py, ui_check_*.py; fallback literal at app/db/session.py:238 | TESTED (grep): none of the three passwords occurs under app/static (served over HTTP), in staff.html, index.html or any js file. They occur only in docs and scripts. These files are in the zip you ship. | Remove from docs/scripts shipped to judges, read from env vars in scripts; keep demo.py and tests. | S |
| S-07 | medium | No per-account login throttle or temporary lock | app/api/endpoints.py:156 | READ IN CODE: only the per-IP `limit("login")` applies. One attacker IP set can guess one account without a lock. | Per-username growing delay (not a permanent lock). | M |
| S-08 | medium | Production validation misses several unsafe settings | app/core/security.py:74-90 | READ IN CODE: `ENV` is compared to the exact string `prod`, so `ENV=production` silently runs as dev (OpenAPI docs stay on and every prod check is skipped). DATA_ENCRYPTION_KEY empty, empty or mixed ALLOWED_ORIGINS, SQLite database are not checked. | Validate ENV values; add the missing checks (4.3). SQLite is decision 2. | S |
| S-09 | low | JWT `exp` is not required | app/core/security.py:39 | TESTED: a token without `exp` signed with the real key is accepted (needs the key, so defence in depth). alg=none token returns 401 (tested). Algorithm pinned to HS256 (read in code). No token version, so no log-out-everywhere (Track 3 dependency). | Require exp, iat, sub. | S |
| S-10 | medium | Permission change for the duplicate endpoints not applied | CHANGES_V27_TRACK_E.md:15 | READ IN CODE. The duplicate router is off by default (AGENT_DUPLICATE_ENABLED), so every actor gets 404 today (tested). Not tested with the flag on yet. | Reproduce with flag on, department-scope the two routes (4.2). | M |
| S-11 | low | No server-level body size limit | app/main.py, gunicorn.conf.py | TESTED: a 5 MB JSON is fully parsed before the field limit gives 422; a 50 MB photo gets 413 from application code (read bounded, endpoints.py:498). Other multipart/JSON routes not tested; gunicorn/proxy limits not examined. | Body-size middleware, or document the proxy limit. | S |
| S-12 | info | Registration reveals taken usernames (409) | app/api/endpoints.py:150 | READ IN CODE (endpoints.py:150). Decision 7. | - | - |
| S-13 | info | Test isolation: test_audit_logs_recorded depends on test order | tests/test_api_flow.py:195 | TESTED: fails alone, passes with the whole file. | Make it create its own audit rows. | S |

## Checked, no finding (evidence)
- Other citizen's record: GET `/api/grievances/{ref}`, `/photos` return 404 for citizen B and for an officer of another department (tested, 1 case).
- `/nearby` and `/location` return 404 for the other-department officer and 403 for both citizens (tested).
- Officer with no department: 403 on all 9 staff GET routes tried, and on case routes (tested).
- `/api/grievances/history` is department-scoped; neither officer's result contained the test case reference (tested). `/api/agents/runtime/runs` returned an empty list for both, but agents are off, so that says nothing about redaction yet.
- CSV export: only the owning department's officer received the reference (tested).
- Mass assignment on register: `role=ADMIN`, `department_id` ignored, account is CITIZEN with no department (tested). Citizen PATCH on `/api/admin/users/{id}` is 403 (tested).
- Wrong username and wrong password return the same message (tested).
- `alg=none` token is refused (tested). Path traversal on /static gives 404 (tested). Malformed JSON returns a validation error with no stack trace or path (tested).
- Docker runs as user `app` and starts gunicorn, not the dev server (read in Dockerfile).
- Photo size is bounded in code (413, tested).

## Known open items from the PRD
(Phase A snapshot. See "Final status in v27.2" below for what was fixed afterwards.)
- Grievance history: scoped (above). Agent runs: scoped for lists but redaction not tested with agents on. Officers without a department: fixed for the routes tried. Recurrence hint: not yet examined. Duplicate endpoints: open (S-10).

## Not examined in Phase A (will be in the Phase B matrix or stated as not tested)
Sensitive-complaint sweep of every endpoint; the other ~25 id routes (dispute, rate, status, urgency, flag-wrong-dept, SLA extension, resolution photo, assign, incident members, approvals, location/correct, correct-category, translate); admin user changes (self-demote is covered by an existing test only); OTP attempt/expiry/single-use and dev-mode code return; token disabled-user path; logs and Langfuse/Sarvam payloads; uploads by magic bytes, pixel limits, voice; CSV formula injection; encryption key rotation; audit-log immutability; secrets scan; pip-audit; vendored library versions; service worker caching; browser tests (no browser run yet).


## Final status in v27.2

"Proof on v27.1" for each row is the Phase A probe output quoted in the Evidence column above (timing, headers, token, CORS). The new tests were written against v27.2; I did **not** re-run them against v27.1 to capture failing output (most import code that only exists in v27.2, so they would fail on import, which proves nothing).

| ID | Status | What changed / why not | Test |
|---|---|---|---|
| S-01 | fixed | dummy hash when user missing or inactive | test_core_hardening (hash call; message equality). Timing itself not measured in a test (flaky); Phase A measured 68 ms vs 3 ms on v27.1, not re-measured on v27.2 |
| S-02 | fixed | CSP (citizen + /staff, enforced), Permissions-Policy, COOP, X-Permitted-Cross-Domain-Policies, HSTS prod+HTTPS only | test_core_hardening; browser run: 0 CSP violations on both pages |
| S-03 | fixed | prod refuses empty or `*`-containing origins. Dev default is still `*` | test_prod_refuses_each_unsafe_setting |
| S-04 | fixed (central) | `esc()` escapes `' `` ` ``; 4 more data-derived values wrapped | test_xss_sinks; browser run: 5 payloads, none executed. Only ~half the citizen-page interpolations were reviewed by hand, see XSS_SINKS.md |
| S-05 | fixed | startup repair + `scripts/disable_demo_accounts.py` (decision 3: disable). Startup skips databases over 2000 users | test_demo_repair |
| S-06 | fixed | passwords removed from DEPLOY.md, RUN_LOCAL.md, scripts (read from env); literals only in app/core/demo.py and tests | grep (re-run at the end) |
| S-07 | fixed | per-username delay 2^n s, capped at 300 s, temporary, cleared on success | test_username_delay_* |
| S-08 | fixed | ENV must be dev/prod; prod refuses 9 unsafe settings | test_core_hardening |
| S-09 | fixed | `exp`, `iat`, `sub` required. Token version / log-out-everywhere arrived with Track 3 (v27.4) and is tested in test_session_routes | test_token_without_exp_and_alg_none_refused |
| S-10 | not a finding | routes were already department-scoped; CHANGES_V27_TRACK_E.md note is stale | test_incident_and_duplicate_scope (flags on) |
| S-11 | fixed | bodies over MAX_BODY_BYTES are refused, also when sent in chunks (app/core/body_limit.py) | tests/test_loose_ends.py |
| S-12 | accepted risk | "Username already taken" stays (decision 7); login/OTP messages do not reveal accounts | - |
| S-13 | fixed | test_audit_logs_recorded creates its own audit rows | test_audit_logs_recorded |
| S-14 | fixed | console email backend wrote the OTP code and full address to the log; in prod it now logs neither | test_console_email_backend_never_logs_codes_in_prod |

## Other results
- Role matrix: 7 actors x every API route, flags off and on for gated routes: 696 pass, 70 skipped (3 copilot/insight routes x 7 actors x 2 flag modes = 42, plus 4 credential endpoints x 7 actors = 28; the copilot/insight routes are tested separately and answer 404 to everyone).
- ID changing: 19 case-reference routes as citizen B and officer Y: all 404 (or 403 for a role mismatch), with no change to the case.
- Sensitive complaint: no username, name or exact coordinate in any GET response for officers, other citizens or anonymous. Admin sees the complaint text (design question for you).
- Uploads: HTML/SVG/polyglot/zip/empty refused by content, 20000x20000 pixel PNG refused, 12 MB refused, EXIF stripped, photos served only through `/api/photos/{id}` with nosniff and `private` cache.
- Secrets scan: 41 hits, all reviewed false positives (test fixtures, CI sample DB password), recorded in `.secrets.baseline`. pip-audit: no known vulnerabilities (requirements are mostly `>=`, so this audited the versions that resolve today).
- Vendored libraries identified: Leaflet 1.9.4, Bootstrap 5.3.3 (CSS), Bootstrap Icons 1.11.3. Not checked against an advisory database.
- Checked in code, no finding: OTP (hashed codes, constant-time compare, attempt limit, expiry, single use, 65 existing tests); Docker runs as user `app` with gunicorn; `data/` holds only CSV masters, templates and mock history, no database.

## Not tested / not done
Logs beyond a grep; what Langfuse, Sarvam and the AI provider receive for sensitive cases; encryption key rotation and key-loss behaviour; audit-log immutability through the API; service-worker caching of /api; per-endpoint 429/Retry-After on every expensive endpoint; voice upload limits; full XSS sink table; the `Content-Disposition` header on photos (not sent; images are served as image/* with nosniff); browser XSS test of the citizen chat bubbles and quick form (only list and detail screens were opened); multi-worker limit effect was reasoned, not measured.


## After merging into v27.5 (v27.6)
- Merged with Tracks 2, 3 and 4. Python files merged without conflicts; conflicts only in index.html, sw.js and two version assertions (resolved to v27.5, then bumped to 27.6 / `shell-v6` because the citizen JS changed).
- 4 new routes from Track 3 (`PATCH /auth/me`, `POST /auth/change-password`, `/auth/logout`, `/auth/logout-all`) were caught by the fail-closed test, classified, and covered by test_session_routes.
- The staff page extraction was redone on the v27.5 `staff.html` (it gained a server logout call).
- Not done from the original brief: a short list of very common passwords is **not** rejected at registration or change-password (only the published demo passwords, the username, and the current password are).
