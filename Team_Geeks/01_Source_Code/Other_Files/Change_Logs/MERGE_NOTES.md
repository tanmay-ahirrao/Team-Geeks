# Merge: handoff + T0B + T0B test fix + T5 + T9 (30 Dec 2026)

T1 is not part of this merge (no T1 files were among the zips).

- Base: shikayat_handoff. T9 already contained T0B and the test fix.
- `.env.example`, `app/core/config.py`: changed by both T5 and T9; merged with no conflicts.
- Fixed: `GET /api/silent-cases` now answers 404 to everyone when SILENT_CITIZEN_ENABLED is off.
- Added that route and flag to the security route matrix.
- Migration: run `alembic upgrade head` (T5, `f5a1c9d3e7b2`).
- New flags, both off: SILENT_CITIZEN_ENABLED, POLICY_VERSIONS_ENABLED.
- T0B is a bug fix with no flag.
- Test counts: see below. Details of each track: CHANGES_T0B.md, CHANGES_T5.md, CHANGES_T9.md.

## Tests (SQLite, Python 3.12.3, one process per file, 158 files)
- Full run before the route-order fix: 3,595 passed, 5 failed, 100 skipped. Four failures were /api/silent-cases
  with the flag off (fixed). The fifth is test_duplicate_suggestions_order (e5 model not installed here).
- After the fix: tests/security plus the silent-citizen, policy-version, offline-retry and unapproved-join tests:
  1,097 passed, 0 failed, 91 skipped. The full suite was NOT rerun after the fix.
- `alembic upgrade head` on empty SQLite works; page scripts parse.
- Not tested: PostgreSQL, a browser, e5 models, Windows.
