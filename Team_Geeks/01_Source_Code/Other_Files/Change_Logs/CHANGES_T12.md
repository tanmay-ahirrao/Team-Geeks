# T12: Recurring hotspots (Extension 6) (30 Dec 2026)

Built on `v4` (T0B + T1 + T2 + T3 + T4 + T5 + T6 + T7 + T8 + T9 + T10 + T11). Not pushed or deployed.

## Flag
`RECURRING_HOTSPOTS_ENABLED=false` by default in `app/core/config.py` and `.env.example`.
- When `false`: `GET /api/analytics/recurring-hotspots` returns `404`.

## Changed
- `app/services/geo_analytics.py`: added `recurring_hotspots(db, user, min_episodes=2, min_gap_days=21, radius_m=1000, window_days=365)`:
  - Enforces department scoping (`staff_scope.own_cases`) and excludes all sensitive / `identity_mask=True` cases.
  - Collapses multiple reports of the same incident or reports within `min_gap_days` without an intervening resolved repair into one episode.
  - Flags recurring hotspots only when `>= min_episodes` separate episodes occur after earlier repairs (`RESOLVED`/`CITIZEN_SATISFIED`).
  - Returns cited case IDs, dates, locations, explicit `uncertainty`, and a `PREVENTIVE_INSPECTION` proposal (`requires_officer_review=True`).
- `app/api/endpoints.py`: added `GET /api/analytics/recurring-hotspots` (staff only, guarded by `RECURRING_HOTSPOTS_ENABLED` and `staff_scope.redact`).
- `tests/security/route_matrix.py`, `tests/security/test_authorization_matrix.py`, `tests/test_department_leaks.py`: registered the new endpoint and flag.
- `tests/test_t12_recurring_hotspots.py`: 2 tests verifying that 4 reports of one leak are not flagged as recurring, leaks months apart after earlier repairs are flagged with citations/uncertainty/preventive inspection, department isolation is enforced, and flag-off returns `404`.

## No migration
No schema changes.

## Tests (SQLite, Windows, Python 3.12.10)
- `tests/test_t12_recurring_hotspots.py` + `tests/security/test_authorization_matrix.py`: **1160 passed, 0 failed, 91 skipped**.

## Not tested
Full 169-file suite re-run after T12, PostgreSQL, live browser UI.
