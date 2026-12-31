# T2: Move queues, permissions, SLA, field work, and closing to tasks (30 Dec 2026)

Merged `shikayat_sarathi_T1.zip` (T1) with `shikayat_sarathi_merged_v3.zip` (T0B, T5, T9, T11) and implemented Track T2 as `v4`. Not pushed or deployed.

## Flag
`TASKS_AS_SOURCE_OF_TRUTH=false` by default in `app/core/config.py` and `.env.example`.
- When `false`: behaviour falls back to `grievances` columns (`department_id`, `secondary_department_id`, `due_date`, `assigned_to`), while T1's session hook keeps `grievance_tasks` mirrored.
- When `true`: `grievance_tasks` is the source of truth for officer scoping, queues, SLA, field work, and closing.

## Changed
- `app/services/tasks.py`: extended with `tasks_for_user`, `task_for_user`, `can_view_task`, `visible_task_dict`, `effective_due_date`, `all_required_tasks_done`, `update_task_fields`, and `sync_complaint_closing`. Multi-task complaints are no longer overwritten by the single-row T1 mirror hook when `TASKS_AS_SOURCE_OF_TRUTH=true`.
- `app/services/staff_scope.py`, `app/services/case_query.py`, `app/services/case_search.py`, `app/services/queue_ranking.py`, `app/services/geo_analytics.py`: scoped officer queries (`own_cases`), department filters, overdue checks, and queue/search due dates to `grievance_tasks`.
- `app/services/sla_predictor.py`, `app/services/autonomy.py`, `app/agents/assessor/api.py`, `app/agents/runtime/caseview.py`, `app/agents/runtime/detectors.py`: read task `department_id`, `due_date`, and `assignee` when T2 is enabled; `autonomy.py` approval execution updates tasks and records history.
- `app/db/models.py`, `app/services/field_work.py`, `app/api/field.py`: `FieldTask` now links to `grievance_tasks.id` (`task_id`, unique per task) instead of one per complaint (`reference_no`), and `field_work.sweep()` and `/api/field/...` operate per task. Approving field work marks the department's task `RESOLVED` and closes the complaint only when all required tasks are done.
- `app/api/endpoints.py`: added `GET /api/grievances/{ref_no}/tasks`, `GET /api/tasks/{task_id}`, and `PATCH /api/tasks/{task_id}` (enforcing strict department scoping: 403 on another department's task; closing the complaint only when all required tasks are done); updated `/api/grievances`, `/api/grievances/{ref_no}`, `/api/grievances/{ref_no}/status`, and `/api/grievances/{ref_no}/assign`.
- `tests/security/route_matrix.py`: registered the new task endpoints.
- `tests/test_t2_task_truth.py`: 5 new tests covering department task isolation, multi-task closing, `FieldTask` per task, single-task parity for queue and SLA, and migration upgrade/downgrade.

## Migrations
1. `f4a7c2e19b63` (from T1, updated `down_revision` to `f11a7c2e9d04` so there is a single Alembic head).
2. `f4b8d1e2a901` (after `f4a7c2e19b63`): adds `task_id` to `field_tasks`, backfills from `grievance_tasks`, and moves uniqueness from `reference_no` to `task_id` (supports SQLite and PostgreSQL).

## Tests (SQLite, Windows, Python 3.12.10)
- Targeted T1 + T2 suite (`tests/test_t2_task_truth.py`, `tests/test_grievance_tasks.py`): **9 passed, 0 failed**.
- Full suite (`pytest --continue-on-collection-errors -q`): **3698 passed, 3 failed, 106 skipped, 2 collection errors** (before fixing the `limit=100` sweep parameter in `test_field_task_is_one_per_task`, which then passed in the targeted run above).
  - Remaining 2 pre-existing / environment failures:
    - `tests/test_duplicate_suggestions_order.py::test_intake_confirm_keeps_tokens_separate_until_approval_and_same_citizen_does_not_inflate` (e5 model not installed; expected `e5_pattern`, got `current`).
    - `tests/agents/demo/test_demo.py::test_story_is_repeatable_and_labelled` (Windows `os.path.relpath` across `C:` temp dir and `D:` repo).
  - 2 environment collection errors:
    - `tests/security/test_rate_limits.py` (`ModuleNotFoundError: No module named 'fcntl'` on Windows via `gunicorn`).
    - `tests/test_photo_evidence.py` (`ModuleNotFoundError: No module named 'cv2'`; `opencv-python-headless` not installed in the local venv).
- `alembic upgrade head` on an empty SQLite database: verified.

## Not tested
PostgreSQL full suite and migrations on PostgreSQL, `test_photo_evidence.py` (needs `opencv-python-headless`), `test_rate_limits.py` (needs Linux/`fcntl`), e5 models, live browser UI.
