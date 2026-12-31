# Shikayat Sarathi (Team Geeks, HackFusion 4.0)

Grievance redressal for Nanded district in Marathi, Hindi and English.

## The 7 extensions

- **1. Live policy and schema changes:** Versioned CSV snapshots applied while running; same case ID; invalid files rejected.
- **2. Prompt injection defence:** Complaint text is data; attempts are logged; permissions are checked in code.
- **3. Dependencies and hand-off loops:** Linked tasks with owner, deadline and status; A-B-A loop stops and alerts.
- **4. Field verification:** Photo reuse, crop, blur, location and time checks; a human decides.
- **5. Silent citizens and connectivity:** Offline queue, idempotent retry, reminders; silence is never consent.
- **6. Recurring hotspots:** Separates repeated incidents from many reports of one; cites cases.
- **7. Reopening and escalation:** Dispute or missed SLA moves the case up one level under one ID.

## Technology

Python 3.12, FastAPI, SQLAlchemy, Alembic, SQLite or PostgreSQL, scikit-learn, OpenCV, vanilla JS web app.

## Architecture

![Architecture](Team_Geeks/02_Documentation/Architecture_Diagram.png)

## Setup

```bash
cd Team_Geeks/01_Source_Code/Backend
python -m venv .venv
.venv\Scripts\activate        # Linux/macOS: source .venv/bin/activate
pip install -r requirements.txt -c constraints.txt
cp .env.example .env           # then add the flags from Environment_Configuration.md
python -m scripts.prestart
python -m uvicorn app.main:app --host 127.0.0.1 --port 8000
python -m app.worker           # second terminal
```

See `05_Setup_Instructions` for flags and credentials.

## Limits

- Keyword safety rules miss much new wording; officers must not rely on them alone.
- History data is synthetic; notifications are simulated unless configured.
- Voice and AI features need SARVAM_API_KEY; tracing needs Langfuse keys; email needs SMTP settings.
- Live Sarvam, live Langfuse, PostgreSQL and Docker are untested.


