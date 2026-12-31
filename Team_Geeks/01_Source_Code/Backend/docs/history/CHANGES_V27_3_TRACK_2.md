# v27.3: Track 2 (welcome, login and registration)

Built on v27.1 (Track 1). Details, decisions and screenshots: `docs/TRACK2_WELCOME_LOGIN.md`, `docs/track2/screens/`.

## What changed
- New welcome screen for signed-out visitors: header with logo and tagline, language switch, Log in / Create account, show password,
  email-code step (staff two-step), 112 button, staff link. Phone, tablet and computer layouts; light and dark; 3 languages.
- Signed-in visitors go straight to home. A rejected token or a 401 mid-work shows the welcome screen with a notice.
- An ended session keeps the unfinished chat and quick form on the phone and reopens them after login; another person logging in never sees them.
- Server English error text is replaced by Marathi/Hindi/English messages. Staff accounts are handed to `/staff`.
- Noto Sans Devanagari is hosted under `/static/app/fonts` (Google Fonts link removed). Page title no longer says "Final v1".
- Log out now also clears the quick form and photos from memory.
- `sw.js`: 27.3, cache `shell-v4`, adds `welcome.css`, `welcome.js` and the fonts.

## Checked
- `scripts/track2_check.mjs`: 48 of 48 pass in headless Chromium (validation, register, reload, log out, wrong password, duplicate name in Hindi,
  language switch, expired token, 401 in chat and in the form, resume after reload, different person, code step with mocked answers, staff hand-off,
  offline, server down, 320px + large text, 44px targets, no JavaScript errors).
- `tests/test_citizen_welcome.py` (new), `test_citizen_structure.py`, `test_track_e.py` updated (`shell-v4`, `WT` strings in all languages).
- Full test suite: 1,233 passed (parallel run, 4 workers, 3m31s). New: 10 tests in `test_citizen_welcome.py`.

## Release step (unchanged)
When you change a css/js file, change `?v=` in `index.html` and `V` in `sw.js` together.

## Not done / not verified
Native-speaker review of Hindi and Marathi; real phones and screen reader; real two-step staff login (mocked only); `scripts/track1_*`
smoke script was updated to the welcome form but not re-run; the offline demo mode (server down, signed out) is replaced by the "can't reach the server" notice.
