# v34: cheaper sign-up under load

Base: v33. No schema change, no migration, no new flag.

## Cause and fix
The CPU was saturated. `create_token` checked for published demo passwords by running PBKDF2 three times, on top of
the one hash for the new password. `register` now compares the typed password with the demo list, as `login` already
does. The password hash itself (200,000 iterations) is unchanged.

Changed: `app/api/endpoints.py` (one line). Added: `tests/test_register_hash_cost.py` (2 tests).

## Load test
1 Xeon core at 2.30 GHz, 4 GB RAM. PostgreSQL 16 (250 connections), 4 gunicorn processes, 1 worker, fake AI with 1.5 s
delay, Locust (`scripts/proof/locustfile.py`, 3 complaints per user) on the same machine. No nginx, rate limits lifted.

| Users, 10 new per second | Submit p95 before | Submit p95 after | Failures before / after | Accepted / saved after |
|---|---|---|---|---|
| 50 | 3.5 s | 0.40 s | 0 / 0 | 150 / 150 |
| 200 | 19.8 s, 20.5 s (profiler on) | 0.56 s, 1.63 s, 1.67 s | 0 / 0 | 600 / 600 |
| 500 | 60 s | 0.48 s, 0.52 s | 242 sign-ups and 130 submits / 0 | 1500 / 1500 |

Before the fix: 50 users 150 accepted, 150 saved; 500 users 644 accepted, 649 saved.

**Target not reliably met:** two of three 200-user runs were above 1 s.

## Still broken
- 500 users arriving within 10 seconds: p95 60 s, 113 sign-ups and 567 of 1139 submits failed, 572 accepted but 615
  saved. The database connection pool ran out. Suspected, not confirmed: `direct_submit_grievance` is `async def` and
  does blocking database work.
- Database errors during sign-in checks can appear as 401 (see `NOTES_5.md`).
- The single worker falls behind: 1492 jobs still pending at the end of a 500-user run.

## Tests
| Full run | Passed | Failed | Skipped |
|---|---|---|---|
| SQLite | 3088 | 0 | 100 |
| PostgreSQL 16 | 3092 | 0 | 96 |

Run file by file because of a command time limit. Secret scan passes. Not tested: Docker, Kubernetes, nginx, a browser,
live outside services, the GitHub Actions run.
