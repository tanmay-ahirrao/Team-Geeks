# v40.10 = v40.9 + PRD Track 10 (files, figures and README)

No app code, `app/static/`, migration or package changed.

## Changed
- `.env.example`: removed the local-embedding block (its files and settings do not exist in the code).
- `.env.example`: `SECRET_KEY=` is now commented out. Copying the example gave an empty key and every login
  returned HTTP 500. `ENV=prod` still requires a real key.
- `eval/REPORT.md` regenerated: intake 52/60 (86.7%), Hindi 9/12. The old file said 85% and 7/12.
- Removed `TEST_RECORDS_AND_SYSTEM_SUMMARY.md` (outdated).
- Moved change logs and notes to `docs/history/`; updated `DEPLOY.md`, `.secrets.baseline` and one test docstring.
- New, shorter `README.md`. The previous one is `docs/history/README_v40_9.md`.

## Tests (SQLite, offline, Python 3.12.3, two batches)
3,461 passed, 2 failed, 100 skipped: the same counts and the same two tests as v40.9 before these changes.
- `tests/agents/copilot/test_copilot.py::test_api_roles_scope_and_run`
- `tests/test_worker.py::test_queue_health_metrics_in_ready_and_admin`
Both files pass when run alone, so Track 9 did not remove every order-dependent failure.

## Demo check
`.env` copied from the example plus the four README settings: demo cases loaded with the expected statuses and
6 webhooks delivered to the built-in mock receiver.

## Not tested
PostgreSQL, live Sarvam or Langfuse, Docker, browser, phone.
