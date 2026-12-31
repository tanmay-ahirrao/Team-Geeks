# Welcome, login and registration (v27.3, Track 2)

Screens: `docs/track2/screens/` (phone 390px, tablet 768px, computer 1280px; light and dark; English, Hindi, Marathi; plus register errors,
expired session, code step, offline, server down, 320px with large text). Check script: `scripts/track2_check.mjs` (48 checks).

## What a visitor sees
| Situation | Result |
|---|---|
| Signed out, opening the app | Welcome screen. Home, header and bottom navigation are hidden (`body.wel`). |
| Signed in, opening the app | Home straight away (no flash of the welcome screen). |
| Token rejected by the server (expired, revoked) | Welcome screen with a notice. |
| Session ends while chatting or sending a form | Welcome screen; work kept; after login the chat or form opens again. |
| Server unreachable, signed out | Welcome screen with "Can't reach the server" and a Try again button. **The old unauthenticated demo path is no longer reachable from the page.** |
| Offline | Notice on the screen; login says so instead of failing silently. Signed-in people keep using the app offline as before. |
| Staff account typed into the citizen page | Handed to `/staff` (the staff token key is set; no citizen session is created). |

## Screen contents (PRD list)
Blue header with logo and tagline, language switch (3 options), Log in / Create account switch, show-password button, code step,
112 call button, staff link. Names, labels and hints are visible; errors sit under the form, are announced, and the first wrong field is focused.
Layout: phone = blue header + overlapping white sheet; tablet = same in a 560px column; computer (900px+) = two columns (blue left, form right).

## Session ending without losing work
`sessionEnded()` (welcome.js) is the only place a 401 ends a session. Order: save the chat (under the owner's id) and the quick form, then clear the token,
close the sheets, show the welcome screen. A refused chat message goes back into the message box. After a reload the notice is rebuilt from `ss_exp`
(no password or token is stored). After login: same person -> the chat or form opens where it was; **different person -> the first person's chat,
form and photos are wiped from memory first** (`wipeApp()`). Not kept: the quick-form photo (too large) and the consent tick (asked again when sending).
The notice only says "saved on this phone" when something was actually saved.

## Files
`index.html` (welcome markup; old `#auth` dialog removed; Google Fonts link removed), `css/welcome.css` (new), `js/welcome.js` (new),
`js/account.js` (log out + `wipeApp`), `js/i18n.js` (`WT`: 3 languages), edits in `core.js`, `chat.js`, `similar.js`, `chat-media.js`,
`quickform.js`, `complaints.js`, `session.js`, `main.js`; `sw.js` (version 27.3, cache `shell-v4`, welcome files and fonts); `css/tokens.css`
(`--err` token, font files); `fonts/` (Noto Sans Devanagari, 6 files, OFL licence).

## Decisions
* **Font:** Track 1 asked for one hosted font before this track. Noto Sans Devanagari is now served from `/static/app/fonts` (it was loaded from Google before, so Devanagari failed offline and each visit told Google). Geist was never loaded and is still in the font stack of older rules.
* **New token `--err`** (red, light and dark): the old red `#b42318` is below 3:1 on the dark card.
* **Code step** is for staff two-step sign-in only (the server never asks citizens for a code). Register has no code step because the backend has none.
* **Server wording is never shown raw**: 401, 409, 422, 429, 5xx and network failures map to words in the three languages.

## Found, not changed (for Track 1/4)
* `.btn`, `.sm` and several older rules use `font:600 15px inherit`, which browsers drop: buttons render 400 weight at the browser default size, not "15px semibold". Welcome overrides it on its screen only.
* Only 429 has no "wait N seconds" because `api()` does not expose `Retry-After`.
* The page's `claude:search` meta tag is still the old publish text.

## Not done / not verified
* Hindi and Marathi text is a first draft: needs a native-speaker review.
* Tagline is the existing hero text (final tagline and logo are on the PRD's "team must supply" list).
* Not run: real phones, screen reader, the Postgres CI job, `scripts/track1_*` other than the updated smoke script (not re-run).
* Real staff two-step login against a server with `STAFF_EMAIL_2FA` on: the code step was checked against mocked answers only.
* Change password, forgot password and "log out everywhere" are Track 3 (no backend yet).
