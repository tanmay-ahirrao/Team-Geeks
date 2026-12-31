# Three minute demo

Uses only what is in v40_11. All history data is synthetic and notifications are simulated. Say so first.

## Before you start (not timed)

Run it on your own computer, without Docker. The demo logins work only when the request comes from the same machine.

1. In `.env` set `ENV=dev`, `DEMO_MODE=true` and `SCHEDULER_ENABLED=false`.
2. Terminal 1:
   ```
   python -m scripts.prestart
   python -m uvicorn app.main:app --host 127.0.0.1 --port 8000
   ```
3. Terminal 2: `python -m app.worker`
4. Window 1: `http://localhost:8000`, signed in as the demo `citizen` account.
5. Window 2: `http://localhost:8000/staff`, signed in as the demo `admin` account.
   Both passwords are listed in `app/core/demo.py`.
6. In window 2, open **Demo console** and press **Reset demo data**.

## Script

| Time | Do | Say |
|---|---|---|
| 0:00 | Window 1. Switch Marathi, Hindi, English; stay on English. | "A grievance prototype for Nanded. The history data is synthetic." |
| 0:20 | **Register a grievance**. Type: `The street light near Vazirabad market in Nanded has been off for a week` | "A citizen can type or speak. The system drafts the ticket." |
| 0:40 | Check the draft, submit it, note the reference number. | "Nothing is filed until the citizen confirms." |
| 1:00 | Window 2. **Demo console**, **Load demo scenarios**. | "These go through the real system, as a demo citizen." |
| 1:20 | Point at the verdict column. | "Routine is auto handled. Harassment is held for a person. The second pipeline report is suggested as a duplicate." |
| 1:45 | **All Grievances**, search your reference number, open it, add a note, **Mark Resolved**. | "An officer does the work and records it." |
| 2:10 | Window 1. **My complaints**, open the same one, **Yes, it is solved**, **Yes, close it**. | "The citizen confirms, or disputes and it reopens." |
| 2:30 | Window 2. **Audit Log**. | "Actions are recorded: who, what and when." |
| 2:45 | Stay on screen. | "The model proposes, code decides. Keyword safety rules miss most new wording, so a person stays in charge." |

## If something differs

- No Sarvam key: the app runs in offline mode. Say "offline mode". Type the sentence, do not use the microphone.
- The case still shows as received: check that the worker in terminal 2 is running.
- "Already loaded": press **Reset demo data**, then load again.

## Optional public map (not part of the three minutes)

A public map and open data download can be added. It is **off by default** (`PUBLIC_MAP_ENABLED=false`).
Show it only if it has been merged, switched on and checked. It hides groups of fewer than 5 complaints, so with
little demo data it may be empty. See `docs/DATA_DICTIONARY.md`.
