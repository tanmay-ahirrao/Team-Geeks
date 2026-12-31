# v27: Track E (dashboard and evaluation)

- Staff page: Priority Queue tab and urgency case view (`app/static/staff_plugins/urgency.js`).
- Citizen page: assessor follow-up questions; offline cache `shell-v2`.
- New: `POST /api/grievances/{ref}/urgency/raise` and `/review/reviewed` (admin, or officer of the department).
- `/api/agents/runtime/runs`: officers see only their department's runs; other references are redacted.
- A safety flag is now re-raised only by evidence not seen before.
- Evaluation: `eval/urgency_eval.py`, `eval/urgency_test.jsonl` (draft), `eval/URGENCY_EVAL.md`.

## Flags to turn on for the screens
`QUEUE_RANKING_ENABLED` (queue), `AGENTS_ENABLED` with `AGENT_ASSESSOR_ENABLED` (questions, quotes),
`AGENT_DUPLICATE_ENABLED` (duplicate verdicts).

## Still open
The department permission change for the duplicate endpoints has not been supplied or applied.
Hindi and Marathi wording of the new citizen labels needs a native speaker's review.
