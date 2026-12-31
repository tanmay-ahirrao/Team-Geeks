"""T6 (Extension 1): apply policy to open cases, local_rules, and manual deadline overrides."""
import json
import os
import subprocess
import sys
import uuid
from datetime import datetime, timedelta, timezone
from pathlib import Path

from fastapi.testclient import TestClient
from sqlalchemy import create_engine, inspect

from app.core.config import settings
from app.core.security import create_token
from app.core.security_hash import hash_password
from app.db.models import Grievance, GrievanceTask, GrievanceTaskHistory, PolicyVersion, User, WorkOrder
from app.db.session import SessionLocal, init_db
from app.main import app
from app.services import policy_apply, policy_store

ROOT = Path(__file__).resolve().parent.parent
POLICY_DIR = ROOT / "tests" / "data" / "policy"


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
            password_hash=hash_password("SyntheticT6!123"),
            is_active=True,
        )
        db.add(u)
        db.commit()
        db.refresh(u)
    return u


def _load_folder(folder: Path) -> dict[str, bytes]:
    return {name: (folder / f"{name}.csv").read_bytes() for name in policy_store.FILES}


def test_nanded_c001_pothole_updates_on_v2_and_reimport_is_idempotent(tmp_path, monkeypatch):
    url = f"sqlite:///{tmp_path}/t6_v2.db"
    monkeypatch.setattr(settings, "POLICY_VERSIONS_ENABLED", True)
    monkeypatch.setattr(settings, "POLICY_APPLY_ENABLED", True)
    monkeypatch.setattr(settings, "TASKS_AS_SOURCE_OF_TRUTH", True)

    # Use isolated DB via subprocess or direct SessionLocal? Use SessionLocal after init_db,
    # and clean up PolicyVersion rows if any, or check isolated Grievance rows.
    init_db()
    with SessionLocal() as db:
        filed_at = (datetime.now(timezone.utc).replace(tzinfo=None) - timedelta(days=1)).replace(microsecond=0)
        ref_open = f"T6OPEN-{uuid.uuid4().hex[:8]}"
        ref_closed = f"T6DONE-{uuid.uuid4().hex[:8]}"

        g_open = Grievance(
            reference_no=ref_open,
            citizen_id="citizen_t6",
            raw_text="Large pothole on Nanded station road",
            category_id="C001",
            department_id="D001",
            taluka="Nanded",
            status="TRIAGED",
            policy_verdict="AUTO_HANDLE",
            created_at=filed_at,
            due_date=filed_at + timedelta(days=5),
        )
        g_closed = Grievance(
            reference_no=ref_closed,
            citizen_id="citizen_t6",
            raw_text="Old resolved pothole",
            category_id="C001",
            department_id="D001",
            taluka="Nanded",
            status="RESOLVED",
            policy_verdict="AUTO_HANDLE",
            created_at=filed_at - timedelta(days=10),
            due_date=filed_at - timedelta(days=5),
        )
        db.add_all([g_open, g_closed])
        db.commit()
        db.add(WorkOrder(
            grievance_id=ref_open,
            department_id="D001",
            assignee="PWD Duty Officer",
            mock_webhook_id="MOCK-WEBHOOK-D001",
            payload=json.dumps({"work_order_id": f"WO-{ref_open}", "department": "Public Works Department"}),
            status="DISPATCHED",
        ))
        db.commit()

        res1 = policy_store.import_snapshot(db, _load_folder(POLICY_DIR / "V2"), "V2", "ADMIN:test")
        assert res1["status"] == "activated"

        db.expire_all()
        [t_open] = db.query(GrievanceTask).filter(GrievanceTask.reference_no == ref_open).all()
        [t_closed] = db.query(GrievanceTask).filter(GrievanceTask.reference_no == ref_closed).all()
        g_open_refreshed = db.query(Grievance).filter(Grievance.reference_no == ref_open).first()
        wos = db.query(WorkOrder).filter(WorkOrder.grievance_id == ref_open).all()

        # V2: Nanded C001 -> D021 (Road Inspection Cell), 4 days from filing
        assert t_open.department_id == "D021"
        assert t_open.due_date == filed_at + timedelta(days=4)
        assert g_open_refreshed.department_id == "D021"
        assert g_open_refreshed.due_date == filed_at + timedelta(days=4)
        assert len(wos) == 1 and wos[0].department_id == "D021"

        # Completed case is untouched
        assert t_closed.department_id == "D001"
        assert t_closed.due_date == filed_at - timedelta(days=5)

        # Applying V2 twice changes nothing
        res2 = policy_store.import_snapshot(db, _load_folder(POLICY_DIR / "V2"), "V2", "ADMIN:test")
        assert res2["status"] == "unchanged"


def test_local_rules_require_review_and_deadline_override_flag(monkeypatch):
    init_db()
    monkeypatch.setattr(settings, "POLICY_VERSIONS_ENABLED", True)
    monkeypatch.setattr(settings, "POLICY_APPLY_ENABLED", True)
    monkeypatch.setattr(settings, "TASKS_AS_SOURCE_OF_TRUTH", True)

    with SessionLocal() as db:
        adm = _ensure_user(db, f"t6_adm_{uuid.uuid4().hex[:6]}", "ADMIN", None)
        off = _ensure_user(db, f"t6_off_{uuid.uuid4().hex[:6]}", "JUNIOR", "D021")

        # Ensure V2 is active
        if policy_store.active_version(db) is None or policy_store.active_version(db).label != "V2":
            policy_store.import_snapshot(db, _load_folder(POLICY_DIR / "V2"), "V2", "ADMIN:test")

        # Under V2, Hadgaon C001 has local_rule require_review=True, sla_days=3
        rule_hadgaon = policy_apply.resolve_rule(db, "C001", "Hadgaon")
        assert rule_hadgaon["local_rule_matched"] is True
        assert rule_hadgaon["sla_days"] == 3
        assert rule_hadgaon["human_review"] is True

        # Protected category C005 in Hadgaon (local_rule require_review=False) keeps human_review=True
        rule_c005 = policy_apply.resolve_rule(db, "C005", "Hadgaon")
        assert rule_c005["human_review"] is True

        # Manual deadline override by admin
        filed_at = (datetime.now(timezone.utc).replace(tzinfo=None) - timedelta(days=1)).replace(microsecond=0)
        ref = f"T6OVR-{uuid.uuid4().hex[:8]}"
        g = Grievance(
            reference_no=ref,
            citizen_id="citizen_t6o",
            raw_text="Manual deadline test",
            category_id="C001",
            department_id="D021",
            taluka="Nanded",
            status="TRIAGED",
            created_at=filed_at,
            due_date=filed_at + timedelta(days=4),
        )
        db.add(g)
        db.commit()
        [task] = db.query(GrievanceTask).filter(GrievanceTask.reference_no == ref).all()

        client = TestClient(app)
        custom_due = (datetime.now(timezone.utc).replace(tzinfo=None) + timedelta(days=6)).replace(microsecond=0)
        # Non-admin officer is refused (403)
        assert client.post(
            f"/api/tasks/{task.id}/deadline",
            json={"due_date": custom_due.isoformat(), "reason": "officer try"},
            headers=_auth_header(off),
        ).status_code == 403

        r_ovr = client.post(
            f"/api/tasks/{task.id}/deadline",
            json={"due_date": custom_due.isoformat(), "reason": "Contractor delayed by rain"},
            headers=_auth_header(adm),
        )
        assert r_ovr.status_code == 200, r_ovr.text
        assert r_ovr.json()["task"]["deadline_overridden"] is True

        # Old date stays in history
        hist = db.query(GrievanceTaskHistory).filter(
            GrievanceTaskHistory.task_id == task.id,
            GrievanceTaskHistory.field == "due_date",
        ).all()
        assert any(h.reason == "Contractor delayed by rain" for h in hist)

        # Activate V3 -> overridden deadline is kept and flagged
        db.expire_all()
        res_v3 = policy_store.import_snapshot(db, _load_folder(POLICY_DIR / "V3"), "V3", "ADMIN:test")
        assert res_v3["status"] == "activated"
        db.expire_all()
        task_after = db.get(GrievanceTask, task.id)
        assert task_after.due_date == custom_due
        assert task_after.deadline_overridden is True
        assert task_after.deadline_override_flagged is True


def test_t6_migration_upgrades_and_downgrades(tmp_path):
    url = f"sqlite:///{tmp_path}/t6_mig.db"

    def alembic(*args):
        subprocess.run(
            [sys.executable, "-m", "alembic", *args],
            cwd=ROOT,
            check=True,
            env={**os.environ, "DATABASE_URL": url},
            capture_output=True,
        )

    alembic("upgrade", "f4d1a5e8c203")
    eng = create_engine(url)
    for _ in range(2):
        alembic("upgrade", "head")
        with eng.connect() as c:
            cols = {col["name"] for col in inspect(c).get_columns("grievance_tasks")}
            assert {"deadline_overridden", "deadline_override_flagged"} <= cols
        alembic("downgrade", "f4d1a5e8c203")
        with eng.connect() as c:
            cols = {col["name"] for col in inspect(c).get_columns("grievance_tasks")}
            assert "deadline_overridden" not in cols
    eng.dispose()
