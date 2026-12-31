# Track A: Platform runtime

**What it does.** Real implementations of every contract in `app/agents/contracts.py`: a DB-backed event bus (`ag_events`),
a worker that runs every enabled agent subscribed to an event and records a run (`ag_runs`), the guarded `call_tool`,
the L2 approval bridge (`ag_pending`), a redacting `CaseView` builder, a fact-checker for citizen-facing tools, detectors
that turn existing table changes into events, and a staff-only API. It contains no agent logic.

**Flags.** `AGENTS_ENABLED` (master, default off) plus each agent's own `AGENT_*_ENABLED`. An agent whose `AgentDef.flag`
is empty never runs. With everything off no event is published, no worker starts and behaviour equals v21.
Extra settings (all in `config.py`, safe defaults): `AGENTS_HANDLER_TIMEOUT_S`, `AGENTS_DETECT_INTERVAL_SECONDS`,
`AGENTS_DETECT_LOOKBACK_HOURS`, `AGENTS_NO_RESPONSE_HOURS`, `AGENTS_DETECT_MAX_PER_SCAN`.

**Guard order** (`runtime/context.py`; refusals are `ToolResult(ok=False, error=code)`): step charged, `unknown_tool` (not
registered or not in the agent's allow-list), `invalid_args`, `budget_exhausted`, `sensitive_case` (the case or a case named in
the args), `fact_check_failed`, then L0/L1 run (L1 audited) or L2 `queued_for_approval`. Tool exceptions become `tool_error`
without their message.

**L2.** `cm_propose_reroute` / `cm_propose_extend_sla` create `ApprovalRequest`s with the existing `reroute_department` /
`extend_sla` types; the existing approval code executes them. Every other L2 tool becomes `agent:<tool>` plus an `ag_pending`
row; the poller executes it once after approval, never after rejection. The two native names are mapped in `runtime/l2.py`
(`register_native` adds more).

**Demo / check.**
```
python -m pytest tests/agents -q                                      # 96+ tests, fakes + real runtime + model layer (mocked HTTP)
AGENTS_CONFORMANCE=real python -m pytest tests/agents/test_contract_conformance.py -q
```
Toy agent: build an `AgentDef` with `flag="AGENT_CASE_MANAGER_ENABLED"`, set `AGENTS_ENABLED=True` and that flag, then
`from app.agents.runtime.worker import run_once; run_once(agents=[agent])`. Staff API: `/api/agents/runtime/runs`,
`/events/stats`, `/health`.

**Known limits (read before relying on it).**
* **Day 0 was reconstructed here.** `contracts.py` is Appendix A verbatim. `fakes.py`, `loader.py` and the conformance file
  were written from the PRD text because `agents_contracts_v1.zip` was not available: the conformance file has 17 tests, not
  the official 22. Drop in the official files and re-run both modes; any difference is a contract question.
* Not done (Day-0 items outside this track): the `staff.html` plugin hook and `GET /api/staff/plugins` (Track J needs them).
* Timeout is cooperative (checked at each tool and model call); a handler stuck in its own code is not interrupted.
* A crash while an approved `agent:<tool>` runs leaves its row `EXECUTING` (at-most-once); `/health` reports `stuck_executing`.
* `undo` in a run record is true only if the tool returned `data["undo"]`; Track A provides no undo mechanism itself.
* "Sensitive" is deliberately broad: category flags, identity mask, `SENSITIVE_HOLD` status or verdict. Agents decline more, never less.
* The promise-word list (English/Hindi/Marathi) is conservative and will reject some harmless text (e.g. Hindi "कल" also means yesterday). Templates remain the primary control.
* `digest.due` / `redteam.nightly` fire at the first scan of each week / day, not at a fixed clock time. `sla.at_risk` reads the alerts the existing scheduler already raised.
* On first enabling, old open cases produce `case.stale` events (capped per scan); consumers should have their own cooldown.
* Evidence: tests ran on the SQLite test DB only; PostgreSQL was not exercised. No live model was involved.
