"""
Guarded triage agent loop (Part A).

The model may only PROPOSE one JSON action per step. Code validates it (Pydantic), guards it
(order, preconditions, repeats, unknown tools), executes it and appends an observation.

What the model can never do (enforced here, not in the prompt):
  * set a verdict, or change a category flag (sensitive / identity_hiding / auto_resolution_allowed)
  * call any close / resolve action (no such tool exists)
  * upgrade anything: `escalate_to_human` can only turn AUTO_HANDLE into HUMAN_REVIEW
  * skip retrieval, the duplicate check or the policy gate before `finish`

If the model is unavailable, slow, or returns invalid JSON twice, the loop continues with a fixed order
and says so (`planner_mode = "fixed_fallback"`). That is returned in the response and written to the trace.

Spans never contain complaint text or personal data: only tool names, case ids, scores, rule ids, counts.
"""
from __future__ import annotations

import json
import logging
import re
from dataclasses import dataclass, field
from typing import Any, Callable, Dict, List, Optional, Tuple

from pydantic import BaseModel, ConfigDict, ValidationError, field_validator
from sqlalchemy.orm import Session

from app.core.config import settings
from app.core.observability import tracer, redact_pii
from app.db.models import Category, Grievance
from app.nlp.retrieval import retrieval_engine
from app.services.classifier import classify_category
from app.services.policy_gate import PolicyGateDecision, evaluate_policy_gate

logger = logging.getLogger(__name__)

TRIAGE_TOOLS = (
    "search_cases", "refine_search", "get_category_policy", "find_categories",
    "check_duplicates", "assess_policy", "escalate_to_human", "finish",
)
REQUIRED_ORDER = ("search_cases", "check_duplicates", "assess_policy", "finish")
MAX_READ_CALLS = 2                 # get_category_policy / find_categories, each
MAX_REFINE_QUERY_CHARS = 300
SEVERITY = {"AUTO_HANDLE": 0, "HUMAN_REVIEW": 1, "SENSITIVE_HOLD": 2}
QUALITY_RANK = {"WEAK": 0, "MEDIUM": 1, "STRONG": 2}
AGENT_ESCALATION_RULE = "RULE_AGENT_ESCALATION"


# --------------------------------------------------------------------------- action schema
class AgentAction(BaseModel):
    model_config = ConfigDict(extra="forbid")
    rationale: str
    action: str
    args: Dict[str, Any] = {}

    @field_validator("rationale")
    @classmethod
    def _short(cls, v: str) -> str:
        if len(v.split()) > 25:
            raise ValueError("rationale must be <= 25 words")
        return v

    @field_validator("action")
    @classmethod
    def _norm(cls, v: str) -> str:
        return v.strip()


def parse_action(raw: str) -> AgentAction:
    """Extract the first JSON object from the model text and validate it. Raises ValueError/ValidationError."""
    text = (raw or "").strip()
    text = re.sub(r"^```(?:json)?|```$", "", text, flags=re.MULTILINE).strip()
    a, b = text.find("{"), text.rfind("}")
    if a < 0 or b <= a:
        raise ValueError("no JSON object")
    return AgentAction.model_validate(json.loads(text[a:b + 1]))


# --------------------------------------------------------------------------- budget + planner
class ModelBudget:
    """At most N model calls per complaint, shared by the triage loop and the write loop."""

    def __init__(self, total: Optional[int] = None):
        self.total = settings.AGENT_MODEL_CALL_BUDGET if total is None else total
        self.used = 0

    @property
    def left(self) -> int:
        return max(0, self.total - self.used)

    def take(self) -> bool:
        if self.left <= 0:
            return False
        self.used += 1
        return True


PLANNER_SYSTEM = (
    "You are the planning step of a grievance triage agent. Reply with ONE JSON object only, no prose, no markdown: "
    '{"rationale": "<=25 words", "action": "<tool>", "args": {}}. '
    "Choose only from allowed_now. You cannot set verdicts, categories or flags, and you cannot close or resolve "
    "anything. Tools: search_cases(); refine_search(query = short ENGLISH rewrite of the complaint); "
    "get_category_policy(category_id); find_categories(keyword); check_duplicates(); assess_policy(); "
    "escalate_to_human(reason); finish()."
)


def llm_planner(summary: Dict[str, Any], budget_note: str = "") -> str:
    """Production planner. Returns raw model text or raises PlannerUnavailable."""
    from app.services.sarvam import sarvam_client
    msgs = [
        {"role": "system", "content": PLANNER_SYSTEM},
        {"role": "user", "content": json.dumps(summary, ensure_ascii=False)},
    ]
    return sarvam_client.chat_completion_strict(
        msgs, temperature=0.0, max_tokens=200, timeout=settings.AGENT_PLANNER_TIMEOUT_SECONDS
    )


def planner_is_available() -> bool:
    from app.services.sarvam import sarvam_client
    return sarvam_client.is_configured


# --------------------------------------------------------------------------- state
@dataclass
class TriageState:
    grievance: Grievance
    db: Session
    trace_id: str
    llm_confidence: float
    guard_res: Any
    query: str                                  # canonical English query; never sent to a span
    max_steps: int
    results: Optional[Dict[str, Any]] = None
    refine_used: bool = False
    dup: Optional[Dict[str, Any]] = None
    category: Optional[Category] = None
    cat_id: Optional[str] = None
    fused: float = 0.0
    decision: Optional[PolicyGateDecision] = None
    escalated: bool = False
    done: set = field(default_factory=set)
    seen: set = field(default_factory=set)
    read_calls: Dict[str, int] = field(default_factory=lambda: {"get_category_policy": 0, "find_categories": 0})
    steps: List[Dict[str, Any]] = field(default_factory=list)
    observations: List[Dict[str, Any]] = field(default_factory=list)
    finished: bool = False
    asked: set = field(default_factory=set)       # decision points already put to the model (once each)

    @property
    def masked(self) -> bool:
        return bool(self.grievance.identity_mask)

    @property
    def quality(self) -> str:
        return (self.results or {}).get("retrieval_quality", "WEAK")


@dataclass
class TriageResult:
    state: TriageState
    planner_mode: str
    planner_reason: str
    model_calls: int

    def summary(self) -> Dict[str, Any]:
        """Safe to return to the client: no complaint text, no other citizen's data."""
        return {
            "planner_mode": self.planner_mode,
            "planner_reason": self.planner_reason,
            "model_calls": self.model_calls,
            "escalated_by_agent": self.state.escalated,
            "steps": [
                {k: s[k] for k in ("n", "tool", "source", "blocked", "blocked_reason") if k in s}
                for s in self.state.steps
            ],
        }


# --------------------------------------------------------------------------- guard
def _argkey(args: Dict[str, Any]) -> str:
    return json.dumps(args, sort_keys=True, ensure_ascii=False)


def next_required(st: TriageState) -> Tuple[str, Dict[str, Any]]:
    for tool in REQUIRED_ORDER:
        if tool == "finish" or tool not in st.done:
            return tool, {}
    return "finish", {}


def required_remaining(st: TriageState) -> int:
    return sum(1 for t in REQUIRED_ORDER if t == "finish" or t not in st.done)


def guard(st: TriageState, action: str, args: Dict[str, Any]) -> Optional[str]:
    """Return None if the action may run, otherwise a short reason code. Pure code, no model involved."""
    if action not in TRIAGE_TOOLS:
        return "unknown_tool"
    if not isinstance(args, dict):
        return "bad_args"
    key = (action, _argkey(args))
    if key in st.seen:
        return "repeat"
    if action in ("search_cases", "check_duplicates", "assess_policy", "escalate_to_human") and action in st.done:
        return "repeat"

    if action == "search_cases":
        return None
    if action == "refine_search":
        if "search_cases" not in st.done:
            return "precondition_search_first"
        if st.refine_used:
            return "refine_already_used"
        if "assess_policy" in st.done:
            return "too_late_after_policy"
        if st.quality not in ("WEAK", "MEDIUM"):
            return "retrieval_already_strong"
        q = args.get("query")
        if not isinstance(q, str) or not q.strip() or len(q) > MAX_REFINE_QUERY_CHARS:
            return "bad_args"
        return None
    if action == "get_category_policy":
        cid = args.get("category_id")
        if not isinstance(cid, str) or not re.fullmatch(r"C\d{3}", cid.strip().upper()):
            return "bad_args"
        return "read_limit" if st.read_calls[action] >= MAX_READ_CALLS else None
    if action == "find_categories":
        kw = args.get("keyword")
        if not isinstance(kw, str) or not (2 <= len(kw.strip()) <= 40):
            return "bad_args"
        return "read_limit" if st.read_calls[action] >= MAX_READ_CALLS else None
    if action == "check_duplicates":
        return None
    if action == "assess_policy":
        return None if "search_cases" in st.done else "precondition_search_first"
    if action == "escalate_to_human":
        if "assess_policy" not in st.done:
            return "precondition_policy_first"
        if not st.decision or st.decision.verdict != "AUTO_HANDLE":
            return "nothing_to_downgrade"
        return None
    if action == "finish":
        missing = [t for t in ("search_cases", "check_duplicates", "assess_policy") if t not in st.done]
        return "premature_finish" if missing else None
    return "unknown_tool"


def allowed_now(st: TriageState) -> List[str]:
    out = []
    probes = {
        "refine_search": {"query": "x"}, "get_category_policy": {"category_id": "C001"},
        "find_categories": {"keyword": "xx"},
    }
    for t in TRIAGE_TOOLS:
        if guard(st, t, probes.get(t, {})) is None:
            out.append(t)
    return out


# --------------------------------------------------------------------------- tools
def _top(results: Optional[Dict[str, Any]], n: int = 3) -> List[Dict[str, Any]]:
    return [
        {"id": x["grievance_id"], "similarity": x["similarity"]}
        for x in ((results or {}).get("neighbors") or [])[:n]
    ]


def _t_search_cases(st: TriageState, args: Dict[str, Any]) -> Dict[str, Any]:
    # The model's query (if any) is ignored on purpose: the first search always uses the canonical text.
    g = st.grievance
    st.results = retrieval_engine.search(
        query=st.query, db=st.db, top_k=5, taluka_filter=g.taluka, locality_filter=g.locality)
    r = st.results
    obs = {"retrieval_quality": r["retrieval_quality"], "neighbors": len(r["neighbors"]),
           "top": _top(r), "sensitive_neighbors": r["sensitive_neighbor_count"]}
    tracer.log_span(
        trace_id=st.trace_id, name="Case_Memory_RAG_Retrieval",
        input_data={"taluka_filter": g.taluka, "query_chars": len(st.query)},
        output_data={"retrieval_quality": obs["retrieval_quality"],
                     "sensitive_neighbors_found": obs["sensitive_neighbors"], "top_precedents": [
                         {"id": n["grievance_id"], "sim": n["similarity"], "category": n["category_id"]}
                         for n in r["neighbors"][:3]]},
        is_identity_masked=st.masked)
    return obs


def _t_refine_search(st: TriageState, args: Dict[str, Any]) -> Dict[str, Any]:
    st.refine_used = True
    g = st.grievance
    q = args["query"].strip()
    new = retrieval_engine.search(query=q, db=st.db, top_k=5,
                                  taluka_filter=g.taluka, locality_filter=g.locality)
    old = st.results or {}
    old_top = (old.get("neighbors") or [{"similarity": 0.0}])[0]["similarity"]
    new_top = (new.get("neighbors") or [{"similarity": 0.0}])[0]["similarity"]
    better = (QUALITY_RANK.get(new["retrieval_quality"], 0), new_top) > (QUALITY_RANK.get(old.get("retrieval_quality", "WEAK"), 0), old_top)
    if better:
        # A refined query may improve evidence, but it can never hide a sensitivity signal.
        new["sensitive_neighbor_count"] = max(new["sensitive_neighbor_count"], old.get("sensitive_neighbor_count", 0))
        st.results = new
    else:
        st.results["sensitive_neighbor_count"] = max(
            old.get("sensitive_neighbor_count", 0), new["sensitive_neighbor_count"])
    return {"adopted": bool(better), "retrieval_quality": st.quality, "top": _top(st.results)}


def _t_get_category_policy(st: TriageState, args: Dict[str, Any]) -> Dict[str, Any]:
    st.read_calls["get_category_policy"] += 1
    cid = args["category_id"].strip().upper()
    c = st.db.query(Category).filter(Category.category_id == cid).first()
    if not c:
        return {"category_id": cid, "found": False}
    return {"category_id": cid, "found": True, "sensitive": bool(c.sensitive),
            "identity_hiding": bool(c.identity_hiding), "auto_resolution_allowed": bool(c.auto_resolution_allowed),
            "sla_days": c.sla_days, "department_id": c.responsible_department_id}


def _t_find_categories(st: TriageState, args: Dict[str, Any]) -> Dict[str, Any]:
    st.read_calls["find_categories"] += 1
    kw = args["keyword"].strip().lower()
    rows = st.db.query(Category).all()
    hits = [{"category_id": c.category_id, "subcategory": c.subcategory} for c in rows
            if kw in (c.category or "").lower() or kw in (c.subcategory or "").lower()][:5]
    return {"matches": hits}


def _t_check_duplicates(st: TriageState, args: Dict[str, Any]) -> Dict[str, Any]:
    # SUGGEST ONLY. This is a read-only scan; the incident suggestion itself is written by the existing
    # clustering step after triage and always waits for officer confirmation. Nothing is merged here.
    from app.services.clustering import clustering_engine
    cand, sim = clustering_engine.find_best_match(st.grievance, st.db)
    st.dup = {"found": cand is not None, "best_score": round(sim, 3) if cand is not None else None}
    return dict(st.dup, mode="suggest_only")


def _resolve_category(st: TriageState) -> None:
    g, db, guard_res = st.grievance, st.db, st.guard_res
    neighbors = (st.results or {}).get("neighbors") or []
    if guard_res.is_sensitive and guard_res.sensitive_category_id:
        cat_id = guard_res.sensitive_category_id
    else:
        cat_id = g.category_id
        if not cat_id or not db.query(Category).filter(Category.category_id == cat_id).first():
            cls = classify_category(
                g.raw_text, db, normalized_english=st.query,
                retrieval_vote=(st.results or {}).get("top_category_vote"),
                retrieval_sim=neighbors[0]["similarity"] if neighbors else 0.0)
            cat_id = cls["category_id"]
    st.cat_id = cat_id
    st.category = db.query(Category).filter(Category.category_id == cat_id).first()


def _t_assess_policy(st: TriageState, args: Dict[str, Any]) -> Dict[str, Any]:
    from app.services.orchestrator import calculate_fused_confidence
    _resolve_category(st)
    r = st.results or {}
    neighbors = r.get("neighbors") or []
    top_sim = neighbors[0]["similarity"] if neighbors else 0.50
    agreement = (sum(1 for n in neighbors if n["category_id"] == st.cat_id) / len(neighbors)) if neighbors else 0.50
    st.fused = calculate_fused_confidence(st.llm_confidence, top_sim, agreement)
    st.decision = evaluate_policy_gate(
        category=st.category, fused_confidence=st.fused,
        retrieval_quality=r.get("retrieval_quality", "WEAK"),
        sensitive_neighbor_count=r.get("sensitive_neighbor_count", 0),
        complaint_text=st.grievance.raw_text)
    d = st.decision
    tracer.log_span(
        trace_id=st.trace_id, name="Deterministic_Policy_Gate",
        input_data={"category_id": st.cat_id, "fused_confidence": st.fused,
                    "retrieval_quality": r.get("retrieval_quality"),
                    "sensitive_neighbors": r.get("sensitive_neighbor_count", 0)},
        output_data={"verdict": d.verdict, "rule_id": d.rule_id, "can_auto_resolve": d.can_auto_resolve,
                     "identity_masked": d.identity_mask, "reason": d.reason},
        is_identity_masked=d.identity_mask)
    return {"verdict": d.verdict, "rule_id": d.rule_id, "confidence": d.confidence, "category_id": st.cat_id}


def _t_escalate(st: TriageState, args: Dict[str, Any]) -> Dict[str, Any]:
    old = st.decision
    # The model's free-text reason is discarded: citizen/staff-visible text is always this fixed sentence.
    st.decision = PolicyGateDecision(
        verdict="HUMAN_REVIEW", rule_id=AGENT_ESCALATION_RULE,
        reason="The triage agent asked for officer verification before any automated handling.",
        identity_mask=old.identity_mask, can_auto_resolve=False, confidence=old.confidence)
    st.escalated = True
    return {"verdict": "HUMAN_REVIEW", "rule_id": AGENT_ESCALATION_RULE}


def _t_finish(st: TriageState, args: Dict[str, Any]) -> Dict[str, Any]:
    st.finished = True
    return {"finished": True}


TOOL_FUNCS: Dict[str, Callable[[TriageState, Dict[str, Any]], Dict[str, Any]]] = {
    "search_cases": _t_search_cases, "refine_search": _t_refine_search,
    "get_category_policy": _t_get_category_policy, "find_categories": _t_find_categories,
    "check_duplicates": _t_check_duplicates, "assess_policy": _t_assess_policy,
    "escalate_to_human": _t_escalate, "finish": _t_finish,
}


# --------------------------------------------------------------------------- planner plumbing
def _summary_for_model(st: TriageState, step_no: int, send_excerpt: bool) -> Dict[str, Any]:
    s: Dict[str, Any] = {
        "step": step_no, "max_steps": st.max_steps, "done": sorted(st.done),
        "allowed_now": allowed_now(st),
        "retrieval_quality": st.quality if st.results else None,
        "top_scores": [x["similarity"] for x in _top(st.results)],
        "duplicates_found": (st.dup or {}).get("found"),
        "verdict": st.decision.verdict if st.decision else None,
        "category_id": st.cat_id,
    }
    if send_excerpt:
        # Only when a rewrite is actually useful, only a redacted excerpt, and never for sensitive-looking text.
        s["complaint_excerpt"] = redact_pii(st.query[:300])
    return s


def _decision_point(st: TriageState, step_no: int) -> Optional[str]:
    """Where the model gets a real choice. Each is put to it once, so the 3-call budget covers all three."""
    if step_no == 1:
        return "order"                                           # which required step first
    if "search_cases" in st.done and "assess_policy" not in st.done and not st.refine_used \
            and st.quality in ("WEAK", "MEDIUM") and "refine" not in st.asked:
        return "refine"                                          # rewrite the query or not
    if st.decision is not None and st.decision.verdict == "AUTO_HANDLE" and not st.escalated \
            and "escalate" not in st.asked:
        return "escalate"                                        # hand to a human or not
    return None


class _Planner:
    """Owns planner mode, the call budget and the visible fallback state for one loop."""

    def __init__(self, fn: Optional[Callable[[Dict[str, Any]], str]], mode: str, budget: ModelBudget,
                 allow_model: bool, call_cap: int):
        self.fn, self.budget, self.call_cap = fn, budget, call_cap
        self.calls = 0
        self.invalid = 0
        self.failed = False
        self.reason = ""
        self.used_llm = False
        self.mode_cfg = mode
        self.usable = True
        if mode == "fixed":
            self.usable, self.reason = False, "mode_fixed"
        elif not allow_model:
            self.usable, self.reason = False, "sensitive_case_no_model"
        elif fn is None:
            self.usable, self.reason = False, "model_not_configured"
            if mode == "llm":
                self.failed = True

    def propose(self, summary: Dict[str, Any]) -> Tuple[Optional[AgentAction], str]:
        """Returns (action or None, source). source is one of llm / code_default / fixed / fixed_fallback."""
        from app.services.sarvam import PlannerUnavailable
        if self.failed:
            return None, "fixed_fallback"
        if not self.usable:
            return None, "fixed"
        for _attempt in range(2):
            if self.calls >= self.call_cap or not self.budget.take():
                if not self.used_llm and not self.reason:
                    self.reason = "model_budget_exhausted"
                return None, "code_default"                       # budget spent: normal, not a failure
            self.calls += 1
            try:
                raw = self.fn(summary)
            except PlannerUnavailable as e:
                self.failed, self.reason = True, f"planner_unavailable:{e}"
                return None, "fixed_fallback"
            except Exception as e:                                # any other transport-level surprise
                self.failed, self.reason = True, f"planner_error:{type(e).__name__}"
                return None, "fixed_fallback"
            try:
                act = parse_action(raw)
                self.used_llm = True
                return act, "llm"
            except (ValueError, ValidationError):
                self.invalid += 1
                if self.invalid >= 2:
                    self.failed, self.reason = True, "invalid_json_twice"
                    return None, "fixed_fallback"
        return None, "code_default"

    @property
    def mode(self) -> str:
        if self.failed:
            return "fixed_fallback"
        return "llm" if self.used_llm else "fixed"


# --------------------------------------------------------------------------- public entry points
def run_triage(
    grievance: Grievance,
    db: Session,
    trace_id: str,
    llm_confidence: float,
    guard_res: Any,
    query: str,
    planner_fn: Optional[Callable[[Dict[str, Any]], str]] = None,
    planner_mode: Optional[str] = None,
    budget: Optional[ModelBudget] = None,
    allow_model: bool = True,
    max_steps: Optional[int] = None,
    model_call_cap: int = 3,
) -> TriageResult:
    mode = (planner_mode or settings.AGENT_PLANNER_MODE or "auto").lower()
    if mode not in ("auto", "llm", "fixed"):
        mode = "auto"
    budget = budget or ModelBudget()
    if planner_fn is None and mode != "fixed" and allow_model and planner_is_available():
        planner_fn = llm_planner
    planner = _Planner(planner_fn, mode, budget, allow_model, model_call_cap)
    st = TriageState(
        grievance=grievance, db=db, trace_id=trace_id, llm_confidence=llm_confidence, guard_res=guard_res,
        query=query, max_steps=max_steps or settings.AGENT_MAX_STEPS)

    for step_no in range(1, st.max_steps + 1):
        if st.finished:
            break
        proposed: Optional[AgentAction] = None
        source = "code_default"
        point = _decision_point(st, step_no)
        if point:
            st.asked.add(point)
            send_excerpt = (not st.guard_res.is_sensitive and "search_cases" in st.done
                            and st.quality in ("WEAK", "MEDIUM") and not st.refine_used)
            proposed, source = planner.propose(_summary_for_model(st, step_no, send_excerpt))
        elif planner.failed:
            source = "fixed_fallback"
        elif not planner.usable:
            source = "fixed"

        action, args = (proposed.action, proposed.args) if proposed else next_required(st)
        blocked_reason = guard(st, action, args) if proposed else None
        # Reserve enough steps for the required ones; optional exploration may not eat them.
        if blocked_reason is None and proposed \
                and not (action in REQUIRED_ORDER and (action == "finish" or action not in st.done)) \
                and (st.max_steps - step_no + 1) <= required_remaining(st):
            blocked_reason = "reserved_for_required_steps"

        step_rec: Dict[str, Any] = {"n": step_no, "source": source}
        if blocked_reason:
            tracer.log_span(
                trace_id=trace_id, name=f"Agent_Step_{step_no}_blocked",
                input_data={"agent": "TriageAgent", "tool": str(action)[:40], "planner_source": source},
                output_data={"blocked": True, "reason": blocked_reason},
                is_identity_masked=st.masked)
            step_rec["blocked"] = True
            step_rec["blocked_reason"] = blocked_reason
            step_rec["blocked_tool"] = str(action)[:40]
            action, args = next_required(st)                       # replaced by the next required step
            source = source if source != "llm" else "guard"
            step_rec["source"] = source

        obs = TOOL_FUNCS[action](st, args)
        st.done.add(action)
        st.seen.add((action, _argkey(args)))
        step_rec["tool"] = action
        st.steps.append(step_rec)
        st.observations.append(obs)

        # Free text arguments are reduced to a length; only a category id (C001..C030) is logged as is.
        span_args = {}
        for k, v in args.items():
            if k == "category_id" and isinstance(v, str) and re.fullmatch(r"C\d{3}", v.strip().upper()):
                span_args[k] = v.strip().upper()
            elif isinstance(v, str):
                span_args[f"{k}_chars"] = len(v)
        tracer.log_span(
            trace_id=trace_id, name=f"Agent_Step_{step_no}_{action}",
            input_data={"agent": "TriageAgent", "tool": action, "planner_source": source,
                        "args": span_args},
            output_data={
                "retrieved": _top(st.results) if action in ("search_cases", "refine_search") else None,
                "retrieval_quality": st.quality if st.results else None,
                "confidence": st.fused if st.decision else None,
                "policy_rule": st.decision.rule_id if st.decision else None,
                "verdict": st.decision.verdict if st.decision else None,
                "duplicates_found": (st.dup or {}).get("found") if action == "check_duplicates" else None,
                "blocked_replacement": bool(step_rec.get("blocked")),
            },
            is_identity_masked=st.masked)

    _complete_required(st)                                          # never leave without the safety gate
    _final_invariants(st)
    result = TriageResult(state=st, planner_mode=planner.mode, planner_reason=planner.reason,
                          model_calls=planner.calls)
    tracer.log_span(
        trace_id=trace_id, name="Agent_Loop_Summary",
        input_data={"agent": "TriageAgent", "planner_mode_config": mode},
        output_data={"planner_mode": result.planner_mode, "planner_reason": result.planner_reason,
                     "model_calls": result.model_calls, "steps": len(st.steps),
                     "escalated_by_agent": st.escalated},
        is_identity_masked=st.masked)
    return result


def _complete_required(st: TriageState) -> None:
    """If the step cap ended the loop early, finish the required steps in code (recorded as guard steps)."""
    for tool in ("search_cases", "check_duplicates", "assess_policy"):
        if tool not in st.done:
            obs = TOOL_FUNCS[tool](st, {})
            st.done.add(tool)
            st.steps.append({"n": len(st.steps) + 1, "source": "guard", "tool": tool,
                             "blocked": True, "blocked_reason": "step_cap_reached"})
            st.observations.append(obs)
    st.finished = True


def _final_invariants(st: TriageState) -> None:
    """Belt and braces: whatever happened in the loop, the outcome can never be less cautious than the gate."""
    r = st.results or {}
    recomputed = evaluate_policy_gate(
        category=st.category, fused_confidence=st.fused,
        retrieval_quality=r.get("retrieval_quality", "WEAK"),
        sensitive_neighbor_count=r.get("sensitive_neighbor_count", 0),
        complaint_text=st.grievance.raw_text)
    if SEVERITY[st.decision.verdict] < SEVERITY[recomputed.verdict]:
        logger.error("Agent outcome was less cautious than the gate; gate verdict restored.")
        st.decision = recomputed
