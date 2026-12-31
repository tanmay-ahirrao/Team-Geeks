# Baseline: v27.1 test run (Phase A)

Environment: Python 3.12.3, FastAPI 0.168.3, Starlette 1.11.1, 1 CPU core. A single `pytest -n 4` run does not finish inside the 300 s tool limit on this machine, so the suite was run in three parts (all `-n 2`, `-p no:cacheprovider`).

| Part | Command scope | Result | Time |
|---|---|---|---|
| 1 | first 31 files of `tests/test_*.py` (alphabetical) | 408 passed | 124 s |
| 2 | last 28 files of `tests/test_*.py` | 465 passed, 1 failed | 126 s |
| 3 | `tests/agents/` | 349 passed | 23 s |
| Total | | 1,222 passed, 1 failed (1,223 tests) | |

Failures and flaky tests
- `tests/test_similar_translate_tts.py::test_not_the_same_issue_hides_it_for_that_citizen`: failed in part 2 under `-n 2`, passes when run alone (matches your note).
- `tests/test_api_flow.py::test_audit_logs_recorded`: passed in part 1, failed under `-n 4` (first attempt), and **also fails when run alone** on v27.1 (`'confirm_and_submit' in []`). It passes when the whole `test_api_flow.py` file runs, so it depends on earlier tests in that file writing audit rows. This differs from your brief ("passes alone"). Cause: test order dependence, not an app bug.

Not measured: wall time of one `-n 4` run (it exceeded 295 s here).
