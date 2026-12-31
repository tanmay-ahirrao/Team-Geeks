# v27.5: Tracks 2, 3 and 4 merged

Merged three separate builds of v27.1 into one: **v27.3 (Track 2, welcome / login / registration)**, **v27.4 (Track 3, account and settings, with the
backend for it)** and **v27.5 as uploaded (Track 4, home and navigation)**. The result is called v27.5; it replaces the Track-4-only v27.5. Track 13 (security) is still
in progress and is not in here. Per-track notes: `CHANGES_V27_3_TRACK_2.md`, `CHANGES_V27_4_TRACK_3.md`, `CHANGES_V27_5_TRACK_4.md`. File map and the shared rules: `docs/V27_5_FILE_MAP.md`.

## How it was merged
Three-way merge from v27.1 (Track 2, then Track 3, then Track 4). Backend files (`app/api/account.py`, `endpoints.py`, `security.py`, `models.py`, `session.py`, `main.py`) and `staff.html`
came only from Track 3. Files changed by more than one track were merged line by line; the lines that collided were resolved by hand:
`index.html` (CSS/script lists, header, toast, skip link), `sw.js` (one file list, `V` = 27.5, cache `shell-v5`), `tokens.css` (Track 2's hosted font + Track 3's tokens; both had added `--err`, Track 3's values kept),
`accessibility.css`, `screens.css`, `account.js`, `core.js`, `complaints.js`. A check afterwards confirmed that every line any track added is still in the result, apart from the lines listed here and the version strings.

## Where the tracks disagreed, and what was decided
- **Session end.** Track 2 (welcome screen that keeps the draft) and Track 3 (toast and sign-out) each handled a 401 their own way, and both would have run on one request. Now one path (see the file map):
  the server's 401 goes through Track 2's `sessionEnded()`, a deliberate log-out goes through Track 3's `signOut()` and then clears what Track 2 needs cleared. The welcome screen's notice replaces Track 3's toast for "your session ended".
- **Log out button.** Track 2 had its own in Settings; Track 3 hides that row when signed in and has "Log out on this device / everywhere". The new buttons are the ones used; they also end the session on the server.
- **Signed-out visitor.** Track 2's welcome screen replaces the signed-out Home that Track 4 had built and tested. Track 4's signed-out Home states are still in the code but no longer reachable.
- **Fonts.** Track 2 hosts the Devanagari font; the Google Fonts link is gone (Track 3 and 4 still had it).
- **Language switch.** Welcome (`pillW`), the Home hero (`pill`), Settings (`pill2`) and Track 4's top bar (`pill3`) are all kept in step by `pill()`.

## Bugs found while merging and fixed
1. **Welcome screen laid out under the app when signed in** (already in v27.3 on its own): the hiding rule was `#wl [hidden]`, not `#wl[hidden]`. On desktop a dark panel with the login form showed at the bottom of every screen. Fixed, with a test.
2. **Manual dark mode ignored by one welcome icon** (`.wl-note svg` followed only the phone's setting). Now a token (`--note-ico`), so Track 3's Auto / Light / Dark applies.
3. Not a v27.x bug, but a mistake of this merge that the checks caught: Track 4's desktop switch (`DK`) was dropped from `core.js` on the first pass; restored.

## Tests and scripts changed for the merge
- `shell-v4` → `shell-v5` (`test_citizen_structure.py`, `test_track_e.py`).
- `test_citizen_welcome.py`: the single-path rule now allows the deliberate log-out in `settings.js`; new test for the hidden welcome screen.
- `test_track3_page.py`: token line found by pattern (Track 2 added lines above it); `ss_user` allowed as the second stored key; `sessionLost` check.
- `scripts/track2_check.mjs`, `track1_smoke.mjs`: log out through Track 3's button. `scripts/track4_check.mjs`: signed-out visitors are checked for the welcome screen (the old signed-out Home checks removed, 569 → 389 checks).
  `scripts/track3_settings_e2e.js`: "session ended elsewhere" now expects the welcome notice, not a toast.

## Checked on the merged tree
- Whole test suite: **1,273 tests, all passed** (run in three parts with 4 workers).
- `track2_check.mjs`: 48 of 48. `track4_check.mjs`: 389 of 389. `track3_settings_e2e.js` (jsdom): 29 of 29. `track1_smoke.mjs`: all true, no script errors. `track1_offline.mjs`: 29 of 29 css/js files cached, opens offline.
- Screenshots of welcome, Home, My complaints and Settings at 390 and 1280 px in light and manual dark looked right (looked at by eye; not a pixel comparison, since every screen changed on purpose).

## Not checked / open
- Real phones, Safari, Firefox, a screen reader; Hindi and Marathi wording of all new strings (Tracks 2, 3, 4) needs a native speaker.
- Track 2's check timed out once in four runs (a login wait in "session ends while sending the form"); it passed on every other run, and the same step passed in a separate manual run. Cause not found.
- Pre-existing, unchanged: on an account with no complaints the page asks the server for questions about the placeholder reference "—" and gets a 404 (also in v27.1).
- Still open from earlier: duplicate-endpoint department permission change; "forgot password" (Track 3 left it out); no change-password on `staff.html`.
- **Release step:** `?v=27.5`, `V = '27.5'`, cache `shell-v5`. Users of v27.3 to v27.5 will fetch the new files on their next visit.
