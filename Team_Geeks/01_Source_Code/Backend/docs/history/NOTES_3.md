# NOTES 3: database, tests, and running several copies

## What I did
1. **The Postgres tests were not testing Postgres.** `tests/conftest.py` always switched to SQLite. It now uses
   Postgres when you set `TEST_DATABASE_URL`.
2. **Fixed the 22 failures and 3 errors seen on real Postgres.** They were test data problems (made-up
   departments, rows deleted in the wrong order).
3. **Fixed crashes at startup.** When several processes started together, some crashed (9 of 15 tries).
   They now take turns (0 of 15).
4. **Added a missing migration** for 6 tables (`alembic/versions/e1987d5ecc5e_...`). It skips tables you
   already have, so it is safe on an existing database.
5. **Fixed two "500" errors:** a very long `language` value, and an invisible NUL character in text.
6. **Fixed job ownership:** one worker could take back a job that another worker held.
7. **Fixed possible double messages:** two processes could send the same notification.

| Test run | Passed | Failed | Errors | Skipped |
|---|---|---|---|---|
| SQLite before | 2837 | 0 | 0 | 98 |
| SQLite after | 2840 | 0 | 0 | 100 |
| Postgres 16 before | 2817 | 22 | 3 | 96 |
| Postgres 16 after | 2844 | 0 | 0 | 96 |

I ran the tests in 3 parts (my machine stops a command after 5 minutes), not in one go.
The "before" Postgres run is the old code plus only the switch from point 1.

## How to test (Mac or Linux terminal, in the project folder)
These Docker commands are written for you; I did **not** run them.

**Step 1.** Copy the files from the zip into your project, keeping the folders.

**Step 2.** Start a throwaway database:

    export PGPASSWORD=localtest
    docker run -d --name sarathi-testdb -e POSTGRES_PASSWORD="$PGPASSWORD" -e POSTGRES_DB=grievance_test -p 5433:5432 postgres:16-alpine
    sleep 10
    docker exec sarathi-testdb createdb -U postgres extra_test
    docker exec sarathi-testdb createdb -U postgres migrate_check

**Step 3.** Install (needs Python 3.12):

    python3.12 -m venv .venv
    source .venv/bin/activate
    pip install -r requirements.txt

**Step 4.** Test on SQLite:

    python -m pytest tests -q

Expected at the end: `2840 passed, 100 skipped`

**Step 5.** Test on Postgres. **This erases the test database**, so never point it at real data.

    export TEST_DATABASE_URL="postgresql+psycopg2://postgres@localhost:5433/grievance_test"
    export TEST_POSTGRES_URL="postgresql+psycopg2://postgres@localhost:5433/extra_test"
    python -m pytest tests -q

Expected: `2844 passed, 96 skipped`

**Step 6.** Check the migrations:

    export DATABASE_URL="postgresql+psycopg2://postgres@localhost:5433/migrate_check"
    alembic upgrade head
    alembic check

Expected last line: `No new upgrade operations detected.`

**Step 7.** Clean up:

    unset TEST_DATABASE_URL TEST_POSTGRES_URL DATABASE_URL PGPASSWORD
    docker rm -f sarathi-testdb

## What I ran without Docker
Real Postgres 16 and Redis, 2 API copies, 1 scheduler, 1 worker:
- All 3 web copies were healthy.
- A login and complaint made on copy 1 could be read on copy 2.
- The worker finished the job on the first try.
- A waiting notification stayed `PENDING` with only API copies, and was `SENT` once the scheduler started.
- Separately: 4 workers, 200 jobs, each job taken exactly once.

## What I could NOT test
- Docker, Docker Compose, Kubernetes, nginx.
- That rate limits are really shared through Redis.
- Real email sending or the Sarvam AI service.
- Heavy load.

## Changes needed from others (I did not make them)
1. **CI (`.github/workflows/ci.yml`), job `postgres`:** set `POSTGRES_DB: grievance_test`, and replace the
   `DATABASE_URL` line with
   `TEST_DATABASE_URL: postgresql://postgres:postgres@localhost:5432/grievance_test`.
   Until then, that job still tests SQLite. After one green run, remove `continue-on-error: true`.
2. **Compose and Kubernetes:** set `SCHEDULER_LEADER=false` on `api` and `worker`. The default is `true`.
   Keep the scheduler at exactly 1 copy with `WEB_CONCURRENCY=1`.
3. **DEPLOY.md:** the "Scheduler started" message did not show in the gunicorn log, so do not use it as a check.

## Known issues I did not fix
- A job that runs longer than 5 minutes (`WORKER_LOCK_TIMEOUT_SECONDS`) can be picked up by a second worker.
  The first one can no longer overwrite the job status, but its processing may already be saved.
- The admin "run scheduler cycle" action can collide with the scheduler and show an error.
- Each process keeps its own: voice error list, location lookup cache and its speed limit, AI model limits.
- Two agent features (incident, insight) still create their own small tables on first use.

## Looked at, no problem found
- Search index: built from fixed history data in each process.
- Learned routes: its cache is rebuilt when the database data changes.
- Chat history: sent by the browser each time.
- Ticket numbers: random, and the database refuses repeats.
