# Loose ends

## Fixed
- Officer recurrence hint no longer uses or names sensitive cases (sensitive category, sensitive hold or masked identity).
- Citizen "keeps happening" check now matches Marathi and English area names, with its strict word matching kept.
- Case manager actions are wired to the existing autonomy, notification and ladder code (`app/agents/case_manager/adapter.py`). The agent is
  still off by default. Try it with agents on in a demo database before using it.
- New Alembic revision `a7c31f0b9d12` creates the six agent tables (safe if they already exist). Run `alembic upgrade head`.
- Agent tests no longer depend on another test having created their tables.
- Request bodies over `MAX_BODY_BYTES` are refused even when sent in chunks.
- The 3-photo limit counts only the citizen's photos.
- `GET /api/my/grievances` adds `updated_at`, `photo_count`, `open_questions` (the frontend does not use them yet).
- Unused imports and a few dead names removed.

- Stale notes corrected (cross-language learning was already fixed in the code) in `CHANGES_V20_LEARNING.md` and `docs/security/FINDINGS.md`.

## Not done: needs your information or a decision
- `app/static/pages/js/site-config.js`: all values are empty (name, contacts, retention, legal text).
- Verifier, incident, insight, copilot and sentinel agent ports are still unwired (configured only in tests).
- `docs/track7/BACKEND_NEEDED.md`: item 3 (question types, one at a time), 5 (dispute after confirmation),
  6 (which statuses mean "Forwarded" and "Resolution in progress"), 7 (translated category names),
  8 (the 404 when agents are off, which follows the rule for all agent routes).
- `test_audit_logs_recorded` order dependence (S-13) was not looked at.
