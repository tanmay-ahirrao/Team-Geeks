"""T8 (Extension 7): reopening and escalation levels with simulated clock."""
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
from app.db.models import Grievance, Notification, StatusHistory, User
from app.db.session import SessionLocal, init_db
from app.main import app
from app.services import scheduler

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
            password_hash=hash_password("SyntheticT8!123"),
            is_active=True,
        )
        db.add(u)
        db.commit()
        db.refresh(u)
    return u


def test_dispute_then_missed_supervisor_deadline_gives_two_escalations_in_one_timeline(monkeypatch):
    init_db()
    monkeypatch.setattr(settings, "ESCALATION_LEVELS_ENABLED", True)

    with SessionLocal() as db:
        cit = _ensure_user(db, f"t8_cit_{uuid.uuid4().hex[:6]}", "CITIZEN", None)
        sup = _ensure_user(db, f"t8_sup_{uuid.uuid4().hex[:6]}", "SENIOR", "D001")
        jr = _ensure_user(db, f"t8_jr_{uuid.uuid4().hex[:6]}", "JUNIOR", "D001")
        jr.reports_to = sup.id
        db.commit()
        sen = _ensure_user(db, f"t8_sen_{uuid.uuid4().hex[:6]}", "SENIOR", "D001")

        filed_at = datetime(2026, 12, 20, 10, 0)
        orig_due = filed_at + timedelta(days=5)
        ref = f"T8-{uuid.uuid4().hex[:8]}"
        g = Grievance(
            reference_no=ref,
            citizen_id=f"citizen_{cit.id}",
            raw_text="Pothole poorly patched",
            category_id="C001",
            department_id="D001",
            status="RESOLVED",
            created_at=filed_at,
            due_date=orig_due,
        )
        db.add(g)
        db.commit()

        client = TestClient(app)
        # 1. Citizen dispute reopens the same complaint and moves OFFICER -> SUPERVISOR (timer +24h default)
        r_disp = client.post(
            f"/api/grievances/{ref}/dispute",
            json={"dispute_reason": "Pothole is still open"},
            headers=_auth_header(cit),
        )
        assert r_disp.status_code == 200, r_disp.text

        db.expire_all()
        g1 = db.query(Grievance).filter(Grievance.reference_no == ref).first()
        assert g1.status == "DISPUTED_REOPENED"
        assert g1.owner_level == "SUPERVISOR"
        from app.services import appeals
        rev = appeals.open_review(db, ref)
        assert rev is not None and rev.due_at is not None
        assert g1.created_at == filed_at
        assert g1.due_date == orig_due
        sup_owner = db.get(User, g1.owner_user_id)
        assert sup_owner is not None
        sup_notif = db.query(Notification).filter(
            Notification.grievance_id == ref, Notification.recipient == sup_owner.username
        ).first()
        assert sup_notif is not None

        # Seed escalation_due_at to exercise the T8 scheduler ladder (SUPERVISOR -> SENIOR_OFFICER -> human intervention)
        g1.escalation_due_at = rev.due_at
        db.commit()

        # 2. Simulated clock before supervisor deadline -> no second escalation
        before_sup_due = (g1.escalation_due_at - timedelta(hours=1)).replace(tzinfo=timezone.utc)
        scheduler.run_periodic_cycle(db, now=before_sup_due)
        db.expire_all()
        assert db.query(Grievance).filter(Grievance.reference_no == ref).first().owner_level == "SUPERVISOR"

        # 3. Simulated clock past supervisor deadline -> moves SUPERVISOR -> SENIOR_OFFICER (timer +12h default)
        after_sup_due = (g1.escalation_due_at + timedelta(hours=1)).replace(tzinfo=timezone.utc)
        scheduler.run_periodic_cycle(db, now=after_sup_due)
        # Re-running at same clock processes the trigger once only
        scheduler.run_periodic_cycle(db, now=after_sup_due + timedelta(minutes=5))

        db.expire_all()
        g2 = db.query(Grievance).filter(Grievance.reference_no == ref).first()
        assert g2.owner_level == "SENIOR_OFFICER"
        assert g2.escalation_due_at is not None
        sen_notif = db.query(Notification).filter(
            Notification.grievance_id == ref,
            Notification.message.contains("SENIOR_OFFICER")
        ).first()
        assert sen_notif is not None

        # Both escalations appear in one timeline, original age and due date preserved
        hist_notes = [
            h.note or "" for h in db.query(StatusHistory).filter(StatusHistory.grievance_id == ref).order_by(StatusHistory.id)
        ]
        assert any("Reopened" in n or "OFFICER -> SUPERVISOR" in n for n in hist_notes)
        assert any("SUPERVISOR -> SENIOR_OFFICER" in n for n in hist_notes)
        assert g2.created_at == filed_at
        assert g2.due_date == orig_due

        # 4. Simulated clock past senior deadline -> flags human intervention
        after_sen_due = (g2.escalation_due_at + timedelta(hours=1)).replace(tzinfo=timezone.utc)
        scheduler.run_periodic_cycle(db, now=after_sen_due)
        db.expire_all()
        g3 = db.query(Grievance).filter(Grievance.reference_no == ref).first()
        assert g3.human_intervention_required is True


def test_t8_migration_upgrades_and_downgrades(tmp_path):
    url = f"sqlite:///{tmp_path}/t8_mig.db"

    def alembic(*args):
        subprocess.run(
            [sys.executable, "-m", "alembic", *args],
            cwd=ROOT,
            check=True,
            env={**os.environ, "DATABASE_URL": url},
            capture_output=True,
        )

    alembic("upgrade", "f4f3c7d1e205")
    eng = create_engine(url)
    for _ in range(2):
        alembic("upgrade", "head")
        with eng.connect() as c:
            cols = {col["name"] for col in inspect(c).get_columns("grievances")}
            assert {"owner_level", "escalation_due_at", "human_intervention_required", "processed_escalation_triggers_json"} <= cols
        alembic("downgrade", "f4f3c7d1e205")
        with eng.connect() as c:
            cols = {col["name"] for col in inspect(c).get_columns("grievances")}
            assert "owner_level" not in cols
    eng.dispose()
