# Track B: Case Manager
**Does:** on stale / SLA / no-response / disputed events, asks the model for one action (max 2 calls), builds the arguments in code, and acts through the guarded tools. Cooldowns in `ag_cm_state`. Sensitive cases and model-down use the fixed ladder.
**Flags:** `AGENTS_ENABLED`, `AGENT_CASE_MANAGER_ENABLED` (keep OFF until `ports.py` is wired).
**Demo / test:** `python -m pytest tests/agents/case_manager -q`
**Known limits**
- `ports.py`: only the timeline read is written. Nudge, priority, escalate, notice, note and ladder return `not_wired`.
- Ladder parity test NOT written (needs `evaluate_ticket_ladder`).
- The 20 scenarios are author-written and replay the scripted answer, so they test plumbing, not model judgement.
- Adversarial test is local; Track H's harness does not exist yet. No live model run.
