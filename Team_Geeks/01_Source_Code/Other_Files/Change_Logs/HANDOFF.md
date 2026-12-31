# Shikayat Sarathi handoff (30 Dec 2026)

HackFusion 4.0, "Agentic AI for Intelligent Grievance Redressal". Mock Nanded-district data.

## Rules
- Do not code until the user says so.
- Read the code, CHANGES files and tests first. Give a short plan. Do only the asked task.
- Never weaken tests. Run the full tests and report real counts.
- Sensitive or masked cases never reach AI prompts, field workers, logs or other departments.
- Server-side department scoping. Alembic migrations must work on PostgreSQL.
- New features are off by default and fall back to the current method. Keep one only if it beats the current one on unseen examples.
- Synthetic test data. No committed secrets. Do not push or deploy without asking.
- User is on Windows PowerShell; server is Linux.
- Deliver a full zip with the next version and a short CHANGES file.

## Who does what
Antigravity handles all model work (local multilingual-e5-small; it only suggests). Coordinate before editing shared files.

## Known bug, fix first
Filing joins matches and shares the token before officer approval.

## Wanted
All seven extensions (handoff/Extensions_1.pdf; policy data in handoff/HackFusion_Policy_Updates.zip).
First: several categories and departments per complaint, share or forward between departments, changeable deadlines.

## Proposed design (not built)
- One GRV number and token, one task per category/department.
- Officer forwards to the other department's duty officer, who assigns a worker.
- Deadline = submission date + SLA days; supervisor override with reason, kept in history.
- Link duplicates at task level; full shared token only if all issues match and an officer approves.

## Tracks
| Track | Work | Needs |
|---|---|---|
| T0 | Back up, run all tests | - |
| T1 | Task and history tables, backfill one task per complaint | T0 |
| T2 | Move queues, permissions, SLA, closing to tasks | T1 |
| T3 | Multiple categories (flagged off) | T2 |
| T4 | Share, forward, dependencies, loop stop (Ext 3) | T3 |
| T5 | Policy versions: import, validate, activate together (Ext 1) | T0 |
| T6 | Apply policy to open cases, manual deadlines | T2, T5 |
| T7 | New intake questions, follow-ups, newly sensitive cases | T6 |
| T8 | Supervisor/senior levels and timers (Ext 7) | T2, T6 |
| T9 | Silent citizens, offline retry (Ext 5) | T0 |
| T10 | Prompt injection and privacy tests (Ext 2) | T2 |
| T11 | Photo evidence checks (Ext 4) | T0 |
| T12 | Recurring hotspots (Ext 6) | T2 |
| T13 | Policy checker on test CSVs, demo script | all |

## Not included in this copy
.env, database, .venv, e5 model files (scripts/fetch_e5.py), caches, Git history. No tests have been run on this copy.
