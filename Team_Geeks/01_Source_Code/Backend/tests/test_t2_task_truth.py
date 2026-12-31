"""T2: tasks as source of truth for queues, permissions, SLA, field work, and closing."""
import os
import subprocess
import sys
import uuid
from datetime import datetime, timedelta
from pathlib import Path

from fastapi.testclient import TestClient
from sqlalchemy import create_engine, inspect, text

from app.core.config import settings
from app.core.security import create_token
from app.core.security_hash import hash_password
from app.db.models import FieldTask, Grievance, GrievanceTask, User
from app.db.session import SessionLocal, init_db
from app.main import app
from app.services import field_work, queue_ranking, sla_predictor

ROOT = Path(__file__).resolve().parent.parent


def _auth_header(user: User) -> dict:
    token = create_token(user)
    return {"Authorization": f"Bearer {token}"}


def _ensure_user(db, username: str, role: str, dept: str | None) -> User:
    u = db.query(User).filter(User.username == username).first()
    if u is None:
        u = User(
            username=username,
            full_name=username,
            role=role,
            department_id=dept,
            password_hash=hash_password("SyntheticT2!123"),
            is_active=True,
        )
        db.add(u)
        db.commit()
        db.refresh(u)
    return u


def _make_case_with_two_tasks(db, *, dept1="D001", dept2="D002"):
    ref = f"T2-{uuid.uuid4().hex[:10]}"
    now = datetime(2026, 12, 20, 10, 0)
    g = Grievance(
        reference_no=ref,
        citizen_id="citizen_t2",
        raw_text="Broken pipe and damaged road near bus stand",
        category_id="C001",
        department_id=dept1,
        status="TRIAGED",
        priority="MEDIUM",
        policy_verdict="AUTO_HANDLE",
        due_date=now + timedelta(days=5),
        created_at=now,
    )
    db.add(g)
    db.commit()

    [t1] = db.query(GrievanceTask).filter(GrievanceTask.reference_no == ref).all()
    t2 = GrievanceTask(
        reference_no=ref,
        category_id="C002",
        department_id=dept2,
        status="TRIAGED",
        due_date=now + timedelta(days=3),
    )
    db.add(t2)
    db.commit()
    db.refresh(t1)
    db.refresh(t2)
    return g, t1, t2


def test_department_cannot_read_another_departments_task(monkeypatch):
    init_db()
    monkeypatch.setattr(settings, "TASKS_AS_SOURCE_OF_TRUTH", True)
    with SessionLocal() as db:
        off1 = _ensure_user(db, f"t2_off1_{uuid.uuid4().hex[:6]}", "JUNIOR", "D001")
        off2 = _ensure_user(db, f"t2_off2_{uuid.uuid4().hex[:6]}", "JUNIOR", "D002")
        off3 = _ensure_user(db, f"t2_off3_{uuid.uuid4().hex[:6]}", "JUNIOR", "D003")
        g, t1, t2 = _make_case_with_two_tasks(db)

        client = TestClient(app)
        # Officer 1 can read task 1, but gets 403 on task 2
        r_own = client.get(f"/api/tasks/{t1.id}", headers=_auth_header(off1))
        assert r_own.status_code == 200
        assert r_own.json()["department_id"] == "D001"

        r_other = client.get(f"/api/tasks/{t2.id}", headers=_auth_header(off1))
        assert r_other.status_code == 403

        # Officer 3 (unrelated department) gets 403 on both tasks and 404 on case tasks
        assert client.get(f"/api/tasks/{t1.id}", headers=_auth_header(off3)).status_code == 403
        assert client.get(f"/api/grievances/{g.reference_no}/tasks", headers=_auth_header(off3)).status_code == 404

        # /api/grievances/{ref}/tasks returns ONLY the caller's department task
        r_list1 = client.get(f"/api/grievances/{g.reference_no}/tasks", headers=_auth_header(off1))
        assert r_list1.status_code == 200
        assert [t["id"] for t in r_list1.json()["tasks"]] == [t1.id]

        r_list2 = client.get(f"/api/grievances/{g.reference_no}/tasks", headers=_auth_header(off2))
        assert r_list2.status_code == 200
        assert [t["id"] for t in r_list2.json()["tasks"]] == [t2.id]


def _senior_for(db, username: str, dept: str) -> User:
    sen = _ensure_user(db, username, "SENIOR", None)
    jr = _ensure_user(db, f"{username}_jr", "JUNIOR", dept)
    jr.reports_to = sen.id
    db.commit()
    return sen


def test_complaint_closes_only_when_all_required_tasks_are_done(monkeypatch):
    init_db()
    monkeypatch.setattr(settings, "TASKS_AS_SOURCE_OF_TRUTH", True)
    with SessionLocal() as db:
        off1 = _ensure_user(db, f"t2_close1_{uuid.uuid4().hex[:6]}", "ADMIN", None)
        off2 = _ensure_user(db, f"t2_close2_{uuid.uuid4().hex[:6]}", "ADMIN", None)
        g, t1, t2 = _make_case_with_two_tasks(db)

        client = TestClient(app)
        # Department 1 finishes its task -> complaint stays open
        r1 = client.patch(
            f"/api/tasks/{t1.id}",
            json={"status": "RESOLVED", "note": "Pipe repaired"},
            headers=_auth_header(off1),
        )
        assert r1.status_code == 200
        assert r1.json()["grievance_status"] not in ("RESOLVED", "CLOSED")

        # Department 2 finishes its task -> complaint now resolves
        r2 = client.patch(
            f"/api/tasks/{t2.id}",
            json={"status": "RESOLVED", "note": "Road patched"},
            headers=_auth_header(off2),
        )
        assert r2.status_code == 200
        assert r2.json()["grievance_status"] == "RESOLVED"


def test_field_task_is_one_per_task(monkeypatch):
    init_db()
    monkeypatch.setattr(settings, "TASKS_AS_SOURCE_OF_TRUTH", True)
    with SessionLocal() as db:
        _ensure_user(db, f"t2_w1_{uuid.uuid4().hex[:6]}", "WORKER", "D001")
        _ensure_user(db, f"t2_w2_{uuid.uuid4().hex[:6]}", "WORKER", "D002")
        g, t1, t2 = _make_case_with_two_tasks(db)

        field_work.sweep(db, limit=100000)
        fts = db.query(FieldTask).filter(FieldTask.reference_no == g.reference_no).all()
        assert {ft.task_id for ft in fts} == {t1.id, t2.id}


def test_single_task_parity_for_queue_and_sla(monkeypatch):
    init_db()
    with SessionLocal() as db:
        off1 = _ensure_user(db, f"t2_par_{uuid.uuid4().hex[:6]}", "JUNIOR", "D008")
        ref = f"T2P-{uuid.uuid4().hex[:10]}"
        g = Grievance(
            reference_no=ref,
            citizen_id="citizen_t2p",
            raw_text="Single task parity check",
            category_id="C001",
            department_id="D008",
            status="TRIAGED",
            priority="HIGH",
            due_date=datetime(2026, 12, 28, 12, 0),
        )
        db.add(g)
        db.commit()

        monkeypatch.setattr(settings, "TASKS_AS_SOURCE_OF_TRUTH", False)
        q_off = [i["reference_no"] for i in queue_ranking.queue_for(db, off1)["items"]]
        sla_off = sla_predictor.sla_predictor.predict_case_delay(g, db)["breach_probability"]

        monkeypatch.setattr(settings, "TASKS_AS_SOURCE_OF_TRUTH", True)
        q_on = [i["reference_no"] for i in queue_ranking.queue_for(db, off1)["items"]]
        sla_on = sla_predictor.sla_predictor.predict_case_delay(g, db)["breach_probability"]

        assert ref in q_off and ref in q_on
        assert sla_off == sla_on


def test_field_tasks_per_task_migration_upgrades_and_downgrades(tmp_path):
    url = f"sqlite:///{tmp_path}/t2_mig.db"

    def alembic(*args):
        subprocess.run(
            [sys.executable, "-m", "alembic", *args],
            cwd=ROOT,
            check=True,
            env={**os.environ, "DATABASE_URL": url},
            capture_output=True,
        )

    alembic("upgrade", "f4a7c2e19b63")
    eng = create_engine(url)
    with eng.begin() as c:
        cols = [x for x in inspect(c).get_columns("grievances") if not x["nullable"] and x["name"] != "id"]
        row = {x["name"]: 0 for x in cols}
        row.update(
            reference_no="MIG-1",
            citizen_id="c",
            raw_text="x",
            language="English",
            department_id="D001",
            status="TRIAGED",
        )
        c.execute(text(f"INSERT INTO grievances ({', '.join(row)}) VALUES ({', '.join(':' + k for k in row)})"), row)
        c.execute(text(
            "INSERT INTO grievance_tasks (reference_no, category_id, department_id, status, created_at, updated_at) "
            "VALUES ('MIG-1', 'C001', 'D001', 'TRIAGED', '2026-12-20 00:00:00', '2026-12-20 00:00:00')"
        ))
        c.execute(text(
            "INSERT INTO field_tasks (reference_no, worker_id, status, due_at, updated_at) "
            "VALUES ('MIG-1', 1, 'ASSIGNED', '2026-12-25 00:00:00', '2026-12-20 00:00:00')"
        ))

    for _ in range(2):
        alembic("upgrade", "head")
        with eng.connect() as c:
            cols = {col["name"] for col in inspect(c).get_columns("field_tasks")}
            assert "task_id" in cols
            tid = c.execute(text("SELECT task_id FROM field_tasks WHERE reference_no='MIG-1'")).scalar()
            assert tid is not None
        alembic("downgrade", "f4a7c2e19b63")
        with eng.connect() as c:
            cols = {col["name"] for col in inspect(c).get_columns("field_tasks")}
            assert "task_id" not in cols
    eng.dispose()
