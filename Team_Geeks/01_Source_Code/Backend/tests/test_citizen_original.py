"""The list shows the confirmed summary; opening a case also shows what the citizen typed."""
import uuid

from fastapi.testclient import TestClient

from app.core.security import create_token, hash_password
from app.db.models import CitizenOriginal, Grievance, User
from app.db.session import SessionLocal, init_db
from app.main import app
from app.worker import run_once

SUMMARY = "Streetlight not working near the school"
WORDS = "आमच्या शाळेजवळचा दिवा बंद आहे\nit is three weeks now, my phone 9876543210"


def _auth(db, role):
    u = User(username=f"co_{uuid.uuid4().hex[:8]}", password_hash=hash_password("x" * 12), full_name=role, role=role,
             is_active=True)
    db.add(u)
    db.commit()
    return {"Authorization": "Bearer " + create_token(u)}


def _file(client, headers, **extra):
    r = client.post("/api/grievances/submit", headers=headers, data={
        "description": SUMMARY, "taluka": "Nanded", "locality": "Vazirabad", "consent": "true"} | extra)
    assert r.status_code == 200, r.text
    return r.json()["reference_no"]


def test_summary_in_list_and_own_words_on_the_case():
    init_db()
    with TestClient(app) as c, SessionLocal() as db:
        citizen, admin = _auth(db, "CITIZEN"), _auth(db, "ADMIN")
        ref = _file(c, citizen, original=WORDS)
        case = c.get(f"/api/grievances/{ref}", headers=admin).json()
        assert case["grievance"]["raw_text"] == SUMMARY
        assert "three weeks" in case["citizen_original"] and "9876543210" not in case["citizen_original"]
        listed = c.get("/api/grievances", headers=admin, params={"q": ref}).json()["items"]
        assert all("citizen_original" not in item for item in listed)
        export = c.get("/api/my/data-export", headers=citizen).json()
        assert "three weeks" in export["grievances"][0]["your_messages"]
        assert c.get(f"/api/grievances/{ref}", headers=_auth(db, "CITIZEN")).status_code == 404
        plain = _file(c, citizen, description="Garbage not collected for a week")
        assert c.get(f"/api/grievances/{plain}", headers=admin).json()["citizen_original"] is None


def test_sensitive_words_left_out_of_the_summary_still_hold_the_case():
    init_db()
    with TestClient(app) as c, SessionLocal() as db:
        ref = _file(c, _auth(db, "CITIZEN"), description="Problem near the bus stand",
                    original="Some men follow and harass girls near the bus stand every evening")
        while run_once():
            pass
        db.expire_all()
        g = db.query(Grievance).filter_by(reference_no=ref).one()
        assert (g.status, g.policy_verdict) == ("SENSITIVE_HOLD", "SENSITIVE_HOLD"), (g.status, g.policy_verdict)
        assert db.get(CitizenOriginal, ref) is not None
