# Account 2 notes: Docker Compose and nginx

## What I made
- `docker-compose.yml` (replaces the old one): db, redis, migrate, api (2 copies), scheduler, worker, nginx.
- `deploy/nginx.conf`: shares requests between both api copies, 12 MB uploads, real visitor IP headers, `X-Upstream`.
- `deploy/env.docker.example`: every setting you need, with PowerShell commands to create the secrets.

One addition to the plan: **api also waits for scheduler to be healthy.** Without this, a first start on an
empty database can crash (see "Changes needed from others", item 1).

## How to run (PowerShell, in the project folder)
You need Docker Desktop running, and Account 1's Dockerfile.

1. `Copy-Item deploy/env.docker.example .env`
   If you already have a `.env`, rename it first so you do not lose its keys.
2. `notepad .env` and fill SECRET_KEY, DATA_ENCRYPTION_KEY, ADMIN_PASSWORD, POSTGRES_PASSWORD.
   The command for each is written above it. Paste the command into PowerShell, then copy the result.
3. If you ran the old compose file before: `docker compose down --remove-orphans`
4. `docker compose up -d --build`
5. `docker compose ps -a`
   Expected: db, redis, api (two), scheduler and nginx are `healthy`; worker is `Up` (it has no healthcheck);
   migrate is `Exited (0)`. The first start can take a few minutes.
6. Open http://localhost:8080 and sign in at http://localhost:8080/staff with your ADMIN_USERNAME and ADMIN_PASSWORD.

The database starts empty: this file uses a new volume, so data from the old setup is not copied.
(The old data is not deleted.)

If something fails: `docker compose logs migrate` or `docker compose logs api`.

## Matched to Account 1's notes
- api and scheduler now use the healthcheck built into the image. So the image must keep its `HEALTHCHECK`,
  or `api` and `nginx` will not start.
- worker and migrate have the healthcheck turned off.
- Only migrate has `build: .`, every service has its own command, and no volume covers `/srv`.
- I have Account 1's notes, not the new Dockerfile, so these two have not been run together.
- Account 1 found the same `prestart.py` crash and suggests the same two-line fix (item 1 below).

## Tests
**Which copy answered** (run 4 to 6 times):

    curl.exe -s -D - -o NUL http://localhost:8080/api/health

Expected: `HTTP/1.1 200 OK` and `X-Upstream: 172.28.x.x:8000`, with two different addresses over several tries.

**Match addresses to copies:**

    docker ps --filter name=shikayat-sarathi-api --format "{{.Names}}" | ForEach-Object { "$_ " + (docker inspect $_ --format "{{range .NetworkSettings.Networks}}{{.IPAddress}}{{end}}") }

**Stop one copy:**

    docker stop shikayat-sarathi-api-1
    1..10 | ForEach-Object { curl.exe -s -o NUL -w "%{http_code} " http://localhost:8080/api/health }

Expected: ten times `200`. A request just after the stop may take about 2 seconds, and `X-Upstream` may
list two addresses (the first did not answer, the second did).

**Recreate a copy:**

    docker rm -f shikayat-sarathi-api-1
    docker compose up -d --no-deps api

Wait until `docker compose ps` shows it healthy, plus about 5 seconds. Both addresses should answer again.

**Scheduler and worker:** `docker compose logs scheduler worker` should show no tracebacks.

**Stop everything:** `docker compose down` (keeps data). `docker compose down -v` DELETES the database.

After editing `deploy/nginx.conf`: `docker compose restart nginx`.

## What I tested, without Docker
- `docker compose config` (v2.32.4) accepts the file, and fails with a clear message if POSTGRES_PASSWORD is empty.
- nginx 1.28.0 with this config (only DNS address and port changed, using a stand-in DNS server):
  both copies used; one killed, requests (GET and POST) still 200; a removed and a new address picked up;
  a made-up `X-Forwarded-For` was overwritten; 11 MB upload passed, 13 MB got 413.
- The app with `ENV=prod` on PostgreSQL 16 and Redis, from an empty database, behind that nginx:
  migrate, scheduler, two api processes and worker started, so the prod startup checks accepted the settings.
  Admin sign-in worked, a token worked on both copies, CORS allowed http://localhost:8080, and rate-limit keys
  appeared in Redis.
- The four secret commands, in PowerShell 7.4 on Linux.

## What I could NOT test
- Anything inside Docker: building the image, `docker compose up`, start order, healthchecks, restart
  policies, the volume, the subnet, Docker's real DNS, or the Tests section above. Please run those.
- Windows PowerShell 5.1 (I only had 7.4). The commands use basic .NET calls, so I expect them to work.
- A dead address that stays silent (my stand-in failed at once, so the 2-second timeout was not exercised).
- Filing a complaint or uploading a photo through the whole stack, and Kubernetes.

## Good to know
- On Docker Desktop the app may see a Docker address instead of your real IP, so visitors who are not signed
  in can share one rate limit. Fine for a local demo. Check this on a real server.
- If port 8080 is busy, stop the other program. Changing the port also means changing ALLOWED_ORIGINS.
- `DATA_ENCRYPTION_KEY`: keep a backup. A new key cannot read old complaints.

## Changes needed from others (I did not make these)
1. **Owner of `scripts/prestart.py` (important, also matters for Kubernetes).** The `ag_*` tables are not
   created by migrate, so several web processes create them at once and one crashes with
   `duplicate key ... pg_type_typname_nsp_index`. In the `if __name__ == "__main__":` block, add before `init_db()`:

       from app.agents.loader import import_models
       import_models()

   I tried this on a throwaway copy: prestart succeeded and created 9 `ag_` tables. The Compose workaround can stay.
2. **Account 1 (Dockerfile):** do not add an `ENTRYPOINT` (Compose supplies the commands), and keep `python` on
   the PATH (healthchecks use it).
3. **Owner of `DEPLOY.md`:** Option A is out of date. Use `deploy/env.docker.example`, port 8080, and service
   `api` (there is no `web` any more).
4. **Owner of the classifier / requirements (FYI):** startup warns that the saved model was built with
   scikit-learn 1.9.1, while `requirements.txt` pins 1.10.0.
