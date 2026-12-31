# v2: merged copy + public map / staff heat map (30 Dec 2026)

The incoming merged.zip was built on an older base (no e5 files, older safety, token and policy code).
Only its new work was ported; its older versions of existing files were not taken.

- Added: public map and open data (PUBLIC_MAP_ENABLED, off by default), staff heat map, their tests and docs.
- Changed from incoming: sensitive categories are read from the category master (is_sensitive_category),
  not a fixed list. Asset version 27.9; service worker cache v11 (two version asserts updated to match).
- Not taken: its older copies of safety, clustering, token, TTS, urgency and other files.
- Also: GET /api/silent-cases is now enabled inside tests/test_department_leaks.py, like other flagged routes
  (the earlier merge's flag-order fix had broken that test).

## Tests (SQLite, one process per file, 162 files)
Full run: 3,669 passed, 3 failed, 106 skipped. Two failures were fixed afterwards; the affected files
(tests/security and test_department_leaks) were rerun and pass. The full suite was not rerun after that.
Remaining: test_duplicate_suggestions_order (e5 model not installed here).
Not tested: PostgreSQL, a browser, the heat map's appearance, e5 models, Windows.
