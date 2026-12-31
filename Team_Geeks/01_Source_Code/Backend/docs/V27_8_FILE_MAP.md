# Citizen app file map (v27.8)

Extends `docs/V27_5_FILE_MAP.md`. Load order in `index.html` (checked against `sw.js` by `tests/test_citizen_structure.py`).
Release rule: change `?v=` in `index.html`, `staff.html` and the three app files the info pages borrow, and `V` and `CACHE` in `sw.js`, together.

## css/ (cascade order)
tokens, base, components, screens, layout (Track 4), welcome (Track 2), **cases** (Track 7: My complaints cards, filters, detail),
**info** (Track 8: the two rows in the app that link to the info pages), **filing** (Track 5: review, success, dialogs), accessibility (always last).

## js/ (execution order)
theme (in `<head>`, Track 3), i18n, **i18n-cases** (Track 7), **i18n-filing** (Track 5), email, core, chat, similar, chat-media, quickform, **filing** (Track 5: review and success screens, safe send),
session, questions, api, notifications, install, reports, complaints, home, **case-detail** (Track 7), account, settings, accessibility, location, welcome, **i18n-info** (Track 8), main (last).

## Outside the app folder
- `app/static/pages/` and `app/web_pages.py`: information pages, error pages, offline page (Track 8). They borrow `theme.js`, `tokens.css`, `accessibility.css` from the app and carry the same `?v=`.
- `app/static/staff.html` + `staff_app.js` + `staff_plugins/`: staff page (Track 13 moved its inline script out; Tracks 9 to 12 will rebuild it).

## Rules that still hold
One path for "the person is gone" (see `docs/V27_5_FILE_MAP.md`); `STAGE` in `session.js` is the only status mapping; no `prefers-color-scheme` outside `tokens.css`;
no raw `innerHTML` of user or server text; case entry from anywhere is `sel = ref; go(1); await sync(); render()`.
