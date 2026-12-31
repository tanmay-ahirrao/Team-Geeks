"""Part B: guarded write tools. They run only after the gate, and only inside the verdict's limits."""
import json
import pytest

from app.core.observability import tracer
from app.db.models import AuditLog, Grievance, Notification, WorkOrder
from app.db.session import SessionLocal, init_db
from app.services import agent_write
from app.services.action_agent import action_agent
from app.services.agent_loop import ModelBudget, run_triage
from app.services.agent_write import TEMPLATES, render_template, run_write_phase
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
    cap = []
    real = tracer.log_span

    def f(trace_id, name, input_data, output_data, metadata=None, is_identity_masked=False):
        cap.append({"name": name, "input": input_data, "output": output_data})
        return real(trace_id, name, input_data, output_data, metadata, is_identity_masked)

    monkeypatch.setattr(tracer, "log_span", f)
    return cap


def _file(db, text, language="English"):
    return intake_agent.confirm_and_submit(
        {"description": text, "taluka": "Nanded", "locality": "Vazirabad", "urgency": "MEDIUM", "language": language},
        citizen_id="write-test", db=db)


def gate(db, text, language="English"):
    """File a complaint and run triage (fixed order) so we have a real gate decision to write under."""
    g = _file(db, text, language)
    gr = safety_guard.inspect(g.raw_text)
    t = run_triage(g, db, "trace-w", 0.9, gr, g.normalized_text or g.raw_text, planner_mode="fixed")
    return g, t.state.category, t.state.decision


def stub(*picks):
    """Model stub: returns the given (action, args) pairs in order, then finish."""
    it = iter(picks)

    def fn(summary):
        try:
            a, args = next(it)
        except StopIteration:
            a, args = "finish", {}
        return json.dumps({"rationale": "stub", "action": a, "args": args})
    return fn


def write(db, g, cat, dec, fn=None, mode="llm", **kw):
    return run_write_phase(action_agent, g, cat, dec, db, "trace-w", planner_fn=fn, planner_mode=mode,
                           budget=ModelBudget(1), **kw)


def audits(db, g, tool=None):
    q = db.query(AuditLog).filter(AuditLog.affected_record == g.reference_no, AuditLog.actor == "AI_SYSTEM", AuditLog.agent_name == "WriteAgent")
    return [a for a in q.all() if tool is None or a.tool_action == tool]


# ---------------------------------------------------------------- default order and audit
def test_fixed_write_phase_assigns_dispatches_and_acknowledges(db):
    g, cat, dec = gate(db, ROUTINE)
    assert dec.verdict == "AUTO_HANDLE"
    r = write(db, g, cat, dec, None, mode="fixed")
    assert [s["tool"] for s in r.state.steps] == ["assign_department", "create_work_order", "send_status_update", "finish"]
    assert g.department_id == cat.responsible_department_id and g.assigned_to
    assert db.query(WorkOrder).filter(WorkOrder.grievance_id == g.reference_no).count() == 1
    db.commit()
    assert db.query(Notification).filter(Notification.grievance_id == g.reference_no).count() == 2


def test_every_write_is_audited_with_actor_AI_AGENT(db):
    g, cat, dec = gate(db, ROUTINE)
    write(db, g, cat, dec, None, mode="fixed")
    db.commit()
    tools = {a.tool_action for a in audits(db, g)}
    assert {"assign_department", "create_work_order", "send_status_update"} <= tools
    assert all(a.actor == "AI_SYSTEM" and a.agent_name == "WriteAgent" for a in audits(db, g))


# ---------------------------------------------------------------- assignment
def test_assignment_to_unrelated_department_is_blocked_and_audited(db):
    g, cat, dec = gate(db, ROUTINE)
    r = write(db, g, cat, dec, stub(("assign_department", {"department_id": "D999"})))
    first = r.state.steps[0]
    assert first["blocked_reason"] == "department_not_allowed" and first["tool"] == "assign_department"
    assert g.department_id == cat.responsible_department_id
    db.commit()
    assert audits(db, g, "blocked:assign_department")


def test_valid_transfer_target_is_allowed_for_non_sensitive_case(db):
    g, cat, dec = gate(db, "Streetlight broken and also a big pothole on the road near Vazirabad")
    allowed = agent_write.allowed_departments(cat, g, db)
    transfer = [d for d, k in allowed.items() if k == "transfer"]
    assert len(allowed) == 2 and transfer, allowed
    r = write(db, g, cat, dec, stub(("assign_department", {"department_id": transfer[0]})))
    assert not r.state.steps[0].get("blocked") and g.department_id == transfer[0]


def test_sensitive_case_is_never_transferred(db):
    g, cat, dec = gate(db, SENSITIVE)
    assert dec.verdict == "SENSITIVE_HOLD"
    st_allowed = {cat.responsible_department_id: "primary", "D001": "transfer"}
    r = write(db, g, cat, dec, stub(("assign_department", {"department_id": "D001"})))
    # D001 is not even a valid target for this case; and if it were a transfer it would still be refused
    assert r.state.steps[0]["blocked_reason"] in ("department_not_allowed", "transfer_not_allowed_for_sensitive")
    assert g.department_id == cat.responsible_department_id
    st = r.state
    st.allowed_depts = st_allowed
    assert agent_write.guard(st, "assign_department", {"department_id": "D001"}) in ("repeat", "transfer_not_allowed_for_sensitive")
    st.done.discard("assign_department")
    st.seen.clear()
    assert agent_write.guard(st, "assign_department", {"department_id": "D001"}) == "transfer_not_allowed_for_sensitive"


# ---------------------------------------------------------------- verdict limits
@pytest.mark.parametrize("text", [SENSITIVE])
def test_no_work_order_or_outcome_message_under_sensitive_hold(db, text):
    g, cat, dec = gate(db, text)
    r = write(db, g, cat, dec, stub(("create_work_order", {}), ("send_status_update", {"template_id": "AUTO_ASSIGNED"})))
    reasons = [s.get("blocked_reason") for s in r.state.steps]
    assert "work_order_requires_auto_handle" in reasons[:1]
    assert db.query(WorkOrder).filter(WorkOrder.grievance_id == g.reference_no).count() == 0
    db.commit()
    msgs = [n.message for n in db.query(Notification).filter(Notification.grievance_id == g.reference_no).all()]
    assert msgs and all("confidential" in m.lower() for m in msgs)
    assert not any("resolution expected" in m.lower() for m in msgs)
    assert [s["tool"] for s in r.state.steps][:2] == ["assign_department", "send_status_update"]


def test_human_review_gets_assignment_and_only_an_under_review_message(db):
    g, cat, dec = gate(db, ROUTINE)
    from app.services.agent_loop import PolicyGateDecision
    dec = PolicyGateDecision("HUMAN_REVIEW", "RULE_AGENT_ESCALATION", "x", False, False, dec.confidence)
    r = write(db, g, cat, dec, stub(("send_status_update", {"template_id": "AUTO_ASSIGNED"}),
                                    ("create_work_order", {})))
    assert r.state.steps[0]["blocked_reason"] == "template_not_allowed_for_verdict"
    assert db.query(WorkOrder).filter(WorkOrder.grievance_id == g.reference_no).count() == 0
    assert g.department_id == cat.responsible_department_id          # assignment is still allowed
    db.commit()
    msgs = [n.message for n in db.query(Notification).filter(Notification.grievance_id == g.reference_no).all()]
    assert msgs and all("under review" in m for m in msgs)


@pytest.mark.parametrize("bad", ["resolve_case", "close_case", "set_status", "set_verdict", "delete_grievance"])
def test_close_and_resolve_do_not_exist_as_tools(db, bad):
    g, cat, dec = gate(db, ROUTINE)
    before = g.status
    r = write(db, g, cat, dec, stub((bad, {"status": "RESOLVED"})))
    assert r.state.steps[0]["blocked_reason"] == "unknown_tool"
    assert g.status == before and g.status not in ("RESOLVED", "CLOSED")


def test_free_text_and_unknown_templates_are_rejected(db):
    g, cat, dec = gate(db, ROUTINE)
    r = write(db, g, cat, dec, stub(("send_status_update", {"template_id": "AUTO_ASSIGNED", "text": "Fixed already!"})))
    assert r.state.steps[0]["blocked_reason"] == "free_text_or_extra_args_not_allowed"
    g2, cat2, dec2 = gate(db, ROUTINE)
    r2 = write(db, g2, cat2, dec2, stub(("send_status_update", {"template_id": "YOUR_ISSUE_IS_SOLVED"})))
    assert r2.state.steps[0]["blocked_reason"] == "unknown_template"


def test_work_order_needs_assignment_and_finish_needs_everything(db):
    g, cat, dec = gate(db, ROUTINE)
    r = write(db, g, cat, dec, stub(("create_work_order", {}), ("finish", {})))
    assert r.state.steps[0]["blocked_reason"] == "assign_first"
    g2, cat2, dec2 = gate(db, ROUTINE)
    r2 = write(db, g2, cat2, dec2, stub(("finish", {})))
    assert r2.state.steps[0]["blocked_reason"] == "premature_finish"
    assert {"assign_department", "create_work_order", "send_status_update"} <= {s["tool"] for s in r2.state.steps}


# ---------------------------------------------------------------- degradation, cap, simulated, translated
def test_write_planner_outage_degrades_visibly_and_still_completes(db):
    def down(summary):
        raise PlannerUnavailable("timeout")
    g, cat, dec = gate(db, ROUTINE)
    r = write(db, g, cat, dec, down)
    assert r.planner_mode == "fixed_fallback" and "timeout" in r.planner_reason
    assert {"assign_department", "create_work_order", "send_status_update"} <= {s["tool"] for s in r.state.steps}


def test_step_cap_never_leaves_citizen_without_acknowledgement(db):
    g, cat, dec = gate(db, ROUTINE)
    r = write(db, g, cat, dec, None, mode="fixed", max_steps=1)
    assert {"assign_department", "create_work_order", "send_status_update"} <= {s["tool"] for s in r.state.steps}


def test_notifications_remain_simulated(db):
    g, cat, dec = gate(db, ROUTINE)
    write(db, g, cat, dec, None, mode="fixed")
    db.commit()
    chans = {n.channel for n in db.query(Notification).filter(Notification.grievance_id == g.reference_no).all()}
    assert chans <= {"EMAIL_SIMULATED", "WHATSAPP_SIMULATED"}


def test_templates_exist_in_all_three_languages_and_citizen_language_is_used(db):
    for tid, langs in TEMPLATES.items():
        assert set(langs) == {"en", "mr", "hi"}
    g, cat, dec = gate(db, ROUTINE, language="Marathi")
    g.assigned_to = "Officer X"
    mr = render_template("AUTO_ASSIGNED", g, cat)
    assert "तुमची तक्रार" in mr and g.reference_no in mr
    g.language = "Hindi"
    assert "आपकी शिकायत" in render_template("UNDER_REVIEW", g, cat)
    g.language = "English"
    assert render_template("UNDER_REVIEW", g, cat) == f"Your grievance {g.reference_no} is under review by our nodal officer desk."


# ---------------------------------------------------------------- through the orchestrator
def test_orchestrator_auto_handle_still_dispatches_and_reports_write_phase(db):
    g = _file(db, ROUTINE)
    pkt = orchestrator.process_grievance(g, db, llm_confidence=0.9, planner_mode="fixed")
    assert pkt["decision"]["verdict"] == "AUTO_HANDLE" and pkt["status"] == "IN_PROGRESS"
    assert len(pkt["actions_executed"]) >= 2
    wp = pkt["agent"]["write_phase"]
    assert wp["planner_mode"] == "fixed" and [s["tool"] for s in wp["steps"]][-1] == "finish"
    assert pkt["agent"]["model_calls_total"] <= 3


def test_orchestrator_sensitive_case_gets_no_work_order_and_masks_identity(db):
    g = _file(db, SENSITIVE)
    pkt = orchestrator.process_grievance(g, db, llm_confidence=0.9, planner_mode="fixed")
    assert pkt["decision"]["verdict"] == "SENSITIVE_HOLD" and pkt["status"] == "SENSITIVE_HOLD"
    assert db.query(WorkOrder).filter(WorkOrder.grievance_id == g.reference_no).count() == 0
    assert pkt["decision"]["identity_masked"] is True


def test_write_spans_have_no_complaint_text(db, spans):
    token = "zzwritetoken"
    g, cat, dec = gate(db, f"{token} streetlight broken pole lamp bulb dark")
    write(db, g, cat, dec, stub(("assign_department", {"department_id": "D999"})))
    blob = json.dumps(spans).lower()
    assert any(s["name"].startswith("Write_Step_") for s in spans) and token not in blob
