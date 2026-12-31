"""The queue's CSV holds the same cases as the filtered list."""
import csv
import io
import uuid

from fastapi.testclient import TestClient

from app.core.security import create_token
from app.db.models import Grievance, User
from app.db.session import SessionLocal, init_db
from app.main import app


def test_csv_follows_department_and_verdict_filters():
    init_db()
    db, tag = SessionLocal(), uuid.uuid4().hex[:8]
    admin = User(username=f"qx_{tag}", full_name="a", password_hash="x", role="ADMIN")
    cases = [Grievance(reference_no=f"QX-{tag}-{i}", citizen_id="qx", raw_text="x", department_id=d, status="TRIAGED",
                       policy_verdict=v) for i, (d, v) in enumerate([("D001", "HUMAN_REVIEW"), ("D002", "HUMAN_REVIEW"),
                                                                    ("D002", "AUTO_HANDLE")])]
    db.add_all([admin, *cases])
    db.commit()
    try:
        client, head = TestClient(app), {"Authorization": f"Bearer {create_token(admin, demo=False)}"}
        for params in ({"department_id": "D002"}, {"verdict": "HUMAN_REVIEW"}, {"department_id": "D002", "verdict": "AUTO_HANDLE"}):
            text = client.get("/api/export/grievances.csv", params=params, headers=head).text.lstrip("\ufeff")
            got = {r["reference_no"] for r in csv.DictReader(io.StringIO(text)) if tag in r["reference_no"]}
            want = {c.reference_no for c in cases if all(getattr(c, "policy_verdict" if k == "verdict" else k) == v
                                                         for k, v in params.items())}
            assert got == want, params
    finally:
        for c in cases:
            db.delete(c)
        db.delete(admin)
        db.commit()
        db.close()
