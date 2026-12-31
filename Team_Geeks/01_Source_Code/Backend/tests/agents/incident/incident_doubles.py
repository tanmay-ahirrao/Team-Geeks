"""STAND-IN test double written from PRD Appendix A. It is NOT app/agents/fakes.py."""
import json
import re
from datetime import datetime, timezone
from pathlib import Path

from sqlalchemy import create_engine, event, text
from sqlalchemy.orm import Session

from app.agents.contracts import Autonomy, Budget, ModelUnavailable, ToolResult
from app.agents.incident import ports
from app.agents.incident.agent import AGENT

GROUPS = Path(__file__).resolve().parents[3] / "eval/agents/incident/groups.jsonl"


def load_groups():
    with GROUPS.open(encoding="utf-8") as f:
        return {g["incident_id"]: [ports.Member(**m) for m in g["members"]]
                for g in map(json.loads, f)}


def make_db():
    engine = create_engine("sqlite://")
    # Documented SQLAlchemy recipe so that SAVEPOINT behaves correctly on pysqlite.
    event.listen(engine, "connect", lambda c, r: setattr(c, "isolation_level", None))
    event.listen(engine, "begin", lambda c: c.exec_driver_sql("BEGIN"))
    db = Session(engine)
    db.execute(text("CREATE TABLE outbox (ref TEXT, lang TEXT, body TEXT)"))
    return db


def enqueue(db, ref, lang, body):
    db.execute(text("INSERT INTO outbox VALUES (:r, :l, :b)"), {"r": ref, "l": lang, "b": body})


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
    def __init__(self, db, model=None, case=None):
        self.db, self.model, self.case = db, model or Model(), case
        self.budget, self.trace = Budget(), Trace()
        self.now = datetime(2026, 12, 16, tzinfo=timezone.utc)
        self.queue, self.calls = [], []

    def call_tool(self, name, args, approved=False):
        spec = next((t for t in AGENT.tools if t.name == name), None)
        if spec is None:
            return ToolResult(False, error="unknown_tool")
        if set(args) != set(spec.args_schema["required"]):
            return ToolResult(False, error="bad_args")
        if self.case is not None and self.case.sensitive and not spec.allowed_when_sensitive:
            return ToolResult(False, error="sensitive")
        if spec.citizen_facing and (re.search(r"\d", args["text"])
                                    or re.search(r"tomorrow|within|guarantee", args["text"], re.I)):
            return ToolResult(False, error="fact_check_failed")
        if spec.level == Autonomy.L2_APPROVAL and not approved:
            self.queue.append((name, args))
            return ToolResult(True, approval_id=len(self.queue))
        if not approved and not self.budget.take_step():
            return ToolResult(False, error="budget")
        self.calls.append(name)
        return spec.fn(self, args)
