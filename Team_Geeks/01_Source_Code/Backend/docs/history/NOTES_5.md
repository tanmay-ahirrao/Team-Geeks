# NOTES 5: load test, failover demos, local deploy guide (Account 5)

## Read this first
- **I did not run Docker Compose or Kubernetes.** Image downloads were blocked where I worked.
- I ran the real app code directly on Linux (PostgreSQL 16, Redis, nginx, gunicorn, worker: 2 api + 1 scheduler + 1 worker, `ENV=prod`, no Sarvam key). The demo scripts used **fake** `docker` and `kubectl` commands pointing at that setup. So the logic is tested, the real Docker and Kubernetes commands are not.
- Three problems in other people's files need fixing before the demo. See "Changes needed from others".

## Update: address and settings file
- Kubernetes now uses http://localhost:8080, the same as Compose (guide and both scripts changed). Run only one of the two at a time.
- The guide now creates `.env` from `deploy/env.docker.example`. That file was not in the zip I received, so I have not seen what is in it.
- The measurements below were taken before this change. Only the address defaults and the guide changed, and I did not rerun the tests.

## What I made
| File | What it does |
|---|---|
| `scripts/proof/locustfile.py` | Test users sign up and file complaints |
| `scripts/proof/run_loadtest.py` | Runs 50, 200, 500 users and compares tickets with database rows |
| `scripts/proof/requirements-proof.txt` | Installs Locust |
| `scripts/proof/compose.loadtest.yml` | Test-only raised limits (not used unless you name it) |
| `scripts/proof/common.ps1`, `failover-compose.ps1`, `failover-k8s.ps1` | Failover demos |
| `docs/DEPLOY_LOCAL.md` | Setup, officer account, load test, 3-minute demo, limitations |

## How to test
Do this after the other accounts' files are merged.

**Step 1.** Unzip into the project folder. Follow sections 1 to 3 of `docs/DEPLOY_LOCAL.md`.
Expected from `Invoke-RestMethod http://localhost:8080/api/health`: `status: ok`.

**Step 2.** Failover demos (do these before the load test):
```powershell
powershell -ExecutionPolicy Bypass -File scripts\proof\failover-compose.ps1
```
Expected lines (ticket numbers will differ):
```
Accepted by the app: 7   Found in the database: 7
PASS: no accepted complaint was lost
Accepted by the app: 5   Found in the database: 5
PASS: no accepted complaint was lost
Jobs waiting in the database while the worker is off: 5
Jobs done: 5   sent to officer review: 0   still waiting: 0
PASS: the worker processed every complaint
```
For Kubernetes use `failover-k8s.ps1`. Expected: the same PASS lines.

**Step 3.** Load test: section 5 of the guide.
Expected: a table with 3 rows, `Failure rate % = 0.0` and `Match = yes`. If not, the script ends with exit code 1.

**Step 4.** Officer account: section 4 of the guide. Expected: the new officer can sign in at `/staff`.

## What I measured (on my test machine, not yours)
2 CPU cores, app and test users on the same machine, 3 complaints per user, one run each.

Database allowing **250** connections, app pool at default:
| Users | Submits | Failed | p95 submit | Accepted = DB rows |
|---|---|---|---|---|
| 50 | 150 | 0% | 0.4 s | 150 = 150 |
| 200 | 600 | 0% | 7.7 s | 600 = 600 |
| 500 | 1500 | 0% | 24 s | 1500 = 1500 |

Database at the normal **100** connections (separate single runs, fresh database):
| Users | Failed | p95 submit | Accepted = DB rows |
|---|---|---|---|
| 200 | 0% | 0.7 s | 600 = 600 |
| 500 | 0.2% (3 x "401") | 4.7 s | 1497 = 1497 |

Smaller app pool (`DB_POOL_SIZE=5`, `DB_MAX_OVERFLOW=10`). **Do not use this:**
| Users | Failed | p95 submit | Accepted vs DB rows |
|---|---|---|---|
| 50 | 0% | 0.5 s | 150 / 150 |
| 200 | 1.2% | 8.7 s | 593 / 594 |
| 500 | 56% | 60 s | 489 / 618 |

- p95 varied a lot between runs and I do not know all the reasons. **Do not quote my numbers.** Use yours.
- In all these runs, no ticket that the app confirmed was missing from the database. In the bad runs there were extra rows: saved, but the user never got the reply.
- The worker was still busy about 9 minutes after the 500-user submissions ended.

## Not tested
- Real `docker compose` containers, the Docker image, the project's nginx config, Kubernetes.
- The demo scripts in Windows PowerShell 5.1 (I used PowerShell 7.4 on Linux).
- The compose override against the real new `docker-compose.yml` (I checked the merge with a small stand-in file).
- The officer account steps and the demo screens by clicking in a browser (written from the code).
- AI features (no key, on purpose).

## Changes needed from others (I did not edit these)

**1. Compose and Kubernetes owners: database connections.**
Each app process may open up to 30 connections. 4 api + 1 scheduler + 1 worker = up to 180. PostgreSQL allows 100 by default, and I saw it refuse connections.
In `docker-compose.yml`, service `db`, add:
```yaml
    command: ["postgres", "-c", "max_connections=250"]
```
In Kubernetes, give the Postgres container `args: ["-c", "max_connections=250"]`.

**2. Backend owner: slow startup (`app/db/session.py`, `app/services/demo_repair.py`).**
In prod, every app process checks every user against 3 demo passwords at startup. With 751 users a restart took **190 seconds**. It also happens when gunicorn recycles a process.
Small fix: run this check only once, in `scripts/prestart.py`, not in every process. Note that the check is skipped above 2000 users, and `python -m scripts.disable_demo_accounts` covers that case.
Until then: Kubernetes owner, use a generous `startupProbe` so slow pods are not killed.

**3. Backend owner: errors under load.**
- `app/core/security.py`, `get_current_user`: any error, including a database failure, becomes "401 Invalid or expired session" and nothing is logged. A database error should be 500 or 503 and be logged.
- `app/api/endpoints.py`, `direct_submit_grievance` is `async def` but does blocking database work. While it waits for a connection, the whole process waits. This is why the small pool failed so badly. Changing it is riskier than item 1, so test well or leave it until after the freeze.

**4. Frontend owner (optional):** `SubmitForm.tsx` sends no `Idempotency-Key`, so pressing Submit again after a lost reply can create two tickets.

**5. nginx owner:** for the api upstream set `proxy_connect_timeout 2s;` so a stopped copy is skipped quickly. A restarted or recreated api container may get a new address; make sure nginx finds it (or run `docker compose restart nginx`). Do not add a strict `limit_req`, because all test users share one IP.

**6. Whoever owns `.dockerignore` / `.gitignore`:** add `scripts/proof/results/`.

**7. Kubernetes owner:** please confirm the database is `deployment/db` or `statefulset/db` with user and database `grievance`. If not, pass `-DbTarget` to the PowerShell script and `--k8s-db` to the load test.
