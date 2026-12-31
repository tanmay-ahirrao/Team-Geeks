# Track T5: policy versions and validation

## What changed
- `app/services/policy_store.py` (new): validates the four files together, then activates them in one transaction.
  Keeps a version log. The first import records the policy already in the database as V1.
- `app/api/policy.py` (new): `POST /api/admin/policy/import` (form field `version`, optional `dry_run`, four file
  fields named after the files) and `GET /api/admin/policy/versions`. Admin only.
- `scripts/import_policy.py` (new): the same import from a folder. Never opens `policy_cases.csv`.
- `app/db/models.py`: `PolicyVersion`. `app/core/config.py`, `.env.example`: flag. `app/main.py`: router.
- `docs/ERASURE.md`, `tests/security/route_matrix.py`, `tests/security/test_authorization_matrix.py`: the new
  table and routes are listed; the new flag was added to the matrix flags.
- `tests/test_policy_versions.py` and `tests/data/policy/` (V2-V4 config files, invalid_V3, README; no policy_cases).

## Migration
`f5a1c9d3e7b2` (after `d91b4e7c2a35`): creates `policy_versions`. Run `alembic upgrade head`.

## Flag
`POLICY_VERSIONS_ENABLED=false` by default: the routes answer 404 and the script does nothing.
Turning it off after an import does NOT restore the earlier categories and departments.

## Use (Windows PowerShell)
    $env:POLICY_VERSIONS_ENABLED="true"
    python scripts\import_policy.py C:\path\to\V2 --dry-run
    python scripts\import_policy.py C:\path\to\V2

## Choices made
- Same content as the active version: nothing happens. A label cannot be reused for different content.
- A snapshot that drops a department or category of the active policy is rejected. So there is no rollback from
  V3 to V2 by re-importing; restore a database backup instead.
- Unknown columns are rejected.
- `local_rules`, `fields`, `required_fields`, `evidence_mode` and `escalation_hours` are stored, not yet used.
  Read them with `policy_store.active_snapshot(db)` (T6, T7, T8, T11).

## Tests (SQLite, Python 3.12.3, two batches)
- Before: 3,515 passed, 1 failed, 100 skipped. After: 3,567 passed, 1 failed, 100 skipped.
- The one failure is the same before and after:
  `test_duplicate_suggestions_order::test_intake_confirm_keeps_tokens_separate_until_approval...`
  expects e5 ordering (`e5_pattern`) and gets `current`. Probably the e5 packages, which were not installed.
- `alembic upgrade head` on an empty SQLite database works; downgrade and upgrade of the new step are tested.

## Not tested
PostgreSQL (including the import lock and migration), two imports at the same moment, e5 models, a live server
over HTTP, Windows.

## Found, not fixed
- New complaints use the new categories as soon as a version is activated (a Nanded pothole goes to D021 under V2),
  but `local_rules` and deadlines on open cases are not applied until T6.
- `token_service.DEPT_SHORT_CODES` stops at D020, so tokens for D021-D028 start with `GEN`.
- The demo officer accounts cover D001 and D002 only, so no demo officer sees cases routed to D021.
- V2 already makes C005 sensitive and C005, C014, C019, C025 identity hiding. Existing cases are not masked until T7.
  Use V2-V4 on synthetic data only until then.
