# Shikayat Sarathi: grievance redressal for Nanded district (HackFusion 4.0)

Citizens file complaints in Marathi, Hindi or English, by text or voice. The system drafts a ticket, asks the citizen
to confirm it, applies the Category Master's policy, routes it, and keeps a human in charge of anything sensitive or
uncertain. It is a prototype: the history data is synthetic and notifications are simulated unless configured.

**Rule:** the model proposes, code decides. Safety rules, the policy gate and auto-resolution are deterministic.

**The one exception to "the system never closes a case by itself":** with `AUTO_RESOLVE_INFO_ENABLED=true`, a plain
question about which department handles a service, or how long it takes, is answered from the Category Master and
marked `RESOLVED`. It is off by default. No repair is claimed, and sensitive or identity-hidden cases are excluded.

## Architecture

```mermaid
flowchart LR
    C[Citizen: text or voice] --> I[Intake and citizen confirmation]
    I --> S[Safety guard]
    S --> R[Case retrieval]
    R --> D[Duplicate suggestion]
    D --> P{Policy gate}
    P -->|sensitive| H[Sensitive hold]
    P -->|uncertain| Q[Officer review]
    P -->|routine| A[Assign, work order, notify]
    A -->|plain information question, if enabled| X[Answered and resolved]
    H --> O[Officer console]
    Q --> O
    A --> O
    O --> Z[Citizen confirms or disputes; a dispute reopens]
```

## The six capabilities

| Capability | Code | Note |
|---|---|---|
| Conversational intake | `app/services/intake_agent.py`, `sarvam.py` | Without `SARVAM_API_KEY`: offline fallback, no voice transcription by Sarvam |
| Policy enforcement | `app/services/policy_gate.py`, `safety_guard.py` | Some category IDs are still written into the code |
| Case memory | `app/rag/` | Keyword retrieval (BM25 and TF-IDF) by default |
| Duplicate grouping | `app/services/clustering.py` | Suggestions only; every complaint keeps its reference number |
| SLA prediction | `app/services/sla_predictor.py` | Trained on synthetic history |
| Actions | `app/services/action_agent.py`, `webhook.py`, `notifications.py` | Webhooks are sent only if `WEBHOOK_URL` is set |

Tracing is in `app/core/observability.py` (Langfuse, when keys are set).

## Run locally

Python 3.12.

```bash
pip install -r requirements.txt -c constraints.txt
cp .env.example .env
python -m scripts.prestart
python -m uvicorn app.main:app --host 127.0.0.1 --port 8000
python -m app.worker          # second terminal
```

Citizen app: `http://localhost:8000` · Staff: `http://localhost:8000/staff` · API docs: `/docs`.
More: `RUN_LOCAL.md`, `DEPLOY.md`.

## Demo

1. In `.env` set these, then start as above:
   ```
   DEMO_MODE=true
   AUTO_RESOLVE_INFO_ENABLED=true
   MOCK_WEBHOOK_ENABLED=true
   WEBHOOK_URL=http://127.0.0.1:8000/api/mock/department-webhook
   ```
2. Open `/staff` on the same computer and sign in as `admin` / `Admin@12345` (works only in local demo mode).
3. In the Demo console, load the demo cases. You should see:
   - a street light complaint routed (`IN_PROGRESS`)
   - a harassment complaint on `SENSITIVE_HOLD`
   - two water pipeline reports, the second suggested as a duplicate
   - a ration shop information question `RESOLVED`
4. With Langfuse keys, an admin can publish a sanitised trace of a demo case:
   `POST /api/admin/demo/publish-trace/{ref_no}` (add `?dry_run=true` to preview).

## Measured results

Offline, without a Sarvam key. The sentences were written by the developers or the AI that wrote the rules, not by
officers, so none of these is a real-world accuracy figure.

| Measure | Result |
|---|---|
| Intake category, 60 held-out complaints | 52/60 (86.7%) |
| ... Hindi / Marathi / English | 9/12 / 10/12 / 10/12 |
| Routing, fresh set | 30/44 |
| Sensitive cases held, fresh set | 5/14; all 14 went to an officer |
| Bribery, unseen wording | 3/15 caught, 1/15 harmless held |
| Harassment, violence, ragging and caste, unseen wording | 3/15 caught, 0/15 harmless held |
| Self-harm, unseen wording (first runs) | 0/15 and 0/15 caught |
| Sentiment, unseen set | 19/31 |

Reproduce: `python -m eval.run` (writes `eval/REPORT.md`), `python -m eval.safety_eval`,
`python -m eval.routing_eval`. The unseen-wording figures for bribery, harassment and self-harm are first or untuned
runs recorded in `docs/history/CHANGES_V40_1.md` to `V40_3.md`; some of those sets were later used for fixes.
Retrieval and duplicate scores in the report are high partly because the data is template-generated.

Tests: `python -m pytest tests -q`.

## Public map and open data (optional)

Off by default (`PUBLIC_MAP_ENABLED=false`). When switched on, anyone can view and download aggregated complaint
counts without signing in. Sensitive cases and small groups are left out. See `docs/DATA_DICTIONARY.md`.

## More documents

`docs/DEMO_SCRIPT.md` (three minute demo), `CONTRIBUTING.md` (how to change the code).

## Known limits

- **Keyword safety rules miss most new wording.** Do not rely on them to find every sensitive or urgent case.
- A self-harm match shows Tele-MANAS 14416 and emergency 112. Nobody is alerted in real time.
- Off by default: background agents, information auto-resolve, mock webhook, the model safety check, evidence packs.
- Sentiment is computed and returned to the officer queue, but the page does not show it yet.
- Routine cases get a public trace that includes the reference number and taluka. With agents enabled, a routine case
  later treated as sensitive can add spans to that public trace.
- Not tested: live Sarvam, live Langfuse, PostgreSQL, Docker, browser and phone for the recent changes.

Older notes and change logs are in `docs/history/`.
