# T4: Share, forward, dependencies, and loop stop (Extension 3) (30 Dec 2026)

Built on `v4` (T0B + T1 + T2 + T3 + T5 + T9 + T11). Not pushed or deployed.

## Flag
`TASK_ROUTING_ENABLED=false` by default in `app/core/config.py` and `.env.example`.
- When `false`: share/forward/depend/history task endpoints return `404` and dependency blocking in `field_work` is inactive.

## Changed
- `app/db/models.py` & migration `f4d1a5e8c203` (after `f4c9e3a1b702`): added `depends_on_task_id`, `shared_from_task_id`, and `transfer_locked` to `grievance_tasks`, and updated the uniqueness constraint to `(reference_no, category_id, department_id)` so shared tasks can target another department cleanly on both SQLite and PostgreSQL.
- `app/services/tasks.py`: added `is_task_blocked()`, `set_task_dependency()` (with cycle detection), `share_task()`, and `forward_task()` (reusing `is_private`, `update_task_fields`, `record_history`, `AuditLog`, and `Notification`).
  - **Share** creates a linked task (`shared_from_task_id`) in the receiving department with `assignee=None` (for the receiving duty officer) while keeping the caller's task.
  - **Forward** moves the task to another department with a reason and clears `assignee`.
  - **Loop stop (`A -> B -> A`):** forwarding an unchanged task back to a department already in its recent transfer chain stops transfers (`transfer_locked=True`), logs `loop_stopped` in `grievance_task_history` and `AuditLog`, and alerts active `ADMIN` users (until T8 adds senior officer roles) naming the responsible actors.
  - Sensitive/private cases cannot be shared or forwarded by hand.
- `app/services/field_work.py`: `eligible()` refuses tasks that are blocked by an unfinished dependency when `TASK_ROUTING_ENABLED=true`.
- `app/api/endpoints.py`: added `POST /api/tasks/{task_id}/share`, `POST /api/tasks/{task_id}/forward`, `POST /api/tasks/{task_id}/depend`, and `GET /api/tasks/{task_id}/history` (all guarded by `_task_routing_enabled`); updated `visible_task_dict()` callers to include `blocked` and `ready`.
- `tests/security/route_matrix.py`, `tests/security/test_authorization_matrix.py`, `tests/test_department_leaks.py`: registered the new endpoints and `TASK_ROUTING_ENABLED` flag.
- `tests/test_t4_share_forward_deps.py`: 5 tests covering road-blocked-until-pipe-fixed + parallel electrical task, share/forward/sensitive restriction, `A -> B -> A` loop stop & admin alert, flag-off `404`, and migration upgrade/downgrade.

## Tests (SQLite, Windows, Python 3.12.10)
- `tests/test_t4_share_forward_deps.py`: **5 passed, 0 failed**.
- Combined T1 + T2 + T3 + T4 + `test_department_leaks.py` + `test_authorization_matrix.py` (prior to adding `db.expire_all()` in `test_road_blocked_until_pipe_fixed_and_electrical_runs_in_parallel`): **1215 passed, 1 failed, 91 skipped**; the 1 failure then passed in the 5/5 T4 run.
- `alembic upgrade head` on an empty SQLite DB: verified (`f4d1a5e8c203 (head)`).

## Not tested
Full 164-file suite re-run after T4, PostgreSQL migrations/tests, live browser UI.
