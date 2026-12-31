"""T4 (Extension 3): share, forward, dependencies, and A -> B -> A transfer loop stop."""
import os
import subprocess
import sys
import uuid
from datetime import datetime, timedelta
from pathlib import Path

from fastapi.testclient import TestClient
from sqlalchemy import create_engine, inspect

from app.core.config import settings
from app.core.security import create_token
from app.core.security_hash import hash_password
from app.db.models import AuditLog, Grievance, GrievanceTask, Notification, User
from app.db.session import SessionLocal, init_db
from app.main import app
from app.services import field_work

ROOT = Path(__file__).resolve().parent.parent


def _auth_header(user: User) -> dict:
    return {"Authorization": f"Bearer {create_token(user)}"}


def _ensure_user(db, username: str, role: str, dept: str | None) -> User:
    u = db.query(User).filter(User.username == username).first()
    if u is None:
        u = User(
            username=username,
            full_name=username,
            role=role,
            department_id=dept,
            password_hash=hash_password("SyntheticT4!123"),
            is_active=True,
        )
        db.add(u)
        db.commit()
        db.refresh(u)
    return u


def _senior_for(db, username: str, dept: str) -> User:
    sen = _ensure_user(db, username, "SENIOR", None)
    jr = _ensure_user(db, f"{username}_jr", "JUNIOR", dept)
    jr.reports_to = sen.id
    db.commit()
    return sen


def test_road_blocked_until_pipe_fixed_and_electrical_runs_in_parallel(monkeypatch):
    init_db()
    monkeypatch.setattr(settings, "TASKS_AS_SOURCE_OF_TRUTH", True)
    monkeypatch.setattr(settings, "MULTI_CATEGORY_ENABLED", True)
    monkeypatch.setattr(settings, "TASK_ROUTING_ENABLED", True)
    with SessionLocal() as db:
        off_road = _ensure_user(db, f"t4_road_{uuid.uuid4().hex[:6]}", "ADMIN", None)
        off_pipe = _ensure_user(db, f"t4_pipe_{uuid.uuid4().hex[:6]}", "ADMIN", None)
        off_elec = _ensure_user(db, f"t4_elec_{uuid.uuid4().hex[:6]}", "ADMIN", None)
        ref = f"T4DEP-{uuid.uuid4().hex[:8]}"
        now = datetime(2026, 12, 20, 10, 0)
        g = Grievance(
            reference_no=ref,
            citizen_id="citizen_t4",
            raw_text="Burst pipe, damaged road, and leaning electric pole",
            category_id="C001",
            department_id="D001",
            status="TRIAGED",
            policy_verdict="AUTO_HANDLE",
            created_at=now,
            due_date=now + timedelta(days=5),
        )
        db.add(g)
        db.commit()
        [t_road] = db.query(GrievanceTask).filter(GrievanceTask.reference_no == ref).all()
        t_pipe = GrievanceTask(reference_no=ref, category_id="C003", department_id="D002", status="TRIAGED")
        t_elec = GrievanceTask(reference_no=ref, category_id="C009", department_id="D005", status="TRIAGED")
        db.add_all([t_pipe, t_elec])
        db.commit()
        db.refresh(t_pipe)
        db.refresh(t_elec)

        client = TestClient(app)
        # Road repair depends on pipe repair
        r_dep = client.post(
            f"/api/tasks/{t_road.id}/depend",
            json={"depends_on_task_id": t_pipe.id, "reason": "Must fix pipe before paving road"},
            headers=_auth_header(off_road),
        )
        assert r_dep.status_code == 200, r_dep.text
        assert r_dep.json()["task"]["blocked"] is True
        assert r_dep.json()["task"]["ready"] is False

        # Road task cannot be dispatched to field worker while blocked; electrical runs in parallel
        db.refresh(t_road)
        assert field_work.eligible(g, db, t_road) is False
        assert field_work.eligible(g, db, t_elec) is True
        r_elec = client.get(f"/api/tasks/{t_elec.id}", headers=_auth_header(off_elec))
        assert r_elec.status_code == 200
        assert r_elec.json()["blocked"] is False and r_elec.json()["ready"] is True

        # Finish pipe repair -> road repair becomes unblocked and ready
        r_done = client.patch(
            f"/api/tasks/{t_pipe.id}",
            json={"status": "RESOLVED", "note": "Pipe fixed"},
            headers=_auth_header(off_pipe),
        )
        assert r_done.status_code == 200, r_done.text

        r_road_after = client.get(f"/api/tasks/{t_road.id}", headers=_auth_header(off_road))
        assert r_road_after.status_code == 200
        assert r_road_after.json()["blocked"] is False and r_road_after.json()["ready"] is True
        db.expire_all()
        assert field_work.eligible(g, db, t_road) is True


def test_share_forward_and_sensitive_restriction(monkeypatch):
    init_db()
    monkeypatch.setattr(settings, "TASKS_AS_SOURCE_OF_TRUTH", True)
    monkeypatch.setattr(settings, "TASK_ROUTING_ENABLED", True)
    with SessionLocal() as db:
        off1 = _ensure_user(db, f"t4_s1_{uuid.uuid4().hex[:6]}", "ADMIN", None)
        off2 = _ensure_user(db, f"t4_s2_{uuid.uuid4().hex[:6]}", "ADMIN", None)
        ref = f"T4SH-{uuid.uuid4().hex[:8]}"
        g = Grievance(
            reference_no=ref,
            citizen_id="citizen_t4s",
            raw_text="Road cave-in near water line",
            category_id="C001",
            department_id="D001",
            assigned_to="Worker Old",
            status="TRIAGED",
        )
        db.add(g)
        db.commit()
        [t1] = db.query(GrievanceTask).filter(GrievanceTask.reference_no == ref).all()

        client = TestClient(app)
        # Share creates a linked task in D002 with assignee=None and keeps D001's task
        r_share = client.post(
            f"/api/tasks/{t1.id}/share",
            json={"target_department_id": "D002", "reason": "Check underground pipe"},
            headers=_auth_header(off1),
        )
        assert r_share.status_code == 200, r_share.text
        body = r_share.json()
        assert body["source_task"]["id"] == t1.id
        assert body["source_task"]["department_id"] == "D001"
        assert body["task"]["department_id"] == "D002"
        assert body["task"]["shared_from_task_id"] == t1.id
        assert body["task"]["assignee"] is None

        # Forward moves D002's linked task to D003 with a reason and clears assignee
        t_shared_id = body["task"]["id"]
        r_fwd = client.post(
            f"/api/tasks/{t_shared_id}/forward",
            json={"target_department_id": "D003", "reason": "Drainage issue, not water supply"},
            headers=_auth_header(off2),
        )
        assert r_fwd.status_code == 200, r_fwd.text
        assert r_fwd.json()["task"]["department_id"] == "D003"
        assert r_fwd.json()["task"]["assignee"] is None

        # Sensitive cases cannot be shared or forwarded by hand
        ref_s = f"T4PRIV-{uuid.uuid4().hex[:8]}"
        gs = Grievance(
            reference_no=ref_s,
            citizen_id="citizen_t4p",
            raw_text="Harassment complaint",
            category_id="C017",
            department_id="D001",
            status="SENSITIVE_HOLD",
            identity_mask=True,
        )
        db.add(gs)
        db.commit()
        [ts] = db.query(GrievanceTask).filter(GrievanceTask.reference_no == ref_s).all()
        assert client.post(
            f"/api/tasks/{ts.id}/share",
            json={"target_department_id": "D002", "reason": "try share"},
            headers=_auth_header(off1),
        ).status_code == 403
        assert client.post(
            f"/api/tasks/{ts.id}/forward",
            json={"target_department_id": "D002", "reason": "try forward"},
            headers=_auth_header(off1),
        ).status_code == 403


def test_transfer_loop_a_to_b_to_a_stops_and_alerts_admin(monkeypatch):
    init_db()
    monkeypatch.setattr(settings, "TASKS_AS_SOURCE_OF_TRUTH", True)
    monkeypatch.setattr(settings, "TASK_ROUTING_ENABLED", True)
    with SessionLocal() as db:
        adm = _ensure_user(db, f"t4_adm_{uuid.uuid4().hex[:6]}", "ADMIN", None)
        off_a = _ensure_user(db, f"t4_a_{uuid.uuid4().hex[:6]}", "ADMIN", None)
        off_b = _ensure_user(db, f"t4_b_{uuid.uuid4().hex[:6]}", "ADMIN", None)
        ref = f"T4LOOP-{uuid.uuid4().hex[:8]}"
        g = Grievance(
            reference_no=ref,
            citizen_id="citizen_t4l",
            raw_text="Unclear jurisdiction issue",
            category_id="C001",
            department_id="D001",
            status="TRIAGED",
        )
        db.add(g)
        db.commit()
        [t] = db.query(GrievanceTask).filter(GrievanceTask.reference_no == ref).all()

        client = TestClient(app)
        # A -> B
        r1 = client.post(
            f"/api/tasks/{t.id}/forward",
            json={"target_department_id": "D002", "reason": "Not PWD"},
            headers=_auth_header(off_a),
        )
        assert r1.status_code == 200, r1.text

        # B -> A (loop on unchanged task!)
        r2 = client.post(
            f"/api/tasks/{t.id}/forward",
            json={"target_department_id": "D001", "reason": "Not WSD either"},
            headers=_auth_header(off_b),
        )
        assert r2.status_code == 409, r2.text
        body = r2.json()
        assert body["loop_detected"] is True
        assert body["task"]["transfer_locked"] is True
        assert f"ADMIN:{off_a.username}" in body["responsible"]
        assert f"ADMIN:{off_b.username}" in body["responsible"]

        # Admin notification + audit log + full transfer history preserved
        notif = db.query(Notification).filter(
            Notification.grievance_id == ref,
            Notification.recipient == adm.username,
        ).first()
        assert notif is not None and off_a.username in notif.message and off_b.username in notif.message
        audit = db.query(AuditLog).filter(
            AuditLog.affected_record == ref,
            AuditLog.tool_action == "task_transfer_loop_stopped",
        ).first()
        assert audit is not None

        r_hist = client.get(f"/api/tasks/{t.id}/history", headers=_auth_header(adm))
        assert r_hist.status_code == 200
        fields = [h["field"] for h in r_hist.json()["history"]]
        assert "department_id" in fields and "loop_stopped" in fields


def test_task_routing_flag_off_returns_404(monkeypatch):
    init_db()
    monkeypatch.setattr(settings, "TASK_ROUTING_ENABLED", False)
    with SessionLocal() as db:
        off = _ensure_user(db, f"t4_off_{uuid.uuid4().hex[:6]}", "JUNIOR", "D001")
        client = TestClient(app)
        assert client.post(
            "/api/tasks/1/share",
            json={"target_department_id": "D002", "reason": "off"},
            headers=_auth_header(off),
        ).status_code == 404
        assert client.post(
            "/api/tasks/1/forward",
            json={"target_department_id": "D002", "reason": "off"},
            headers=_auth_header(off),
        ).status_code == 404


def test_t4_migration_upgrades_and_downgrades(tmp_path):
    url = f"sqlite:///{tmp_path}/t4_mig.db"

    def alembic(*args):
        subprocess.run(
            [sys.executable, "-m", "alembic", *args],
            cwd=ROOT,
            check=True,
            env={**os.environ, "DATABASE_URL": url},
            capture_output=True,
        )

    alembic("upgrade", "f4c9e3a1b702")
    eng = create_engine(url)
    for _ in range(2):
        alembic("upgrade", "head")
        with eng.connect() as c:
            cols = {col["name"] for col in inspect(c).get_columns("grievance_tasks")}
            assert {"depends_on_task_id", "shared_from_task_id", "transfer_locked"} <= cols
        alembic("downgrade", "f4c9e3a1b702")
        with eng.connect() as c:
            cols = {col["name"] for col in inspect(c).get_columns("grievance_tasks")}
            assert "depends_on_task_id" not in cols
    eng.dispose()
