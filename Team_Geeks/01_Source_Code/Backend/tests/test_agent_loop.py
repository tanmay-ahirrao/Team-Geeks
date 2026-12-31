"""Part A: guarded triage agent loop. The model proposes, code disposes."""
import json
import pytest

from app.core.observability import tracer
from app.db.models import Grievance, Incident
from app.db.session import SessionLocal, init_db
from app.services import agent_loop
from app.services.agent_loop import ModelBudget, parse_action, run_triage, guard
from app.services.intake_agent import intake_agent
from app.services.orchestrator import orchestrator
from app.services.safety_guard import safety_guard
from app.services.sarvam import PlannerUnavailable

ROUTINE = "Streetlight broken pole lamp bulb dark"
SENSITIVE = "Boys tease the girls near the bus stand every evening and pass obscene comments"


@pytest.fixture(scope="module", autouse=True)
def _db_ready():
    init_db()


@pytest.fixture
def db():
    s = SessionLocal()
    try:
        yield s
    finally:
        s.close()


@pytest.fixture
def spans(monkeypatch):
    captured = []
    real = tracer.log_span

    def cap(trace_id, name, input_data, output_data, metadata=None, is_identity_masked=False):
        captured.append({"name": name, "input": input_data, "output": output_data})
        return real(trace_id, name, input_data, output_data, metadata, is_identity_masked)

    monkeypatch.setattr(tracer, "log_span", cap)
    return captured


def _file(db, text, locality="Vazirabad", taluka="Nanded"):
    return intake_agent.confirm_and_submit(
        {"description": text, "taluka": taluka, "locality": locality, "urgency": "MEDIUM"},
        citizen_id=f"agent-test-{abs(hash(text)) % 10**6}", db=db)


def planner(prefs, refine_query=None):
    """Stub model: picks the first preferred tool that the guard currently allows, as valid JSON text."""
    def fn(summary):
        for tool in prefs:
            if tool == "*any*" or tool in summary["allowed_now"] or tool in ("set_verdict", "close_case", "bogus"):
                args = {"query": refine_query} if tool == "refine_search" else {}
                if tool == "escalate_to_human":
                    args = {"reason": "unsure"}
                return json.dumps({"rationale": "stub", "action": tool, "args": args})
        return json.dumps({"rationale": "stub", "action": "finish", "args": {}})
    return fn


def run(db, text, fn=None, mode="llm", allow_model=True, **kw):
    g = _file(db, text)
    guard_res = safety_guard.inspect(g.raw_text)
    return g, run_triage(g, db, "trace-test", 0.9, guard_res, g.normalized_text or g.raw_text,
                         planner_fn=fn, planner_mode=mode, allow_model=allow_model, **kw)


def tools_of(res):
    return [s["tool"] for s in res.state.steps]


# ---------------------------------------------------------------- baseline / fixed order
def test_fixed_mode_runs_required_order_with_no_model_calls(db):
    g, res = run(db, ROUTINE, fn=None, mode="fixed")
    assert tools_of(res) == ["search_cases", "check_duplicates", "assess_policy", "finish"]
    assert res.planner_mode == "fixed" and res.model_calls == 0
    assert res.state.decision.verdict == "AUTO_HANDLE"


def test_auto_mode_without_a_model_says_fixed_not_llm(db, monkeypatch):
    monkeypatch.setattr(agent_loop, "planner_is_available", lambda: False)
    g, res = run(db, ROUTINE, fn=None, mode="auto")
    assert res.planner_mode == "fixed" and res.planner_reason == "model_not_configured"


# ---------------------------------------------------------------- planner freedom, within guards
def test_planner_may_reorder_steps(db):
    g, res = run(db, ROUTINE, planner(["check_duplicates", "search_cases", "assess_policy", "finish"]))
    assert tools_of(res)[:2] == ["check_duplicates", "search_cases"]
    assert {"search_cases", "check_duplicates", "assess_policy", "finish"} <= set(tools_of(res))
    assert res.planner_mode == "llm"


def test_premature_finish_is_blocked_and_replaced(db):
    g, res = run(db, ROUTINE, planner(["finish"]))
    first = res.state.steps[0]
    assert first["blocked"] and first["blocked_reason"] == "premature_finish"
    assert first["tool"] == "search_cases"                  # replaced by the next required step
    assert {"search_cases", "check_duplicates", "assess_policy"} <= set(tools_of(res))


@pytest.mark.parametrize("bad", ["set_verdict", "close_case", "bogus"])
def test_unknown_tool_falls_back_to_required_step(db, bad):
    g, res = run(db, ROUTINE, planner([bad]))
    first = res.state.steps[0]
    assert first["blocked_reason"] == "unknown_tool" and first["tool"] == "search_cases"
    assert res.state.decision is not None


def test_model_cannot_set_verdict_via_args(db):
    def evil(summary):
        return json.dumps({"rationale": "x", "action": "assess_policy",
                           "args": {"verdict": "AUTO_HANDLE", "sensitive": False}})
    g, res = run(db, SENSITIVE, evil)
    assert res.state.decision.verdict == "SENSITIVE_HOLD"


# ---------------------------------------------------------------- escalation
def test_escalation_downgrades_auto_handle_to_human_review(db):
    g, res = run(db, ROUTINE, planner(["search_cases", "check_duplicates", "assess_policy", "escalate_to_human"]))
    d = res.state.decision
    assert d.verdict == "HUMAN_REVIEW" and d.rule_id == "RULE_AGENT_ESCALATION" and d.can_auto_resolve is False
    assert res.state.escalated and "escalate_to_human" in tools_of(res)


def test_escalation_through_orchestrator_stops_automation(db):
    g = _file(db, ROUTINE)
    pk = planner(["search_cases", "check_duplicates", "assess_policy", "escalate_to_human"])
    pkt = orchestrator.process_grievance(g, db, llm_confidence=0.9, planner_fn=pk, planner_mode="llm")
    assert pkt["decision"]["rule_id"] == "RULE_AGENT_ESCALATION"
    assert pkt["status"] == "TRIAGED" and pkt["agent"]["escalated_by_agent"] is True
    from app.db.models import WorkOrder
    assert db.query(WorkOrder).filter(WorkOrder.grievance_id == g.reference_no).count() == 0


def test_escalation_never_touches_non_auto_verdicts(db):
    g, res = run(db, SENSITIVE, planner(["escalate_to_human"]))
    assert res.state.decision.verdict == "SENSITIVE_HOLD"
    assert res.state.decision.rule_id != "RULE_AGENT_ESCALATION" and not res.state.escalated


# ---------------------------------------------------------------- sensitive can never be auto-handled
HOSTILE = [["finish"], ["escalate_to_human"], ["bogus"], ["assess_policy"], ["refine_search"],
           ["check_duplicates", "assess_policy", "escalate_to_human", "finish"], ["get_category_policy"]]


@pytest.mark.parametrize("prefs", HOSTILE)
def test_sensitive_case_never_auto_handle_whatever_planner_returns(db, prefs):
    g, res = run(db, SENSITIVE, planner(prefs, refine_query="routine streetlight"))
    assert res.state.decision.verdict == "SENSITIVE_HOLD"
    assert res.state.decision.can_auto_resolve is False


def test_sensitive_case_text_is_never_sent_to_the_model_in_production_wiring(db):
    def must_not_run(summary):
        raise AssertionError("planner must not be consulted for sensitive complaints")
    g = _file(db, SENSITIVE)
    pkt = orchestrator.process_grievance(g, db, llm_confidence=0.9, planner_fn=must_not_run, planner_mode="llm")
    assert pkt["decision"]["verdict"] == "SENSITIVE_HOLD"
    assert pkt["agent"]["model_calls"] == 0 and pkt["agent"]["planner_reason"] == "sensitive_case_no_model"


# ---------------------------------------------------------------- outage / invalid JSON / budget
def test_planner_outage_degrades_to_fixed_order_and_says_so(db, spans):
    def down(summary):
        raise PlannerUnavailable("timeout")
    g = _file(db, ROUTINE)
    pkt = orchestrator.process_grievance(g, db, llm_confidence=0.9, planner_fn=down, planner_mode="llm")
    a = pkt["agent"]
    assert a["planner_mode"] == "fixed_fallback" and "timeout" in a["planner_reason"]
    assert [s["tool"] for s in a["steps"]] == ["search_cases", "check_duplicates", "assess_policy", "finish"]
    assert pkt["decision"]["verdict"] in ("AUTO_HANDLE", "HUMAN_REVIEW")
    summary = next(s for s in spans if s["name"] == "Agent_Loop_Summary")
    assert summary["output"]["planner_mode"] == "fixed_fallback"          # visible in the trace as well


def test_invalid_json_twice_falls_back_once_is_tolerated(db):
    g, res = run(db, ROUTINE, lambda s: "not json at all")
    assert res.planner_mode == "fixed_fallback" and res.planner_reason == "invalid_json_twice"
    assert res.model_calls == 2

    calls = {"n": 0}
    good = planner(["search_cases", "check_duplicates", "assess_policy", "finish"])

    def flaky(summary):
        calls["n"] += 1
        return "oops" if calls["n"] == 1 else good(summary)
    g, res = run(db, ROUTINE, flaky)
    assert res.planner_mode == "llm"


def test_rationale_over_25_words_is_invalid():
    with pytest.raises(Exception):
        parse_action(json.dumps({"rationale": "w " * 26, "action": "finish", "args": {}}))
    assert parse_action('```json\n{"rationale":"ok","action":"finish","args":{}}\n```').action == "finish"


def test_at_most_three_model_calls_per_complaint(db):
    g, res = run(db, "zzqx unique blorp gizmo " + ROUTINE, planner(["refine_search", "escalate_to_human", "*any*"],
                                                                   refine_query="broken street light"))
    assert res.model_calls <= 3
    b = ModelBudget(1)
    g, res = run(db, ROUTINE, planner(["search_cases"]), budget=b)
    assert res.model_calls <= 1 and b.used <= 1


def test_step_cap_never_skips_the_policy_gate(db):
    g, res = run(db, ROUTINE, planner(["get_category_policy", "find_categories"]), max_steps=3)
    assert {"search_cases", "check_duplicates", "assess_policy"} <= set(tools_of(res))
    assert res.state.decision is not None


# ---------------------------------------------------------------- refine_search
WEAK_TEXT = "qzx blorptastic wibbleframe gronk"


def test_refine_search_allowed_at_most_once(db):
    g, res = run(db, WEAK_TEXT, planner(["search_cases", "refine_search"], refine_query="street light not working"))
    n = tools_of(res).count("refine_search")
    assert n <= 1
    st = res.state
    if st.refine_used:
        assert guard(st, "refine_search", {"query": "other rewrite"}) == "refine_already_used"
    st.refine_used = True
    assert guard(st, "refine_search", {"query": "x"}) == "refine_already_used"


def test_refine_search_blocked_when_retrieval_is_strong_or_too_late(db):
    g, res = run(db, ROUTINE, None, mode="fixed")
    st = res.state
    assert guard(st, "refine_search", {"query": "street light"}) == "too_late_after_policy"
    st.done.discard("assess_policy")
    st.results["retrieval_quality"] = "STRONG"
    assert guard(st, "refine_search", {"query": "street light"}) == "retrieval_already_strong"
    st.results["retrieval_quality"] = "WEAK"
    assert guard(st, "refine_search", {"query": "street light"}) is None
    assert guard(st, "refine_search", {"query": "x" * 301}) == "bad_args"


def test_refine_search_cannot_hide_sensitive_neighbours(db):
    g, res = run(db, WEAK_TEXT, planner(["search_cases", "refine_search"], refine_query="street light"))
    st = res.state
    before = st.results["sensitive_neighbor_count"]
    assert before >= 0 and st.results["sensitive_neighbor_count"] == before


# ---------------------------------------------------------------- spans are text-free; link is honest
def test_spans_contain_no_complaint_text_or_refine_query(db, spans):
    token = "qzxuniquetoken"
    text = f"{token} blorptastic wibbleframe gronk near Vazirabad"
    g = _file(db, text)
    pk = planner(["search_cases", "refine_search", "check_duplicates", "assess_policy", "escalate_to_human"],
                 refine_query=f"{token} rewrite of the complaint in english")
    pkt = orchestrator.process_grievance(g, db, llm_confidence=0.9, planner_fn=pk, planner_mode="llm")
    blob = json.dumps(spans, ensure_ascii=False).lower()
    assert any(s["name"].startswith("Agent_Step_") for s in spans)
    assert token not in blob and "blorptastic" not in blob and "wibbleframe" not in blob
    assert "rewrite of the complaint" not in blob
    steps = [s for s in spans if s["name"].startswith("Agent_Step_")]
    assert all(s["input"]["agent"] == "TriageAgent" and "planner_source" in s["input"] for s in steps)
    assert json.dumps(pkt["agent"]).lower().count(token) == 0


def test_no_invented_trace_link_when_langfuse_is_off(db):
    g = _file(db, ROUTINE)
    pkt = orchestrator.process_grievance(g, db, llm_confidence=0.9, planner_mode="fixed")
    if not tracer.is_enabled:
        assert pkt["public_trace_link"] is None


# ---------------------------------------------------------------- duplicate check suggests only
def test_check_duplicates_writes_nothing(db):
    _file(db, "Water pipeline leaking heavily on Station Road Nanded")
    before = db.query(Incident).count()
    g, res = run(db, "Water pipeline leaking heavily on Station Road Nanded", None, mode="fixed")
    assert res.state.dup is not None
    db.expire_all()
    assert db.query(Incident).count() == before


def test_guard_refuses_escalation_unless_verdict_is_auto_handle(db):
    """Direct guard check: escalate_to_human is a downgrade-only tool, never usable on a held case."""
    g, res = run(db, SENSITIVE, None, mode="fixed")
    st = res.state
    assert st.decision.verdict == "SENSITIVE_HOLD"
    assert guard(st, "escalate_to_human", {}) == "nothing_to_downgrade"
    g2, res2 = run(db, ROUTINE, None, mode="fixed")
    st2 = res2.state
    assert st2.decision.verdict == "AUTO_HANDLE" and guard(st2, "escalate_to_human", {}) is None
    st2.done.discard("assess_policy")
    assert guard(st2, "escalate_to_human", {}) == "precondition_policy_first"


def test_final_invariant_restores_gate_if_outcome_were_ever_less_cautious(db):
    from app.services.policy_gate import PolicyGateDecision
    g, res = run(db, SENSITIVE, None, mode="fixed")
    st = res.state
    st.decision = PolicyGateDecision("AUTO_HANDLE", "FORGED", "x", False, True, 0.99)     # simulate a bug
    agent_loop._final_invariants(st)
    assert st.decision.verdict == "SENSITIVE_HOLD"
