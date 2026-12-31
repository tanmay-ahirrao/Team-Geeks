"""STAND-IN test doubles written from PRD Appendix A. NOT app/agents/fakes.py."""
import json
from datetime import datetime, timezone
from pathlib import Path

from sqlalchemy import create_engine, event, text
from sqlalchemy.orm import Session

from app.agents.contracts import Autonomy, Budget, ModelUnavailable, ToolResult
from app.agents.insight.agent import AGENT
from app.agents.insight.tools import valid

EVAL = Path(__file__).resolve().parents[3] / "eval/agents/insight"
VOCAB = json.loads((EVAL / "vocabulary.json").read_text(encoding="utf-8"))
ROWS = [{"key": "Nanded", "value": 12, "n": 12}, {"key": "Kinwat", "value": 5, "n": 5}]


class ScriptedModel:
    def __init__(self, plan=None, answer=None):
        self.plan, self.answer, self.calls = plan, answer, []

    def complete_json(self, **kw):
        self.calls.append(kw)
        if "action" in kw["schema"]["properties"]:
            if self.plan is None:
                raise ModelUnavailable()
            return self.plan
        if self.answer is None:
            raise ModelUnavailable()
        return {"answer": self.answer}


class Trace:
    def __init__(self):
        self.spans = []

    def span(self, *a):
        self.spans.append(a)


def make_db():
    engine = create_engine("sqlite://")
    event.listen(engine, "connect", lambda c, r: setattr(c, "isolation_level", None))
    event.listen(engine, "begin", lambda c: c.exec_driver_sql("BEGIN"))
    db = Session(engine)
    db.execute(text("CREATE TABLE outbox (addr TEXT, body TEXT)"))
    return db


def enqueue(db, address, subject, body):
    db.execute(text("INSERT INTO outbox VALUES (:a, :b)"), {"a": address, "b": body})


class Ctx:
    def __init__(self, model=None, db=None):
        self.model, self.db, self.case = model or ScriptedModel(), db, None
        self.budget, self.trace = Budget(), Trace()
        self.now = datetime(2026, 12, 16, tzinfo=timezone.utc)
        self.ran = []

    def call_tool(self, name, args):
        spec = next((t for t in AGENT.tools if t.name == name), None)
        if spec is None or spec.level == Autonomy.L3_FREE:
            return ToolResult(False, error="unknown_tool")
        if not valid(args, spec.args_schema):
            return ToolResult(False, error="bad_args")
        if not self.budget.take_step():
            return ToolResult(False, error="budget")
        self.ran.append(name)
        return spec.fn(self, args)
