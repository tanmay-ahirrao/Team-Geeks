# T6: Apply policy to open cases and manual deadlines (Extension 1) (30 Dec 2026)

Built on `v4` (T0B + T1 + T2 + T3 + T4 + T5 + T9 + T11). Not pushed or deployed.

## Flag
`POLICY_APPLY_ENABLED=false` by default in `app/core/config.py` and `.env.example`.
- When `false`: activating a policy version only updates the master tables (T5 behaviour) and `/api/tasks/{task_id}/deadline` returns `404`.
- When `true`: `local_rules` and category defaults apply at intake and on policy activation to all open tasks (including overdue ones; completed history is untouched).

## Changed
- `app/db/models.py` & migration `f4e2b6c9d104` (after `f4d1a5e8c203`): added `deadline_overridden` and `deadline_override_flagged` to `grievance_tasks`.
- `app/services/policy_apply.py` (new):
  - `resolve_rule(db, category_id, taluka)`: checks `local_rules` for `(category_id, taluka)` to replace department, SLA days, and duty officer; otherwise uses category defaults. `require_review=True` adds review; `False` never removes master protections (`sensitive`, `identity_hiding`, or `auto_resolution_allowed=False`).
  - `apply_to_open_cases(db, snapshot, actor, version_label)`: re-evaluates all open tasks (`due_date = created_at + sla_days`), updates existing tasks and existing `WorkOrder`s in place (never creating a second `WorkOrder`), and keeps existing `deadline_overridden` deadlines while setting `deadline_override_flagged=True` if the new policy's deadline differs.
  - `override_deadline(db, task, new_due_date, reason, actor)`: records the old and new date in `grievance_task_history` and `AuditLog`, marks `deadline_overridden=True`, and syncs `grievance.due_date`.
- `app/services/policy_store.py`: calls `policy_apply.apply_to_open_cases()` on activation when `POLICY_APPLY_ENABLED=true`; re-importing the same content remains a no-op.
- `app/services/grievance_processor.py`: applies `policy_apply.resolve_rule()` at intake when `POLICY_APPLY_ENABLED=true`.
- `app/services/tasks.py`: exposes `deadline_overridden` and `deadline_override_flagged` in `visible_task_dict()`.
- `app/api/endpoints.py`, `tests/security/route_matrix.py`, `tests/security/test_authorization_matrix.py`: added `POST /api/tasks/{task_id}/deadline` (Admin only until T8 adds supervisors; guarded by `POLICY_APPLY_ENABLED`).
- `tests/test_t6_policy_apply.py`: 3 tests covering Nanded `C001` V1 -> V2 transition (`D001` 5d -> `D021` 4d from filing), idempotent re-import, completed case preservation, `local_rules` `require_review`, admin deadline override + V3 flagging, and migration upgrade/downgrade.

## Tests (SQLite, Windows, Python 3.12.10)
- `tests/test_t6_policy_apply.py`: **3 passed, 0 failed**.
- `tests/test_policy_versions.py` + `tests/security/test_authorization_matrix.py` (run with `test_t6_policy_apply.py` prior to adding `db.expire_all()` in the test): **1142 passed, 1 failed, 91 skipped**; the 1 test failure then passed in the 3/3 T6 run.
- `alembic upgrade head` on an empty SQLite DB: verified (`f4e2b6c9d104 (head)`).

## Not tested
Full 165-file suite re-run after T6, PostgreSQL migrations/tests, live browser UI.
