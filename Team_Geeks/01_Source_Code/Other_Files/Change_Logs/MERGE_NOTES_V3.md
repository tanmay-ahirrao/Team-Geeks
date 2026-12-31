# v3: v2 + T11 photo evidence (30 Dec 2026)

- Three-way merge against the handoff copy. `.env.example` and `app/db/models.py` had add/add conflicts: both kept.
- Migration f11a7c2e9d04 now follows f5a1c9d3e7b2 (T5), so there is one head. Run `alembic upgrade head`.
- New dependency (opencv-python-headless): run `pip install -r requirements.txt`.
- New flag, off by default: PHOTO_EVIDENCE_ENABLED. See CHANGES_T11.md for limits and the open decision.

## Tests (SQLite, Python 3.12.3, one process per file, 163 files)
3,705 passed, 1 failed, 106 skipped. The failure is test_duplicate_suggestions_order (e5 model not installed here).
Upgrade to head on an empty database works.
Not tested: PostgreSQL, a browser, real photos, e5 models, Windows.
