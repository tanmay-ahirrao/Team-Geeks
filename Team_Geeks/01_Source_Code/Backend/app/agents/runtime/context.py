"""
AgentContext implementation and the tool guard. `call_tool` is the ONLY way an agent acts.

Guard order (identical to fakes.py; refusal codes are part of the contract, never reword them):
  1. the step is charged (every attempt costs a step, so a looping agent always ends)
  2. unknown_tool         tool not registered, or not in this agent's allow-list / the shared read-only tools (R6)
  3. invalid_args         args are not an object, or fail the tool's args_schema
  4. budget_exhausted     no steps left, or the run's deadline has passed (R8)
  5. sensitive_case       the case (or a case named in the args) is sensitive and the tool is not allowed_when_sensitive (R2)
  6. fact_check_failed    citizen_facing tool whose args['text'] fails the fact check (R5)
  7. level                L0/read: run; L1: run and audit; L2: queue an ApprovalRequest -> error 'queued_for_approval' (R3, R4)
A refusal is a ToolResult(ok=False, error=<code>), never an exception. Errors never carry complaint or provider text (R7).
"""
from __future__ import annotations

import json
import logging
import time
from datetime import datetime
from typing import Any, Dict, List, Optional

from sqlalchemy.orm import Session

from app.agents.contracts import (
    AgentDef, AgentEvent, Autonomy, Budget, CaseView, ModelUnavailable, ToolResult, ToolSpec,
)
from app.agents.runtime import factcheck
from app.agents.runtime.argcheck import schema_errors
from app.agents.runtime.caseview import sensitive_refs
from app.agents.runtime.l2 import queue_l2
from app.agents.runtime.registry import RuntimeRegistry
from app.agents.runtime.util import quotes_text, utcnow
from app.core.config import settings
from app.core.observability import redact_pii
from app.db.models import AuditLog, Grievance

logger = logging.getLogger(__name__)

UNKNOWN_TOOL, INVALID_ARGS, BUDGET_EXHAUSTED = "unknown_tool", "invalid_args", "budget_exhausted"
SENSITIVE_CASE, QUEUED_FOR_APPROVAL, FACT_CHECK_FAILED, TOOL_ERROR = (
    "sensitive_case", "queued_for_approval", "fact_check_failed", "tool_error")
MAX_WHY_WORDS = 25


class BudgetedModel:
    """Wraps the injected ModelClient: counts calls against the budget, honours the run deadline, and refuses to send
    a sensitive case's complaint text to the model (R2, R8). Every failure is ModelUnavailable (callers fall back)."""

    def __init__(self, inner: Any, ctx: "RuntimeContext"):
        self._inner, self._ctx = inner, ctx

    def complete_json(self, *, system: str, user: Dict[str, Any], schema: Dict[str, Any], max_tokens: int = 400,
                      timeout: float = 8.0) -> Dict[str, Any]:
        ctx = self._ctx
        left = ctx.time_left()
        if left <= 0:
            ctx._model_fail("deadline")
            raise ModelUnavailable("deadline")
        if ctx.case is not None and ctx.case.sensitive and ctx._leaks_sensitive_text(system, user):
            ctx._model_fail("sensitive_text_blocked")
            raise ModelUnavailable("sensitive_text_blocked")
        if not ctx.budget.take_model_call():
            ctx._model_fail("budget_exhausted")
            raise ModelUnavailable("budget_exhausted")
        try:
            out = self._inner.complete_json(system=system, user=user, schema=schema, max_tokens=max_tokens,
                                            timeout=min(timeout, settings.AGENTS_MODEL_TIMEOUT_S, max(0.5, left)))
        except ModelUnavailable:
            ctx._model_fail("unavailable")
            raise
        except Exception as e:                       # includes ModelInvalidOutput: counted, text never kept
            ctx.trace.span("model_call", {"calls": ctx.budget.model_calls}, {"error": type(e).__name__})
            raise
        ctx.trace.span("model_call", {"calls": ctx.budget.model_calls}, {"ok": True})
        return out


class RuntimeContext:
    def __init__(self, *, registry: RuntimeRegistry, bus: Any, model: Any, case: Optional[CaseView],
                 event: Optional[AgentEvent], agent: Optional[AgentDef], budget: Optional[Budget], now: Optional[datetime],
                 db: Optional[Session], trace: Any, deadline_s: Optional[float] = None, model_label: str = "none"):
        self.registry, self.bus = registry, bus
        self.case, self.event, self.agent = case, event, agent
        self.trace, self.db = trace, db
        self.budget = budget or Budget(max_steps=settings.AGENTS_MAX_STEPS, max_model_calls=settings.AGENTS_MAX_MODEL_CALLS)
        self.now = now or utcnow()
        self.agent_name = agent.name if agent else "adhoc"
        self.agent_version = agent.version if agent else "0"
        self.actor = f"AI_AGENT:{self.agent_name}"
        self.model_label = model_label
        self.model = BudgetedModel(model, self)
        self._deadline = time.monotonic() + (deadline_s if deadline_s is not None else settings.AGENTS_HANDLER_TIMEOUT_S)
        self._allowed = None if agent is None else ({t.name for t in agent.tools} | registry.shared_names)
        self.actions: List[Dict[str, Any]] = []
        self.model_failed = False
        self._raw_text: Optional[str] = None

    # -- helpers -------------------------------------------------------------------------------------------
    def time_left(self) -> float:
        return self._deadline - time.monotonic()

    def _model_fail(self, why: str) -> None:
        self.model_failed = True
        self.trace.span("model_call", {"calls": self.budget.model_calls}, {"error": why})

    def _leaks_sensitive_text(self, system: str, user: Dict[str, Any]) -> bool:
        if self.db is None or self.case is None:
            return False
        if self._raw_text is None:
            g = self.db.query(Grievance).filter(Grievance.reference_no == self.case.reference_no).first()
            self._raw_text = ((g.normalized_text or "") + " " + (g.raw_text or "")) if g else ""
        blob = system + " " + json.dumps(user, ensure_ascii=False, default=str)
        return quotes_text(blob, self._raw_text)

    def _why(self, args: Dict[str, Any]) -> str:
        cand = args.get("why") if isinstance(args.get("why"), str) else args.get("reason") if isinstance(args.get("reason"), str) else ""
        cand = " ".join(str(redact_pii(cand)).split())
        if not cand or (self.case is not None and quotes_text(cand, self.case.text)) or (self.case is not None and self.case.sensitive):
            return ""
        return " ".join(cand.split()[:MAX_WHY_WORDS])

    def _touches_sensitive(self, args: Dict[str, Any]) -> bool:
        if self.case is not None and self.case.sensitive:
            return True
        refs: List[str] = []
        if isinstance(args.get("reference_no"), str):
            refs.append(args["reference_no"])
        if isinstance(args.get("reference_nos"), list):
            refs.extend(r for r in args["reference_nos"][:200] if isinstance(r, str))
        refs = [r for r in refs if not (self.case and r == self.case.reference_no)]
        return bool(refs and self.db is not None and sensitive_refs(self.db, refs))

    def _record(self, name: str, spec: Optional[ToolSpec], outcome: str, args: Optional[Dict[str, Any]] = None,
                undo: bool = False) -> None:
        self.actions.append({"tool": str(name)[:60], "level": int(spec.level) if spec else None, "outcome": outcome,
                             "why": self._why(args or {}), "undo": bool(undo)})
        self.trace.span("tool_call" if outcome in ("ok", "queued") else "tool_refused",
                        {"tool": str(name)[:60], "level": int(spec.level) if spec else None}, {"outcome": outcome})

    def _refuse(self, name: Any, spec: Optional[ToolSpec], code: str, args: Any = None) -> ToolResult:
        self._record(name if isinstance(name, str) else "?", spec, code, args if isinstance(args, dict) else {})
        if code == UNKNOWN_TOOL:
            logger.warning("agent %s named a tool it may not call (refused)", self.agent_name)   # tool name deliberately not logged
        return ToolResult(ok=False, error=code)

    def _audit(self, spec: ToolSpec, outcome: str, prefix: str = "") -> None:
        if self.db is None or spec.read_only:
            return
        try:
            self.db.add(AuditLog(
                actor=self.actor, agent_name=self.agent_name, model_name=self.model_label,
                tool_action=f"{prefix}{spec.name}"[:100], affected_record=(self.case.reference_no if self.case else "SYSTEM"),
                policy_rule=f"RULE_AGENT_L{int(spec.level)}", trace_id=getattr(self.trace, "trace_id", None),
                summary=f"{self.agent_name} v{self.agent_version}: {prefix}{spec.name} -> {outcome}"))
            self.db.commit()
        except Exception:
            self.db.rollback()
            logger.warning("audit write failed for agent %s", self.agent_name)

    def _precheck(self, name: str, args: Any, took_step: bool) -> "tuple[Optional[ToolSpec], Optional[str]]":
        spec = self.registry.get(name)
        if spec is None or (self._allowed is not None and name not in self._allowed):
            return spec, UNKNOWN_TOOL
        if not isinstance(args, dict) or schema_errors(spec.args_schema, args):
            return spec, INVALID_ARGS
        if not took_step or self.time_left() <= 0:
            return spec, BUDGET_EXHAUSTED
        if not spec.allowed_when_sensitive and self._touches_sensitive(args):
            return spec, SENSITIVE_CASE
        if spec.citizen_facing and not factcheck.check(args.get("text"), self.case.facts if self.case else {}):
            return spec, FACT_CHECK_FAILED
        if spec.level == Autonomy.L3_FREE or int(spec.level) > 2:
            return spec, UNKNOWN_TOOL
        return spec, None

    # -- the guard -----------------------------------------------------------------------------------------
    def call_tool(self, name: str, args: Dict[str, Any]) -> ToolResult:
        took = self.budget.take_step()
        spec, code = self._precheck(name, args, took)
        if code:
            return self._refuse(name, spec, code, args)
        assert spec is not None
        if spec.level == Autonomy.L2_APPROVAL:
            try:
                res = queue_l2(self, spec, args)
            except Exception as e:
                if self.db is not None:
                    self.db.rollback()
                logger.warning("L2 queue failed (%s)", type(e).__name__)
                return self._refuse(name, spec, TOOL_ERROR, args)
            if res.error == QUEUED_FOR_APPROVAL:
                self._record(name, spec, "queued", args)
                self._audit(spec, f"queued approval #{res.approval_id}")
            else:
                self._record(name, spec, res.error or INVALID_ARGS, args)
            return res
        res = self._run(spec, args)
        self._record(name, spec, "ok" if res.ok else (res.error or "refused"), args,
                     undo=bool(res.ok and isinstance(res.data, dict) and res.data.get("undo")))
        if not spec.read_only:
            self._audit(spec, "ok" if res.ok else (res.error or "refused"))
        return res

    def _run(self, spec: ToolSpec, args: Dict[str, Any]) -> ToolResult:
        try:
            res = spec.fn(self, args)
            if not isinstance(res, ToolResult):
                return ToolResult(ok=False, error=TOOL_ERROR)
            return res
        except Exception as e:
            if self.db is not None:
                self.db.rollback()
            logger.warning("tool %s raised %s", spec.name, type(e).__name__)      # class only: never the message (R7)
            return ToolResult(ok=False, error=TOOL_ERROR)

    def execute_approved(self, spec: ToolSpec, args: Dict[str, Any]) -> ToolResult:
        """Run an L2 tool AFTER a human approved it. Everything that can have changed since queuing is checked again."""
        if not isinstance(args, dict) or schema_errors(spec.args_schema, args):
            return ToolResult(ok=False, error=INVALID_ARGS)
        if not spec.allowed_when_sensitive and self._touches_sensitive(args):
            return ToolResult(ok=False, error=SENSITIVE_CASE)
        if spec.citizen_facing and not factcheck.check(args.get("text"), self.case.facts if self.case else {}):
            return ToolResult(ok=False, error=FACT_CHECK_FAILED)
        res = self._run(spec, args)
        self._record(spec.name, spec, "ok" if res.ok else (res.error or "refused"), args)
        self._audit(spec, "ok" if res.ok else (res.error or "refused"), prefix="approved:")
        return res
