"""Routing learns from officer corrections: trial -> trusted, safeguards, audit, admin control."""
import uuid
import pytest
from fastapi.testclient import TestClient

from app.main import app
from app.core.config import settings
from app.db.models import AuditLog, Category, Grievance, OfficerCorrection
from app.db.session import SessionLocal, init_db
from app.services import learned_routes
from app.services.classifier import classify_category

# Plain-language complaint with no category keyword, so the keyword router has nothing to hold on to.
TOPIC = [
    "Nobody has come to clear the heap beside our building for days and it smells terrible",
    "The heap next to our building has not been cleared for many days and the smell is unbearable",
    "The heap near our building is not being cleared and it smells",
    "Heap outside our building stinks, no one comes to clear it",       # shorter, less alike: used last
]
PROBE = "The heap beside our flats has not been cleared for days, awful smell"
TARGET = "C006"


@pytest.fixture(autouse=True)
def clean():
    init_db()
    with SessionLocal() as db:
        db.query(OfficerCorrection).filter(OfficerCorrection.reference_no.like("LT-%")).delete(synchronize_session=False)
        db.query(AuditLog).filter(AuditLog.tool_action == "route_by_learning", AuditLog.affected_record.like("LT-%")).delete(synchronize_session=False)
        db.commit()
    learned_routes.reset_cache()
    yield
    with SessionLocal() as db:
        db.query(OfficerCorrection).filter(OfficerCorrection.reference_no.like("LT-%")).delete(synchronize_session=False)
        db.query(AuditLog).filter(AuditLog.tool_action == "route_by_learning", AuditLog.affected_record.like("LT-%")).delete(synchronize_session=False)
        db.commit()
    learned_routes.reset_cache()


def teach(db, n, officers=("OFFICER:a", "OFFICER:b"), cat=TARGET, status="CONFIRMED", kind="CATEGORY", reason="", texts=TOPIC):
    for i in range(n):
        db.add(OfficerCorrection(reference_no=f"LT-{uuid.uuid4().hex[:6]}", kind=kind, original_value="C028", corrected_value=cat,
                                 officer=officers[i % len(officers)], reason=reason, status=status, text_snapshot=texts[i % len(texts)]))
    db.commit()
    learned_routes.reset_cache()


def route(db, text=PROBE):
    return classify_category(text, db, use_learning=True)


def test_without_any_lesson_the_keyword_router_does_not_know_this_complaint():
    with SessionLocal() as db:
        c = route(db)
        assert c["category_id"] != TARGET and c["routed_by"] == "keywords" and c["learning"] is None


def test_one_correction_makes_a_trouble_spot_held_for_review_not_a_reroute():
    with SessionLocal() as db:
        teach(db, 1)
        c = route(db)
        assert c["category_id"] != TARGET                              # not trusted yet: category unchanged
        assert c["learning"]["trouble_spot"] and c["learning"]["state"] == "TRIAL"
        assert c["confidence"] <= settings.LEARN_TRIAL_MAX_CONFIDENCE < settings.AUTO_HANDLE_CONFIDENCE_THRESHOLD


def test_three_corrections_from_two_people_become_a_trusted_lesson():
    with SessionLocal() as db:
        teach(db, 3)
        c = route(db)
        assert c["category_id"] == TARGET and c["routed_by"] == "learned" and c["department_id"] == "D003"
        assert c["learning"]["state"] == "TRUSTED" and c["learning"]["support"] >= 3 and c["learning"]["officers"] == 2
        assert c["confidence"] <= settings.LEARN_MAX_CONFIDENCE < 0.85


def test_one_person_cannot_promote_a_lesson_alone():
    with SessionLocal() as db:
        teach(db, 3, officers=("OFFICER:solo",))
        c = route(db)
        assert c["routed_by"] != "learned" and c["learning"]["state"] == "TRIAL"


def test_rejected_pending_and_placeholder_corrections_teach_nothing():
    with SessionLocal() as db:
        teach(db, 2, status="REJECTED")
        teach(db, 2, status="PROPOSED")
        teach(db, 2, kind="DEPARTMENT", reason="flagged wrong department (placeholder target)")
        assert route(db)["learning"] is None


def test_sensitive_categories_are_never_learned_and_never_overridden():
    with SessionLocal() as db:
        teach(db, 3, cat="C017")                                        # women-safety: owned by the safety guard
        assert route(db)["learning"] is None
        teach(db, 3, cat=TARGET)
        stalk = classify_category("A man keeps stalking and harassing my daughter on her way to college", db, use_learning=True)
        assert stalk["category_id"] == "C017" and stalk["routed_by"] == "safety_guard"


def test_admin_rejecting_an_example_removes_the_lesson():
    with TestClient(app) as c:
        adm = c.post("/api/auth/login", json={"username": "admin", "password": "Admin@12345", "portal": "admin"}).json()["access_token"]
        h = {"Authorization": f"Bearer {adm}"}
        with SessionLocal() as db:
            teach(db, 3)
            assert route(db)["routed_by"] == "learned"
            ids = [r.id for r in db.query(OfficerCorrection).filter(OfficerCorrection.reference_no.like("LT-%")).all()]
        rules = c.get("/api/learning/rules", headers=h).json()["rules"]
        rule = next(r for r in rules if r["category_id"] == TARGET)
        assert rule["state"] == "TRUSTED" and rule["corrections"] >= 3
        assert c.post(f"/api/learning/corrections/{ids[0]}/reject", headers=h).json()["changed"] is True
        with SessionLocal() as db:
            assert route(db)["routed_by"] != "learned"                  # two examples are no longer enough


def test_learning_endpoints_are_admin_only():
    with TestClient(app) as c:
        r = c.post("/api/auth/register", json={"username": f"cz_{uuid.uuid4().hex[:6]}", "password": "Passw0rd!x", "full_name": "C"})
        h = {"Authorization": f"Bearer {r.json()['access_token']}"}
        assert c.get("/api/learning/rules", headers=h).status_code == 403
        assert c.post("/api/learning/corrections/1/reject", headers=h).status_code == 403


def test_a_lesson_whose_tickets_keep_being_corrected_again_is_demoted():
    with SessionLocal() as db:
        teach(db, 3)
        assert route(db)["routed_by"] == "learned"
        refs = [f"LT-APP{i}" for i in range(settings.LEARN_DEMOTE_MIN_APPLICATIONS)]
        for ref in refs:
            db.add(AuditLog(actor="AI_LEARNING", tool_action="route_by_learning", affected_record=ref,
                            summary=f"Learned from 3 officer correction(s) by 2 people: routed ->{TARGET} (keywords said C028)."))
        for ref in refs[:3]:                                            # 3 of 5 were corrected again: 60% > 30%
            db.add(OfficerCorrection(reference_no=ref, kind="CATEGORY", original_value=TARGET, corrected_value="C001",
                                     officer="OFFICER:a", status="CONFIRMED", text_snapshot="something else entirely"))
        db.commit()
        learned_routes.reset_cache()
        c = route(db)
        assert c["routed_by"] != "learned" and c["learning"]["demoted"] and c["learning"]["state"] == "TRIAL"


def test_department_correction_becomes_a_category_lesson_only_when_unambiguous():
    with SessionLocal() as db:
        health = learned_routes.infer_category_for_department(db, "mosquitoes breeding in stagnant water near the drain", "D004")
        assert health == "C012"
        assert learned_routes.infer_category_for_department(db, "please look into this soon", "D004") is None
        single = [d for (d,) in db.query(Category.responsible_department_id).distinct()
                  if len([c for c in db.query(Category).filter(Category.responsible_department_id == d, Category.sensitive.is_(False))
                          if c.category_id not in ("C028", "C029")]) == 1]
        assert single, "master has no single-category department"
        only = db.query(Category).filter(Category.responsible_department_id == single[0], Category.sensitive.is_(False)).first()
        assert learned_routes.infer_category_for_department(db, "anything at all about it", single[0]) == only.category_id


def test_admin_reroute_is_recorded_as_a_confirmed_correction_and_a_noop_is_not():
    with TestClient(app) as c:
        adm = c.post("/api/auth/login", json={"username": "admin", "password": "Admin@12345", "portal": "admin"}).json()["access_token"]
        h = {"Authorization": f"Bearer {adm}"}
        r = c.post("/api/auth/register", json={"username": f"lr_{uuid.uuid4().hex[:6]}", "password": "Passw0rd!x", "full_name": "L"})
        ch = {"Authorization": f"Bearer {r.json()['access_token']}"}
        g_raw = c.post("/api/grievances/submit", headers=ch, data={"description": "Big pothole on the main road, asphalt broken near the market",
                                                                 "taluka": "Naigaon", "locality": f"LrLoc{uuid.uuid4().hex[:5]}", "pincode": "431709"}).json()
        from tests.sync_helper import process_submitted
        g = process_submitted(g_raw)
        ref, dept = g["reference_no"], g["department_id"] if "department_id" in g else None
        with SessionLocal() as db:
            cur = db.query(Grievance).filter_by(reference_no=ref).first().department_id
        c.patch(f"/api/grievances/{ref}/assign", headers=h, json={"department_id": cur, "assignee": "X"})     # same department
        c.patch(f"/api/grievances/{ref}/assign", headers=h, json={"department_id": "D003" if cur != "D003" else "D002", "assignee": "X"})
        with SessionLocal() as db:
            rows = db.query(OfficerCorrection).filter_by(reference_no=ref).all()
            assert len(rows) == 1 and rows[0].status == "CONFIRMED" and rows[0].kind == "DEPARTMENT" and rows[0].original_value == cur
            db.query(OfficerCorrection).filter_by(reference_no=ref).delete()
            db.commit()
        learned_routes.reset_cache()


def test_end_to_end_a_trusted_lesson_routes_a_new_submission_and_is_audited_but_still_reviewed():
    with TestClient(app) as c, SessionLocal() as db:
        teach(db, 3)
        r = c.post("/api/auth/register", json={"username": f"e2_{uuid.uuid4().hex[:6]}", "password": "Passw0rd!x", "full_name": "E"})
        ch = {"Authorization": f"Bearer {r.json()['access_token']}"}
        out = c.post("/api/grievances/submit", headers=ch, data={"description": PROBE, "taluka": "Biloli",
                                                                   "locality": f"E2Loc{uuid.uuid4().hex[:5]}", "pincode": "431710"})
        assert out.status_code == 200, out.text
        from tests.sync_helper import process_submitted
        process_submitted(out.json())
        ref = out.json()["reference_no"]
        g = db.query(Grievance).filter_by(reference_no=ref).first()
        assert g.category_id == TARGET and g.department_id == "D003"
        assert g.policy_verdict != "AUTO_HANDLE"
        row = db.query(AuditLog).filter_by(tool_action="route_by_learning", affected_record=ref).first()
        assert row and f"->{TARGET}" in row.summary
        db.query(AuditLog).filter_by(tool_action="route_by_learning", affected_record=ref).delete()
        db.commit()
