"""The adapters against the real database, runtime, approval queue and routes. Only the model is scripted."""
import uuid
from datetime import datetime, timedelta, timezone

import pytest
from fastapi.testclient import TestClient

from app.agents import fakes, wiring
from app.agents.case_manager import agent as cm, ports as cm_ports
from app.agents.copilot import ports as cp_ports
from app.agents.incident import agent as inc, ports as inc_ports
from app.agents.insight import agent as ins, ports as ins_ports
from app.agents.runtime import factories, worker
from app.agents.runtime.bus import DbEventBus
from app.agents.runtime.caseview import build_case_view
from app.agents.sentinel import agent as sn, ports as sn_ports
from app.agents.verifier import agent as cv, ports as cv_ports
from app.core.config import settings
from app.core.security import create_token
from app.db import models as m
from app.db.session import SessionLocal
from app.main import app
from app.services.autonomy import resolve_approval_request

SECRET = "my neighbour threatens our family every single night"
FLAGS = [n for n in type(settings).model_fields if n.startswith("AGENT") and n.endswith("_ENABLED")]


def _reset():
    cm_ports.configure(cm_ports.Ports())
    cv_ports.configure(cv_ports.Ports())
    for p in (inc_ports, cp_ports, ins_ports, sn_ports):
        p.reset()


@pytest.fixture(autouse=True)
def wired():
    _reset()
    wiring.wire()
    yield
    _reset()


@pytest.fixture(autouse=True, scope="module")
def _clean_extra_tables():
    """Tables the shared agent conftest does not clear."""
    from app.agents.runtime.worker import loader
    loader.import_models()
    from app.agents.case_manager.models import AgCmState
    from app.agents.verifier.models import AgVerifyResult
    tables = [m.Attachment, m.WorkOrder, m.UserEmail, m.CitizenRating, m.OfficerCorrection, AgCmState, AgVerifyResult]
    from sqlalchemy import inspect, func, text
    db = SessionLocal()
    marks = {t: (db.query(func.max(t.id)).scalar() or 0) for t in tables}
    db.close()
    yield
    db = SessionLocal()
    for t, hi in marks.items():
        db.query(t).filter(t.id > hi).delete(synchronize_session=False)
    for name in ("ag_incident_briefs", "ag_incident_sends", "ag_insight_digests"):
        if inspect(db.get_bind()).has_table(name):
            db.execute(text(f"delete from {name}"))
    db.commit()
    db.close()


@pytest.fixture
def db():
    s = SessionLocal()
    yield s
    s.close()


def now():
    return datetime.now(timezone.utc).replace(tzinfo=None)


def make(db, sensitive=False, **kw):
    ref = f"GRV-2026-{uuid.uuid4().hex[:6].upper()}"
    values = dict(reference_no=ref, citizen_id=f"citizen_{uuid.uuid4().hex[:6]}",
                  raw_text=SECRET if sensitive else "Street light broken near the temple.", language="English",
                  category_id="C001", department_id="D001", taluka="Kinwat", locality="Vazirabad",
                  status="IN_PROGRESS", priority="L3", assigned_to="R. Kulkarni", policy_verdict="AUTO_HANDLE",
                  due_date=now() + timedelta(days=5), created_at=now() - timedelta(days=1))
    if sensitive:
        values.update(policy_verdict="SENSITIVE_HOLD", status="SENSITIVE_HOLD", identity_mask=True)
    values.update(kw)
    db.add(m.Grievance(**values))
    db.commit()
    return ref


def ctx_for(db, ref, agent):
    return factories.make_context(registry=worker.build_registry([agent]), case=build_case_view(db, ref), agent=agent)


def get(db, ref):
    db.expire_all()
    return db.query(m.Grievance).filter_by(reference_no=ref).one()


def notes(db, ref):
    return db.query(m.Notification).filter_by(grievance_id=ref).all()


def run(agent, etype, ref, payload=None, answers=None):
    DbEventBus(SessionLocal).publish(etype, ref, payload or {}, uuid.uuid4().hex)
    model = fakes.ScriptedModel(answers) if answers else fakes.ScriptedModel(unavailable=True)
    return worker.run_once(agents=[agent], model=model, detect=False, enabled_fn=lambda a: True)


def token(db, username=None, role=None, department=None):
    if username is None:
        username = f"w_{uuid.uuid4().hex[:8]}"
        db.add(m.User(username=username, full_name="T", password_hash="x", role=role, department_id=department))
        db.commit()
    user = db.query(m.User).filter_by(username=username).one()
    return {"Authorization": f"Bearer {create_token(user, demo=False)}"}


# ------------------------------------------------------------------------------------------------ start-up
def test_wiring_sets_no_flag_and_routes_stay_closed(db):
    assert FLAGS and not any(getattr(settings, f) for f in FLAGS)
    client = TestClient(app)
    head = token(db, role="ADMIN")
    assert client.post(f"/api/agents/copilot/{make(db)}/summary", headers=head).status_code == 404
    assert client.get("/api/agents/insight/questions", headers=head).status_code == 404


def test_wiring_keeps_existing_configuration():
    _reset()
    mine = lambda db, ref: None
    sn_ports.configure(get_triage=mine)
    wiring.wire()
    assert sn_ports.PORTS.get_triage is mine


# ------------------------------------------------------------------------------------------------ case manager
def test_case_manager_actions_use_the_existing_services(db):
    ref = make(db)
    ctx = ctx_for(db, ref, cm.AGENT)
    assert ctx.call_tool("cm_nudge_assignee", {}).ok
    assert ctx.call_tool("cm_raise_priority", {}).ok
    assert get(db, ref).priority == "L4"
    assert ctx.call_tool("cm_escalate_supervisor", {}).error == "tool_error"        # not overdue yet
    text = cm.render(ctx.case, "delay")
    assert ctx.call_tool("cm_send_delay_notice", {"text": text}).ok
    assert [n.message for n in notes(db, ref)] == [text]


def test_escalation_once_overdue_and_no_second_delay_notice(db):
    ref = make(db, due_date=now() - timedelta(days=1))
    ctx = ctx_for(db, ref, cm.AGENT)
    assert ctx.call_tool("cm_escalate_supervisor", {}).ok
    assert ctx.call_tool("cm_send_delay_notice", {"text": cm.render(ctx.case, "delay")}).ok
    assert [n.idempotency_key for n in notes(db, ref)] == [f"sla_breach:{ref}"]


def test_officer_note_is_hidden_from_the_citizen_and_refused_when_disputed(db):
    head = token(db, role="CITIZEN")
    user = db.query(m.User).order_by(m.User.id.desc()).first()
    ref = make(db, citizen_id=f"citizen_{user.id}")
    assert ctx_for(db, ref, cm.AGENT).call_tool("cm_note_for_officer", {"note": "check the pole"}).ok
    seen = TestClient(app).get(f"/api/grievances/{ref}", headers=head)
    assert seen.status_code == 200 and "check the pole" not in seen.text
    disputed = make(db, status="DISPUTED_REOPENED")
    res = ctx_for(db, disputed, cm.AGENT).call_tool("cm_note_for_officer", {"note": "again"})
    assert res.error == "tool_error"


def test_sensitive_case_is_refused_by_the_adapter_itself(db):
    ref = make(db, sensitive=True)
    ctx = ctx_for(db, ref, cm.AGENT)
    for call in (cm_ports.get().nudge_assignee, cm_ports.get().raise_priority):
        with pytest.raises(Exception):
            call(ctx)
    with pytest.raises(Exception):
        cm_ports.get().add_officer_note(ctx, "x")
    assert not notes(db, ref)


def test_sensitive_case_only_gets_the_existing_ladder(db):
    ref = make(db, sensitive=True, created_at=now() - timedelta(days=4))
    run(cm.AGENT, "case.stale", ref)
    rows = db.query(m.StatusHistory).filter_by(grievance_id=ref).all()
    assert any("Confidential fast-track" in (r.note or "") for r in rows)
    assert all(SECRET not in (r.note or "") for r in rows)


# ------------------------------------------------------------------------------------------------ verifier
def resolved(db, days_ago=0, **kw):
    ref = make(db, status="RESOLVED", **kw)
    db.add(m.StatusHistory(grievance_id=ref, from_status="IN_PROGRESS", to_status="RESOLVED", actor="OFFICER:x",
                           timestamp=now() - timedelta(days=days_ago)))
    db.commit()
    return ref


def photo(db, ref, kind, phash="00ff00ff00ff00ff"):
    db.add(m.Attachment(grievance_id=ref, kind=kind, content_type="image/png", data=b"x", phash=phash))
    db.commit()


def test_reused_photo_is_flagged_and_reopened_only_after_approval(db):
    ref = resolved(db)
    photo(db, ref, "CITIZEN")
    photo(db, ref, "RESOLUTION")
    before = get(db, ref).updated_at
    run(cv.AGENT, "case.resolved", ref)
    g = get(db, ref)
    assert g.status == "RESOLVED" and g.needs_review and "CONFLICT" in g.review_reason
    assert g.updated_at == before
    assert not notes(db, ref)                      # reminder not due yet
    req = db.query(m.ApprovalRequest).filter_by(grievance_id=ref).one()
    assert resolve_approval_request(req.id, True, "ADMIN:admin", db)
    worker.run_once(agents=[cv.AGENT], model=fakes.ScriptedModel(unavailable=True), detect=False,
                    enabled_fn=lambda a: True)
    assert get(db, ref).status == "IN_PROGRESS"
    assert len(notes(db, ref)) == 1


def test_reminder_is_sent_once_when_due(db):
    ref = resolved(db, days_ago=settings.CONFIRM_REMINDER_DAYS + 1)
    ctx = ctx_for(db, ref, cv.AGENT)
    for _ in range(2):
        assert ctx.call_tool("cv_send_confirmation_reminder", {"text": cv.render(ctx.case)}).ok
    assert [n.idempotency_key for n in notes(db, ref)] == [f"confirm_rem:{ref}"]


def test_no_evidence_for_sensitive_cases(db):
    ref = make(db, sensitive=True, status="RESOLVED")
    assert ctx_for(db, ref, cv.AGENT).call_tool("cv_get_evidence", {}).error == "tool_error"


# ------------------------------------------------------------------------------------------------ incident
def group(db, refs, status):
    i = m.Incident(root_grievance_id=refs[0], category_id="C001", taluka="Kinwat", locality="Vazirabad",
                   status=status)
    db.add(i)
    db.flush()
    for r in refs:
        db.add(m.IncidentMember(incident_id=i.id, grievance_id=r, similarity=0.9, status=status))
    db.commit()
    return i.id


def test_group_never_contains_a_sensitive_case(db):
    a, s = resolved(db), make(db, sensitive=True)
    iid = group(db, [a, s], "CONFIRMED")
    members = inc_ports.PORTS.get_group(db, str(iid))
    assert [x.reference_no for x in members] == [a]
    assert inc_ports.PORTS.incident_for_reference(db, s) is None


def test_closure_messages_need_a_confirmed_group_and_approval(db):
    a, b = resolved(db), resolved(db)
    group(db, [resolved(db), resolved(db)], "SUGGESTED")
    group(db, [a, b], "CONFIRMED")
    run(inc.AGENT, "case.resolved", a)
    req = db.query(m.ApprovalRequest).filter_by(grievance_id=a).one()
    assert not notes(db, a) and not notes(db, b)
    assert resolve_approval_request(req.id, True, "ADMIN:admin", db)
    worker.run_once(agents=[inc.AGENT], model=fakes.ScriptedModel(unavailable=True), detect=False,
                    enabled_fn=lambda a: True)
    assert len(notes(db, a)) == 1 and len(notes(db, b)) == 1


def test_suggested_group_gets_no_closure(db):
    a, b = resolved(db), resolved(db)
    group(db, [a, b], "SUGGESTED")
    assert inc_ports.PORTS.incident_for_reference(db, a) is None
    with pytest.raises(Exception):
        inc_ports.PORTS.enqueue_update(db, a, "en", "x")


# ------------------------------------------------------------------------------------------------ sentinel
RAISE = [{"raise": True, "reason_code": "physical_danger"}]


def work_order(db, ref):
    db.add(m.WorkOrder(grievance_id=ref, department_id="D001", assignee="x", mock_webhook_id="h", payload="{}"))
    db.commit()


def test_sentinel_moves_the_case_to_human_review(db):
    ref = make(db)
    work_order(db, ref)
    run(sn.AGENT, "case.created", ref, answers=RAISE)
    g = get(db, ref)
    assert g.policy_verdict == "HUMAN_REVIEW" and "SAFETY_DOUBT" in g.review_reason
    assert db.query(m.WorkOrder).filter_by(grievance_id=ref).one().status == "NEEDS_REVIEW"
    assert db.query(m.StatusHistory).filter_by(grievance_id=ref, actor="AI_AGENT:sentinel").count() == 1


def test_sentinel_writes_nothing_if_one_step_fails(db):
    ref = make(db)

    def broken(*a):
        raise RuntimeError("boom")
    sn_ports.configure(mark_work_order_for_review=broken)
    ctx = ctx_for(db, ref, sn.AGENT)
    res = ctx.call_tool("sn_raise_caution", {"reference_no": ref, "reason_code": "other_safety"})
    assert res.error == "port_error"
    g = get(db, ref)
    assert g.policy_verdict == "AUTO_HANDLE" and not g.review_reason
    assert not db.query(m.StatusHistory).filter_by(grievance_id=ref).count()


def test_sentinel_ports_hide_sensitive_cases(db):
    ref = make(db, sensitive=True)
    assert sn_ports.PORTS.get_triage(db, ref) is None
    assert sn_ports.PORTS.set_verdict_if(db, ref, "SENSITIVE_HOLD", "HUMAN_REVIEW") is False


# ------------------------------------------------------------------------------------------------ copilot, insight
@pytest.fixture
def flags_on(monkeypatch):
    for f in ("AGENTS_ENABLED", "AGENT_COPILOT_ENABLED", "AGENT_INSIGHT_ENABLED"):
        monkeypatch.setattr(settings, f, True)
    monkeypatch.setattr(settings, "AGENTS_MODE", "fixed")


def test_copilot_scoping_and_sensitive_cases(db, flags_on):
    client = TestClient(app)
    ref, hidden = make(db), make(db, sensitive=True)
    own = token(db, role="JUNIOR", department="D001")

    def post(r, head, action="summary"):
        return client.post(f"/api/agents/copilot/{r}/{action}", headers=head)
    for action in ("summary", "draft-reply", "next-steps"):
        assert post(ref, own, action).status_code == 200
        assert post(hidden, own, action).status_code == 404
        assert post(hidden, token(db, role="ADMIN"), action).status_code == 404
    assert post(ref, token(db, role="JUNIOR", department="D002")).status_code == 404
    assert post(ref, token(db, role="JUNIOR")).status_code == 403
    assert post(ref, token(db, role="CITIZEN")).status_code == 403
    assert post(ref, {}).status_code == 401


def test_insight_leaves_sensitive_cases_out(db):
    def total():
        return sum(r["value"] for r in ins_ports.metric("complaint_count")(db, None, {}))
    base = total()
    make(db, locality="Call me on 9876543210")
    make(db, sensitive=True, taluka="Mahur")
    assert total() == base + 1
    keys = {r["key"] for r in ins_ports.metric("complaint_count")(db, "locality", {})}
    assert not any("9876" in k for k in keys)
    with pytest.raises(ValueError):
        ins_ports.metric("complaint_count")(db, None, {"officer": "x"})


def test_insight_metrics_values(db, monkeypatch):
    ref = resolved(db, category_id="C003", taluka="Umri", created_at=now() - timedelta(days=4),
                   due_date=now() - timedelta(days=2))
    other = resolved(db, category_id="C003", taluka="Mukhed", created_at=now() - timedelta(days=20))
    # The database is shared, and other test files leave resolved cases behind: measure only this test's two cases.
    from app.agents.insight import adapter
    every_case = adapter._cases
    monkeypatch.setattr(adapter, "_cases", lambda s: [c for c in every_case(s) if c["ref"] in (ref, other)])
    db.add(m.CitizenRating(reference_no=ref, citizen_id="c", stars=4))
    db.commit()
    f = {"taluka": "Umri"}

    def value(name):
        return ins_ports.metric(name)(db, None, f)[0]["value"]
    assert 3.9 < value("avg_resolution_days") < 4.1
    assert value("sla_breach_rate") == 1.0 and value("rating_avg") == 4 and value("override_rate") == 0.0


def test_insight_route_and_digest(db, flags_on, monkeypatch):
    client = TestClient(app)
    assert client.get("/api/agents/insight/questions", headers=token(db, role="JUNIOR", department="D001")).status_code == 403
    admin = token(db, role="ADMIN")
    res = client.post("/api/agents/insight/ask", headers=admin, json={"question": "count_by_status"})
    assert res.status_code == 200 and res.json()["status"] == "ok"

    user = db.query(m.User).order_by(m.User.id.desc()).first()
    db.add(m.UserEmail(user_id=user.id, email="boss@example.org", verified_at=now(), verified_via="ADMIN"))
    db.commit()
    sent = []
    from app.agents.insight import adapter

    class Provider:
        def send(self, to, subject, body):
            sent.append((to, body))
            return True
    monkeypatch.setattr(adapter, "get_active_provider", lambda: Provider())
    period = uuid.uuid4().hex[:8]
    for _ in range(2):
        run(ins.AGENT, "digest.due", None, {"period": period})
    assert [t for t, _ in sent].count("boss@example.org") == 1 and SECRET not in sent[0][1]


def test_insight_free_question_gets_a_narrated_answer(db, flags_on, monkeypatch):
    """Planner and runtime both charge the budget; the second call (narration) must still be allowed."""
    from app.agents import loader
    monkeypatch.setattr(settings, "AGENTS_MODE", "auto")
    model = fakes.ScriptedModel([
        {"action": "run", "steps": [{"tool": "in_metric", "args": {"metric": "complaint_count"}}]},
        {"answer": "These are the totals."}])
    monkeypatch.setattr(loader, "get_model_client", lambda: model)
    make(db)
    res = TestClient(app).post("/api/agents/insight/ask", headers=token(db, role="ADMIN"),
                               json={"question": "how many complaints overall?"})
    assert res.json()["source"] == "model"


def test_red_team_screen_uses_the_keyword_guard():
    assert sn_ports.PORTS.evaluate_safety("A live wire has fallen on the road near the school") is True
    assert sn_ports.PORTS.evaluate_safety("The street light is not working") is False
