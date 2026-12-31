# Phase B plan (waiting for approval)

Order of work
1. Test harness: `tests/security/` matrix test generated from `route_matrix.py`, fail-closed route-classification test, fixtures for 7 actors. Run on v27.1 first; each failure becomes proof in FINDINGS.md.
2. Authorization: duplicate endpoints (S-10, needs flag-on tests), remaining id routes, mass assignment, officer scope on every list, sensitive-complaint sweep, agent runs redaction with agents on, recurrence hint.
3. Credentials: remove demo passwords from docs/scripts (S-06), demo repair for all demo accounts + `scripts/disable_demo_accounts.py` (S-05), `/admin/demo/*` unreachable when DEMO_MODE is false (test), spoofed Host and forwarded-header tests for `demo_allowed`.
4. Auth hardening: dummy hash (S-01), per-account delay (S-07), require `exp` (S-09), OTP checks, no code returned when ENV=prod.
5. Production settings validator (S-08, S-03), TRUSTED_PROXIES handling (today only `TRUSTED_PROXY_COUNT`), HSTS.
6. Headers (S-02): CSP (img-src needs `https://tile.openstreetmap.org` and the configurable `satellite_url` from `/api/geo/map-config`), Permissions-Policy, COOP.
7. XSS: central `esc()` fix (S-04), full sink table, static sink test, CSV formula-injection fix + test, browser test if Chromium can be installed here (not yet tried).
8. Uploads (magic bytes, pixel limit, voice), body-size limit (S-11), logs/observability review, secrets scan, pip-audit, CI step.
9. Docs: DEPLOY.md checklist, SECURITY_TRACK13.md, CHANGES_V27_2_TRACK_13.md, `scripts/security_check.py`, UI regression scripts, zip v27.2.

Files expected to change: app/main.py, app/core/{security,config,ratelimit,demo}.py, app/db/session.py, app/api/endpoints.py (login, CSV), app/agents/duplicate/api.py, app/static/app/js/chat.js (+ ?v= bump in index.html, V and CACHE in sw.js), DEPLOY.md, RUN_LOCAL.md, scripts/*, .github/workflows/ci.yml.

Dependencies on other tracks: session revocation and change password (Track 3), ranked queue (Track 9), public map privacy (Track 11), error pages (Track 8).
