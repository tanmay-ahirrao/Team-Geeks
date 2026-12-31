# Deployment guide

## Accounts & panels
| Role | How created | Panel |
|---|---|---|
| Citizen | Self sign-up on the login page | File a complaint (AI chat/voice), My complaints (track, confirm, dispute) |
| Government Officer | Created by an Admin (can be tied to one department) | Queue (own department only), duplicate clusters, SLA alerts, status updates |
| Admin | Seeded from `ADMIN_USERNAME` / `ADMIN_PASSWORD` | Overview, all grievances + re-routing, users, SLA & bottlenecks, audit log |

Demo logins (local demo only: `DEMO_MODE=true`, `ENV=dev`, opened on the same computer): the published demo passwords are listed only in `app/core/demo.py` (developers). Anywhere else these passwords are refused, for any account.
**In prod these are not created** and the app refuses to start with a default secret/password.

## Option A - Docker on any VPS (simplest, full control)
```bash
cp .env.example .env     # fill SECRET_KEY, ADMIN_PASSWORD, POSTGRES_PASSWORD, ALLOWED_ORIGINS, SARVAM_API_KEY
docker compose up -d --build
```
Put Caddy or nginx in front for HTTPS (e.g. Caddy: `your-domain.in { reverse_proxy localhost:8000 }`), and set `TRUSTED_PROXIES` to the address the app sees the proxy as. With Docker and a proxy on the host this is usually the Docker network gateway (check the client address in the access log), not `127.0.0.1`.

## Option B - Render / Railway (managed, no server admin)
1. Push this folder to GitHub.
2. Create a **PostgreSQL** database; copy its internal URL into `DATABASE_URL`.
3. Create a **Web Service** from the repo, Docker runtime (it uses the `Dockerfile`).
4. Environment variables: `ENV=prod`, `SECRET_KEY`, `ADMIN_PASSWORD`, `ALLOWED_ORIGINS=https://<your-url>`, `DATABASE_URL`, `SARVAM_API_KEY`, `WEB_CONCURRENCY=4`.
5. Health check path: `/api/health`.
Use a plan that does not sleep when idle (free tiers pause and the first visitor waits ~30-60 s).

## Why it should hold up under many users
- Gunicorn with several Uvicorn workers; workers recycled periodically; 60 s hard timeout so a stuck AI call cannot freeze a worker.
- PostgreSQL with a connection pool (SQLite fallback runs in WAL mode for local dev only).
- Search index built once at startup and swapped atomically; seeding runs once before workers start.
- All list endpoints are paginated and indexed; no per-row queries in loops.
- Rate limits: per user on the whole API, per IP for visitors who are not signed in, a per-IP flood ceiling, per-user on AI endpoints, plus login/sign-up limits (see "Rate limits").
- `/api/health` (liveness) and `/api/ready` (DB check + queue depth & oldest pending age) for load balancers.
- Background complaint processing runs in a separate worker process (`python -m app.worker`), keeping API requests fast and free of heavy processing. Run one or more worker processes alongside the web server after `python -m scripts.prestart`.

## Rate limits
All values are per minute. Many people on one Wi-Fi, or behind one proxy, share an IP.

| Variable | Default | Counts |
|---|---|---|
| `RATE_LIMIT_PER_MIN` | 120 | API requests of one signed-in user (token signature and expiry verified) |
| `RATE_LIMIT_ANON_PER_MIN` | 600 | API requests without a valid token, per IP |
| `RATE_LIMIT_IP_CEILING_PER_MIN` | 6000 | all admitted API requests from one IP |
| `RATE_LIMIT_LOGIN_PER_MIN` | 120 | sign-in attempts, per IP |
| `RATE_LIMIT_LOGIN_FAILS_PER_MIN` | 30 | failed sign-ins, per IP, across all usernames. When reached, sign-in from that IP pauses |
| `RATE_LIMIT_REGISTER_PER_MIN` | 100 | sign-ups, per IP |
| `RATE_LIMIT_OTP_PER_MIN` | 10 | email-code calls of one user (verified session or sign-in token) |
| `RATE_LIMIT_OTP_IP_PER_MIN` | 200 | email-code calls from one IP |
| `RATE_LIMIT_OTP_FAILS_PER_MIN` | 10 | wrong codes from one IP, across all accounts; sign-in and address checks count separately |

The growing delay per username after repeated wrong passwords also still applies. `/api/health` and `/api/ready` are not limited.

`X-Forwarded-For` is read only when the direct peer is listed in `TRUSTED_PROXIES`. If a proxy on the same machine is used, set `TRUSTED_PROXIES=127.0.0.1`; without it every visitor appears to be the proxy.

Upgrading: an existing `.env` that has `RATE_LIMIT_LOGIN_PER_MIN=30` or `RATE_LIMIT_REGISTER_PER_MIN=30` overrides the new defaults, so change those lines.

## Known limits (be aware)
- Rate-limit counters are per worker process, so the effective limit is about `WEB_CONCURRENCY` x the configured value. For a strict global limit use Redis or the platform's/Cloudflare rate limiting.
- The periodic SLA/autonomy scan runs in one web process at a time: processes take a PostgreSQL advisory lock (a lock file on SQLite), and another takes over if the holder exits. With several web servers on one PostgreSQL database this still holds. A transaction-pooling proxy (such as PgBouncer in transaction mode) breaks session locks; connect directly. `SCHEDULER_LEADER=false` keeps a server out of the election.
- Notification channels default to `ConsoleProvider` (`EMAIL_SIMULATED` / `WHATSAPP_SIMULATED`) unless `SMTP_HOST` and `SMTP_FROM` are configured.
- The AI call (Sarvam) runs inside the request. If the AI provider is slow, those requests are slow; the rest of the site stays responsive. A job queue would be the next step for very large scale.
- Load test before the event: see `loadtest/README.md`.

## Frontend
The citizen app is plain HTML, CSS and JavaScript in `app/static/app/`. There is no build step: edit those files.
Routes: `/` = citizen app, `/staff` = officer & admin workspace.

## Backup and restore
Complaints, users and photos are all in PostgreSQL. `DATA_ENCRYPTION_KEY` is **not**: without it a restored database cannot show encrypted text, so store the key in a password manager, away from the dumps.

```bash
# back up (from the folder with docker-compose.yml); writes backups/grievance-<time>.dump
sh scripts/backup.sh
# restore: stop the app, replace the database contents, start again
docker compose stop web worker
sh scripts/restore.sh backups/grievance-<time>.dump
docker compose up -d web worker
```
Without Docker, set `PG_URL=postgresql://user:password@host:5432/grievance` for both scripts. Dumps hold personal data: keep them encrypted and off the server, and delete old ones on your retention schedule. Schedule the backup with cron, and try a restore into a spare database from time to time.

## Production checklist (Track 13)
The app refuses to start with `ENV=prod` unless all of these hold. Messages never print secret values.

| Variable | Requirement | How |
|---|---|---|
| `ENV` | exactly `prod` (a typo such as `production` is refused) | |
| `SECRET_KEY` | 32+ random characters, not the dev default | `python -c "import secrets;print(secrets.token_urlsafe(48))"` |
| `DATA_ENCRYPTION_KEY` | set (Fernet key). **If it is lost, encrypted fields cannot be read.** Back it up separately from the database | `python -c "from cryptography.fernet import Fernet;print(Fernet.generate_key().decode())"` |
| `ALLOWED_ORIGINS` | your https origin(s), comma separated, no `*` | |
| `DEMO_MODE` | false or unset | |
| `ADMIN_PASSWORD` | 10+ characters, not a published demo password | |
| `DATABASE_URL` | PostgreSQL (SQLite is refused) | |
| `STAFF_EMAIL_2FA` | if not `off`: `EMAIL_BACKEND=smtp`; if `required`: `ADMIN_EMAIL` too | |
| `TRUSTED_PROXIES` | IPs/CIDRs of your reverse proxy. Empty = `X-Forwarded-*` is ignored (then every request looks like it comes from the proxy and per-IP limits are shared by everyone) | |
| `REDIS_URL` | optional; shares rate limits and login delays between workers | |
| `MAX_BODY_BYTES` | default 12 MB; also set a body limit on the proxy | |

Secrets live in the host's environment or secret store, never in the repository or the image (`.dockerignore` excludes `.env`, databases and caches). To rotate `SECRET_KEY`: change it and restart; every signed-in user must sign in again. `DATA_ENCRYPTION_KEY` accepts several comma-separated Fernet keys (read in `app/core/crypto.py`): the first encrypts, all can decrypt. To rotate, put the new key first and keep the old ones; do not remove an old key while data encrypted with it exists. A re-encryption script was not looked for or tested here.
Run `python -m scripts.disable_demo_accounts` once on any database that was ever used in demo mode, then `python scripts/security_check.py https://your-domain --expect-prod`.

## Kubernetes
For local Kubernetes (k3d) steps, see docs/history/NOTES_4.md.
