"""Track E: Officer Copilot. On demand only (api.py); it subscribes to no events."""
from __future__ import annotations

from app.agents.contracts import AgentDef, AgentOutcome

from .tools import TOOLS


def handle(ctx, event) -> AgentOutcome:
    return AgentOutcome("skipped", "copilot runs on demand only")


AGENT = AgentDef(name="copilot", version="1.0", subscribes=(), handler=handle, tools=TOOLS,
                 flag="AGENT_COPILOT_ENABLED")
