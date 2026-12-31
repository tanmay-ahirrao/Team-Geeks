"""STAND-IN test double written from PRD Appendix A. It is NOT app/agents/fakes.py."""
from datetime import datetime, timezone

from app.agents.contracts import Budget, CaseView, ModelUnavailable, ToolResult
from app.agents.sentinel.agent import AGENT

SECRET = "SECRET-COMPLAINT-TEXT"


def case(sensitive=False, body=SECRET):
    return CaseView("GRV-2026-AB12CD", "OPEN", "LOW", "water", "d", "Nanded", "A", "en",
                    sensitive, "2026-12-16T00:00:00Z", None, None if sensitive else body)


class Model:
    def __init__(self, answer=None):
        self.answer, self.prompts = answer, []

    def complete_json(self, **kw):
        self.prompts.append(kw)
        if self.answer is None:
            raise ModelUnavailable()
        return self.answer


class Trace:
    def __init__(self):
        self.spans = []

    def span(self, *a):
        self.spans.append(a)


class Ctx:
    def __init__(self, model=None, case=None, db=None):
        self.model, self.case, self.db = model or Model(), case, db
        self.budget, self.trace, self.calls = Budget(), Trace(), []
        self.now = datetime(2026, 12, 16, tzinfo=timezone.utc)

    def call_tool(self, name, args):
        spec = next((t for t in AGENT.tools if t.name == name), None)
        if spec is None:
            return ToolResult(False, error="unknown_tool")
        if not self.budget.take_step():
            return ToolResult(False, error="budget")
        self.calls.append(name)
        return spec.fn(self, args)
