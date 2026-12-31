# T1: task table and backfill (30 Dec 2026)

Includes T0B and its test fix (see CHANGES_T0B.md). Not pushed or deployed.

## Changed
- New tables `grievance_tasks` and `grievance_task_history` (app/db/models.py).
- `app/services/tasks.py`: creates one task per new complaint and keeps category, department, assignee, status and
  due date in step. Loaded by app/db/session.py. Does nothing if the tables do not exist yet.
- `scripts/seed_map_demo.py` removes task rows before its bulk delete. `docs/ERASURE.md` lists the new tables.
- New `tests/test_grievance_tasks.py` (4 tests).

## Migration
`f4a7c2e19b63` (after d91b4e7c2a35): backfills one task per existing complaint; secondary departments get none.
Run `alembic upgrade head`. Downgrade drops both tables. No new flag; nothing reads tasks yet.

## Known limits
History actor is always SYSTEM. Task status copies complaint status. Bulk query updates/deletes bypass syncing.

## Tests
SQLite: 3524 passed, 1 failed (duplicate_suggestions_order, e5 model missing), 100 skipped.
Before T1: 3520 passed, the same 1 failed, 100 skipped.
PostgreSQL 16: migration with 500 complaints, downgrade, re-upgrade and table drift check passed.

## Not finished
The full PostgreSQL test run is incomplete and its failures have not been analysed. Do this before deploying.

Partial PostgreSQL run (123 of 156 files): 2905 passed, 5 failed, 9 errors, 97 skipped. Failing files include
test_case_export, test_dup_ai, test_duplicate_suggestions_order, test_learned_routes, test_learned_routes_cross_language.
Not checked against the code before T1.
