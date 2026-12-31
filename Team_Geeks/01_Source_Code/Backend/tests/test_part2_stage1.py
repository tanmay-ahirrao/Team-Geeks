"""Part 2, first stage: repeat-dispute count and erasure of agent tables."""
import uuid

from fastapi.testclient import TestClient

from app.db.models import Base, Grievance, StatusHistory
from app.db.session import SessionLocal, init_db
from app.main import app
from app.services import erasure


def test_a_staff_note_on_a_disputed_case_is_not_a_second_dispute():
    init_db()
    with TestClient(app) as c:
        tok = c.post("/api/auth/register", json={"username": f"d_{uuid.uuid4().hex[:8]}",
                                                 "password": "Passw0rd!xyz"}).json()["access_token"]
        h = {"Authorization": f"Bearer {tok}"}
        ref = c.post("/api/grievances/submit", headers=h,
                     data={"description": "Street light is not working", "taluka": "Loha"}).json()["reference_no"]

        def resolve():
            with SessionLocal() as db:
                g = db.query(Grievance).filter_by(reference_no=ref).one()
                g.status = "RESOLVED"
                db.commit()

        resolve()
        assert c.post(f"/api/grievances/{ref}/dispute", headers=h, json={"dispute_reason": "still dark at night"}).status_code == 200
        with SessionLocal() as db:        # what a nudge or officer note writes
            db.add(StatusHistory(grievance_id=ref, from_status="DISPUTED_REOPENED", to_status="DISPUTED_REOPENED",
                                 actor="AI_AUTONOMY_AGENT", note="nudge"))
            db.commit()
            real = db.query(StatusHistory).filter(StatusHistory.grievance_id == ref,
                                                  StatusHistory.to_status == "DISPUTED_REOPENED",
                                                  StatusHistory.from_status != StatusHistory.to_status).count()
        assert real == 1
        from app.agents.runtime.detectors import _count_to
        with SessionLocal() as db:
            assert _count_to(db, ref, "DISPUTED_REOPENED") == 1


def test_erasure_removes_agent_rows_only_for_that_case():
    init_db()
    tables = Base.metadata.tables
    mine, other = f"GRV-{uuid.uuid4().hex[:8]}", f"GRV-{uuid.uuid4().hex[:8]}"
    with SessionLocal() as db:
        for ref in (mine, other):
            db.execute(tables["ag_questions"].insert().values(reference_no=ref, factors_json="[]",
                                                             answers_json='{"danger": "my address is ..."}'))
        db.execute(tables["ag_duplicate_pairs"].insert().values(ref_a=other, ref_b=mine, verdict="SAME",
                   judged_by="RULE", quote_a="q", quote_b="my words", raise_pending=False))
        db.commit()
        erasure.erase_cases(db, [mine])
        db.commit()
        q = tables["ag_questions"]
        assert db.execute(q.select().where(q.c.reference_no == mine)).first() is None
        assert db.execute(q.select().where(q.c.reference_no == other)).first() is not None
        p = tables["ag_duplicate_pairs"]
        assert db.execute(p.select().where(p.c.ref_b == mine)).first() is None
