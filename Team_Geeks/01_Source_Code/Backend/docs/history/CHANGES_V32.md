# v32: complete erasure

Base: v31. No schema change, no migration, no new flag.

## Fixed (account deletion and retention)
- Now erased: citizen chat words (`citizen_originals`), field-worker notes (`field_tasks.note`), officer correction
  reason, duplicate match reason, ward or village, nearby landmark and distance, request hash, and the suggested cause
  in incident briefs.
- Retention now also deletes long-expired sign-in codes, which hold email addresses.
- Cases erased by an older version were never revisited. New: `python -m scripts.retention --repair --apply`.

## Run after unpacking
`python -m scripts.retention --repair` shows the count; add `--apply` to clean. Back up first.

## Added
- `docs/ERASURE.md`: every table and store, what is erased, what is kept and why.
- `tests/test_erasure_complete.py`: 4 tests, including that another citizen's rows do not change.

## Decisions for you
- The audit log still holds usernames, locality and officer-typed reasons. Not changed.
- Backups, server logs and data already sent outside cannot be erased by the app.

## Found, not changed
- The CI `postgres` job sets `DATABASE_URL`, which `tests/conftest.py` overrides with SQLite, so that job has not been
  testing PostgreSQL. To fix: set `TEST_DATABASE_URL=postgresql+psycopg2://.../grievance_test` in the workflow.
- A case erased by retention while `RESOLVED` can still be disputed and reopened with `[erased]` text.

## Tests
| Full run | Passed | Failed | Skipped |
|---|---|---|---|
| SQLite, before | 3082 | 0 | 100 |
| SQLite, after | 3086 | 0 | 100 |
| PostgreSQL 16, before | 3086 | 0 | 96 |
| PostgreSQL 16, after | 3090 | 0 | 96 |

Run in parts because of a command time limit. Not tested: Docker, Kubernetes, a browser, live outside services.
