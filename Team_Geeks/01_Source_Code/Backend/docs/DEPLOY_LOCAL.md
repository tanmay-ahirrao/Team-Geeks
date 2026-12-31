# Running Shikayat Sarathi on your own computer (demo guide)

All commands are for **Windows PowerShell**, typed from the project folder (the one with `docker-compose.yml`).

Browser address, for both Docker Compose and Kubernetes: **http://localhost:8080**

Both use the same port, so run only one at a time. Before starting Kubernetes, run `docker compose down`.

## 1. Install once
- Docker Desktop (start it and wait until it says it is running). For Kubernetes, also turn on Kubernetes in its settings.
- Python 3.11 or newer.

## 2. Make the settings file (once)
```powershell
Copy-Item deploy\env.docker.example .env
python -c "import secrets;print(secrets.token_urlsafe(48))"                        # SECRET_KEY
python -c "import base64,os;print(base64.urlsafe_b64encode(os.urandom(32)).decode())"  # DATA_ENCRYPTION_KEY
python -c "import secrets;print(secrets.token_hex(16))"                            # POSTGRES_PASSWORD
notepad .env
```
Check that `.env` has these lines, with your own values, and save:
```
ENV=prod
SECRET_KEY=<first output>
DATA_ENCRYPTION_KEY=<second output>
ADMIN_USERNAME=admin
ADMIN_PASSWORD=<your own password, 10 or more characters>
POSTGRES_PASSWORD=<third output>
ALLOWED_ORIGINS=http://localhost:8080
SARVAM_API_KEY=
WEB_CONCURRENCY=2
TRUSTED_PROXIES=172.28.0.0/16
DEMO_MODE=false
```
Never share or commit `.env`. If `DATA_ENCRYPTION_KEY` is lost, stored complaint text cannot be read again.

## 3. Start (Docker Compose)
```powershell
docker compose up -d --build
docker compose ps
Invoke-RestMethod http://localhost:8080/api/health
```
Expected: `db`, `redis`, `nginx`, `scheduler`, `worker` and two `api` containers are running, `migrate` has exited with code 0, and the last command shows `status: ok`.

Stop: `docker compose down`. Stop **and erase all data**: `docker compose down -v`.

For Kubernetes, deploy first with the Kubernetes instructions of this project. This guide assumes namespace `sarathi`, deployments `api` (2 pods) and `worker`.

## 4. Create the officer account
Demo logins do not work with `ENV=prod`. Create a real account:
1. Open http://localhost:8080/staff
2. Sign in with `ADMIN_USERNAME` and `ADMIN_PASSWORD` from `.env`.
3. Open the **Users** tab. The box is called **Create Officer / Account**.
4. Fill in a username (3 to 40 letters, digits, `_ . -`, for example `officer.pwd`), a full name, and a password of 8 or more characters.
5. Role: **Government Officer**.
6. Department: **D001 Public Works Department**. Do not leave "All Departments": an officer without a department is refused.
7. Press **Create Account**, sign out, and sign in as the new officer.

## 5. Load test (50, 200, 500 users)
Do this **before** preparing the demo, because it fills the database with test complaints.

Every test user has the same IP address, so two per-IP limits must be raised for the test:

| Setting | Normal default | During the test |
|---|---|---|
| `RATE_LIMIT_REGISTER_PER_MIN` | 100 | 5000 |
| `RATE_LIMIT_IP_CEILING_PER_MIN` | 6000 | 60000 |

The other limits are per signed-in user (120 requests and 20 complaint submissions per minute) and stay on.

**Docker Compose**
```powershell
python -m pip install -r scripts\proof\requirements-proof.txt
docker compose -f docker-compose.yml -f scripts/proof/compose.loadtest.yml up -d api
docker compose restart nginx
Invoke-RestMethod http://localhost:8080/api/health     # repeat until it says ok
python scripts\proof\run_loadtest.py
# UNDO the test settings and erase the test data (always do this)
docker compose down -v
docker compose up -d
```
`down -v` erases **all** data, so create the officer again (section 4). To undo the settings but keep the data, run `docker compose up -d api` and `docker compose restart nginx` instead, and expect a long wait (see the warning below).

**Kubernetes**
```powershell
kubectl set env deployment/api -n sarathi RATE_LIMIT_REGISTER_PER_MIN=5000 RATE_LIMIT_IP_CEILING_PER_MIN=60000
kubectl rollout status deployment/api -n sarathi
python scripts\proof\run_loadtest.py --target k8s
# UNDO (the minus sign at the end removes the setting)
kubectl set env deployment/api -n sarathi RATE_LIMIT_REGISTER_PER_MIN- RATE_LIMIT_IP_CEILING_PER_MIN-
kubectl rollout status deployment/api -n sarathi
```
If your Kubernetes files already set either value, run `kubectl apply` on them again after the undo.

The table is printed and saved in `scripts\proof\results\report.md`.
- **Failure rate**: share of submissions that did not return a ticket number.
- **p95 submit ms**: 95 out of 100 submissions were at least this fast.
- **Match = yes**: the tickets the app confirmed are exactly the rows in the database.

**Warning: restarts are slow after a load test.** At startup each api process checks every account against the demo passwords. With about 750 accounts a restart took about 3 minutes on the test machine. Use an empty database for the demo.

## 6. Failover demos
Run these on a database without load-test data, or the restarted api copy takes minutes to come back.
```powershell
# Docker Compose
powershell -ExecutionPolicy Bypass -File scripts\proof\failover-compose.ps1
# Kubernetes
powershell -ExecutionPolicy Bypass -File scripts\proof\failover-k8s.ps1
```
Add `-Demo api` or `-Demo worker` to run only one. Each demo ends with green `PASS` lines, or stops with a red error.
- **api**: one copy is stopped while complaints are being filed. Every accepted complaint must be in the database.
- **worker**: the worker is stopped, 5 complaints are filed and shown waiting in the database, then the worker starts and processes them.

## 7. Three-minute demo script
Replace every `<...>` with a number from **your** run. Do not quote a number you have not measured.

**Before:** app running, officer created, a citizen account signed up, three windows open (citizen, officer in a private window, PowerShell).

| Time | Show | Say |
|---|---|---|
| 0:00 to 0:20 | Home page | "Shikayat Sarathi takes a citizen's complaint and gets it to the right department." |
| 0:20 to 1:00 | Citizen: **Register a Grievance**, **Quick Form**, type "Deep pothole on the main road near Vazirabad causing accidents", submit | "The citizen gets a ticket number at once. Sorting happens in the background." |
| 1:00 to 1:30 | Officer: open the queue and the new ticket | "The officer sees it, with department and urgency, and can update the status." |
| 1:30 to 2:20 | PowerShell: `...\failover-compose.ps1 -Demo worker` | "I switch the background worker off. Citizens can still file. The work waits in the database, and nothing is lost when the worker returns." |
| 2:20 to 2:40 | Load test table | "With `<users>` test users, p95 submit time was `<p95>` ms, failure rate `<rate>` %, and accepted tickets matched database rows: `<yes/no>`." |
| 2:40 to 3:00 | Home page | "It runs as two api copies, a worker and a scheduler. Known limits: `<pick two from section 8>`." |

Use the **Quick Form**, not the AI chat: without a Sarvam key the chat runs without AI, and chat submissions do not go through the worker.

## 8. Known limitations
- **Single points of failure:** one database, one Redis, one nginx, one worker, one scheduler. Only the api has two copies.
- **A request that is running when an api copy dies can fail.** The citizen has to submit again.
- **Possible double tickets:** the Quick Form sends no request ID, so submitting again after a lost reply can create a second ticket.
- **AI chat submissions** (`/api/intake/confirm`) are processed inside the request, not by the worker. The failover demos do not cover them.
- **A worker that is killed in the middle of a job** leaves that job locked for up to 5 minutes before it is retried. The demo stops the worker normally.
- **One worker is slow under bursts.** Complaints are saved at once but sorted later. Measured on your computer: `<complaints per second>`.
- **Slow startup as accounts grow:** restarting takes longer with every account, up to 2000 accounts (above that the check is skipped). This also delays recovery after a failure.
- **Database connections:** with default settings a heavy load can use up all PostgreSQL connections. Affected users see "Invalid or expired session".
- **No AI without `SARVAM_API_KEY`:** speech, translation and AI chat are unavailable or simplified. This setup was chosen so that tests cost nothing.
- **Local only:** plain HTTP, no domain, no HTTPS.
- **Notifications** are simulated unless email (SMTP) is configured.
- **Photos are stored in the database**, so it grows quickly with many photos.
- **Load test numbers come from one computer** that runs both the app and the test users. They are not a capacity promise for a real server.

## 9. Results to fill in
| Users | Failure rate % | p95 submit ms | Tickets accepted | Database rows | Match |
|---|---|---|---|---|---|
| 50 | `<fill>` | `<fill>` | `<fill>` | `<fill>` | `<fill>` |
| 200 | `<fill>` | `<fill>` | `<fill>` | `<fill>` | `<fill>` |
| 500 | `<fill>` | `<fill>` | `<fill>` | `<fill>` | `<fill>` |

Computer used: `<CPU, RAM>`. Date: `<date>`.
