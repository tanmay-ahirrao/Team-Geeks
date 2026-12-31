"""Track A: six-level urgency core."""
import json
import uuid
from datetime import datetime, timedelta, timezone

import pytest
from sqlalchemy import create_engine
from sqlalchemy.orm import Session

from app.db.models import AuditLog, Base, Category, Grievance, HistoryGrievance, User
from app.services import urgency as u
from app.services.autonomy import evaluate_ticket_ladder
from app.services.safety_guard import SafetyGuardResult
from app.services.token_service import build_incident_token, parse_token


@pytest.fixture()
def db():
    engine = create_engine("sqlite://")
    Base.metadata.create_all(engine)
    with Session(engine) as session:
        yield session


def ticket(db, level=None, category="C001", **kw):
    ref = f"GRV-2026-{uuid.uuid4().hex[:6].upper()}"
    g = Grievance(reference_no=ref, citizen_id="c", raw_text="pothole", category_id=category, priority=level,
                  urgency_level=level, status="IN_PROGRESS", created_at=datetime.now(timezone.utc), **kw)
    db.add(g)
    db.flush()
    return g


def guard(category=None, precaution=False):
    rule = "RULE_02_SENSITIVE_PRECAUTION_ESCALATION" if precaution else (
        "RULE_01_SENSITIVE_CATEGORY_HOLD" if category else "RULE_DEFAULT_SAFE")
    return SafetyGuardResult(is_sensitive=bool(category) and not precaution, sensitive_category_id=category,
                             detected_concept=None, reason="", identity_mask=bool(category or precaution),
                             escalation_rule=rule)


def cat(default):
    return Category(default_priority=default)


@pytest.mark.parametrize("total,level", [(0, "L1"), (14, "L1"), (15, "L2"), (29, "L2"), (30, "L3"), (44, "L3"),
                                         (45, "L4"), (59, "L4"), (60, "L5"), (74, "L5"), (75, "L6"), (100, "L6")])
def test_level_boundaries(total, level):
    assert u.score_band(total) == level


def test_maximum_points():
    assert u.FACTORS == {"danger": 40, "people_affected": 20, "vulnerable": 15, "duration": 15,
                         "essential_service": 10}


@pytest.mark.parametrize("guard_result,level", [
    (guard("C010"), "L6"), (guard("C017"), "L6"), (guard("C018"), "L6"), (guard("C026"), "L6"),
    (guard("C030"), "L4"), (guard(precaution=True), "L4"), (guard(), None)])
def test_safety_floors(guard_result, level):
    assert u.safety_floor(guard_result) == level


@pytest.mark.parametrize("model,level", [
    ({"priority": "CRITICAL", "category_id": "C030"}, "L4"),
    ({"priority": "CRITICAL", "category_id": None}, "L4"),
])
def test_c030_word_critical_is_not_enough(db, model, level):
    g = ticket(db, category="C030")
    u.assess_submission(db, g, cat("L4"), guard(), model)
    assert g.priority == level


def test_model_can_raise_but_not_lower(db):
    g = ticket(db)
    u.assess_submission(db, g, cat("L4"), guard(), {"priority": "LOW", "category_id": None})
    assert g.priority == "L4"
    g2 = ticket(db)
    u.assess_submission(db, g2, cat("L2"), guard(), {"priority": "CRITICAL", "category_id": None})
    assert g2.priority == "L6"


def test_missing_factors_are_unknown_and_not_safety_doubt(db):
    g = ticket(db)
    u.assess_submission(db, g, cat("L4"), guard())
    out = u.assessment(g)
    assert set(out["factor_scores"].values()) == {"unknown"} and out["confidence"] == 0.0
    assert out["level"] == "L4" and out["needs_review"] and out["review_reason"] == [u.NOT_SCORED]
    h = ticket(db)
    u.assess_submission(db, h, cat("L4"), guard(precaution=True))
    assert u.SAFETY_DOUBT in u.assessment(h)["review_reason"]


def test_partial_and_invalid_factors_never_go_below_floor(db):
    g = ticket(db, "L4")
    u.score(db, g, {"danger": 10, "duration": 999, "vulnerable": "15"}, input_id="complaint")
    out = u.assessment(g)
    assert out["level"] == "L4" and out["factor_scores"]["danger"] == 10
    assert out["factor_scores"]["duration"] == "unknown" and out["needs_review"]


def test_full_factors_raise_and_clear_review(db):
    g = ticket(db, "L2")
    u.score(db, g, {"danger": 40, "people_affected": 20, "vulnerable": 15, "duration": 0,
                    "essential_service": 0}, input_id="complaint")
    assert g.priority == "L6" and g.needs_review is False


@pytest.mark.parametrize("start,after", [("L1", "L2"), ("L4", "L5"), ("L5", "L5"), ("L6", "L6")])
def test_duplicate_steps_up_once_capped_and_never_lowers(db, start, after):
    g = ticket(db, start)
    u.step_up(db, g, input_id="report:X", source="duplicate", reason="matching report")
    u.step_up(db, g, input_id="report:X", source="duplicate", reason="matching report")
    assert g.priority == after


@pytest.mark.parametrize("start,n,after", [("L2", 1, "L4"), ("L6", 1, "L6"), ("L4", 2, "L5"), ("L6", 2, "L6")])
def test_dispute_floors(db, start, n, after):
    g = ticket(db, start)
    u.apply(db, g, input_id=f"dispute:{n}", source="dispute", floor="L5" if n > 1 else "L4", reason="d")
    assert g.priority == after


@pytest.mark.parametrize("due_in_days", [-1, 5])
def test_one_sla_raise_per_case(db, monkeypatch, due_in_days):
    from app.services.sla_predictor import sla_predictor
    monkeypatch.setattr(sla_predictor, "evaluate_case_sla", lambda g, d: True)
    g = ticket(db, "L2")
    g.due_date = datetime.now(timezone.utc) + timedelta(days=due_in_days)
    for _ in range(3):
        evaluate_ticket_ladder(g, db)
    assert g.priority == "L3"
    g.due_date = datetime.now(timezone.utc) - timedelta(days=1)      # predicted first, missed later
    evaluate_ticket_ladder(g, db)
    assert g.priority == "L3"


def test_missed_deadline_on_protected_case_raises_once(db):
    g = ticket(db, "L4", identity_mask=True)
    g.due_date = datetime.now(timezone.utc) - timedelta(days=1)
    evaluate_ticket_ladder(g, db)
    evaluate_ticket_ladder(g, db)
    assert g.priority == "L5"


def test_override_sticks_until_new_evidence(db):
    g = ticket(db, category="C010")
    u.assess_submission(db, g, cat("L6"), guard("C010"))
    u.step_up(db, g, input_id="report:A", source="duplicate", reason="matching report")
    u.lower(db, g, "L2", "Inspected: wire already removed", actor="officer")
    assert g.priority == g.urgency_level == "L2"

    # the same category, safety, score and report evidence must not restore it
    u.assess_submission(db, g, cat("L6"), guard("C010"), {"priority": "CRITICAL", "category_id": "C010"})
    u.score(db, g, {k: top for k, top in u.FACTORS.items()}, input_id="complaint")
    u.step_up(db, g, input_id="report:A", source="duplicate", reason="matching report")
    assert g.priority == "L2"

    u.step_up(db, g, input_id="report:B", source="duplicate", reason="matching report")
    assert g.priority == "L3"
    logged = db.query(AuditLog).filter_by(tool_action="urgency_raised_after_override").one()
    assert "matching report" in logged.summary and "report:B" in logged.summary

    u.score(db, g, {"danger": 40, "people_affected": 20}, input_id="photo:7")
    assert g.priority == "L5"          # only the new photo's 60 points count


@pytest.mark.parametrize("level,note", [("L4", "same level"), ("L5", "higher"), ("L2", "  "), ("XX", "note")])
def test_bad_override_rejected(db, level, note):
    g = ticket(db, "L4")
    with pytest.raises(ValueError):
        u.lower(db, g, level, note, actor="officer")
    assert g.priority == "L4"


@pytest.mark.parametrize("old,new", [("U1", "L2"), ("U2", "L3"), ("U3", "L4"), ("U4", "L6")])
def test_old_tokens_parse(old, new):
    parsed = parse_token(f"PWD-431601-C001-{old}-20261209-1")
    assert parsed["urgency_code"] == old and parsed["urgency_level"] == new


@pytest.mark.parametrize("level", u.LEVELS)
def test_new_tokens(level):
    token = build_incident_token("D001", "431601", "C001", level, None, 1)
    assert parse_token(token)["urgency_code"] == level == parse_token(token)["urgency_level"]


def test_migration_maps_levels_is_repeatable_and_keeps_tokens(db):
    token = "PWD-431601-C001-U4-20261209-1"
    g = ticket(db, "CRITICAL", incident_token=token)
    for old in ("LOW", "MEDIUM", "HIGH"):
        ticket(db, old)
    db.add(Category(category_id="C900", category="x", subcategory="y", responsible_department_id="D001",
                    responsible_department="d", default_assignee="a", sla_days=1, default_priority="HIGH"))
    db.commit()
    assert u.migrate_legacy_levels(db.get_bind()) > 0
    assert u.migrate_legacy_levels(db.get_bind()) == 0
    db.expire_all()
    assert sorted(x.priority for x in db.query(Grievance)) == ["L2", "L3", "L4", "L6"]
    assert (g.priority, g.urgency_level, g.incident_token) == ("L6", "L6", token)
    assert db.get(Category, "C900").default_priority == "L4"


# ---------- through the API ----------
from tests.test_quality_privacy import _login, admin, citizen, client, file_case, officer  # noqa: E402,F401


def test_lower_endpoint_is_officer_only_and_needs_note(client, admin, officer):
    h = citizen(client)
    ref = file_case(client, h)
    url = f"/api/grievances/{ref}/urgency/lower"
    body = {"level": "L1", "note": "Checked on site"}
    assert client.post(url, json=body, headers=h).status_code == 403
    assert client.post(url, json=body, headers=admin).status_code == 403
    assert client.post(url, json={"level": "L1", "note": " "}, headers=officer).status_code == 422
    r = client.post(url, json=body, headers=officer)
    assert r.status_code == 200, r.text
    assert r.json()["level"] == "L1"
    seen = client.get(f"/api/grievances/{ref}", headers=h).json()["grievance"]
    assert "urgency_assessment" not in seen


def test_client_urgency_is_ignored(client, admin):
    h = citizen(client)
    r = client.post("/api/grievances/submit", headers=h, data={
        "description": "The public park bench near Vazirabad garden is broken and needs repair",
        "taluka": "Nanded", "locality": "Vazirabad", "category_id": "C016", "urgency": "CRITICAL",
        "consent": "true"})
    assert r.status_code == 200, r.text
    from tests.sync_helper import process_submitted
    ev = process_submitted(r.json(), category_id="C016")
    assert ev["priority"] in ("L2", "L3")          # L2 default; L3 if it matched a duplicate


@pytest.mark.parametrize("text,category,level", [
    ("My HIV test report from the government hospital was disclosed, please keep it confidential", "C030", "L4"),
    ("There is a live electric wire hanging low near the school in Vazirabad", "C010", "L6"),
])
def test_guard_hits_end_to_end(client, text, category, level):
    h = citizen(client)
    chat = client.post("/api/intake/chat", headers=h, json={
        "message": text + " in Vazirabad, Nanded", "conversation_history": [], "language": "en"}).json()
    assert chat["draft"]["urgency"] == level
    r = client.post("/api/grievances/submit", headers=h, data={
        "description": text, "taluka": "Nanded", "locality": "Vazirabad", "urgency": "CRITICAL", "consent": "true"})
    assert r.status_code == 200, r.text
    from tests.sync_helper import process_submitted
    ev = process_submitted(r.json())
    assert ev["category"]["category_id"] == category
    out = client.get(f"/api/grievances/{r.json()['reference_no']}", headers={**_login(client, "admin", "Admin@12345"), "X-Access-Reason": "urgency evaluation"}).json()
    first = {e["source"]: e["level"] for e in out["grievance"]["urgency_assessment"]["evidence"] if e["input"] == "complaint"}
    assert u.highest(*first.values()) == level          # what the complaint itself supports (duplicates aside)
