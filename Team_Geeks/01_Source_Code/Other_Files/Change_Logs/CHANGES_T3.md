# T3: Multiple categories per complaint (30 Dec 2026)

Built on `v4` (T0B + T1 + T2 + T5 + T9 + T11). Not pushed or deployed.

## Flag
`MULTI_CATEGORY_ENABLED=false` by default in `app/core/config.py` and `.env.example`.
- When `false`: intake creates one task per complaint and officer add/cancel task endpoints return `404`.
- When `true`: intake rules may create multiple tasks per complaint (one per category, each with its own department and deadline), and officers can add or cancel tasks.

## Changed
- `app/services/classifier.py`: added `suggest_categories()` using rule-based keyword matching (e5 never assigns).
- `app/services/tasks.py`: `effective_due_date()` uses the **latest** open task's due date when `MULTI_CATEGORY_ENABLED=true`; added `active_tasks()`, `sync_complaint_due_date()`, `create_or_ensure_task()`, `cancel_task()` (sets `status="CANCELLED"`, never deletes), and `category_protection_flags()`.
- `app/services/grievance_processor.py`: creates one `GrievanceTask` per detected category with its own `department_id` and `due_date = created_at + sla_days`. Protects the whole complaint if any category is sensitive or identity-hiding, allows auto-resolution only if every category allows it, and sets `grievance.due_date` to the latest open task's due date.
- `app/api/endpoints.py`: added `POST /api/grievances/{ref_no}/tasks` and `POST /api/tasks/{task_id}/cancel` (guarded by `MULTI_CATEGORY_ENABLED`), and added `department_progress` to `GET /api/grievances/{ref_no}` so the citizen sees one complaint with a progress line per department.
- `app/static/app/js/complaints.js` and `app/static/app/js/case-detail.js`: renders `department_progress` in the citizen case detail view.
- `app/db/models.py` and `app/services/clustering.py`: added `IncidentMember.task_id` for task-level duplicate linking; `confirm_member()` grants a full shared token (`adopt_incident_token`) only when all active categories match and an officer approves.
- `tests/security/route_matrix.py` and `tests/security/test_authorization_matrix.py`: registered the new endpoints and `MULTI_CATEGORY_ENABLED` flag.
- `tests/test_t3_multi_category.py`: 5 tests covering pipe-and-road two-task intake, flag-off parity, sensitivity propagation, officer add/cancel (never delete), citizen per-department progress, task-level duplicate linking vs. full shared token, and migration upgrade/downgrade.

## Migration
- `f4c9e3a1b702` (after `f4b8d1e2a901`): adds `task_id` to `incident_members` (SQLite + PostgreSQL). `alembic upgrade head` on an empty SQLite DB passes with single head `f4c9e3a1b702`.

## Tests (SQLite, Windows, Python 3.12.10)
- T1 + T2 + T3 + Authorization Matrix (`tests/test_t3_multi_category.py`, `tests/test_t2_task_truth.py`, `tests/test_grievance_tasks.py`, `tests/security/test_authorization_matrix.py`): **1060 passed, 0 failed, 91 skipped**.
- Citizen structure & department leaks (`tests/test_citizen_structure.py`, `tests/test_department_leaks.py`): **98 passed, 0 failed**.

## Not tested
Full 163-file suite re-run after T3 (run after T2: 3698 passed, 3 failed, 106 skipped, 2 env errors), PostgreSQL migrations/tests, live browser UI for `case-detail.js`, e5 models.
