# v27.7 - Track 5: complaint filing (on top of v27.6 = v27.5 + Track 13 security)

## 1. What a citizen sees now
- **Review screen** before anything is sent: description (with a counter against the server limit of 3000), place and how it was captured, photos with Remove buttons, consent, "Back and edit" and "Send complaint". Nothing is sent before this screen.
- **Success screen** (not a chat bubble): reference number large and monospace with Copy, the six stage names ("what happens next", no time promises), "Track this complaint", "File another complaint", "Home". When the phone could not reach the server it shows "Saved on this phone" with a pending list (Send now / Delete).
- **Errors in plain words** in 3 languages, text/photos/place/consent kept: offline, timeout, too many tries (countdown from Retry-After), photo too large, form problem, server problem. No raw server text.
- **Draft banner** "We kept what you wrote" + "Start again" + a line that photos must be added again. Quick form text now survives a page reload.
- **Dialogs:** centred on desktop (640px), sheets on phones that follow the keyboard; focus trap, Esc, browser Back, background inert. Line icons instead of emoji for camera, location, microphone, stop, speaker; voice shows asking / recording with timer and stop / processing / done / denied (with what to do).

## 2. Files
Added: `js/i18n-filing.js`, `js/filing.js`, `css/filing.css`, `tests/test_track5_static.py`, `scripts/track5_flows.mjs`, `scripts/track5_baseline.mjs`, `docs/track5/` (DECISIONS, baseline, flow results, 29 screenshots).
Edited (every change):
- `index.html`: two new dialogs `#fr`, `#fs`; emoji removed from `#cam #gps #mic`; `aria-labelledby` on `#chat`/`#qf`; one `<script>` line each for i18n-filing.js (after i18n.js) and filing.js (after quickform.js); one `<link>` for filing.css (after welcome.css); `?v=` 27.6 -> 27.7.
- `sw.js`: the three new files added to the lists (same positions); V 27.7; cache `shikayat-sarathi-shell-v7`.
- `js/chat.js`: confirm button now opens `FILE.review` instead of sending (old direct-send block removed); `queue()` keeps the key (no reset) and uses `FILE.keyFor`; `flushPending()` keeps a rejected (4xx) item in the queue instead of dropping it, releases the key on success, tells the person via `FILE.sent`; speaker and mic icons/states via FILE.
- `js/quickform.js`: Send now opens `FILE.review` (old direct-send block removed); check-mark glyph removed.
- `js/chat-media.js`: photo alt text; the file input also enforces the 3-photo limit; voice done/fail states.
- `js/similar.js`: emoji removed from button texts (notice logic untouched).
- `css/tokens.css`, `css/accessibility.css`: one new token `--scrim` (light, dark, high-contrast).
- `app/static/staff.html`: version query only (27.7). Nothing under `app/` Python changed.
- Existing tests/scripts adapted to the new review step: `tests/test_citizen_structure.py`, `tests/test_track_e.py` (cache name v7), `tests/security/test_xss_sinks.py` (quickform allow-list 6 -> 4), `tests/security/` route list unchanged; `scripts/track1_smoke.mjs` and `scripts/track2_check.mjs` (one extra click on the review Send).

## 3. The idempotency finding (measured on v27.6 before changing anything; `docs/track5/BASELINE_v27_6.json`)
- **Double taps were already safe:** 5 rapid taps = 1 request = 1 complaint (the button is disabled at once).
- **The real duplicate:** after a *lost response* (server filed it, the phone never saw the answer) the app said "saved on this phone", queued the item, then **reset the key**; the next tap on Send used a new key and the database held **2 complaints**. Cause: `queue()` called `IDK(true)` right after queuing. The brief's guess (a new key at every send) was wrong: the old key was kept per user and reset only on success or queue.
- Other findings: a 422 showed the raw server text; a 5xx said "Can't reach the server"; 429 had no countdown; the queue dropped any item the server rejected with a 4xx.
- **Fix:** content-bound key kept until success (`FILE.keyFor`/`release`), one request at a time, queue keeps the key and rejected items. After the fix (browser, real server): 5 taps = 1 request = 1 complaint; lost response then typing the same text again = still 1 complaint; flush afterwards = 1.

## 4. Checks (counts)
- `scripts/track5_flows.mjs`: **88 passed, 0 failed** (headless Chromium, real server, fault injection on fetch). Covers: QF and chat end to end; Copy; Track opens the right case; 5 rapid taps; lost response; 422/429/413/500 then retry; offline save and reconnect; delete pending; 401 mid-send; photo add/remove/limit; similar notice (join, new, back); draft banner/reload/start again; centred dialog, inert background, 24-Tab focus trap, Esc, browser Back; 360x360 with keyboard; voice (permission denied, recording, transcript) with mocked recorder; no emoji; hi/mr/en light and dark; XSS payloads in review and success.
- Python: `tests/test_*.py` 935 tests: 934 pass, 1 known flaky (`test_not_the_same_issue_hides_it_for_that_citizen`, passes alone); `tests/agents` + `tests/security` 1142 pass, 91 skipped; `test_track5_static.py` 11 pass.
- Other tracks' checks on this build: track2_check ALL PASSED; track4_check 389 checks 0 failed; track1_smoke all true; track1_offline 32/32 cached (`shell-v7`); track3_settings_e2e 0 failed of 29; security_browser (Track 13) 0 CSP violations, 0 XSS; security_check 35/35.
- Screenshots of the old screens: only the chat and quick-form screens (icons, close buttons), the settings screens (random username shown) and one login screen (72 pixels) differ from v27.6; the login difference was not investigated.

## 5. Not tested (and why)
Real microphone, camera, phones, slow networks, screen reader; HEIC photos; the on-screen keyboard (simulated by resizing the viewport to 360x360); resume after login once the 401 flow returns (the draft is kept, the resubmit after login was not run); browser Back after a *success* (two dialogs close at once, history entries may be left over); large-text and high-contrast on the new dialogs (colours come from tokens, not checked by eye); the 3-photo limit on the QF (it has one photo by design).

## 6. Not built / gaps (said first)
- No upload progress bar for photos (chat photos upload after the complaint is saved; QF photo goes with it).
- The review does not show the optional extra fields of the quick form (phone, e-mail, pincode) and offers no category/department edit in the QF; the chat confirm card still has its own category/text edit before the review.
- Removing a photo in the review does not re-run the weak-location check (`locGate` warns only once by design; location.js untouched).
- The consent box on the review is pre-filled from the tick the person already made on the form (never ticked by the app); unticking disables Send.
- Photos cannot be kept offline (said on the screen).
- Backend needed: none required. Nice to have: the submit endpoint could return machine-readable error codes (today the client maps by HTTP status, and uses `phTip` for photo texts). Track 6 needed: none.

## 7. Native review needed
All Hindi and Marathi strings in `js/i18n-filing.js` (68 keys each) were written by the developer, not by a native speaker: review before release.

## 8. If another change set is merged later
`index.html`/`sw.js` lists: keep `i18n-filing.js` right after `i18n.js`, `filing.js` right after `quickform.js`, `filing.css` between `welcome.css` and `accessibility.css`; do one `?v=` and cache bump.
