"""The narrow information auto-resolve, its trace step, the demo mock webhook and the supervisor SLA email."""
import uuid
from datetime import timedelta, timezone

import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient

from app.core.config import settings
from app.core.observability import tracer
from app.core.track_b_settings import flags
from app.db.models import (Attachment, AuditLog, Category, Department, Grievance, Notification, SLAAlert,
                           StatusHistory, WebhookDelivery, WorkOrder)
from app.db.session import SessionLocal, init_db
from app.services import auto_resolve, webhook
from app.services.grievance_processor import process_complaint
from app.services.orchestrator import orchestrator
from app.services.policy_gate import PolicyGateDecision
from app.services.sla_predictor import sla_predictor

QUESTION = "Which department handles ration shop complaints and how many days does it take?"


@pytest.fixture
def db():
    init_db()
    with SessionLocal() as s:
        yield s


@pytest.fixture
def on(monkeypatch):
    monkeypatch.setattr(flags, "AUTO_RESOLVE_INFO_ENABLED", True)


def case(db, text=QUESTION, **kw):
    kw.setdefault("locality", f"L{uuid.uuid4().hex[:6]}")
    g = Grievance(reference_no=f"AR-{uuid.uuid4().hex[:8]}", citizen_id="citizen_77", raw_text=text, taluka="Nanded",
                  status="RECEIVED", language=kw.pop("language", "English"), **kw)
    db.add(g)
    db.commit()
    return g


@pytest.mark.parametrize("cat,text", [
    ("C025", QUESTION),
    ("C009", "Who handles street light complaints?"),
    ("C009", "Please tell me which department handles streetlight repair. How long does it take?"),
    ("C025", "राशन दुकान की शिकायत कौन सा विभाग देखता है और कितने दिन लगते हैं?"),
    ("C025", "रेशन दुकान तक्रारी कोणता विभाग पाहतो आणि किती दिवस लागतात?"),
])
def test_plain_questions_are_recognised(cat, text):
    assert auto_resolve.is_information_request(text, cat)


@pytest.mark.parametrize("cat,text", [
    ("C009", "Street light not working"),
    ("C009", "Which department handles the street light that is off?"),
    ("C009", "Street light broken. Which department handles it?"),
    ("C009", "Street lights, which department handles complaints?"),
    ("C009", "Can you repair street light how long does it take?"),
    ("C009", "Who handles my street light complaint?"),
    ("C009", "Who will repair street light?"),
    ("C003", "Water pipeline leakage near Shivaji statue, which department handles it?"),
    ("C003", "पाइप लीकेज है शिकायत कौन सा विभाग देखता है?"),
    ("C003", "पाईप गळती आहे तक्रार कोणता विभाग पाहतो?"),
    ("C001", "सड़क पर गड्ढा है, कौन सा विभाग?"),
    ("C009", "Which department handles ration shop complaints?"),     # topic does not match the category
    ("C010", "Which department handles wire complaints?"),            # no topic list for a sensitive category
    ("C009", ""),
])
def test_anything_else_goes_to_a_person(cat, text):
    assert not auto_resolve.is_information_request(text, cat)


def test_question_is_answered_recorded_notified_and_disputable(db, on):
    g = case(db)
    packet = orchestrator.process_grievance(g, db, llm_confidence=0.95, planner_mode="fixed")
    assert packet["auto_resolve"]["approved"], packet["auto_resolve"]
    assert g.status == "RESOLVED" and g.ai_auto_closed and g.policy_rule == auto_resolve.RULE_ID
    assert g.department_id == "D015"
    assert db.query(WorkOrder).filter_by(grievance_id=g.reference_no).count() == 0
    note = db.query(Notification).filter_by(grievance_id=g.reference_no).one()
    assert "Food and Civil Supplies" in note.message and "7 day" in note.message
    assert db.query(AuditLog).filter_by(affected_record=g.reference_no, tool_action=auto_resolve.AUDIT_ACTION).one()

    # a retry after the citizen disputed must not resolve it again or order work
    g.status = "DISPUTED_REOPENED"
    db.commit()
    orchestrator.process_grievance(g, db, llm_confidence=0.95, planner_mode="fixed")
    assert g.status == "DISPUTED_REOPENED"
    assert db.query(WorkOrder).filter_by(grievance_id=g.reference_no).count() == 0


def test_dispute_endpoint_reopens_an_answered_question(db, on):
    from app.main import app
    with TestClient(app) as c:
        name = f"u{uuid.uuid4().hex[:8]}"
        r = c.post("/api/auth/register", json={"username": name, "password": "Passw0rd!123", "full_name": "T"})
        assert r.status_code == 200, r.text
        h = {"Authorization": f"Bearer {r.json()['access_token']}"}
        ref = c.post("/api/grievances/submit", headers=h, data={
            "description": QUESTION, "taluka": "Nanded", "locality": "Cidco", "language": "English",
            "consent": "true"}).json()["reference_no"]
        g = db.query(Grievance).filter_by(reference_no=ref).one()
        process_complaint(db, g)
        assert g.status == "RESOLVED"
        r = c.post(f"/api/grievances/{ref}/dispute", headers=h, json={"dispute_reason": "shop is still shut"})
        assert r.status_code == 200, r.text
        db.refresh(g)
        assert g.status == "DISPUTED_REOPENED"


def test_physical_fault_is_never_marked_fixed(db, on):
    g = case(db, "Street lights in our lane have been off for two weeks")
    packet = orchestrator.process_grievance(g, db, llm_confidence=0.99, planner_mode="fixed")
    assert not packet["auto_resolve"]["approved"] and g.status != "RESOLVED" and not g.ai_auto_closed


def test_flag_is_off_by_default(db):
    assert type(flags).model_fields["AUTO_RESOLVE_INFO_ENABLED"].default is False
    g = case(db)
    packet = orchestrator.process_grievance(g, db, llm_confidence=0.95, planner_mode="fixed")
    assert packet["auto_resolve"]["code"] == "switched_off" and g.status == "IN_PROGRESS"


@pytest.mark.parametrize("change,code", [
    ({"sensitive": True}, "sensitive"),
    ({"mask": True}, "identity_hidden"),
    ({"identity_hiding": True}, "identity_hidden"),
    ({"allowed": False}, "not_allowed"),
    ({"confidence": 0.5}, "low_confidence"),
    ({"verdict": "HUMAN_REVIEW"}, "policy_gate"),
    ({"status": "DISPUTED_REOPENED"}, "not_new"),
    ({"photo": True}, "fault_evidence"),
    ({"recurring": True}, "fault_evidence"),
])
def test_each_condition_blocks(db, on, change, code):
    g = case(db)
    real = db.get(Category, "C025")
    cat = Category(category_id="C025", responsible_department_id="D015", sla_days=7, subcategory="x",
                   sensitive=change.get("sensitive", False), identity_hiding=change.get("identity_hiding", False),
                   auto_resolution_allowed=change.get("allowed", real.auto_resolution_allowed))
    g.identity_mask = change.get("mask", False)
    g.status = change.get("status", "RECEIVED")
    g.citizen_flagged_recurring = change.get("recurring", False)
    if change.get("photo"):
        db.add(Attachment(grievance_id=g.reference_no, kind="CITIZEN", content_type="image/jpeg", data=b"x"))
        db.flush()
    decision = PolicyGateDecision(change.get("verdict", "AUTO_HANDLE"), "R", "r", False, True,
                                  change.get("confidence", 0.9))
    out = auto_resolve.decide(g, cat, decision, db, sensitive=False)
    assert (out.approved, out.code) == (False, code)
    db.rollback()


@pytest.mark.parametrize("enabled,approved", [(True, True), (False, False)])
def test_trace_step_says_why(db, monkeypatch, enabled, approved):
    monkeypatch.setattr(flags, "AUTO_RESOLVE_INFO_ENABLED", enabled)
    spans = []
    monkeypatch.setattr(tracer, "log_span", lambda **kw: spans.append(kw))
    orchestrator.process_grievance(case(db), db, llm_confidence=0.95, planner_mode="fixed")
    (span,) = [s for s in spans if s["name"] == "Auto_Resolve_Decision"]
    assert span["output_data"]["approved"] is approved and span["output_data"]["why"]
    assert QUESTION not in str(span)


# ------------------------------------------------------------------ webhook and demo
@pytest.mark.parametrize("url", ["MOCK-WEBHOOK-D001", "http://MOCK-WEBHOOK-D001/x", "https://hooks.example.invalid/a"])
def test_placeholder_urls_are_never_called(db, monkeypatch, url):
    db.query(WebhookDelivery).delete()
    db.commit()
    monkeypatch.setattr(settings, "WEBHOOK_URL", url)
    monkeypatch.setattr(webhook.requests, "post", lambda *a, **k: pytest.fail("called"))
    g = case(db)
    db.add(WorkOrder(grievance_id=g.reference_no, department_id="D002", assignee="o", mock_webhook_id="M", payload="{}"))
    db.commit()
    assert webhook.deliver_one(db) == "skipped"


def test_demo_adds_the_scenario_and_delivers_to_the_mock_receiver(db, on, monkeypatch):
    from app.api.mock_webhook import router
    from app.main import app
    receiver = FastAPI()
    receiver.include_router(router, prefix="/api")
    rc = TestClient(receiver)
    monkeypatch.setattr(flags, "MOCK_WEBHOOK_ENABLED", True)
    monkeypatch.setattr(settings, "WEBHOOK_URL", "http://127.0.0.1:8000/api/mock/department-webhook")
    monkeypatch.setattr(webhook.requests, "post",
                        lambda url, json, headers, **kw: rc.post(url, json=json, headers=headers))
    with TestClient(app) as c:
        token = c.post("/api/auth/login", json={"username": "admin", "password": "Admin@12345", "portal": "admin"}).json()["access_token"]
        h = {"Authorization": f"Bearer {token}"}
        c.post("/api/admin/demo/reset", headers=h)
        try:
            out = c.post("/api/admin/demo/load", headers=h).json()
            assert out["demo_cases"] == 5
            info = out["items"][-1]
            assert info["scenario"] == "Information request (answered automatically)" and info["status"] == "RESOLVED"
            assert out["webhooks"].get("delivered", 0) >= 1 and set(out["webhooks"]) == {"delivered"}
        finally:
            c.post("/api/admin/demo/reset", headers=h)
    assert rc.post("/api/mock/department-webhook", json={}, headers={"Idempotency-Key": "nope"}).status_code == 404


def test_mock_route_is_absent_unless_enabled():
    from app.main import app
    with TestClient(app) as c:
        assert c.post("/api/mock/department-webhook", json={}).status_code in (404, 405)


# ------------------------------------------------------------------ supervisor SLA email
def overdue(db, monkeypatch, **kw):
    monkeypatch.setattr(sla_predictor, "predict_case_delay", lambda g, d: {
        "breach_probability": 0.9, "predicted_total_days": 9, "sla_days": 5, "factors": []})
    g = case(db, "SECRETWORDS pothole", department_id="D001", category_id="C001", **kw)
    return g


def emails(db, g):
    return db.query(Notification).filter(Notification.grievance_id == g.reference_no,
                                         Notification.idempotency_key.like("sla_supervisor:%")).all()


def test_sla_risk_emails_the_supervisor_once_and_again_after_reroute(db, monkeypatch):
    g = overdue(db, monkeypatch)
    sla_predictor.evaluate_case_sla(g, db)
    sla_predictor.evaluate_case_sla(g, db)
    (n,) = emails(db, g)
    assert (n.channel, n.status) == ("EMAIL_SIMULATED", "SENT")
    assert n.recipient == db.get(Department, "D001").contact_email_demo
    assert g.reference_no in n.message and "SECRETWORDS" not in n.message
    g.department_id = "D002"
    db.commit()
    sla_predictor.evaluate_case_sla(g, db)
    assert len(emails(db, g)) == 2


def test_confidential_case_sends_no_supervisor_email(db, monkeypatch):
    g = overdue(db, monkeypatch, identity_mask=True)
    sla_predictor.evaluate_case_sla(g, db)
    assert not emails(db, g)


def test_scheduler_never_asks_whether_an_answered_question_was_fixed(db, on):
    from app.services.scheduler import run_periodic_cycle
    g = case(db)
    orchestrator.process_grievance(g, db, llm_confidence=0.95, planner_mode="fixed")
    run_periodic_cycle(db, now=g.created_at.replace(tzinfo=timezone.utc) + timedelta(days=30))
    assert db.query(Notification).filter_by(grievance_id=g.reference_no).count() == 1      # only the answer
    assert not db.query(AuditLog).filter(AuditLog.affected_record == g.reference_no,
                                         AuditLog.tool_action.like("%resolution%")).count()
