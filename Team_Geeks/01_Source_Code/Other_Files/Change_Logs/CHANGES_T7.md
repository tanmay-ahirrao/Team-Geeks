# T7: Intake questions and newly sensitive cases (Extension 1) (30 Dec 2026)

Built on `v4` (T0B + T1 + T2 + T3 + T4 + T5 + T6 + T9 + T11). Not pushed or deployed.

## Flag
`POLICY_FIELDS_ENABLED=false` by default in `app/core/config.py` and `.env.example`.
- When `false`: `/api/grievances/{ref_no}/policy-questions` and `/api/grievances/{ref_no}/policy-answers` return `404`, and `policy_apply` does not run newly-sensitive masking.

## Changed
- `app/db/models.py` & migration `f4f3c7d1e205` (after `f4e2b6c9d104`): added `answers_json` and `asked_fields_json` to `grievances`.
- `app/services/policy_fields.py` (new):
  - Parses answers with `json.loads()` and validates `text` (nonempty after trim), `integer` (whole JSON number in `a..b`, rejecting booleans/floats), `boolean` (`true`/`false`), and `enum` (exact listed choice split on `|`).
  - Splits `required_fields` on `|` for active category/task(s); asks open cases only for missing or newly invalid answers (e.g. V4 narrowing `affected_sites` to `1..100`), tracking `(field_id, constraint)` in `asked_fields_json` so each question is asked once per complaint.
- `app/services/policy_apply.py`: when `POLICY_FIELDS_ENABLED=true`, activating a snapshot masks newly sensitive or identity-hiding cases (`identity_mask=True`, `SENSITIVE_HOLD`), closes open `FieldTask`s, rejects active `IncidentMember` duplicate links, and releases shared incident tokens (`release_incident_token`).
- `app/api/endpoints.py`, `tests/security/route_matrix.py`, `tests/security/test_authorization_matrix.py`: added `GET /api/grievances/{ref_no}/policy-questions` and `POST /api/grievances/{ref_no}/policy-answers` (guarded by `POLICY_FIELDS_ENABLED`), and included `policy_questions` in `GET /api/grievances/{ref_no}` when enabled.
- `tests/test_t7_policy_fields_and_masking.py`: 3 tests covering V2 `landmark` question, ask-once behaviour, JSON type validation, V4 `affected_sites` narrowing, V3 newly sensitive case masking + unlinking + token release, and migration upgrade/downgrade.

## Tests (SQLite, Windows, Python 3.12.10)
- `tests/test_t7_policy_fields_and_masking.py` + `tests/security/test_authorization_matrix.py`: **1147 passed, 0 failed, 91 skipped**.
- `alembic upgrade head` on an empty SQLite DB: verified (`f4f3c7d1e205 (head)`).

## Not tested
Full 166-file suite re-run after T7, PostgreSQL migrations/tests, live browser UI.
