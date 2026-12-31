# Security (Track 13) - one page for the team

## What is protected (v27.2)
- Every API route has a declared auth class in `tests/security/route_matrix.py`. A test fails if a route is added without one, or if its real dependencies differ from the declaration.
- Another citizen's or another department's reference number returns 404 (role mismatch returns 403). Officers without a department get 403 on all staff data. Mass-assigned fields are ignored.
- Sensitive complaints: no name, username or exact coordinates reach officers, other citizens or anonymous users; they are skipped by clustering and similar-case search. Admin can read the text.
- Sign-in: same message for wrong user and wrong password, hashing work for unknown users, temporary per-username delay (max 5 min), per-IP limits, JWT needs `exp`/`iat`/`sub`, algorithm pinned to HS256, a disabled user's token stops working on the next request.
- Production start-up refuses unsafe settings (below). Demo passwords work only in local demo mode from localhost; other accounts that still use them are disabled at start-up.
- Headers: CSP (citizen page and /staff, no inline scripts), Permissions-Policy, COOP, nosniff, frame deny, HSTS (prod over HTTPS), `Cache-Control: no-store` on /api, no `Server` banner under gunicorn.
- Uploads are checked by content, size and pixel count, re-encoded without EXIF, and served only through an authorised endpoint.

## Run the checks
```
python -m pytest tests/security -q                      # 793 tests, ~25 s
python scripts/security_check.py https://your-domain --expect-prod    # against a live server (3 sign-in attempts; --skip-login-checks to avoid)
node scripts/security_browser.mjs http://127.0.0.1:8000  # needs DEMO_MODE=true locally, puppeteer-core + @sparticuz/chromium,
                                                         # DEMO_ADMIN_PASSWORD / DEMO_OFFICER_PASSWORD from app/core/demo.py
python -m scripts.disable_demo_accounts                 # disable accounts that still use a published demo password
```
CI (`.github/workflows/ci.yml`, job `security`) runs the security tests, the secrets scan and `pip-audit`.

## Production checklist
See DEPLOY.md, section "Production checklist".

## Known residual risks
1. Token in `localStorage` (`ss_tok`): any XSS is an account takeover. Mitigated by CSP and escaping, not removed.
2. `style-src 'unsafe-inline'` (many `style="..."` attributes). Track-wide to-do.
3. Without Redis each gunicorn worker counts separately, so the effective limit is about (limit x workers). With `REDIS_URL` set the counters are shared (not tested against a real Redis server here, only the fallback when it is down).
4. Body limit is by `Content-Length` only; set a limit on the reverse proxy too.
5. Session revocation now exists (Track 3, v27.4: `token_version`, `jti`, logout, logout-all, change password). Tested here: logout ends only that session, logout-all ends all sessions of that user only, change-password ends old tokens and is limited to 5 tries a minute per account. Stolen tokens still work until expiry, logout or password change.
6. Usernames can be discovered through registration (accepted, decision 7).
7. Admin can read sensitive complaint text (design question).
8. Dev default CORS is `*` and dev may use the demo console; both are refused or off in prod.
9. Retention and deletion rules are not defined (PRD section 8). Tables with personal data: `users`, `grievances` (text, location, geohash), `grievance_photos`, `status_history`, `audit_logs`, `email_otp`, incident members, feedback/ratings, correction records. Please verify this list against the models before the Privacy page uses it.
10. Dependencies: `requirements.txt` mostly uses `>=`; pin before release.

## Depends on other tracks
Ranked queue (Track 9), public map privacy rules (Track 11), error pages (Track 8).
