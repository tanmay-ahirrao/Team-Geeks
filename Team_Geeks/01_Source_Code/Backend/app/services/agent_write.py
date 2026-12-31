"""
Guarded WRITE tools (Part B). Runs AFTER the policy gate, and only inside this module's guards.

Tools: assign_department(department_id), create_work_order(), send_status_update(template_id), finish().

What the guard enforces (code, never the prompt):
  * assign_department: target must be the category's responsible department, or a valid transfer target
    (the secondary department found by the existing mixed-department detector). Never for an unknown id.
    Sensitive holds are never transferred.
  * create_work_order: only after assignment, and only when the gate verdict is AUTO_HANDLE.
  * send_status_update: fixed, translated templates only (no free text, no extra args). A template that
    reports an outcome (AUTO_ASSIGNED) is refused unless the verdict is AUTO_HANDLE and the work order exists.
    SENSITIVE_HOLD / HUMAN_REVIEW only ever get a neutral "received / under review" acknowledgement.
  * There is no tool that resolves, closes, or changes a verdict. Such a request is an unknown tool.
Every executed write, and every blocked attempt, gets an audit row with actor "AI_AGENT".
All notifications stay simulated (console / simulated channels).
"""
from __future__ import annotations

import json
import logging
from dataclasses import dataclass, field
from typing import Any, Callable, Dict, List, Optional, Tuple

from sqlalchemy.orm import Session

from app.core.config import settings
from app.core.observability import tracer
from app.db.models import AuditLog, Category, Department, Grievance
from app.services.agent_loop import ModelBudget, _Planner, _argkey, planner_is_available
from app.services.policy_gate import PolicyGateDecision

logger = logging.getLogger(__name__)

WRITE_TOOLS = ("assign_department", "create_work_order", "send_status_update", "finish")
ACTOR = "AI_AGENT"

# --------------------------------------------------------------------------- fixed, translated templates
TEMPLATES: Dict[str, Dict[str, str]] = {
    "AUTO_ASSIGNED": {
        "en": "Your grievance {ref} regarding {subcategory} has been auto-triaged and assigned to {assignee}. "
              "Resolution expected within {sla} days.",
        "mr": "तुमची तक्रार {ref} ({subcategory}) स्वयंचलित पद्धतीने वर्गीकृत करून {assignee} यांच्याकडे सोपवली आहे. "
              "निराकरण {sla} दिवसांत अपेक्षित आहे.",
        "hi": "आपकी शिकायत {ref} ({subcategory}) को स्वचालित रूप से वर्गीकृत कर {assignee} को सौंपा गया है। "
              "समाधान {sla} दिनों के भीतर अपेक्षित है।",
    },
    "UNDER_REVIEW": {
        "en": "Your grievance {ref} is under review by our nodal officer desk.",
        "mr": "तुमची तक्रार {ref} अधिकारी पुनरावलोकनासाठी पाठवली आहे.",
        "hi": "आपकी शिकायत {ref} नोडल अधिकारी की समीक्षा में है।",
    },
    "CONFIDENTIAL_RECEIVED": {
        "en": "Your confidential submission {ref} has been received and securely assigned directly to a designated "
              "senior officer. Your identity is protected.",
        "mr": "तुमची गोपनीय तक्रार {ref} प्राप्त झाली असून ती वरिष्ठ अधिकाऱ्याकडे सुरक्षितपणे सोपवली आहे. "
              "तुमची ओळख सुरक्षित आहे.",
        "hi": "आपकी गोपनीय शिकायत {ref} प्राप्त हो गई है और सुरक्षित रूप से वरिष्ठ अधिकारी को सौंपी गई है। "
              "आपकी पहचान सुरक्षित है।",
    },
}
# Which templates a verdict may ever use. An outcome message needs AUTO_HANDLE.
ALLOWED_TEMPLATES = {
    "AUTO_HANDLE": {"AUTO_ASSIGNED"},
    "HUMAN_REVIEW": {"UNDER_REVIEW"},
    "SENSITIVE_HOLD": {"CONFIDENTIAL_RECEIVED"},
}
DEFAULT_TEMPLATE = {"AUTO_HANDLE": "AUTO_ASSIGNED", "HUMAN_REVIEW": "UNDER_REVIEW",
                    "SENSITIVE_HOLD": "CONFIDENTIAL_RECEIVED"}
ARG_KEYS = {"assign_department": {"department_id"}, "send_status_update": {"template_id"},
            "create_work_order": set(), "finish": set()}


def _lang_code(grievance: Grievance) -> str:
    lang = (grievance.language or "English").lower()
    return "mr" if "marathi" in lang else "hi" if "hindi" in lang else "en"


def render_template(template_id: str, grievance: Grievance, category: Optional[Category]) -> str:
    t = TEMPLATES[template_id][_lang_code(grievance)]
    return t.format(
        ref=grievance.reference_no,
        subcategory=category.subcategory if category else "your issue",
        assignee=grievance.assigned_to or "the duty officer",
        sla=category.sla_days if category else 7,
    )


# --------------------------------------------------------------------------- state
@dataclass
class WriteState:
    grievance: Grievance
    category: Optional[Category]
    decision: PolicyGateDecision
    db: Session
    trace_id: str
    agent: Any                                   # ActionAgent: owns the real assignment / work-order / outbox code
    allowed_depts: Dict[str, str]                # department_id -> "primary" | "transfer"
    max_steps: int
    done: set = field(default_factory=set)
    seen: set = field(default_factory=set)
    steps: List[Dict[str, Any]] = field(default_factory=list)
    actions_taken: List[str] = field(default_factory=list)
    work_order: Any = None
    notified: bool = False
    finished: bool = False

    @property
    def verdict(self) -> str:
        return self.decision.verdict

    @property
    def masked(self) -> bool:
        return bool(self.grievance.identity_mask or self.decision.identity_mask)


@dataclass
class WriteResult:
    state: WriteState
    planner_mode: str
    planner_reason: str
    model_calls: int

    def summary(self) -> Dict[str, Any]:
        return {
            "planner_mode": self.planner_mode, "planner_reason": self.planner_reason,
            "model_calls": self.model_calls,
            "steps": [{k: s[k] for k in ("n", "tool", "source", "blocked", "blocked_reason") if k in s}
                      for s in self.state.steps],
        }


# --------------------------------------------------------------------------- guard
def required_tools(st: WriteState) -> List[str]:
    req = []
    if st.category is not None:
        req.append("assign_department")
    if st.verdict == "AUTO_HANDLE" and st.category is not None:
        req.append("create_work_order")
    req.append("send_status_update")
    return req


def next_required(st: WriteState) -> Tuple[str, Dict[str, Any]]:
    for t in required_tools(st):
        if t not in st.done:
            if t == "assign_department":
                primary = next(d for d, kind in st.allowed_depts.items() if kind == "primary")
                return t, {"department_id": primary}
            if t == "send_status_update":
                return t, {"template_id": DEFAULT_TEMPLATE[st.verdict]}
            return t, {}
    return "finish", {}


def guard(st: WriteState, action: str, args: Any) -> Optional[str]:
    if action not in WRITE_TOOLS:
        return "unknown_tool"                    # includes any close / resolve / set_verdict attempt
    if not isinstance(args, dict):
        return "bad_args"
    if set(args) - ARG_KEYS[action]:
        return "free_text_or_extra_args_not_allowed"
    if (action, _argkey(args)) in st.seen or (action != "finish" and action in st.done):
        return "repeat"

    if action == "assign_department":
        if st.category is None:
            return "no_category"
        dep = args.get("department_id")
        if not isinstance(dep, str) or dep not in st.allowed_depts:
            return "department_not_allowed"
        if st.allowed_depts[dep] == "transfer" and st.verdict == "SENSITIVE_HOLD":
            return "transfer_not_allowed_for_sensitive"
        return None
    if action == "create_work_order":
        if st.verdict != "AUTO_HANDLE":
            return "work_order_requires_auto_handle"
        if st.category is not None and "assign_department" not in st.done:
            return "assign_first"
        return None
    if action == "send_status_update":
        tid = args.get("template_id")
        if not isinstance(tid, str) or tid not in TEMPLATES:
            return "unknown_template"
        if tid not in ALLOWED_TEMPLATES[st.verdict]:
            return "template_not_allowed_for_verdict"
        if tid == "AUTO_ASSIGNED" and ("create_work_order" not in st.done):
            return "work_not_dispatched_yet"
        if st.notified:
            return "already_notified"
        return None
    if action == "finish":
        return "premature_finish" if any(t not in st.done for t in required_tools(st)) else None
    return "unknown_tool"


def allowed_now(st: WriteState) -> List[str]:
    probes = {"assign_department": {"department_id": next((d for d, k in st.allowed_depts.items() if k == "primary"), "")},
              "send_status_update": {"template_id": DEFAULT_TEMPLATE[st.verdict]}}
    return [t for t in WRITE_TOOLS if guard(st, t, probes.get(t, {})) is None]


# --------------------------------------------------------------------------- audited tools
def _audit(st: WriteState, tool: str, summary: str, blocked: bool = False) -> None:
    st.db.add(AuditLog(
        actor=ACTOR, agent_name="WriteAgent", model_name="guarded_tool",
        tool_action=("blocked:" + tool) if blocked else tool,
        affected_record=st.grievance.reference_no, confidence=st.decision.confidence,
        policy_rule=st.decision.rule_id, summary=summary[:500], trace_id=st.trace_id))


def _t_assign(st: WriteState, args: Dict[str, Any]) -> str:
    dep = args["department_id"]
    g, cat = st.grievance, st.category
    g.department_id = dep
    g.assigned_to = st.agent._pick_balanced_assignee(dep, cat.default_assignee if dep == cat.responsible_department_id else "Nodal Officer", st.db)
    kind = st.allowed_depts[dep]
    return f"assigned to department {dep} ({kind})"


def _t_work_order(st: WriteState, args: Dict[str, Any]) -> str:
    st.work_order = st.agent._create_work_order(st.grievance, st.category, st.db)
    wo = st.work_order
    st.actions_taken.append(f"WorkOrder created (ID: {wo.id}) dispatched to webhook {wo.mock_webhook_id}")
    return f"work order {wo.id} created (simulated webhook)"


def _t_send(st: WriteState, args: Dict[str, Any]) -> str:
    tid = args["template_id"]
    msg = render_template(tid, st.grievance, st.category)
    st.agent._send_notifications(st.grievance, msg, st.db)
    st.notified = True
    if tid == "AUTO_ASSIGNED":
        st.actions_taken.append("Simulated Email & WhatsApp dispatch confirmation sent to citizen")
    return f"simulated notification sent with template {tid}"


def _t_finish(st: WriteState, args: Dict[str, Any]) -> str:
    st.finished = True
    return "finished"


TOOLS: Dict[str, Callable[[WriteState, Dict[str, Any]], str]] = {
    "assign_department": _t_assign, "create_work_order": _t_work_order,
    "send_status_update": _t_send, "finish": _t_finish,
}

WRITE_SYSTEM = (
    "You are the action step of a grievance agent. The policy verdict is already fixed by code. Reply with ONE JSON "
    'object only: {"rationale": "<=25 words", "action": "<tool>", "args": {}}. Choose only from allowed_now. Tools: '
    "assign_department(department_id); create_work_order(); send_status_update(template_id from allowed_templates); "
    "finish(). You cannot resolve or close anything and you cannot write free text to citizens."
)


def _llm_write_planner(summary: Dict[str, Any]) -> str:
    from app.services.sarvam import sarvam_client
    msgs = [{"role": "system", "content": WRITE_SYSTEM}, {"role": "user", "content": json.dumps(summary)}]
    return sarvam_client.chat_completion_strict(
        msgs, temperature=0.0, max_tokens=150, timeout=settings.AGENT_PLANNER_TIMEOUT_SECONDS)


def _summary(st: WriteState, step_no: int) -> Dict[str, Any]:
    return {"step": step_no, "verdict": st.verdict, "done": sorted(st.done), "allowed_now": allowed_now(st),
            "allowed_departments": sorted(st.allowed_depts), "allowed_templates": sorted(ALLOWED_TEMPLATES[st.verdict])}


def allowed_departments(category: Optional[Category], grievance: Grievance, db: Session) -> Dict[str, str]:
    if category is None:
        return {}
    from app.services.clustering import detect_secondary_department
    out = {category.responsible_department_id: "primary"}
    sec = detect_secondary_department(grievance.normalized_text or grievance.raw_text or "", category.responsible_department_id)
    if sec and sec not in out and db.get(Department, sec) is not None:
        out[sec] = "transfer"
    return out


def run_write_phase(
    agent: Any, grievance: Grievance, category: Optional[Category], decision: PolicyGateDecision, db: Session,
    trace_id: str, planner_fn: Optional[Callable[[Dict[str, Any]], str]] = None,
    planner_mode: Optional[str] = None, budget: Optional[ModelBudget] = None,
    allow_model: bool = True, max_steps: Optional[int] = None,
) -> WriteResult:
    mode = (planner_mode or settings.AGENT_PLANNER_MODE or "auto").lower()
    if mode not in ("auto", "llm", "fixed"):
        mode = "auto"
    if planner_fn is None and mode != "fixed" and allow_model and planner_is_available():
        planner_fn = _llm_write_planner
    planner = _Planner(planner_fn, mode, budget or ModelBudget(0), allow_model, call_cap=1)
    st = WriteState(grievance=grievance, category=category, decision=decision, db=db, trace_id=trace_id,
                    agent=agent, allowed_depts=allowed_departments(category, grievance, db),
                    max_steps=max_steps or settings.AGENT_MAX_WRITE_STEPS)

    for step_no in range(1, st.max_steps + 1):
        if st.finished:
            break
        proposed, source = (None, "code_default")
        if step_no == 1:                                          # the only choice worth a model call: ordering
            proposed, source = planner.propose(_summary(st, step_no))
        elif planner.failed:
            source = "fixed_fallback"
        elif not planner.usable:
            source = "fixed"
        action, args = (proposed.action, proposed.args) if proposed else next_required(st)
        reason = guard(st, action, args) if proposed else None
        rec: Dict[str, Any] = {"n": step_no, "source": source}
        if reason:
            _audit(st, str(action)[:40], f"blocked ({reason})", blocked=True)
            tracer.log_span(trace_id=trace_id, name=f"Write_Step_{step_no}_blocked",
                            input_data={"agent": "WriteAgent", "tool": str(action)[:40], "planner_source": source},
                            output_data={"blocked": True, "reason": reason, "verdict": st.verdict},
                            is_identity_masked=st.masked)
            rec.update(blocked=True, blocked_reason=reason)
            action, args = next_required(st)
            rec["source"] = "guard" if source == "llm" else source
        detail = TOOLS[action](st, args)
        st.done.add(action)
        st.seen.add((action, _argkey(args)))
        if action != "finish":
            _audit(st, action, detail)
        rec["tool"] = action
        st.steps.append(rec)
        tracer.log_span(trace_id=trace_id, name=f"Write_Step_{step_no}_{action}",
                        input_data={"agent": "WriteAgent", "tool": action, "planner_source": rec["source"],
                                    "args": {k: v for k, v in args.items() if k in ("department_id", "template_id")}},
                        output_data={"verdict": st.verdict, "policy_rule": st.decision.rule_id,
                                     "blocked_replacement": bool(rec.get("blocked"))},
                        is_identity_masked=st.masked)

    # The step cap must never leave a citizen without their acknowledgement or a case without its department.
    for t in required_tools(st):
        if t not in st.done:
            _, a = next_required(st)
            TOOLS[t](st, a)
            st.done.add(t)
            _audit(st, t, "completed by code after step cap")
            st.steps.append({"n": len(st.steps) + 1, "source": "guard", "tool": t, "blocked": True,
                             "blocked_reason": "step_cap_reached"})
    return WriteResult(state=st, planner_mode=planner.mode, planner_reason=planner.reason, model_calls=planner.calls)
