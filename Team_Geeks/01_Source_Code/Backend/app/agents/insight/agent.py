"""Track F: Insight Agent. digest.due is its only event; questions come through api.py."""
from __future__ import annotations

from app.agents.contracts import AgentDef, AgentEvent, AgentOutcome

from .tools import TOOLS


def handle(ctx, event: AgentEvent) -> AgentOutcome:
    if event.type != "digest.due":
        return AgentOutcome("skipped", "unexpected event")
    period = str(event.payload.get("period") or event.dedupe_key)[:64]
    res = ctx.call_tool("in_send_digest", {"period": period})
    if res.ok:
        return AgentOutcome("done", f"digest queued for {res.data.get('sent', 0)} admins")
    if res.error in ("port_error", "send_failed"):
        return AgentOutcome("retry", "digest send failed", retry_in_s=300)
    return AgentOutcome("skipped", f"digest not sent: {res.error}")


AGENT = AgentDef(name="insight", version="1.0", subscribes=("digest.due",), handler=handle,
                 tools=TOOLS, flag="AGENT_INSIGHT_ENABLED")
