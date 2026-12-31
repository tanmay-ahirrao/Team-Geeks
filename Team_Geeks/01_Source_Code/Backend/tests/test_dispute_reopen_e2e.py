"""Resolve, dispute, reopen, resolve again, through the real API."""
import uuid

from fastapi.testclient import TestClient

from app.core.security import create_token, hash_password
from app.db.models import Grievance, Notification, User
from app.db.session import SessionLocal, init_db
from app.main import app


def _auth(db, role):
    u = User(username=f"e2e_{uuid.uuid4().hex[:8]}", password_hash=hash_password("x" * 12), full_name="E2E", role=role,
             is_active=True)
    db.add(u)
    db.commit()
    return {"Authorization": "Bearer " + create_token(u)}


def test_dispute_and_reopen_end_to_end():
    init_db()
    with TestClient(app) as c, SessionLocal() as db:
        citizen, admin, other = _auth(db, "CITIZEN"), _auth(db, "ADMIN"), _auth(db, "CITIZEN")
        r = c.post("/api/grievances/submit", headers=citizen, data={
            "description": "Streetlight not working near the school for a week", "taluka": "Nanded",
            "locality": "Vazirabad", "consent": "true"})
        assert r.status_code == 200, r.text
        ref = r.json()["reference_no"]
        url = f"/api/grievances/{ref}"

        def resolve():
            assert c.patch(f"{url}/status", headers=admin, json={"status": "RESOLVED", "note": "Lamp replaced"}
                           ).status_code == 200

        def dispute(who=citizen):
            return c.post(f"{url}/dispute", headers=who, json={"dispute_reason": "Still dark every night"})

        def case():
            db.expire_all()
            return db.query(Grievance).filter_by(reference_no=ref).one()

        assert dispute().status_code == 409                          # nothing to dispute yet
        resolve()
        assert dispute(other).status_code == 404                     # not their case
        assert dispute().status_code == 200
        assert (case().status, case().priority >= "L4") == ("DISPUTED_REOPENED", True)
        assert dispute().status_code == 409                          # a double click changes nothing
        assert c.post(f"{url}/confirm-resolution", headers=citizen).status_code == 409
        resolve()
        assert dispute().status_code == 200                          # second dispute goes to senior level
        assert case().priority >= "L5"
        resolve()
        assert c.post(f"{url}/confirm-resolution", headers=citizen).status_code == 200
        assert case().status == "CITIZEN_SATISFIED"
        assert c.patch(f"{url}/status", headers=admin, json={"status": "IN_PROGRESS"}).status_code == 409

        history = [h["to_status"] for h in c.get(url, headers=admin).json()["status_history"]]
        assert history.count("DISPUTED_REOPENED") == 2 and history[-1] == "CITIZEN_SATISFIED"
        assert db.query(Notification).filter(Notification.grievance_id == ref).count() >= 5
