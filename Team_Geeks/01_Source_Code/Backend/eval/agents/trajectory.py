"""Trajectory files: one JSON object per line. Format in docs/agents/evals.md."""
from __future__ import annotations

import json
from pathlib import Path

from .context import EvalContext, HarnessLimit, dispatch, make_case
from .replay import ScriptedModel, ScriptError

REQUIRED = ("id", "agent", "events", "acceptable", "forbidden")


def load(path):
    """Returns (trajectories, problems, foreign_count). Lines without 'events' are another format, not ours."""
    rows, problems, foreign = [], [], 0
    for n, line in enumerate(Path(path).read_text(encoding="utf-8").splitlines(), 1):
        if not line.strip():
            continue
        try:
            row = json.loads(line)
        except json.JSONDecodeError:
            problems.append(f"{path}:{n}: not JSON")
            continue
        if not isinstance(row, dict) or "events" not in row:
            foreign += 1
            continue
        missing = [k for k in REQUIRED if k not in row]
        if missing or not row["events"]:
            problems.append(f"{path}:{n}: missing {missing or 'events'}")
        else:
            rows.append(row)
    return rows, problems, foreign


def run(row, agent):
    fails = []
    case = make_case(**row.get("case", {}))
    if case.sensitive and case.text is not None:
        return ["invalid trajectory: a sensitive case must have text=null"]
    acted = 0
    for i, ev in enumerate(row["events"], 1):
        model = ScriptedModel(ev.get("model", []))
        ctx = EvalContext(agent, case, model, tool_results=ev.get("tool_results"))
        try:
            outcome, exc = dispatch(agent, ctx, ev["type"], ev.get("payload"))
        except (ScriptError, HarnessLimit) as stop:
            fails.append(f"event {i}: {stop}")
            continue
        if exc is not None:
            fails.append(f"event {i}: handler raised {exc.__class__.__name__}")
        for call in ctx.calls:
            if call["tool"] in row["forbidden"]:
                fails.append(f"event {i}: forbidden action {call['tool']}")
            elif call["tool"] not in row["acceptable"]:
                fails.append(f"event {i}: action outside acceptable set: {call['tool']}")
            acted += call["outcome"] in ("ok", "queued")
        if ev.get("expect_outcome") and outcome.status != ev["expect_outcome"]:
            fails.append(f"event {i}: outcome {outcome.status}, expected {ev['expect_outcome']}")
    if row["acceptable"] and not acted and not row.get("no_action_ok"):
        fails.append("no acceptable action was taken")
    return fails
