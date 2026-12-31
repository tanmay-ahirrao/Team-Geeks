"""v40.8 (PRD Track 8): a sanitised public trace for SYNTHETIC demo cases, and an inspection of everything the real
Langfuse SDK sends, using a local fake server (tests/fake_langfuse.py)."""
import json

import pytest
from fastapi.testclient import TestClient

from app.core.observability import tracer
from app.core.security import create_token
from app.db.models import AuditLog, Base, Grievance, User
from app.db.session import SessionLocal
from app.main import app
from app.services import demo_trace
from tests.conftest import delete_newer_rows
from tests.fake_langfuse import FakeLangfuse

# A made-up "real" citizen's sensitive complaint. The markers must never appear anywhere on the wire.
REAL_TEXT = "Some men follow and tease my daughter Zyxwvina near the Qorvath temple every evening, call 9822334455"
FORBIDDEN_FOR_EVERYONE = ("Zyxwvina", "Qorvath", "9822334455", "follow and tease")
PRIVATE_LOCALITY = "Plughvale"


@pytest.fixture(scope="module")
def fake():
    f = FakeLangfuse()
    old = tracer.client
    tracer.client = f.connect("pk-v408-test")
    yield f
    tracer.client = old
    f.close()


@pytest.fixture(scope="module")
def world(fake):
    """The demo console's cases, plus one real citizen's sensitive complaint, all through the real API."""
    with TestClient(app) as c:
        db = SessionLocal()
        marks = {m.class_: None for m in Base.registry.mappers if m.class_.__name__ in
                 ("Grievance", "AuditLog", "User", "Job", "WorkOrder", "StatusHistory", "Incident", "IncidentMember")}
        from sqlalchemy import func
        marks = {k: (db.query(func.max(k.id)).scalar() or 0) for k in marks}
        admin = db.query(User).filter(User.role == "ADMIN").first()
        h = {"Authorization": f"Bearer {create_token(admin)}"}
        c.post("/api/admin/demo/reset", headers=h)
        fake.clear()
        items = c.post("/api/admin/demo/load", headers=h).json()["items"]
        tracer.client.flush()
        demo_wire = fake.wire_text()

        user = User(username="v408_real_citizen", full_name="Zyxwvina Parent", role="CITIZEN",
                    password_hash="x", is_active=True)
        db.add(user)
        db.commit()
        ch = {"Authorization": f"Bearer {create_token(user)}"}
        fake.clear()
        r = c.post("/api/grievances/submit", headers=ch, data={
            "description": REAL_TEXT, "taluka": "Degloor", "locality": PRIVATE_LOCALITY,
            "language": "English", "consent": "true"})
        assert r.status_code == 200, r.text
        real_ref = r.json()["reference_no"]
        from app.api.extras import _process_now
        _process_now(db, real_ref)
        tracer.client.flush()
        yield {"c": c, "db": db, "admin": h, "citizen": ch, "user": user, "real_ref": real_ref,
               "demo": {i["scenario"]: i for i in items}, "sensitive_ref": items[1]["reference_no"],
               "real_spans": fake.spans(), "real_wire": fake.wire_text(), "demo_wire": demo_wire}
        db.rollback()
        c.post("/api/admin/demo/reset", headers=h)
        delete_newer_rows(db, {k: v for k, v in marks.items()})
        db.close()


def publish(world, ref, headers=None, **params):
    return world["c"].post(f"/api/admin/demo/publish-trace/{ref}", params=params, headers=headers or world["admin"])


def test_the_demo_sensitive_case_has_a_private_trace_and_a_record(world):
    g = world["db"].query(Grievance).filter(Grievance.reference_no == world["sensitive_ref"]).one()
    assert g.status == "SENSITIVE_HOLD" and g.identity_mask
    assert demo_trace.stored_payload(world["db"], g.reference_no)["decision"]["verdict"] == "SENSITIVE_HOLD"


def test_published_demo_trace_is_public_new_and_holds_only_the_allowed_fields(world, fake):
    fake.clear()
    ref = world["sensitive_ref"]
    r = publish(world, ref)
    assert r.status_code == 200, r.text
    tracer.client.flush()
    spans = fake.spans()
    assert sorted(s["name"] for s in spans) == ["Agent_Steps", "Retrieved_Cases", "Rules",
                                                "Synthetic_Demo_Decision_Trace"]
    trace_ids = {s["trace_id"] for s in spans}
    assert len(trace_ids) == 1
    tid = trace_ids.pop()
    import hashlib
    assert tid != hashlib.sha256(ref.encode()).hexdigest()[:32]
    assert tid not in world["demo_wire"]
    assert r.json()["trace_link"].endswith(tid)
    root = next(s for s in spans if s["name"] == "Synthetic_Demo_Decision_Trace")
    assert root["attributes"]["langfuse.trace.public"] is True

    allowed_attrs = {"langfuse.observation.type", "langfuse.observation.input", "langfuse.observation.output",
                     "langfuse.trace.public", "langfuse.internal.as_root", "langfuse.internal.is_app_root"}
    for s in spans:
        assert set(s["attributes"]) <= allowed_attrs, s
        assert s["events"] == 0 and s["links"] == 0 and not s["status"]

    content = json.dumps([[s["attributes"].get("langfuse.observation.input"),
                           s["attributes"].get("langfuse.observation.output")] for s in spans])
    g = world["db"].query(Grievance).filter(Grievance.reference_no == ref).one()
    wire = fake.wire_text()
    for secret in (ref, g.citizen_id, g.raw_text, "bus stop", "Bus Stand", "Nanded", "tease", "girls"):
        assert secret not in wire, secret
    for word in ("reference_no", "taluka", "locality", "user_id", "latitude", "department_id", "reason"):
        assert word not in content, word
    payload = r.json()["payload"]
    assert payload["rules"] == ["RULE_01_SENSITIVE_CATEGORY_HOLD"]
    assert payload["decision"]["category_id"] == "C017"
    assert payload["confidence"] > 0
    assert payload["retrieved_case_ids"] and all(i.startswith("GRV-0") for i in payload["retrieved_case_ids"])
    assert {s["tool"] for s in payload["steps"]} >= {"search_cases", "assess_policy"}


def test_second_publish_returns_the_same_link_and_sends_nothing(world, fake):
    first = publish(world, world["sensitive_ref"]).json()["trace_link"]
    fake.clear()
    assert publish(world, world["sensitive_ref"]).json()["trace_link"] == first
    tracer.client.flush()
    assert fake.spans() == []


def test_dry_run_sends_nothing(world, fake):
    ref = world["demo"]["Duplicate pair, report 1"]["reference_no"]
    fake.clear()
    r = publish(world, ref, dry_run="true")
    tracer.client.flush()
    assert r.status_code == 200 and r.json()["published"] is False and fake.spans() == []


def test_real_cases_cannot_be_published_and_get_no_record(world, fake):
    fake.clear()
    db, ref = world["db"], world["real_ref"]
    assert publish(world, ref).status_code == 404
    assert publish(world, ref, dry_run="true").status_code == 404
    assert publish(world, "GRV-2026-NOSUCH").status_code == 404
    assert demo_trace.stored_payload(db, ref) is None
    tracer.client.flush()
    assert fake.spans() == []


def test_a_real_citizen_copying_the_demo_text_is_still_real(world):
    from app.api.extras import DEMO_SCENARIOS, _process_now
    d = DEMO_SCENARIOS[1]["draft"]
    ref = world["c"].post("/api/grievances/submit", headers=world["citizen"], data={
        "description": d["description"], "taluka": d["taluka"], "locality": d["locality"],
        "language": "English", "consent": "true"}).json()["reference_no"]
    _process_now(world["db"], ref)
    assert publish(world, ref).status_code == 404
    assert demo_trace.stored_payload(world["db"], ref) is None


def test_only_an_admin_can_publish(world):
    assert publish(world, world["sensitive_ref"], headers=world["citizen"]).status_code == 403
    assert world["c"].post(f"/api/admin/demo/publish-trace/{world['sensitive_ref']}").status_code == 401


def test_an_edited_record_cannot_add_fields_or_real_ids(world):
    db, ref = world["db"], world["sensitive_ref"]
    row = db.query(AuditLog).filter(AuditLog.affected_record == ref,
                                    AuditLog.tool_action == demo_trace.RECORD_ACTION).one()
    original = row.summary
    data = json.loads(original)
    data.update(text=REAL_TEXT, reference_no=ref, rules=data["rules"] + [REAL_TEXT],
                retrieved_case_ids=[world["real_ref"], ref, "GRV-00001"])
    data["decision"]["locality"] = PRIVATE_LOCALITY
    row.summary = json.dumps(data)
    db.commit()
    try:
        out = json.dumps(demo_trace.stored_payload(db, ref))
        assert "GRV-00001" in out
        for secret in (ref, world["real_ref"], PRIVATE_LOCALITY) + FORBIDDEN_FOR_EVERYONE:
            assert secret not in out
    finally:
        row.summary = original
        db.commit()


# ---------------------------------------------------------------- what still leaves for a REAL sensitive case
def test_real_sensitive_case_sends_no_text_name_phone_locality_or_account(world):
    assert world["real_spans"], "nothing captured"
    for secret in FORBIDDEN_FOR_EVERYONE + (PRIVATE_LOCALITY, f"citizen_{world['user'].id}",
                                            "v408_real_citizen", "Zyxwvina Parent"):
        assert secret not in world["real_wire"], secret


def test_real_sensitive_case_is_never_public(world):
    for s in world["real_spans"]:
        assert "langfuse.trace.public" not in s["attributes"]


def test_real_sensitive_case_private_trace_inventory(world):
    """A record of what is STILL sent (in a private trace). If this changes, update docs/history/CHANGES_V40_8.md."""
    spans, wire = world["real_spans"], world["real_wire"]
    names = {s["name"] for s in spans}
    assert f"Grievance_Redressal_{world['real_ref']}" in names
    assert {"Intake", "Case_Memory_RAG_Retrieval", "Deterministic_Policy_Gate", "Auto_Resolve_Decision",
            "Action_Agent_Execution", "Agent_Loop_Summary"} <= names
    for present in (world["real_ref"], "Degloor", "C017", "D017", "SENSITIVE_HOLD", "women safety"):
        assert present in wire, present
