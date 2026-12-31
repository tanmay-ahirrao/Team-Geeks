# XSS sinks (v27.2, partly reviewed)

Status: **only partly classified.** Phase A only counted sink patterns (`innerHTML`, `outerHTML`, `insertAdjacentHTML`, `document.write`, `eval(`, `new Function`, string `setTimeout`). The per-sink table (data source, user-written or not, escaped or not) is Phase B work.

| File | Sink-pattern lines |
|---|---|
| app/static/staff_plugins/field.js (worker names, notes and places pass through esc(); the rest is fixed text) | 2 |
| app/static/staff.html (inline scripts) | 34 |
| app/static/app/js/core.js | 9 |
| app/static/app/js/quickform.js | 6 |
| similar.js / location.js / email.js / chat.js | 4 each |
| complaints.js | 3 |
| reports.js, notifications.js, account.js | 1 each |
| staff_plugins/*.js, other app/js files | 0 |

Read in code
- `app/static/app/js/chat.js:15`: `esc=s=>s.replace(/[&<>"]/g, ...)` escapes `& < > "` but **not `'`** (finding S-04). Any single-quoted attribute that receives user text is a hole until this is fixed.
- staff.html still builds HTML with inline `onclick="..."` strings (for example `onclick="demoLoad()"`, line 853), which prevents a strict CSP for `/staff`.

## v27.2 changes
- `staff.html` has no inline script and no inline handler. The script is `staff_app.js` (34 sink lines, unchanged logic); the 43 handlers became `data-click` / `data-change` / `data-enter` attributes dispatched by one listener. Only functions that already exist on `window` can be called, with string/JSON arguments from `data-*`.
- `esc()` now also escapes `'` and a backtick and accepts non-strings.
- Reviewed by hand and now wrapped in `esc()`: email.js (masked email, error text), complaints.js and core.js (reference numbers).
- Reviewed by hand, already escaped: chat.js `bub()` callers for the user's own message.
- **Not reviewed individually:** the remaining interpolations in quickform.js, location.js, similar.js, notifications.js, reports.js, account.js and the 34 sink lines in staff_app.js (the staff page escapes with its own `esc`). The browser test covers the case list and case detail on the staff page and the citizen list and detail.
- `staff_app.js` is now 36 lines: the tab loading spinner (fixed text) and the tab error card (message and tab key pass through `esc()`), both from v6 Track 13.
- `staff_plugins/dashboard.js` (v6 Track 13, 5 lines): server text passes through `esc()`; the rest is fixed text and counts.
- Guard: `tests/security/test_xss_sinks.py` fails if a file gains sink lines, a new file has any, or either page gets an inline script or handler.
- Token storage risk: the citizen app keeps its token in localStorage (`ss_tok`), so any XSS is an account takeover. Not changed (design decision).

## Merge into v27.5 (Tracks 2, 3, 4)
The sink guard flagged four changes from v27.5. Reviewed by hand:
- `home.js:15` (recent complaints card): the reference number goes through `esc()`; the other interpolations are fixed translation strings or stage names from the translation table.
- `welcome.js:24`: translation strings and constant icons only.
- `reports.js` (public figures card, 2 more lines): values come from the public statistics endpoint and are numbers.
- `account.js` (2 lines): clears elements with an empty string.
No finding. Allow-list raised to the new counts.

## v27.7 (Track 5, complaint filing)
- New files `filing.js` and `i18n-filing.js` contain no HTML-injection sink. User text goes in through `textContent`; the one piece of markup (the escaped similar-complaint card made by similar.js) is parsed with `DOMParser`. `quickform.js` went from 6 to 4 sink lines (allow-list lowered). Tested in a browser with `<img onerror>` / `<svg onload>` payloads in description and locality: shown literally on the review and success screens, nothing ran.

## New design (frontend v5)
- `shared.js` (1), `homepage.js` (3), `chatui.js` (1): fixed icons, markup and translation strings only. No server or user text.
- `views.js` (3): counts and labels; server values and category names go through `esc()`; month strings and counts come from `/api/public/charts`.
- `staff_ui.js` is outside the guard's file list; it was read by hand and escapes server text with `e()`.
