# v40.11 = v40.10 + the two order-dependent test failures

Two test files changed. No app code, migration or package. No assertion changed, no retry or skip added.

- `tests/test_worker.py::test_queue_health_metrics_in_ready_and_admin`: earlier tests left jobs queued. In a long
  run they aged past 120 s and `/api/ready` correctly answered 503. The test now clears pending jobs first.
- `tests/agents/copilot/test_copilot.py::test_api_roles_scope_and_run`: an earlier app import left
  `current_user` wired (401 instead of 503). The test now resets the ports first.

Each failure was reproduced on demand before the fix and passes after it.

Full suite, SQLite, offline, Python 3.12.3, two batches, run twice: 3,463 passed, 0 failed, 100 skipped each time.

Not tested: PostgreSQL, live Sarvam or Langfuse, Docker, browser, phone.
