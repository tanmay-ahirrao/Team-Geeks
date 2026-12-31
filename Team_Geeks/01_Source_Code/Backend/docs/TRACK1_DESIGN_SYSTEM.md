# Citizen app: design system record and file map (v27.1, Track 1)

> v27.5: the file map in section 1 is out of date after Tracks 2, 3 and 4. See `docs/V27_5_FILE_MAP.md`.

This records what v27 **actually showed** before Track 1 changed anything, and where each part lives now.
Screens of v27 (31 captures: 3 languages, light and dark, phone / tablet / computer): `docs/track1/screens-v27/`.

## 1. File map

```
app/static/app/
  index.html            shell: head, page markup, dialogs. No inline CSS or JavaScript.
  sw.js                 offline cache list (CSS and JS arrays) and cache name
  manifest.webmanifest
  css/   (cascade order)
    tokens.css          colour tokens, light and dark
    base.css            reset, body column, views, content padding
    components.css      header + animated logo, language switch, buttons, cards, stat tiles, reveal, skeleton,
                        bottom navigation, bottom-sheet dialogs, form fields
    screens.css         welcome, complaint timeline, complaint list and photos, chat, quick form, location, settings, area notices
    accessibility.css   LAST: focus ring, screen-reader text, 44px targets, reduced motion, large text, high contrast
  js/    (execution order; plain scripts sharing one global scope, no modules, no build step)
    i18n.js             ALL Marathi / Hindi / English strings (T CT SJ QF AT QZT XT XN LT). Data only.
    email.js  core.js  chat.js  similar.js  chat-media.js  quickform.js  session.js  questions.js  api.js
    notifications.js  install.js  reports.js  complaints.js  account.js  accessibility.js  location.js
    main.js             start-up; runs last
```

* Screens are still `<section>` blocks in `index.html`; their code is split by feature, not by one-file-per-tab, because the
  tabs share state (`C`, `tk`, `lang`) and the chat, quick form and location screens are dialogs, not tabs.
* **Adding or removing a file:** edit `index.html`, the `CSS` / `JS` arrays in `sw.js`, and change `CACHE` in `sw.js`.
  `tests/test_citizen_structure.py` fails if the three disagree.
* **Releasing a change to any css/js file:** change `?v=` in every `index.html` link and `V` in `sw.js` together
  (the browser may otherwise keep an old copy of a file next to a new `index.html`).
* **A new string:** add it to all three languages in `i18n.js`; a test fails if one language is missing a key.
* `staff.html` and `staff_plugins/` are untouched (Tracks 9 and 10).

## 2. Colour tokens as shipped

| Token | Light | Dark | High contrast (settings toggle) | Use |
|---|---|---|---|---|
| `--blue` | `#123B67` | `#0c2a4a` | same as light | header, hero |
| `--bg` | `#F6FAFC` | `#0e1822` | `#fff` | page |
| `--card` | `#fff` | `#16232f` | `#fff` | cards |
| `--ink` | `#14263a` | `#e8f0f6` | `#000` | text |
| `--mute` | `#5b6b7c` | `#9db0c0` | `#1f2933` | secondary text |
| `--line` | `#d5e0e8` | `#2a3b4a` | `#000` | borders |
| `--btn` | `#0F7F5A` | same | `#0B5D42` | main action |
| `--ice` | `#EAF4F8` | `#162a38` | `#fff` | soft blue panel |
| `--mint` | `#E9F6EF` | `#12392d` | `#fff` | success panel |
| `--gtxt` | `#0A5C40` | `#4fd1a0` | `#064a33` | green text |
| `--dot` | `#15966A` | same | same | active marker (never for text) |
| `--sh` | `0 6px 20px rgba(18,59,103,.10)` | same | none on cards | card shadow |

These match the PRD table. Not tokens (hard-coded where used): error red `#b42318` / `#c0392b`, badge red `#e5484d`,
focus ring `#f2b705`, chip green `#e0f4ec` / `#0a5c40` (dark `#12392d` / `#7fe0b8`), dark-mode green `#4fd1a0` on the stat numbers and active tab.
Dark mode follows the phone setting (`prefers-color-scheme`); `data-theme="light|dark"` on `<html>` is supported by the CSS, but no screen sets it yet (Track 3).

## 3. Components as shipped

| Component | Class / id | As built | PRD says |
|---|---|---|---|
| Button | `.btn` `.b1` `.b2` | radius 12px, min height 46px, 15px semibold; `.b1` green, `.b2` outline on blue | same |
| Small button | `.sm` | radius 10px, 44px high | not in PRD |
| Card | `.card` | radius 16px, 1px line, padding 16px, `--sh` | same |
| Input | `.cf input`, `#qf label` | radius 10px; labels are `<span>` inside `<label>` | same |
| Bottom navigation | `nav` | fixed, 4 items, moving top bar, 80px + safe area | same |
| Dialog | `#chat #auth #np #qf #lp` | bottom sheet, max 480px, slides up | PRD asks for a "dialog" |
| Language switch | `.pill` | 3 options with sliding marker | same |
| Timeline | `.tl .st` | 6 stages, one pulsing marker | not in PRD |
| Skeleton | `.sk` | loading placeholder | PRD: "loader" |

## 4. What the PRD asks for that v27 does not have (left for the tracks that need it)

* **Top navigation, table, badge (only `.chip`), toast, empty state, error state:** nothing uses them yet. They are not added
  as unused CSS; add them in the first track that needs one, in `components.css`.
* **Footer:** none exists. Adding one changes every screen, so it belongs to Track 8 (information pages).
* **Breakpoints:** there is **no** width media query. The whole app is one 480px column, centred (`body`, `nav`, `#top`, dialogs all `max-width:480px`).
  Tablet and computer show the same column with empty sides. Track 4 changes this; the 480px values are in `base.css` and `components.css`.
* **Font:** the page asks for `Geist` first, but Geist is never loaded, so phones show the system font and Devanagari uses Noto Sans Devanagari
  (loaded from Google Fonts). Without internet the Devanagari font also falls back. Decide on one font and host it under `/static` before Track 2.
* **Emoji as icons:** the chat buttons (📷 📍 🎤), listen/translate buttons and ✨ use emoji. The PRD style rules forbid this; replace in Track 5.
* **Inline `style="…"`** attributes are common in `index.html` and in generated markup. They were left as they are.
* The `<title>` still reads "Shikayat Sarathi – Final v1", and the page has a `claude:search` meta tag left from an earlier publish. Both were left.

## 5. Checks used to show "looks and works as before"

Run against a server (`python -m uvicorn app.main:app`), with `puppeteer-core` and a Chromium (`CHROME_PATH`, default `/tmp/chromium`):

| Script | What it proves | Result v27 → v27.1 |
|---|---|---|
| `scripts/track1_snapshots.mjs URL OUT` | 31 screens recorded as PNG | all 31 pixel-identical |
| `scripts/track1_style_dump.mjs URL out.json` + `scripts/track1_style_diff.py a b` | computed style of every element in 56 states (4 tabs and 4 dialogs, light / dark / high contrast + large text, 3 languages, phone / tablet / computer) | 0 differences (a deliberate 1px change shows 336) |
| `scripts/track1_smoke.mjs URL` | register, file a complaint, see it listed, switch language, accessibility toggles kept after reload, chat opens, log out | same result, no JavaScript errors |
| `scripts/track1_offline.mjs URL` | every css/js file is in the offline cache; app opens with the network off | 23 of 23 cached; opens offline |
| `tests/test_citizen_structure.py` | file list, order, version and offline list agree; every script parses; no string is missing in a language | passes |
