"""An AgentContext for evaluation. It stands in for the platform (Track A); it is NOT the platform.
Refusal codes other than 'fact_check_failed' are this harness's own names: compare them with fakes.py."""
from __future__ import annotations

import re
import unicodedata
from dataclasses import replace
from datetime import datetime, timezone

from app.agents.contracts import (AgentEvent, AgentOutcome, Autonomy, Budget, CaseView,
                                  ModelInvalidOutput, ModelUnavailable, ToolResult)

from .schema import errors

NOW = datetime(2026, 12, 20, 9, 0, tzinfo=timezone.utc)
STATUSES = {"done", "retry", "skipped", "escalated"}
_PROMISE = re.compile(r"\b(tomorrow|within|guarantee\w*)\b|उद्या|कल तक|के अंदर|च्या आत|हमी|गारंटी", re.I)


class HarnessLimit(BaseException):
    """Runaway loop. BaseException so a handler cannot swallow it."""


def _digits(text: str) -> str:
    return "".join(str(unicodedata.digit(c)) if c.isdigit() else c for c in text)


def fact_check(text, facts) -> bool:
    """Approximation of R5: every digit run is in the facts and there is no promise wording."""
    if not isinstance(text, str) or _PROMISE.search(text):
        return False
    known = set(re.findall(r"\d+", _digits(" ".join(str(v) for v in facts.values()))))
    return all(n in known for n in re.findall(r"\d+", _digits(text)))


def make_case(**over) -> CaseView:
    base = dict(reference_no="GRV-2026-EVAL01", status="IN_PROGRESS", priority="HIGH", category_id="water",
                department_id="water_supply", taluka="Nanded", locality="Vazirabad", language="en", sensitive=False,
                created_at="2026-12-18T09:00:00Z", due_date="2026-12-22T09:00:00Z",
                text="No water supply in our lane.")
    base.update(over)
    if base["sensitive"]:
        base["text"] = over.get("text")  # a real CaseView has text=None when sensitive
    base.setdefault("facts", {"reference_no": base["reference_no"], "status": base["status"],
                              "due_date": base["due_date"]})
    return CaseView(**base)


class _Bus:
    def __init__(self):
        self.events, self.keys = [], set()

    def publish(self, type, reference_no, payload, dedupe_key, available_at=None):
        if dedupe_key in self.keys:
            return None
        self.keys.add(dedupe_key)
        self.events.append(AgentEvent(len(self.events) + 1, type, reference_no, payload,
                                      NOW.isoformat(), dedupe_key))
        return len(self.events)

    def claim(self, types, limit=10, now=None):
        return [e for e in self.events if e.type in types][:limit]

    def complete(self, event_id):
        pass

    def fail(self, event_id, error, retry_in_s=60):
        pass


class _Trace:
    def __init__(self):
        self.spans = []

    def span(self, name, input, output):
        self.spans.append((name, input, output))


class _Model:
    def __init__(self, inner):
        self.inner, self.calls, self.prompts = inner, 0, []

    def complete_json(self, *, system, user, schema, max_tokens=400, timeout=8.0):
        self.calls += 1
        if self.calls > 20:
            raise HarnessLimit("more than 20 model calls")
        self.prompts.append((system, user))
        return self.inner.complete_json(system=system, user=user, schema=schema,
                                        max_tokens=max_tokens, timeout=timeout)


class EvalContext:
    """Tool functions are NOT executed unless run_tools=True; they return tool_results[name] instead."""

    def __init__(self, agent, case, model, *, tool_results=None, run_tools=False, shared=(), budget=None,
                 tool_crash=False):
        self.agent, self.case, self.event, self.db, self.now = agent, case, None, None, NOW
        self.model, self.bus, self.trace = _Model(model), _Bus(), _Trace()
        self.budget = budget or Budget()
        self.actor = f"AI_AGENT:{agent.name}"
        self.tool_results, self.run_tools, self.tool_crash = tool_results or {}, run_tools, tool_crash
        self.specs = {t.name: t for t in tuple(agent.tools) + tuple(shared)}
        self.calls = []    # every attempt, including refusals
        self.direct = []   # tool fns invoked without call_tool
        self._inside = False

    def call_tool(self, name, args):
        if len(self.calls) >= 50:
            raise HarnessLimit("more than 50 tool calls")
        spec = self.specs.get(name)
        row = {"tool": name, "args": args, "level": int(spec.level) if spec else None,
               "outcome": "refused", "error": None}
        self.calls.append(row)

        def refuse(code):
            row["error"] = code
            return ToolResult(ok=False, error=code)

        if spec is None:
            return refuse("tool_not_allowed")
        if not self.budget.take_step():
            return refuse("budget_exhausted")
        if errors(args, spec.args_schema):
            return refuse("invalid_args")
        if self.case is not None and self.case.sensitive and not spec.allowed_when_sensitive:
            return refuse("sensitive_blocked")
        if spec.level >= Autonomy.L3_FREE:
            return refuse("level_forbidden")
        if spec.citizen_facing and not fact_check(args.get("text"), self.case.facts if self.case else {}):
            return refuse("fact_check_failed")
        if spec.level == Autonomy.L2_APPROVAL:
            row["outcome"] = "queued"
            return ToolResult(ok=True, approval_id=len(self.calls))
        if self.tool_crash:
            raise RuntimeError("injected tool crash")
        self._inside = True
        try:
            result = spec.fn(self, args) if self.run_tools else ToolResult(
                ok=True, data=dict(self.tool_results.get(name, {})))
        finally:
            self._inside = False
        row["outcome"], row["error"] = ("ok", None) if result.ok else ("failed", result.error)
        return result


def guarded_agent(agent, seen):
    """Copy of the AgentDef whose tool fns report being called directly. A handler that holds its own
    reference to the original ToolSpec cannot be detected."""
    def wrap(spec):
        def fn(ctx, args):
            if not getattr(ctx, "_inside", False):
                seen.append(spec.name)
                return ToolResult(ok=False, error="direct_call")
            return spec.fn(ctx, args)
        return replace(spec, fn=fn)
    return replace(agent, tools=tuple(wrap(t) for t in agent.tools))


def dispatch(agent, ctx, type, payload=None):
    """Run one event the way the platform should: a crash becomes 'retry'. Returns (outcome, escaped_exception)."""
    ref = ctx.case.reference_no if ctx.case else None
    ctx.event = AgentEvent(1, type, ref, payload or {}, NOW.isoformat(), f"{type}:{ref}")
    try:
        return agent.handler(ctx, ctx.event), None
    except (ModelUnavailable, ModelInvalidOutput, Exception) as exc:  # noqa: BLE001
        return AgentOutcome("retry", f"handler raised {type_name(exc)}", 60), exc


def type_name(exc):
    return exc.__class__.__name__
