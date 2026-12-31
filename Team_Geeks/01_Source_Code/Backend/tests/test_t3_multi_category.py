"""T3: multiple categories per complaint, officer add/cancel tasks, citizen progress, task-level duplicates."""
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
from app.db.models import Category, Grievance, GrievanceTask, IncidentMember, User
from app.db.session import SessionLocal, init_db
from app.main import app
from app.services.clustering import clustering_engine
from app.services.grievance_processor import process_complaint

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
            password_hash=hash_password("SyntheticT3!123"),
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


def test_pipe_and_road_creates_two_tasks_and_flag_off_keeps_one(monkeypatch):
    init_db()
    with SessionLocal() as db:
        cit = _ensure_user(db, f"t3_cit_{uuid.uuid4().hex[:6]}", "CITIZEN", None)
        text_body = "Burst water pipe leaking and deep pothole on damaged road near Vazirabad"

        # Flag OFF: single task only
        monkeypatch.setattr(settings, "MULTI_CATEGORY_ENABLED", False)
        g_off = Grievance(
            reference_no=f"T3OFF-{uuid.uuid4().hex[:8]}",
            citizen_id=f"citizen_{cit.id}",
            raw_text=text_body,
            taluka="Nanded",
            locality="Vazirabad",
            language="en",
            status="RECEIVED",
        )
        db.add(g_off)
        db.commit()
        process_complaint(db, g_off)
        tasks_off = db.query(GrievanceTask).filter(GrievanceTask.reference_no == g_off.reference_no).all()
        assert len(tasks_off) == 1

        # Flag ON: pipe + road creates two tasks with own departments and latest open due_date
        monkeypatch.setattr(settings, "MULTI_CATEGORY_ENABLED", True)
        monkeypatch.setattr(settings, "TASKS_AS_SOURCE_OF_TRUTH", True)
        g_on = Grievance(
            reference_no=f"T3ON-{uuid.uuid4().hex[:8]}",
            citizen_id=f"citizen_{cit.id}",
            raw_text=text_body,
            taluka="Nanded",
            locality="Vazirabad",
            language="en",
            status="RECEIVED",
        )
        db.add(g_on)
        db.commit()
        process_complaint(db, g_on)
        tasks_on = db.query(GrievanceTask).filter(GrievanceTask.reference_no == g_on.reference_no).all()
        cats = {t.category_id for t in tasks_on}
        depts = {t.department_id for t in tasks_on}
        assert "C001" in cats and "C003" in cats
        assert len(depts) >= 2
        latest_due = max(t.due_date for t in tasks_on if t.due_date is not None)
        assert g_on.due_date == latest_due


def test_sensitive_and_auto_resolve_across_multiple_categories(monkeypatch):
    init_db()
    monkeypatch.setattr(settings, "MULTI_CATEGORY_ENABLED", True)
    monkeypatch.setattr(settings, "TASKS_AS_SOURCE_OF_TRUTH", True)
    with SessionLocal() as db:
        cit = _ensure_user(db, f"t3_sens_{uuid.uuid4().hex[:6]}", "CITIZEN", None)
        off1 = _ensure_user(db, f"t3_off_{uuid.uuid4().hex[:6]}", "ADMIN", None)
        g = Grievance(
            reference_no=f"T3SENS-{uuid.uuid4().hex[:8]}",
            citizen_id=f"citizen_{cit.id}",
            raw_text="Pothole on main road",
            category_id="C001",
            department_id="D001",
            status="TRIAGED",
            policy_verdict="AUTO_HANDLE",
            created_at=datetime(2026, 12, 20, 10, 0),
        )
        db.add(g)
        db.commit()

        client = TestClient(app)
        # Adding a sensitive category (C017) protects the whole complaint
        r = client.post(
            f"/api/grievances/{g.reference_no}/tasks",
            json={"category_id": "C017", "reason": "harassment reported too"},
            headers=_auth_header(off1),
        )
        assert r.status_code == 200, r.text
        db.refresh(g)
        assert g.identity_mask is True
        assert g.status == "SENSITIVE_HOLD"


def test_officer_add_cancel_and_citizen_department_progress(monkeypatch):
    init_db()
    monkeypatch.setattr(settings, "MULTI_CATEGORY_ENABLED", True)
    monkeypatch.setattr(settings, "TASKS_AS_SOURCE_OF_TRUTH", True)
    with SessionLocal() as db:
        cit = _ensure_user(db, f"t3_cp_{uuid.uuid4().hex[:6]}", "CITIZEN", None)
        off1 = _ensure_user(db, f"t3_o1_{uuid.uuid4().hex[:6]}", "ADMIN", None)
        off2 = _ensure_user(db, f"t3_o2_{uuid.uuid4().hex[:6]}", "ADMIN", None)
        g = Grievance(
            reference_no=f"T3CP-{uuid.uuid4().hex[:8]}",
            citizen_id=f"citizen_{cit.id}",
            raw_text="Road damaged near school",
            category_id="C001",
            department_id="D001",
            status="TRIAGED",
            created_at=datetime(2026, 12, 20, 10, 0),
            due_date=datetime(2026, 12, 25, 10, 0),
        )
        db.add(g)
        db.commit()

        client = TestClient(app)
        r_add = client.post(
            f"/api/grievances/{g.reference_no}/tasks",
            json={"category_id": "C003", "reason": "pipe leak also present"},
            headers=_auth_header(off1),
        )
        assert r_add.status_code == 200, r_add.text
        t2_id = r_add.json()["task"]["id"]

        # Citizen sees one complaint with two department progress lines
        r_cit = client.get(f"/api/grievances/{g.reference_no}", headers=_auth_header(cit))
        assert r_cit.status_code == 200, r_cit.text
        dp = r_cit.json().get("department_progress", [])
        assert len(dp) == 2
        assert {x["department_id"] for x in dp} == {"D001", "D002"}

        # Officer 2 cancels task 2 (never deleted!)
        r_can = client.post(
            f"/api/tasks/{t2_id}/cancel",
            json={"reason": "No pipe leak found on site"},
            headers=_auth_header(off2),
        )
        assert r_can.status_code == 200, r_can.text
        assert r_can.json()["task"]["status"] == "CANCELLED"
        assert db.get(GrievanceTask, t2_id) is not None

        # Citizen now sees only the remaining active department progress line
        r_cit2 = client.get(f"/api/grievances/{g.reference_no}", headers=_auth_header(cit))
        assert len(r_cit2.json()["department_progress"]) == 1


def test_task_level_duplicate_linking_vs_full_shared_token(monkeypatch):
    init_db()
    monkeypatch.setattr(settings, "MULTI_CATEGORY_ENABLED", True)
    monkeypatch.setattr(settings, "TASKS_AS_SOURCE_OF_TRUTH", True)
    with SessionLocal() as db:
        c1 = _ensure_user(db, f"t3_d1_{uuid.uuid4().hex[:6]}", "CITIZEN", None)
        c2 = _ensure_user(db, f"t3_d2_{uuid.uuid4().hex[:6]}", "CITIZEN", None)
        c3 = _ensure_user(db, f"t3_d3_{uuid.uuid4().hex[:6]}", "CITIZEN", None)
        loc = f"LocT3_{uuid.uuid4().hex[:6]}"
        now = datetime(2026, 12, 20, 10, 0)

        # Root has C001 + C003
        g_root = Grievance(
            reference_no=f"T3R-{uuid.uuid4().hex[:8]}",
            citizen_id=f"citizen_{c1.id}",
            raw_text=f"Pothole and water pipe burst at {loc}",
            category_id="C001",
            department_id="D001",
            taluka="Nanded",
            locality=loc,
            status="TRIAGED",
            incident_token=f"PWD-431601-C001-L3-20261220-{uuid.uuid4().hex[:4]}",
            created_at=now,
        )
        # Partial match: has C001 only (not C003) -> task-level link, NO shared token
        g_part = Grievance(
            reference_no=f"T3P-{uuid.uuid4().hex[:8]}",
            citizen_id=f"citizen_{c2.id}",
            raw_text=f"Pothole at {loc}",
            category_id="C001",
            department_id="D001",
            taluka="Nanded",
            locality=loc,
            status="TRIAGED",
            incident_token=f"PWD-431601-C001-L3-20261220-{uuid.uuid4().hex[:4]}",
            created_at=now + timedelta(minutes=5),
        )
        # Full match: has C001 + C003 -> shared token on officer approval
        g_full = Grievance(
            reference_no=f"T3F-{uuid.uuid4().hex[:8]}",
            citizen_id=f"citizen_{c3.id}",
            raw_text=f"Pothole and water pipe burst at {loc}",
            category_id="C001",
            department_id="D001",
            taluka="Nanded",
            locality=loc,
            status="TRIAGED",
            incident_token=f"PWD-431601-C001-L3-20261220-{uuid.uuid4().hex[:4]}",
            created_at=now + timedelta(minutes=10),
        )
        db.add_all([g_root, g_part, g_full])
        db.commit()
        db.add(GrievanceTask(reference_no=g_root.reference_no, category_id="C003", department_id="D002", status="TRIAGED"))
        db.add(GrievanceTask(reference_no=g_full.reference_no, category_id="C003", department_id="D002", status="TRIAGED"))
        db.commit()

        part_own_tok = g_part.incident_token
        res_part = clustering_engine.decide_suggestion(g_part, g_root, True, "OFFICER:o1", db)
        assert res_part["ok"] is True
        db.refresh(g_part)
        assert g_part.incident_token == part_own_tok  # partial match does NOT share full token
        m_part = db.query(IncidentMember).filter(IncidentMember.grievance_id == g_part.reference_no).first()
        assert m_part is not None and m_part.task_id is not None

        res_full = clustering_engine.decide_suggestion(g_full, g_root, True, "OFFICER:o1", db)
        assert res_full["ok"] is True
        db.refresh(g_full)
        assert g_full.incident_token == g_root.incident_token  # full match shares token on approval


def test_incident_member_task_id_migration(tmp_path):
    url = f"sqlite:///{tmp_path}/t3_mig.db"

    def alembic(*args):
        subprocess.run(
            [sys.executable, "-m", "alembic", *args],
            cwd=ROOT,
            check=True,
            env={**os.environ, "DATABASE_URL": url},
            capture_output=True,
        )

    alembic("upgrade", "f4b8d1e2a901")
    eng = create_engine(url)
    for _ in range(2):
        alembic("upgrade", "head")
        with eng.connect() as c:
            cols = {col["name"] for col in inspect(c).get_columns("incident_members")}
            assert "task_id" in cols
        alembic("downgrade", "f4b8d1e2a901")
        with eng.connect() as c:
            cols = {col["name"] for col in inspect(c).get_columns("incident_members")}
            assert "task_id" not in cols
    eng.dispose()
