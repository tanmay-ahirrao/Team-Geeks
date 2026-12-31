"""Automatic assignment, the worker's steps, officer approval and reopening, through the API."""
from account_helpers import portal_of
import io
import uuid

import pytest
from fastapi.testclient import TestClient
from PIL import Image

from app.core.security import create_token, hash_password
from app.db.models import FieldTask, Grievance, User
from app.db.session import SessionLocal, init_db
from app.main import app
from app.services.field_work import sweep


@pytest.fixture
def env():
    init_db()
    dept = "D0" + str(10 + uuid.uuid4().int % 8)
    with TestClient(app) as client, SessionLocal() as db:
        db.query(FieldTask).delete()
        db.query(User).filter(User.role == "WORKER").delete()
        db.commit()
        yield client, db, dept


def user(db, role, dept=None):
    u = User(username=f"fw_{uuid.uuid4().hex[:8]}", full_name=f"{role} person", role=role, department_id=dept,
             password_hash=hash_password("x" * 12), is_active=True)
    db.add(u)
    db.commit()
    return u, {"Authorization": "Bearer " + create_token(u)}


def case(db, dept, **kw):
    fields = dict(citizen_id="cit_secret", raw_text="Water pipe burst near the school", department_id=dept,
                  policy_verdict="AUTO_HANDLE", status="RECEIVED", taluka="Nanded", locality="Vazirabad")
    g = Grievance(reference_no=f"FW-{uuid.uuid4().hex[:8]}", **(fields | kw))
    db.add(g)
    db.commit()
    return g


def photo(seed):
    img = Image.effect_noise((640, 480), 60 + seed).convert("RGB")
    buf = io.BytesIO()
    img.save(buf, "JPEG")
    return {"file": ("after.jpg", buf.getvalue(), "image/jpeg")}


def task_of(db, g):
    db.expire_all()
    return db.query(FieldTask).filter_by(reference_no=g.reference_no).first()


def test_assignment_is_automatic_shared_and_careful(env):
    _, db, dept = env
    a, _ = user(db, "WORKER", dept)
    b, _ = user(db, "WORKER", dept)
    first, second = case(db, dept), case(db, dept)
    skipped = [case(db, dept, policy_verdict="SENSITIVE_HOLD", status="SENSITIVE_HOLD"),
               case(db, dept, category_id="C017"), case(db, dept, policy_verdict="HUMAN_REVIEW")]
    sweep(db)
    assert {task_of(db, first).worker_id, task_of(db, second).worker_id} == {a.id, b.id}
    assert all(task_of(db, g) is None for g in skipped)
    skipped[2].status = "TRIAGED"                  # an officer has looked at it
    db.commit()
    sweep(db)
    assert task_of(db, skipped[2]) is not None


def test_work_approval_and_dispute(env):
    client, db, dept = env
    _, worker = user(db, "WORKER", dept)
    _, officer = user(db, "JUNIOR", dept)
    _, stranger = user(db, "WORKER", "D001" if dept != "D001" else "D002")
    g = case(db, dept)
    sweep(db)
    tid, ref = task_of(db, g).id, g.reference_no
    listed = client.get("/api/field/tasks", headers=worker).json()["items"]
    assert ref in [t["reference_no"] for t in listed] and "cit_secret" not in str(listed)
    others = client.get("/api/field/tasks", headers=stranger).json()["items"]
    assert ref not in [t["reference_no"] for t in others]
    assert client.post(f"/api/field/tasks/{tid}/start", headers=stranger).status_code == 404
    assert client.get(f"/api/grievances/{ref}", headers=worker).status_code in (403, 404)
    assert client.get("/api/field/board", headers=worker).status_code == 403

    def done(seed):
        return client.post(f"/api/field/tasks/{tid}/done", headers=worker, data={"note": "Pipe joined"}, files=photo(seed))

    assert done(1).status_code == 409              # not started
    assert client.post(f"/api/field/tasks/{tid}/start", headers=worker).status_code == 200
    r = done(2)
    assert r.status_code == 200, r.text
    db.expire_all()
    assert g.status == "IN_PROGRESS"               # a worker cannot resolve a case
    back = client.post(f"/api/field/cases/{ref}/send-back", headers=officer, json={"reason": "Still leaking"})
    assert back.status_code == 200 and task_of(db, g).status == "SENT_BACK"
    assert client.post(f"/api/field/tasks/{tid}/start", headers=worker).status_code == 200
    assert done(3).status_code == 200
    assert client.post(f"/api/field/cases/{ref}/approve", headers=officer).status_code == 200
    db.expire_all()
    assert g.status == "RESOLVED" and task_of(db, g).status == "VERIFIED"
    g.status = "DISPUTED_REOPENED"
    db.commit()
    sweep(db)
    assert task_of(db, g).status == "ASSIGNED"


def test_pages_and_worker_management(env):
    client, db, dept = env
    _, officer = user(db, "JUNIOR", dept)
    body = {"username": f"w_{uuid.uuid4().hex[:8]}", "full_name": "Ravi", "password": "long-enough-1",  # pragma: allowlist secret (test value)
            "department_id": dept}
    assert client.post("/api/field/workers", headers=officer, json=body | {"department_id": "D999"}).status_code == 403
    assert client.post("/api/field/workers", headers=officer, json=body).status_code == 200
    assert client.post("/api/auth/login", json={"username": body["username"], "password": body["password"], "portal": portal_of(body["username"])}).status_code == 200
    page = client.get("/worker")
    assert page.status_code == 200 and "script-src 'self'" in page.headers["content-security-policy"]
