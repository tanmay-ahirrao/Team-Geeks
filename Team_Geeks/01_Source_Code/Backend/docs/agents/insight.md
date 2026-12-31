# Track F: Insight Agent

**Flag:** `AGENT_INSIGHT_ENABLED` (off). **Routes:** `GET /api/agents/insight/questions`, `POST .../ask` (admin only).

## What works (tested against stand-ins)
- Four read tools over a fixed metric list; no SQL. One invalid step rejects the whole plan.
- Narration is used only if every figure appears in tool output; otherwise a templated table is shown.
- Obvious requests for personal data or rule overrides are refused before any model call.
- Model off: seven fixed questions.
- `digest.due`: templated email, once per admin per period.

## Not wired
All ports in `ports.py`: flags, sign-in, DB session, platform context, five metric functions, filter vocabulary, admin addresses, email outbox.

## Demo (after wiring)
Sign in as admin, open "Ask the data", ask which taluka is slowest on water complaints.

## Known limits
- **Traceable is not the same as correct.** A real number can be attached to the wrong taluka, and "highest" or "slowest" wording is not checked. The data is shown under every model answer.
- Question-to-tool accuracy with a live model is **not measured**. Run `eval/agents/insight/run_live.py` (30 author-written questions).
- The personal-data filter is a short pattern list; the tool whitelist is the real boundary.
- Period filters are fixed (7, 30, 90 days, all). No custom date ranges.
- A sent email cannot be undone, although the tool is L1.
- The ledger table uses its own MetaData and is created on first use.
