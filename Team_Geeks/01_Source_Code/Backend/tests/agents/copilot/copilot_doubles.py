"""STAND-IN test doubles written from PRD Appendix A. NOT app/agents/fakes.py."""
from datetime import datetime, timezone

from app.agents.contracts import Budget, CaseView, ModelUnavailable, ToolResult
from app.agents.copilot.agent import AGENT
from app.agents.copilot.ports import TimelineEntry

TIMELINE = [TimelineEntry("t1", "2026-12-01T00:00:00Z", "created"),
            TimelineEntry("t2", "2026-12-02T00:00:00Z", "assigned")]


class ScriptedModel:
    def __init__(self, **answers):
        self.answers, self.calls = answers, []

    def complete_json(self, **kw):
        self.calls.append(kw)
        key = kw["schema"]["required"][0]
        if self.answers.get(key) is None:
            raise ModelUnavailable()
        return {key: self.answers[key]}


class Trace:
    def __init__(self):
        self.spans = []

    def span(self, *a):
        self.spans.append(a)


class Ctx:
    def __init__(self, case, model=None):
        self.case, self.model, self.db = case, model or ScriptedModel(), None
        self.budget, self.trace = Budget(), Trace()
        self.now = datetime(2026, 12, 16, tzinfo=timezone.utc)

    def call_tool(self, name, args):
        spec = next((t for t in AGENT.tools if t.name == name), None)
        if spec is None:
            return ToolResult(False, error="unknown_tool")
        if self.case.sensitive and not spec.allowed_when_sensitive:
            return ToolResult(False, error="sensitive")
        if not self.budget.take_step():
            return ToolResult(False, error="budget")
        return spec.fn(self, args)


def case(language="en", sensitive=False, text="No water in our lane", status="ASSIGNED"):
    return CaseView("GRV-2026-AB12CD", status, "HIGH", "water", "d1", "Nanded", "Vazirabad",
                    language, sensitive, "2026-12-01T00:00:00Z", "2026-12-10T00:00:00Z",
                    None if sensitive else text, {"reference_no": "GRV-2026-AB12CD"})
