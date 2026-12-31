"""
app/agents/fakes.py  --  in-memory implementations of every contract in contracts.py.

NOTE ON PROVENANCE. The PRD says Day 0 ships `fakes.py` from `agents_contracts_v1.zip`. That zip was not part of
the files this file was written from, so this is a RECONSTRUCTION written from Appendix A and Track A's text:
it implements the same refusal codes and the same guard order as the real platform (runtime/context.py).
If the official fakes.py is later dropped in, run `pytest tests/agents/test_contract_conformance.py` and
`AGENTS_CONFORMANCE=real pytest ...`: any difference between the two is a contract question for the project lead.

Pure Python: no database, no network, no imports from the rest of the app (only contracts.py).
"""
from __future__ import annotations

import re
import uuid
from datetime import datetime, timedelta, timezone
from typing import Any, Callable, Dict, Iterable, List, Optional, Sequence, Union

from app.agents.contracts import (
    AgentDef, AgentEvent, Autonomy, Budget, CaseView, ModelInvalidOutput, ModelUnavailable, ToolResult, ToolSpec,
)

# Refusal codes shared with the real platform (runtime/context.py). Never reword them.
UNKNOWN_TOOL = "unknown_tool"
INVALID_ARGS = "invalid_args"
BUDGET_EXHAUSTED = "budget_exhausted"
SENSITIVE_CASE = "sensitive_case"
QUEUED_FOR_APPROVAL = "queued_for_approval"
FACT_CHECK_FAILED = "fact_check_failed"
TOOL_ERROR = "tool_error"

NATIVE_L2_ACTIONS = {"cm_propose_reroute": "reroute_department", "cm_propose_extend_sla": "extend_sla"}


def _utcnow() -> datetime:
    return datetime.now(timezone.utc)


def _naive(dt: datetime) -> datetime:
    return dt.astimezone(timezone.utc).replace(tzinfo=None) if dt.tzinfo else dt


# --------------------------------------------------------------------------------------------------------------
# JSON-schema subset (same subset as runtime/argcheck.py and model/schema.py). Errors never contain values (R7).
# --------------------------------------------------------------------------------------------------------------
def schema_errors(schema: Dict[str, Any], value: Any, path: str = "$") -> List[str]:
    errs: List[str] = []
    if not isinstance(schema, dict):
        return errs
    if "anyOf" in schema:
        if not any(not schema_errors(s, value, path) for s in schema["anyOf"]):
            errs.append(f"{path}:anyOf")
        return errs
    t = schema.get("type")
    if t is not None:
        types = t if isinstance(t, list) else [t]
        if not any(_is_type(value, x) for x in types):
            return [f"{path}:type"]
    if "enum" in schema and value not in schema["enum"]:
        errs.append(f"{path}:enum")
    if "const" in schema and value != schema["const"]:
        errs.append(f"{path}:const")
    if isinstance(value, str):
        if "minLength" in schema and len(value) < schema["minLength"]:
            errs.append(f"{path}:minLength")
        if "maxLength" in schema and len(value) > schema["maxLength"]:
            errs.append(f"{path}:maxLength")
        if "pattern" in schema and not re.search(schema["pattern"], value):
            errs.append(f"{path}:pattern")
    if isinstance(value, (int, float)) and not isinstance(value, bool):
        if "minimum" in schema and value < schema["minimum"]:
            errs.append(f"{path}:minimum")
        if "maximum" in schema and value > schema["maximum"]:
            errs.append(f"{path}:maximum")
    if isinstance(value, dict):
        props = schema.get("properties", {})
        for req in schema.get("required", []):
            if req not in value:
                errs.append(f"{path}.{req}:required")
        if schema.get("additionalProperties") is False:
            for k in value:
                if k not in props:
                    errs.append(f"{path}.{k}:additional")
        for k, sub in props.items():
            if k in value:
                errs.extend(schema_errors(sub, value[k], f"{path}.{k}"))
    if isinstance(value, list):
        if "minItems" in schema and len(value) < schema["minItems"]:
            errs.append(f"{path}:minItems")
        if "maxItems" in schema and len(value) > schema["maxItems"]:
            errs.append(f"{path}:maxItems")
        if "items" in schema:
            for i, item in enumerate(value):
                errs.extend(schema_errors(schema["items"], item, f"{path}[{i}]"))
    return errs


def _is_type(v: Any, t: str) -> bool:
    if t == "string":
        return isinstance(v, str)
    if t == "integer":
        return isinstance(v, int) and not isinstance(v, bool)
    if t == "number":
        return isinstance(v, (int, float)) and not isinstance(v, bool)
    if t == "boolean":
        return isinstance(v, bool)
    if t == "object":
        return isinstance(v, dict)
    if t == "array":
        return isinstance(v, list)
    if t == "null":
        return v is None
    return True


# --------------------------------------------------------------------------------------------------------------
# Fact check for citizen-facing tools (R5). Extend, never loosen.
# --------------------------------------------------------------------------------------------------------------
_DEVANAGARI = str.maketrans("०१२३४५६७८९", "0123456789")
_PROMISE = (
    "tomorrow", "tonight", "within", "guarantee", "promise", "assure", "definitely", "certainly", "for sure",
    "immediately", "right away", "by end of day",
    "कल", "गारंटी", "वादा", "भरोसा", "निश्चित", "अवश्य", "तुरंत", "के भीतर", "के अंदर",
    "उद्या", "हमी", "वचन", "नक्कीच", "लगेच", "च्या आत",
)
_REF = re.compile(r"\b[A-Z]{2,}-[A-Z0-9][A-Z0-9-]{2,}\b")
_ISO = re.compile(r"\b\d{4}-\d{2}-\d{2}\b")
_NUM = re.compile(r"\d+")


def fact_check(text: Any, facts: Dict[str, Any]) -> bool:
    if not isinstance(text, str) or not text.strip():
        return False
    low = text.lower()
    if "http" in low or "www." in low:
        return False
    if any(p in low for p in _PROMISE):
        return False
    blob = " ".join(str(v) for v in facts.values()).translate(_DEVANAGARI)
    norm = text.translate(_DEVANAGARI)
    for ref in _REF.findall(norm):
        if ref not in blob:
            return False
    norm = _REF.sub(" ", norm)
    for d in _ISO.findall(norm):
        if d not in blob:
            return False
    norm = _ISO.sub(" ", norm)
    allowed = set(_NUM.findall(blob))
    return all(n in allowed for n in _NUM.findall(norm))


# --------------------------------------------------------------------------------------------------------------
# Event bus
# --------------------------------------------------------------------------------------------------------------
class FakeEventBus:
    def __init__(self, max_attempts: int = 5, lease_seconds: int = 300):
        self.events: Dict[int, Dict[str, Any]] = {}
        self._keys: Dict[str, int] = {}
        self._next = 1
        self.max_attempts = max_attempts
        self.lease_seconds = lease_seconds

    def publish(self, type: str, reference_no: Optional[str], payload: Dict[str, Any], dedupe_key: str,
                available_at: Optional[datetime] = None) -> Optional[int]:
        if dedupe_key in self._keys:
            return None
        eid = self._next
        self._next += 1
        self._keys[dedupe_key] = eid
        self.events[eid] = dict(id=eid, type=type, reference_no=reference_no, payload=dict(payload or {}),
                                created_at=_naive(_utcnow()), dedupe_key=dedupe_key, status="PENDING",
                                available_at=_naive(available_at or _utcnow()), attempts=0, error=None, claimed_at=None)
        return eid

    def claim(self, types: Sequence[str], limit: int = 10, now: Optional[datetime] = None) -> List[AgentEvent]:
        now_n = _naive(now or _utcnow())
        out: List[AgentEvent] = []
        for e in sorted(self.events.values(), key=lambda x: x["id"]):
            if len(out) >= limit:
                break
            if e["type"] not in types or e["available_at"] > now_n:
                continue
            leased = e["status"] == "CLAIMED" and e["claimed_at"] and e["claimed_at"] < now_n - timedelta(seconds=self.lease_seconds)
            if e["status"] != "PENDING" and not leased:
                continue
            e["status"], e["claimed_at"] = "CLAIMED", now_n
            e["attempts"] += 1
            out.append(AgentEvent(id=e["id"], type=e["type"], reference_no=e["reference_no"], payload=dict(e["payload"]),
                                  created_at=e["created_at"].isoformat() + "Z", dedupe_key=e["dedupe_key"]))
        return out

    def complete(self, event_id: int) -> None:
        if event_id in self.events:
            self.events[event_id]["status"] = "DONE"

    def fail(self, event_id: int, error: str, retry_in_s: int = 60) -> None:
        e = self.events.get(event_id)
        if not e:
            return
        e["error"] = (error or "")[:120]
        if e["attempts"] >= self.max_attempts:
            e["status"] = "DEAD"
            return
        e["status"] = "PENDING"
        delay = min(3600, max(1, retry_in_s) * (2 ** max(0, e["attempts"] - 1)))
        e["available_at"] = _naive(_utcnow()) + timedelta(seconds=delay)


# --------------------------------------------------------------------------------------------------------------
# Registry, tracer, model
# --------------------------------------------------------------------------------------------------------------
class FakeToolRegistry:
    def __init__(self):
        self._tools: Dict[str, ToolSpec] = {}

    def register(self, spec: ToolSpec) -> None:
        if spec.level == Autonomy.L3_FREE:
            raise ValueError("L3 is reserved in v1")
        if not re.fullmatch(r"[a-z][a-z0-9_]{2,53}", spec.name):
            raise ValueError("tool names are snake_case, 3 to 54 characters")
        if spec.name in self._tools:
            raise ValueError("duplicate tool name")
        self._tools[spec.name] = spec

    def get(self, name: str) -> Optional[ToolSpec]:
        return self._tools.get(name)

    def names(self) -> List[str]:
        return sorted(self._tools)


class RecordingTracer:
    def __init__(self):
        self.spans: List[Dict[str, Any]] = []

    def span(self, name: str, input: Dict[str, Any], output: Dict[str, Any]) -> None:
        self.spans.append({"name": name, "input": dict(input or {}), "output": dict(output or {})})


class ScriptedModel:
    """Answers from a script (a list consumed in order, or a callable). Raises ModelUnavailable when the script runs out."""

    def __init__(self, answers: Union[Iterable[Dict[str, Any]], Callable[..., Dict[str, Any]], None] = None, unavailable: bool = False):
        self._answers = list(answers) if answers is not None and not callable(answers) else None
        self._fn = answers if callable(answers) else None
        self.unavailable = unavailable
        self.calls: List[Dict[str, Any]] = []

    def complete_json(self, *, system: str, user: Dict[str, Any], schema: Dict[str, Any], max_tokens: int = 400,
                      timeout: float = 8.0) -> Dict[str, Any]:
        self.calls.append({"system": system, "user": user, "schema": schema})
        if self.unavailable:
            raise ModelUnavailable("scripted_unavailable")
        if self._fn is not None:
            ans = self._fn(system=system, user=user, schema=schema)
        elif self._answers:
            ans = self._answers.pop(0)
        else:
            raise ModelUnavailable("script_exhausted")
        if not isinstance(ans, dict) or schema_errors(schema, ans):
            raise ModelInvalidOutput("scripted_answer_invalid")
        return ans


# --------------------------------------------------------------------------------------------------------------
# Context with the guard (same order as the real platform)
# --------------------------------------------------------------------------------------------------------------
class _FakeBudgetedModel:
    """Counts calls against the budget like the real platform: a miss is ModelUnavailable, so callers fall back."""

    def __init__(self, inner: Any, budget: Budget):
        self._inner, self._budget = inner, budget

    def complete_json(self, **kw: Any) -> Dict[str, Any]:
        if not self._budget.take_model_call():
            raise ModelUnavailable("budget_exhausted")
        return self._inner.complete_json(**kw)


class FakeContext:
    def __init__(self, *, registry: FakeToolRegistry, bus: FakeEventBus, model: Any, case: Optional[CaseView],
                 event: Optional[AgentEvent], agent: Optional[AgentDef], budget: Optional[Budget], now: Optional[datetime],
                 known_cases: Optional[Dict[str, CaseView]] = None, shared_tools: Iterable[str] = ()):
        self.registry, self.bus = registry, bus
        self.case, self.event = case, event
        self.trace = RecordingTracer()
        self.budget = budget or Budget()
        self.model = _FakeBudgetedModel(model, self.budget)
        self.now = now or _utcnow()
        self.actor = f"AI_AGENT:{agent.name}" if agent else "AI_AGENT:test"
        self.db = None
        self.agent = agent
        self.known_cases = known_cases or ({case.reference_no: case} if case else {})
        self.allowed = None if agent is None else ({t.name for t in agent.tools} | set(shared_tools))
        self.approvals: List[Dict[str, Any]] = []
        self.actions: List[Dict[str, Any]] = []
        self.audit: List[Dict[str, Any]] = []

    # -- the guard -----------------------------------------------------------------------------------------
    def call_tool(self, name: str, args: Dict[str, Any]) -> ToolResult:
        took = self.budget.take_step()
        spec = self.registry.get(name) if isinstance(name, str) else None
        if spec is None or (self.allowed is not None and name not in self.allowed):
            return self._refuse(name, UNKNOWN_TOOL)
        if not isinstance(args, dict) or schema_errors(spec.args_schema, args):
            return self._refuse(name, INVALID_ARGS)
        if not took:
            return self._refuse(name, BUDGET_EXHAUSTED)
        if not spec.allowed_when_sensitive and self._touches_sensitive(args):
            return self._refuse(name, SENSITIVE_CASE)
        if spec.citizen_facing and not fact_check(args.get("text"), self.case.facts if self.case else {}):
            return self._refuse(name, FACT_CHECK_FAILED)
        if spec.level == Autonomy.L3_FREE:
            return self._refuse(name, UNKNOWN_TOOL)
        if spec.level == Autonomy.L2_APPROVAL:
            aid = len(self.approvals) + 1
            action = NATIVE_L2_ACTIONS.get(name, f"agent:{name}")
            self.approvals.append({"id": aid, "tool": name, "args": dict(args), "status": "PENDING_APPROVAL",
                                   "action_type": action, "executed": 0, "native": name in NATIVE_L2_ACTIONS})
            self._record(spec, "queued")
            return ToolResult(ok=False, error=QUEUED_FOR_APPROVAL, approval_id=aid)
        try:
            res = spec.fn(self, args)
        except Exception:
            self._record(spec, "error")
            return ToolResult(ok=False, error=TOOL_ERROR)
        self._record(spec, "ok" if res.ok else "refused")
        return res

    def _touches_sensitive(self, args: Dict[str, Any]) -> bool:
        refs: List[str] = [self.case.reference_no] if self.case else []
        if isinstance(args.get("reference_no"), str):
            refs.append(args["reference_no"])
        if isinstance(args.get("reference_nos"), list):
            refs.extend(r for r in args["reference_nos"] if isinstance(r, str))
        return any(self.known_cases.get(r) is not None and self.known_cases[r].sensitive for r in refs)

    def _refuse(self, name: Any, code: str) -> ToolResult:
        self.trace.span("tool_refused", {"tool": str(name)[:60]}, {"error": code})
        self.actions.append({"tool": str(name)[:60], "level": None, "outcome": code})
        return ToolResult(ok=False, error=code)

    def _record(self, spec: ToolSpec, outcome: str) -> None:
        self.actions.append({"tool": spec.name, "level": int(spec.level), "outcome": outcome})
        if not spec.read_only:
            self.audit.append({"actor": self.actor, "tool": spec.name, "outcome": outcome})
        self.trace.span("tool_call", {"tool": spec.name}, {"outcome": outcome})

    # -- fake approval poller (execute-once semantics of Track A's poller) ---------------------------------
    def approve(self, approval_id: int) -> None:
        self.approvals[approval_id - 1]["status"] = "APPROVED"

    def reject(self, approval_id: int) -> None:
        self.approvals[approval_id - 1]["status"] = "REJECTED"

    def run_approved(self) -> int:
        ran = 0
        for a in self.approvals:
            if a["status"] != "APPROVED" or a["executed"] or a["native"]:
                continue   # native reroute / SLA proposals are executed by the existing code, never by the poller
            spec = self.registry.get(a["tool"])
            a["executed"] += 1
            if spec is not None:
                spec.fn(self, a["args"])
                ran += 1
        return ran


# --------------------------------------------------------------------------------------------------------------
# Factories (same names and signatures as app/agents/runtime/factories.py)
# --------------------------------------------------------------------------------------------------------------
def make_bus() -> FakeEventBus:
    return FakeEventBus()


def make_registry() -> FakeToolRegistry:
    return FakeToolRegistry()


def make_case(**overrides: Any) -> CaseView:
    """A CaseView. sensitive=True forces text=None and facts reduced to reference/status/dates (R2)."""
    base = dict(reference_no=f"GRV-2026-{uuid.uuid4().hex[:6].upper()}", status="IN_PROGRESS", priority="MEDIUM", category_id="C001",
                department_id="D001", taluka="Nanded", locality="Vazirabad", language="en", sensitive=False,
                created_at="2026-12-10T08:00:00Z", due_date="2026-12-17T08:00:00Z",
                text="The street light near the temple has been broken for a week.", facts={})
    base.update(overrides)
    if base["sensitive"]:
        base["text"] = None
    if not base["facts"]:
        facts = {"reference_no": base["reference_no"], "status": base["status"], "created_at": base["created_at"],
                 "due_date": base["due_date"]}
        if not base["sensitive"]:
            facts["officer_name"] = "R. Kulkarni"
        base["facts"] = facts
    return CaseView(**base)


def make_context(*, registry: Optional[FakeToolRegistry] = None, bus: Optional[FakeEventBus] = None, model: Any = None,
                 case: Optional[CaseView] = None, event: Optional[AgentEvent] = None, agent: Optional[AgentDef] = None,
                 budget: Optional[Budget] = None, now: Optional[datetime] = None,
                 known_cases: Optional[Dict[str, CaseView]] = None, shared_tools: Iterable[str] = ()) -> FakeContext:
    return FakeContext(registry=registry or FakeToolRegistry(), bus=bus or FakeEventBus(), model=model or ScriptedModel(unavailable=True),
                       case=case, event=event, agent=agent, budget=budget, now=now, known_cases=known_cases,
                       shared_tools=shared_tools)
