# T8: Reopening and escalation (Extension 7) (30 Dec 2026)

Built on `v4` (T0B + T1 + T2 + T3 + T4 + T5 + T6 + T7 + T9 + T11). Not pushed or deployed.

## Flag
`ESCALATION_LEVELS_ENABLED=false` by default in `app/core/config.py` and `.env.example`.
- When `false`: disputes only raise urgency as before, and `scheduler.run_periodic_cycle` does not run level escalations.

## Changed
- `app/db/models.py` & migration `f4f8d2a3c106` (after `f4f3c7d1e205`): added `owner_level` (`OFFICER` | `SUPERVISOR` | `SENIOR_OFFICER`), `escalation_due_at`, `human_intervention_required`, and `processed_escalation_triggers_json` to `grievances`.
- `app/core/security.py` & `app/api/endpoints.py`: added `SUPERVISOR` and `SENIOR_OFFICER` roles (allowed in admin user creation/updates; `SUPERVISOR` requires a department like `OFFICER`; `SUPERVISOR`/`SENIOR_OFFICER`/`ADMIN` can override task deadlines on `POST /api/tasks/{task_id}/deadline`).
- `app/services/escalation.py` (new):
  - `escalate_one_level(db, g, trigger_key, reason, actor, now)`: moves up one level (`OFFICER -> SUPERVISOR -> SENIOR_OFFICER`), notifies the new owner (`Notification`), starts a timer from `escalation_hours` (`supervisor|senior`, default `24|12`), processes each `trigger_key` once, and flags `human_intervention_required=True` if a senior deadline is missed. Preserves original `created_at`, evidence, and past deadlines/history.
  - `check_missed_deadlines(db, now)`: scans open cases against the injected `now` clock.
- `app/api/endpoints.py` (`/dispute`) & `app/services/scheduler.py` (`run_periodic_cycle`): wired `escalation.escalate_one_level()` and `escalation.check_missed_deadlines()` behind `ESCALATION_LEVELS_ENABLED`.
- `tests/security/route_matrix.py`: updated `/api/tasks/{task_id}/deadline` auth to `roles:SUPERVISOR/SENIOR_OFFICER/ADMIN`.
- `tests/test_t8_escalation.py`: 2 tests covering dispute -> supervisor -> missed supervisor deadline -> senior officer -> missed senior deadline -> human intervention with a simulated clock, single-trigger idempotency, and migration upgrade/downgrade.

## Tests (SQLite, Windows, Python 3.12.10)
- `tests/test_t8_escalation.py`: **2 passed, 0 failed**.
- `alembic upgrade head` on an empty SQLite DB: verified (`f4f8d2a3c106 (head)`).

## Not tested
Full 167-file suite re-run after T8, PostgreSQL migrations/tests, live browser UI.
