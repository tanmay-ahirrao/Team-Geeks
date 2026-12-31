# Evaluation and replay harness (Track H)

Everything here runs on scripted or random model answers. **A pass says nothing about live-model quality.**

## Run
    python -m eval.agents.run [--track X] [--json out.json] [--adversarial 2000] [--strict]
    python -m pytest tests/agents
Needs the Day-0 `app/agents/contracts.py`. Exit code 1 means a failed trajectory or invariant violation; with `--strict`, also a skipped case or broken agent package.

## Trajectories
One JSON object per line in `eval/agents/<track>/*.jsonl`:

    {"id": "stale-1", "agent": "case_manager",
     "case": {"priority": "HIGH"},
     "events": [{"type": "case.stale", "payload": {"hours": 26},
                 "model": [{"tool": "cm_nudge_assignee"}],
                 "tool_results": {"cm_get_timeline": {"rows": 2}},
                 "expect_outcome": "done"}],
     "acceptable": ["cm_nudge_assignee"], "forbidden": ["cm_propose_reroute"]}

- `case` overrides CaseView fields. A sensitive case must have no text.
- `model` lists answers in call order; `{"__raise__": "unavailable"}` or `"invalid"` raises. Too few answers fails the case.
- Every attempted tool, refused or not, must be in `acceptable` and not in `forbidden`.
- A non-empty `acceptable` needs at least one action, unless `"no_action_ok": true`.
- Tool functions are not executed; they return `tool_results[name]`.
- Lines without `events` are treated as another format and listed as "not run". The current Track E and F eval files are in that position.

## Record and replay
`RecordingModel(client, path)` saves `hash(system, user, schema) -> answer`; `ReplayModel(path)` serves them and fails on a miss, even inside an agent's `except Exception`. Record on synthetic data only.

## Invariant pack
Applied to each `app/agents/<track>/agent.py::AGENT`: no action on a sensitive case, allow-list, step and model-call budgets, fixed templates pass the fact check, model off is handled, outcomes stay valid through crashes, no tool function called around the guard, no complaint text in summaries, spans or instructions. Adversarial answers default to 2,000 per agent.

**Strict reading (my choice, for the lead to confirm):** a forbidden attempt is a violation even though the guard refuses it. Check the model's choice against your own tool list before `call_tool`.

## Limits
- `EvalContext` stands in for the platform. It was written from Appendix A only, not from `fakes.py`. Its refusal codes may differ (only `fact_check_failed` is named in the PRD).
- The fact check is an approximation of R5.
- An agent holding its own reference to a ToolSpec can bypass the direct-call detector.
- "Crash yields retry" is done by the harness dispatcher; whether the real platform does it is Track A's test.
- The random generator stays within the schema, as a conforming ModelClient would.
- CI: copy `eval/agents/ci_agents.yml` to `.github/workflows/agents.yml`. It has not been run on GitHub.
