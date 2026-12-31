# v38: verification and fixes. No new features, no migration.

## Fixed
1. Queue CSV ignored the list's filters. Without a search it exported everything in scope; department and verdict
   filters were never applied. It now follows the list (the screen's button now respects Status and Overdue).
2. Phone: a long unbroken string (e.g. a link) in a complaint widened the officer/admin case screen to 647px.
3. Search: a one-word place typed in Hindi/Marathi now finds it written in English, and the reverse.

## Results
- Tests: 3206 passed, 0 failed, 100 skipped on SQLite and on PostgreSQL 16 (three batches each).
- List/total/sidebar/CSV and access audit (all flags on): 4037 checks, 0 failures on SQLite and PostgreSQL.
- Search set: dev 105/105. Kept-aside 91/102 (was 88), no wrong results. It is no longer blind for place names,
  because fix 3 was made after seeing its failure. The query files are unchanged.
- Phone (390px, Chromium, English): no sideways overflow on officer/admin tabs, one case screen, worker task list.

## Response times, PostgreSQL, 1 CPU, in-process, one request at a time
| Request (admin) | 10,000 | 50,000 |
|---|---|---|
| Department list | 0.07 s | 0.35 s |
| Search | 0.3-0.5 s | 1.9-2.4 s |
| Queue search | 0.5 s | 2.8 s |
| CSV export | 0.3-0.5 s | 2.3 s |
| Case detail | 0.14 s | 0.38 s |
| Hotspots (50k only) | - | 2.1 s |

Officer requests at 50,000 were under 0.5 s. Slowest SQL: department list query, 0.28 s. Search time is mostly
decrypting and matching text in Python, so an SQL index would not fix it.

## Still failing or not covered
- Search: "नळ गळती" misses 8 expected cases, "pipeline leakage" misses 3. Two-word place names are not matched across scripts.
- AI duplicate accuracy and delay: not measured (no key).
- Copilot test fails when all tests run in one process (seen in v36/v37; not rechecked).
- Not tested: real phones or Safari, Hindi/Marathi screen layout, every dialog, concurrent users, the real server,
  Docker, intake speed with 50,000 cases.

## Re-run (PowerShell)
    python -m eval.audit.consistency
    $env:DATABASE_URL="<URL of an empty PostgreSQL database>"; alembic upgrade head; python -m eval.audit.perf 10000
