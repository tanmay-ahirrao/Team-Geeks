# Citizen app file map (v27.5)

`app/static/app/index.html` is the shell. Everything below loads in exactly this order (a test checks `index.html` and `sw.js` agree).
Release rule: change `?v=` in `index.html` and `V` and `CACHE` in `sw.js` together whenever any file here changes.

## css/ (cascade order)
| File | Owns | From |
|---|---|---|
| `tokens.css` | colour tokens (light, dark, manual theme), the hosted Noto Sans Devanagari `@font-face` | Tracks 1, 2, 3 |
| `base.css` | reset, body column, views | Track 1 |
| `components.css` | header, buttons, cards, bottom navigation, dialogs, form fields | Track 1 (+3, 4) |
| `screens.css` | timeline, chat, quick form, location, settings (profile, theme, security), Home cards | Tracks 1, 3, 4 |
| `layout.css` | 600px and 900px+ layouts: top bar, two columns, wide My complaints | Track 4 |
| `welcome.css` | welcome, login, registration, email-code step | Track 2 |
| `accessibility.css` | LAST: focus, 44px targets, reduced motion, large text, high contrast, skip link | Tracks 1, 3, 4 |

## js/ (execution order)
| File | Owns | From |
|---|---|---|
| `theme.js` | Auto / Light / Dark, set from `<head>` before any CSS (`THEME.get/set`, key `ss_theme`, `data-theme` on `<html>`) | Track 3 |
| `i18n.js` | all Marathi / Hindi / English strings (also `WT` welcome strings, 11 Home strings) | Tracks 1, 2, 4 |
| `email.js`, `core.js`, `chat.js`, `similar.js`, `chat-media.js`, `quickform.js` | app core, language, tabs, chat, quick form | Track 1 (+2, 3, 4 hooks) |
| `session.js`, `questions.js`, `api.js`, `notifications.js`, `install.js`, `reports.js`, `complaints.js` | state, status mapping (the only one), API helper, bell, public figures, My complaints | Track 1 (+2, 4) |
| `home.js` | "Recent complaints" card on Home, skip link | Track 4 |
| `account.js` | `wipeApp()` and the Settings log-out row | Tracks 1, 2, 3 |
| `settings.js` | Profile, theme buttons, change password, log out here / everywhere, `endSession()`, `sessionLost()`, toast | Track 3 |
| `accessibility.js` | large text and high contrast toggles, area notices | Track 1 |
| `location.js` | location screen | Track 1 |
| `welcome.js` | welcome / login / registration / email code, `sessionEnded()`, `showWelcome()` | Track 2 |
| `main.js` | start-up, runs last | Track 1 (+2) |

## One path for "the person is gone" (the part where three tracks met)
- **The server ends the session** (401 anywhere): `api()` calls `sessionLost()` one tick later; that calls `sessionEnded()` (welcome.js): it keeps the chat and
  quick-form draft, closes the sheets, clears Settings' memory (`settingsReset()`), and the welcome screen explains what happened.
  Callers that keep a refused message themselves (chat, quick form) call `sessionEnded({text})` first; whichever runs first wins, the other sees `tk===''` and returns.
- **The person logs out on purpose** (Settings > Security, or the old row signed-out): `signOut()` (settings.js) tells the server, then `endSession()`: clears the token,
  `ss_user`, the welcome notes, `wipeApp()` (chat, quick form, photos), `settingsReset()`, then shows the welcome screen.
- Do not add a third place that sets `tk=''`. `tests/test_citizen_welcome.py` checks this.

## Dark mode
Only `tokens.css` may follow the phone's dark setting (`@media (prefers-color-scheme:dark)`); every other rule uses tokens. A colour that is not a token will ignore the
manual Light / Dark choice. `tests/test_track3_page.py` checks this.


## Added by Track 13 (v27.6)
- `app/static/staff_app.js`: the staff page script, moved out of `staff.html` so it can run under a Content-Security-Policy. Event handlers are `data-click` / `data-change` / `data-enter` attributes dispatched at the end of this file.
- `app/services/demo_repair.py`, `app/services/csv_safe.py`, `app/core/workers.py`, `tests/security/`, `docs/security/`, `scripts/security_check.py`, `scripts/security_browser.mjs`, `scripts/disable_demo_accounts.py`.


## Added by Track 5 (v27.7)
- `js/i18n-filing.js` (strings, en/hi/mr; also overrides the old emoji strings of i18n.js), `js/filing.js` (send pipeline, review, success, dialog behaviour, icons, voice states, draft banner, pending list), `css/filing.css`, markup `#fr` (review) and `#fs` (success) in index.html, `--scrim` token. Tests: `tests/test_track5_static.py`; scripts `scripts/track5_flows.mjs`, `track5_baseline.mjs`; docs `docs/track5/`.
