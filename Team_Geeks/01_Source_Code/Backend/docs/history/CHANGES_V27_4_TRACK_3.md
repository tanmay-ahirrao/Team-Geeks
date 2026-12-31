# v27.4: Track 3 (account and settings)

Base: v27.1 (Track 1). Settings screen now has Profile, Theme and Security; the server can end sessions.

## What a citizen gets (Settings tab)
- **Profile:** username (read-only), full name (editable, citizens only), email add / change with the existing code check (moved here from the top card).
- **Theme:** Auto (device) / Light / Dark, kept in this browser. Applied from `<head>` (`js/theme.js`) so there is no flash.
- **Security:** change password (current + new + repeat, show passwords, 8+ characters), **Log out on this device**, **Log out on all devices** (asks first, inside the page; no browser dialogs).
- When the server ends a session (logged out elsewhere, password changed, account disabled) the page signs out with a message; it also checks quietly when the tab comes back into view.
- All new text exists in English, Hindi and Marathi. Messages say what happened and nothing is shown only by colour.

## Backend (new `app/api/account.py`)
| Route | Does |
|---|---|
| `POST /api/auth/change-password` | needs current password; ends every other session; returns a new token for this device. Wrong current password is **400** (not 401); 5 tries/min per account (429); refuses unchanged, publicly known demo passwords (outside demo mode) and password = username |
| `POST /api/auth/logout` | ends only this session (token id stored in `revoked_sessions`) |
| `POST /api/auth/logout-all` | ends all sessions of the account, this one included |
| `PATCH /api/auth/me` | citizen edits own `full_name` only (staff: 403, names are kept by an admin) |

How revocation works: tokens now carry `jti` (own id) and `tv` (account's `users.token_version`). `get_current_user` rejects a token whose `tv` differs from the account's, or whose `jti` is in `revoked_sessions`. `token_version` is raised by log out everywhere, change password, **admin password reset** and **admin deactivation** (so re-activating never revives old sessions). Rows in `revoked_sessions` are deleted once past their expiry.
Audit log: `change_password`, `logout_all` (no passwords in the text). Staff page: its "Sign out" now also calls `/auth/logout`.

## Upgrading
- `users.token_version` is added automatically on start-up (SQLite and PostgreSQL); `revoked_sessions` is created by `create_all`.
- Sessions issued before v27.4 carry no `jti`/`tv`: they keep working until their normal expiry or the account's first revocation. "Log out on this device" cannot end such a token (the server says `legacy_token`); it ends by itself within 8 hours. New logins are unaffected.
- **Release step (unchanged from v27.1):** files carry `?v=27.4`, `sw.js` has `V = '27.4'`, cache name `shell-v4`.

## Other changes you may notice
- `tokens.css`: new tokens `--logo-lt --accent --chip-bg --chip-ink --err`. Five rules in `components.css` that followed only the phone's dark setting now use them, so a manual Light/Dark choice also recolours the header, chips, counters and tabs. Light and device-dark values are unchanged.
- High-contrast mode gets matching values for the new tokens.
- New small toast (`#toast`). Files: `js/theme.js` (in `<head>`), `js/settings.js`; `core.js`, `account.js`, `api.js` have one-line hooks (`api()` signs out on a 401, except for login/register or when a call passes `keep401`).
- Old "Account: Log in / Log out" row is hidden when signed in (the Security card has the buttons); it still shows signed out.

## Checked
- **Whole test suite, one normal process: 1,254 passed, 0 failed** (v27.1's 1,223 plus 31 new).
- `tests/test_track3_account.py` (22): old sessions die after change password, log out everywhere, admin reset, deactivate + reactivate; log out here ends only that device; other accounts untouched; legacy tokens; throttle; staff change their own password; name rules; audit has no password.
- `tests/test_track3_page.py` (9): ids exist, theme script first, no HTML injection or dialogs, only the session token is stored, strings complete in 3 languages, theme script behaviour, no OS-only dark rules left.
- `scripts/track3_settings_e2e.js` (jsdom against a running server): 29 checks pass (all flows above incl. validation messages, focus, language switch, revoked-elsewhere, stale token at start-up, no script errors).
- Updated for v27.4: `test_citizen_structure.py` (theme.js first, settings.js order, `shell-v4`), `test_track_e.py` (`shell-v4`).

## Not done / open
- **Forgot password:** not added (PRD: only if email reset works). The email-code service exists, so it is possible as a later step; say if you want it.
- **No change-password screen on `staff.html`** yet; the API already works for officers and admins.
- Hindi and Marathi wording is mine and needs a native speaker's review (with the v27 open items).
- Not run: real phones, a screen reader, Playwright screenshots (no browser here), the Postgres job. The colour change is by value, not by screenshot; compare the Settings and Welcome screens in light and dark on your phone.
- Still open from v27: duplicate-endpoint department permission change.
