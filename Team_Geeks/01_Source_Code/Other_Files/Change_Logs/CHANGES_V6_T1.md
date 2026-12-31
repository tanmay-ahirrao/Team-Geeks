# v6 Track 1: accounts, roles, hierarchy, separate logins

## Upgrade steps
Back up the database first.

- **Database already managed by Alembic:** `alembic upgrade head`
- **Database created by starting the app (no `alembic_version` table), such as a local SQLite file:**
  `alembic stamp f4f8d2a3c106` then `alembic upgrade head`.
  Starting the new code without this fails, because `users.reports_to` is missing.
  Use the stamp command only on a database that is at the v5 schema.
- **Then, as admin (`/admin` > Users):** create the seniors and give every converted junior a senior. They can work
  before that, but any change to their role, department or active state needs one.
- **Downgrade:** `alembic downgrade f4f8d2a3c106`. Converted accounts get their old role back. Accounts created later
  as JUNIOR/SENIOR become OFFICER/SUPERVISOR. Reporting lines are lost.

New revision: `a6d1c3e8b502` (parent `f4f8d2a3c106`). It adds `users.reports_to` and a small `user_role_history`
table used only by the downgrade.

## Demo logins (needs DEMO_MODE=true, ENV=dev, same computer)
| Sign-in page | Usernames | Password |
|---|---|---|
| /junior | `officer`, `GOV-PWD-001` (D001), `GOV-WSD-002` (D002), `junior-d003` ... `junior-d020` | `Officer@12345` |
| /senior | `senior1` ... `senior4` | `Officer@12345` |
| /admin | `admin` | `Admin@12345` |
| / | `citizen` | `Citizen@12345` |

## Behaviour changes to know
- `POST /api/auth/login`, `/login/verify`, `/login/resend`, `/email/request` and `/email/verify` need `portal`.
  `/register` does not (it only ever creates a citizen).
- SENIOR can use only its own account routes (`SENIOR_ALLOWED_PATHS` in `app/core/roles.py`). Track 2 opens more.
- Task deadline override is ADMIN only until Track 2. Former supervisors lose it for now.
- Admin API: a junior needs a department and an active senior; a worker needs a department; a senior takes none.
  Disabling or demoting a senior clears `reports_to` on their already-disabled juniors.
- `/officer` and `/staff` are a chooser for Junior and Senior. Admins use `/admin`. The citizen page's staff link
  leads to the chooser, and staff can no longer sign in on the citizen page.

## For later tracks
- Escalation picks a senior as before (same department if set, else the first one). It does **not** follow
  `reports_to`. The demo now has seniors, so with escalation on, `assigned_to` changes to a senior's name.
- The two old senior levels now reach the same account.
- The demo-password safety cleanup can disable a demo senior without moving juniors who report to them.
- Some new admin-screen labels have no Marathi or Hindi translation.

## Test results (pytest, three chunks because of a time limit)
| | Passed | Failed | Skipped |
|---|---|---|---|
| Before | 3941 | 2 | 106 |
| After | 3989 | 2 | 106 |

48 new tests are in `tests/test_v6_t1_accounts.py`. The same two tests fail before and after:
`test_duplicate_suggestions_order.py::test_intake_confirm_keeps_tokens_separate_until_approval_and_same_citizen_does_not_inflate`
and `test_worker.py::test_alembic_e097870440d7_upgrade_with_legacy_duplicates`.

Also checked by hand: headless browser sign-in on /junior, /senior and /admin; the citizen page sends portal=citizen; create, move and disable a junior on
the admin screen; upgrade of a SQLite database created by v5 using the stamp steps above.

## Not verified
- PostgreSQL (migration and the senior row lock were only run on SQLite).
- Edit of role/department/password through the browser form; phone-size layout; a real worker signing in on /worker.
- Real email delivery of sign-in codes.
- Edited helper, load-test, audit and `.mjs` scripts, and `frontend/` (old React source): not run or built.
- `scripts/track2_check.mjs` still expects the old staff hand-off from the citizen page. Not updated.

## Fixed afterwards: the two tests that failed before this track
- `test_worker.py` upgrade test: inserted a row with today's model into an old schema. It now uses plain SQL.
- `test_duplicate_suggestions_order.py`: expected the optional E5 ranker. It now expects `e5_pattern` only when
  that model loads, and `current` otherwise. The E5 ordering itself is still untested here.

Both test files were rerun (16 passed, 1 skipped). The full suite was not rerun after this test-only change.

## Old tests changed (65)
| File | Why |
|---|---|
| `tests/agents/assessor/test_assessor.py` | sign-in sends portal=citizen |
| `tests/agents/duplicate/test_duplicate.py` | login calls send portal and/or OFFICER became JUNIOR (juniors created through the API get a senior) |
| `tests/agents/runtime/test_runtime_api_and_units.py` | login calls send portal and/or OFFICER became JUNIOR (juniors created through the API get a senior) |
| `tests/agents/wiring/test_wiring.py` | login calls send portal and/or OFFICER became JUNIOR (juniors created through the API get a senior) |
| `tests/security/conftest_world.py` | portal; role rename; the no-department junior is written to the database because the admin API now refuses it |
| `tests/security/route_matrix.py` | role names; deadline-override routes are ADMIN only; new pages /junior /senior /admin /officer |
| `tests/security/test_authorization_matrix.py` | login calls send portal and/or OFFICER became JUNIOR (juniors created through the API get a senior) |
| `tests/security/test_core_hardening.py` | login calls send portal and/or OFFICER became JUNIOR (juniors created through the API get a senior) |
| `tests/security/test_demo_repair.py` | login calls send portal and/or OFFICER became JUNIOR (juniors created through the API get a senior) |
| `tests/security/test_rate_limits.py` | portal; mfa token now carries the portal; role rename |
| `tests/security/test_session_routes.py` | login calls send portal and/or OFFICER became JUNIOR (juniors created through the API get a senior) |
| `tests/test_api_flow.py` | login calls send portal and/or OFFICER became JUNIOR (juniors created through the API get a senior) |
| `tests/test_auto_resolve.py` | login calls send portal and/or OFFICER became JUNIOR (juniors created through the API get a senior) |
| `tests/test_case_export.py` | audit actor prefix is JUNIOR: |
| `tests/test_case_search.py` | login calls send portal and/or OFFICER became JUNIOR (juniors created through the API get a senior) |
| `tests/test_case_view.py` | login calls send portal and/or OFFICER became JUNIOR (juniors created through the API get a senior) |
| `tests/test_citizen_welcome.py` | login calls send portal and/or OFFICER became JUNIOR (juniors created through the API get a senior) |
| `tests/test_cross_category_grouping.py` | login calls send portal and/or OFFICER became JUNIOR (juniors created through the API get a senior) |
| `tests/test_csv_exports.py` | login calls send portal and/or OFFICER became JUNIOR (juniors created through the API get a senior) |
| `tests/test_demo_passwords.py` | login calls send portal and/or OFFICER became JUNIOR (juniors created through the API get a senior) |
| `tests/test_department_leaks.py` | login calls send portal and/or OFFICER became JUNIOR (juniors created through the API get a senior) |
| `tests/test_department_permissions.py` | portal; role rename; juniors need a senior; no-department junior written directly |
| `tests/test_department_routing.py` | login calls send portal and/or OFFICER became JUNIOR (juniors created through the API get a senior) |
| `tests/test_dup_ai.py` | login calls send portal and/or OFFICER became JUNIOR (juniors created through the API get a senior) |
| `tests/test_duplicate_suggestions_order.py` | login calls send portal and/or OFFICER became JUNIOR (juniors created through the API get a senior) |
| `tests/test_email_login.py` | citizen email sign-in sends portal=citizen |
| `tests/test_email_otp.py` | portal on login, verify and resend; role rename |
| `tests/test_field_languages.py` | login calls send portal and/or OFFICER became JUNIOR (juniors created through the API get a senior) |
| `tests/test_field_work.py` | login calls send portal and/or OFFICER became JUNIOR (juniors created through the API get a senior) |
| `tests/test_free_features.py` | login calls send portal and/or OFFICER became JUNIOR (juniors created through the API get a senior) |
| `tests/test_geo_features.py` | login calls send portal and/or OFFICER became JUNIOR (juniors created through the API get a senior) |
| `tests/test_hybrid_token.py` | login calls send portal and/or OFFICER became JUNIOR (juniors created through the API get a senior) |
| `tests/test_image_and_tokens.py` | login calls send portal and/or OFFICER became JUNIOR (juniors created through the API get a senior) |
| `tests/test_learned_routes.py` | login calls send portal and/or OFFICER became JUNIOR (juniors created through the API get a senior) |
| `tests/test_location_capture.py` | login calls send portal and/or OFFICER became JUNIOR (juniors created through the API get a senior) |
| `tests/test_officer_and_recurrence.py` | login calls send portal and/or OFFICER became JUNIOR (juniors created through the API get a senior) |
| `tests/test_photo_evidence.py` | login calls send portal and/or OFFICER became JUNIOR (juniors created through the API get a senior) |
| `tests/test_pilot.py` | portal on login and citizen email sign-in |
| `tests/test_policy_versions.py` | login calls send portal and/or OFFICER became JUNIOR (juniors created through the API get a senior) |
| `tests/test_postgres_safety.py` | login calls send portal and/or OFFICER became JUNIOR (juniors created through the API get a senior) |
| `tests/test_quality_privacy.py` | login calls send portal and/or OFFICER became JUNIOR (juniors created through the API get a senior) |
| `tests/test_queue_ranking.py` | login calls send portal and/or OFFICER became JUNIOR (juniors created through the API get a senior) |
| `tests/test_rag_evidence.py` | login calls send portal and/or OFFICER became JUNIOR (juniors created through the API get a senior) |
| `tests/test_silent_citizens.py` | login calls send portal and/or OFFICER became JUNIOR (juniors created through the API get a senior) |
| `tests/test_similar_translate_tts.py` | login calls send portal and/or OFFICER became JUNIOR (juniors created through the API get a senior) |
| `tests/test_staff_heat.py` | login calls send portal and/or OFFICER became JUNIOR (juniors created through the API get a senior) |
| `tests/test_staff_heat_ui.py` | tab list key is JUNIOR |
| `tests/test_staff_queue_filters.py` | login calls send portal and/or OFFICER became JUNIOR (juniors created through the API get a senior) |
| `tests/test_t12_recurring_hotspots.py` | login calls send portal and/or OFFICER became JUNIOR (juniors created through the API get a senior) |
| `tests/test_t2_task_truth.py` | login calls send portal and/or OFFICER became JUNIOR (juniors created through the API get a senior) |
| `tests/test_t3_multi_category.py` | login calls send portal and/or OFFICER became JUNIOR (juniors created through the API get a senior) |
| `tests/test_t4_share_forward_deps.py` | role rename, including the JUNIOR: actor prefix |
| `tests/test_t6_policy_apply.py` | login calls send portal and/or OFFICER became JUNIOR (juniors created through the API get a senior) |
| `tests/test_t8_escalation.py` | SUPERVISOR and SENIOR_OFFICER are one SENIOR role, so both escalation levels now notify the same account |
| `tests/test_token_department.py` | login calls send portal and/or OFFICER became JUNIOR (juniors created through the API get a senior) |
| `tests/test_track3_account.py` | login calls send portal and/or OFFICER became JUNIOR (juniors created through the API get a senior) |
| `tests/test_track6_audit_actor.py` | login calls send portal and/or OFFICER became JUNIOR (juniors created through the API get a senior) |
| `tests/test_track7_sentiment.py` | login calls send portal and/or OFFICER became JUNIOR (juniors created through the API get a senior) |
| `tests/test_track8_errors.py` | /staff is now the chooser, not the staff desk |
| `tests/test_track_e.py` | login calls send portal and/or OFFICER became JUNIOR (juniors created through the API get a senior) |
| `tests/test_unapproved_join.py` | login calls send portal and/or OFFICER became JUNIOR (juniors created through the API get a senior) |
| `tests/test_v14_extras.py` | login calls send portal and/or OFFICER became JUNIOR (juniors created through the API get a senior) |
| `tests/test_v18_safety_model.py` | login calls send portal and/or OFFICER became JUNIOR (juniors created through the API get a senior) |
| `tests/test_voice_codes_and_tts_compat.py` | login calls send portal and/or OFFICER became JUNIOR (juniors created through the API get a senior) |
| `tests/test_voice_location.py` | login calls send portal and/or OFFICER became JUNIOR (juniors created through the API get a senior) |

New test files: `tests/test_v6_t1_accounts.py`, `tests/account_helpers.py`.

## Source files changed (68)
New: `app/core/roles.py`, `app/services/accounts.py`, `app/static/staff_chooser.html`,
`alembic/versions/a6d1c3e8b502_junior_senior_roles.py`.

Changed:
- `app/agents/assessor/api.py`
- `app/agents/copilot/adapter.py`
- `app/agents/duplicate/api.py`
- `app/agents/insight/adapter.py`
- `app/agents/runtime/api.py`
- `app/api/account.py`
- `app/api/account_self.py`
- `app/api/case_view.py`
- `app/api/chart_stats.py`
- `app/api/dup_ai.py`
- `app/api/email_login.py`
- `app/api/endpoints.py`
- `app/api/extras.py`
- `app/api/field.py`
- `app/api/learning.py`
- `app/api/otp.py`
- `app/api/policy.py`
- `app/api/quality.py`
- `app/api/queue.py`
- `app/core/security.py`
- `app/db/models.py`
- `app/db/session.py`
- `app/main.py`
- `app/services/action_agent.py`
- `app/services/case_query.py`
- `app/services/demo_trace.py`
- `app/services/email_otp.py`
- `app/services/escalation.py`
- `app/services/field_work.py`
- `app/services/photo_evidence.py`
- `app/services/queue_ranking.py`
- `app/services/staff_scope.py`
- `app/services/tasks.py`
- `app/static/app/js/email-login.js`
- `app/static/app/js/welcome.js`
- `app/static/app/sw.js`
- `app/static/pages/html/privacy.en.html`
- `app/static/pages/html/privacy.hi.html`
- `app/static/pages/html/privacy.mr.html`
- `app/static/pages/js/pages-content.js`
- `app/static/staff.html`
- `app/static/staff_app.js`
- `app/static/staff_i18n.js`
- `app/static/staff_plugins/agent_activity.js`
- `app/static/staff_plugins/urgency.js`
- `app/static/staff_ui.css`
- `app/static/staff_ui.js`
- `app/static/worker.html`
- `app/static/worker.js`
- `app/static/worker_ui.css`
- `docs/track8/NATIVE_REVIEW.md`
- `eval/audit/consistency.py`
- `eval/audit/perf.py`
- `eval/audit/phone_seed.py`
- `frontend/src/components/AuthSheet.tsx`
- `loadtest/locustfile.py`
- `scripts/check_languages.py`
- `scripts/check_voice.py`
- `scripts/demo_all_extensions.py`
- `scripts/security_browser.mjs`
- `scripts/security_check.py`
- `scripts/track3_settings_e2e.js`
- `scripts/track7_flows.mjs`
- `scripts/track7_shots.mjs`
- `scripts/track8_content.py`
- `scripts/ui_check_officer_map.py`
- `scripts/ui_check_otp.py`
- `scripts/ui_check_quality.py`
