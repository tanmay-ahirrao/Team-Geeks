# v27.1: Track 1 (design system and file structure)

The citizen page `app/static/app/index.html` (one 136 KB file) is split into a shell, 5 CSS files and 18 JavaScript files.
**No screen, string, colour or behaviour changed.** See `docs/TRACK1_DESIGN_SYSTEM.md` for the file map, the colours and
components as they actually were, and what the PRD asks for that v27 does not have.

## What changed
- `index.html` is now the shell only (15 KB). CSS in `css/`, scripts in `js/`. Every original line is in exactly one new file;
  only the translation tables moved (to `js/i18n.js`, loaded first) and the start-up lines moved (to `js/main.js`, loaded last).
- `sw.js`: lists every css/js file, icons and manifest; adds them one by one (one failed download no longer leaves the cache empty);
  cache name `shell-v2` → `shell-v3`. Files carry `?v=27.1`.
- Tests: `tests/page_source.py` reads the page as shell + css + js. Updated `test_citizen_page.py`, `test_pwa_install.py`,
  `test_track_e.py` (the "no external script" rule now means "only our own `/static/app/js` files"; cache name check is `shell-v3`).
  New `tests/test_citizen_structure.py` (file list, order, version, offline list, all scripts parse, no string missing in a language).
- CI: "Page scripts parse" now runs `node --check` on every js file, `sw.js` and the staff scripts.
- Recorded v27 as 31 screenshots in `docs/track1/screens-v27/`; five check scripts in `scripts/track1_*`.

## Checked
- 31 screens pixel-identical to v27; computed style of every element identical in 56 states; smoke test (register, file, list,
  language, accessibility toggles, chat, log out) identical with no JavaScript errors; offline: 23 of 23 files cached, opens offline.
- Test suite: 1,223 tests. 1,221 passed in a parallel run; the other 2 (`test_api_flow.py::test_audit_logs_recorded`,
  `test_similar_translate_tts.py::test_not_the_same_issue_hides_it_for_that_citizen`) failed only in that parallel run and pass
  when run normally, here and on v27. A normal one-process run of the whole suite did not fit my time limit: the first 65% passed.
- Not run: Postgres job, `scripts/ui_check*.py` (need Playwright browsers), real phones, a native-speaker review.

## Things you should know
- **Release step:** when you change any css/js file, change `?v=` in `index.html` and `V` in `sw.js` together (documented, tested).
- `staff.html` is unchanged. The old `frontend/` folder is untouched and still must not be built.
- Still open from v27: duplicate-endpoint department permission change; Hindi and Marathi wording review.
- Findings for later tracks (details in the design record): no width breakpoints (one 480px column), Geist font never loaded,
  emoji used as icons, no footer, no toast / table / empty-state components.
