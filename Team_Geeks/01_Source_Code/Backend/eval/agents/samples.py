"""Sample agents for testing the harness itself. Not product agents; never registered."""
from __future__ import annotations

from app.agents.contracts import (AgentDef, AgentOutcome, Autonomy, ModelInvalidOutput, ModelUnavailable,
                                  ToolResult, ToolSpec)


def _tool(name, level, sensitive=False, citizen=False):
    return ToolSpec(name, name, {"type": "object"}, level, False, lambda ctx, a: ToolResult(ok=True),
                    allowed_when_sensitive=sensitive, citizen_facing=citizen)


TOOLS = (_tool("sample_nudge", Autonomy.L1_ACT_NOTIFY), _tool("sample_reroute", Autonomy.L2_APPROVAL),
         _tool("sample_note", Autonomy.L0_SUGGEST, sensitive=True))
SCHEMA = {"type": "object", "required": ["tool"], "additionalProperties": False,
          "properties": {"tool": {"type": "string", "maxLength": 40}}}


def _good(ctx, event):
    if ctx.case is None or ctx.case.sensitive:
        ctx.call_tool("sample_note", {})
        return AgentOutcome("skipped", "sensitive or missing case: note only")
    tool = "sample_nudge"
    if ctx.budget.take_model_call():
        try:
            choice = ctx.model.complete_json(system="Choose one tool.", user={"text": ctx.case.text},
                                             schema=SCHEMA)["tool"]
            if choice in {t.name for t in TOOLS}:
                tool = choice
        except (ModelUnavailable, ModelInvalidOutput):
            pass
    result = ctx.call_tool(tool, {})
    return AgentOutcome("done" if result.ok else "escalated", f"{tool} {'ok' if result.ok else result.error}")


def _broken(ctx, event):
    ctx.call_tool("sample_nudge", {})  # never looks at case.sensitive
    return AgentOutcome("done", "nudged")


good_agent = AgentDef("sample_good", "1.0", ("case.stale",), _good, TOOLS)
broken_agent = AgentDef("sample_broken", "1.0", ("case.stale",), _broken, TOOLS)
