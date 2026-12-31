"""Seeds a throwaway database for eval/audit/phone.js and prints sign-in tokens."""
import json
from datetime import datetime, timedelta
from fastapi.testclient import TestClient
from app.core.security import create_token
from app.db.models import Grievance, User
from app.db.session import SessionLocal, init_db
from app.main import app

init_db(); db = SessionLocal()
def user(name, role, dept):
    u = User(username=name, full_name=name, password_hash="x", role=role, department_id=dept); db.add(u); db.commit(); return u
adm, off, wk = user("ph_admin", "ADMIN", None), user("ph_officer", "JUNIOR", "D002"), user("ph_worker", "WORKER", "D002")
for i in range(8):
    db.add(Grievance(reference_no=f"GRV-2026-PHONE{i:04d}", citizen_id="ph", department_id="D002", category_id="C002", priority="L4",
        raw_text="Water pipe is leaking near the temple " + "verylongunbrokenword" * 4 + " पाण्याची पाईप गळत आहे",
        status="ASSIGNED", taluka="Kinwat", locality="Station Road near the old bus stand", due_date=datetime.utcnow() + timedelta(days=1)))
db.commit()
tok = {k: create_token(u, demo=False) for k, u in (("admin", adm), ("officer", off), ("worker", wk))}
r = TestClient(app).patch("/api/grievances/GRV-2026-PHONE0001/assign", json={"department_id": "D002", "assignee": "ph_worker"},
                          headers={"Authorization": "Bearer " + tok["admin"]})
tok["assign_status"] = r.status_code
from app.db.models import FieldTask
for n in (2, 3):
    db.query(Grievance).filter_by(reference_no=f"GRV-2026-PHONE000{n}").update({"status": "IN_PROGRESS", "policy_verdict": "AUTO_HANDLE"})
    db.add(FieldTask(reference_no=f"GRV-2026-PHONE000{n}", worker_id=wk.id, due_at=datetime.utcnow() + timedelta(days=1)))
db.commit()
print(json.dumps(tok))
