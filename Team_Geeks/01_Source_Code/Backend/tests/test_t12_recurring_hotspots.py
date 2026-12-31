"""T12 (Extension 6): recurring hotspots separated from single-incident reports."""
import uuid
from datetime import datetime, timedelta

from fastapi.testclient import TestClient

from app.core.config import settings
from app.core.security import create_token
from app.core.security_hash import hash_password
from app.db.models import Grievance, Incident, IncidentMember, User
from app.db.session import SessionLocal, init_db
from app.main import app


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
            password_hash=hash_password("SyntheticT12!123"),
            is_active=True,
        )
        db.add(u)
        db.commit()
        db.refresh(u)
    return u


def test_single_leak_many_reports_not_recurring_but_months_apart_is_recurring(monkeypatch):
    init_db()
    monkeypatch.setattr(settings, "RECURRING_HOTSPOTS_ENABLED", True)
    monkeypatch.setattr(settings, "TASKS_AS_SOURCE_OF_TRUTH", True)

    with SessionLocal() as db:
        off_wsd = _ensure_user(db, f"t12_wsd_{uuid.uuid4().hex[:6]}", "JUNIOR", "D002")
        off_other = _ensure_user(db, f"t12_pwd_{uuid.uuid4().hex[:6]}", "JUNIOR", "D001")
        base_dt = datetime(2026, 6, 1, 10, 0)

        # 1. Many reports of ONE leak in LocalityA within 2 days -> NOT recurring
        loc_one = f"OneLeak_{uuid.uuid4().hex[:6]}"
        for i in range(4):
            db.add(Grievance(
                reference_no=f"T12ONE-{i}-{uuid.uuid4().hex[:6]}",
                citizen_id=f"citizen_t12_{i}",
                raw_text="Water pipe leaking",
                category_id="C003",
                department_id="D002",
                taluka="Nanded",
                locality=loc_one,
                latitude=19.1550,
                longitude=77.3150,
                status="TRIAGED",
                created_at=base_dt + timedelta(hours=i * 6),
            ))

        # 2. Leaks months apart after earlier repairs in LocalityB -> RECURRING hotspot
        loc_rec = f"RecLeak_{uuid.uuid4().hex[:6]}"
        ref_ep1 = f"T12REC1-{uuid.uuid4().hex[:6]}"
        ref_ep2 = f"T12REC2-{uuid.uuid4().hex[:6]}"
        ref_ep3 = f"T12REC3-{uuid.uuid4().hex[:6]}"
        db.add_all([
            Grievance(
                reference_no=ref_ep1, citizen_id="c1", raw_text="Pipe burst Jan",
                category_id="C003", department_id="D002", taluka="Nanded", locality=loc_rec,
                latitude=19.1800, longitude=77.3400, status="RESOLVED",
                created_at=base_dt,
            ),
            Grievance(
                reference_no=ref_ep2, citizen_id="c2", raw_text="Pipe burst again Apr",
                category_id="C003", department_id="D002", taluka="Nanded", locality=loc_rec,
                latitude=19.1802, longitude=77.3402, status="RESOLVED",
                created_at=base_dt + timedelta(days=90),
            ),
            Grievance(
                reference_no=ref_ep3, citizen_id="c3", raw_text="Pipe burst again Jul",
                category_id="C003", department_id="D002", taluka="Nanded", locality=loc_rec,
                latitude=19.1801, longitude=77.3401, status="TRIAGED",
                created_at=base_dt + timedelta(days=180),
            ),
        ])
        db.commit()

        client = TestClient(app)
        r_wsd = client.get("/api/analytics/recurring-hotspots?window_days=365", headers=_auth_header(off_wsd))
        assert r_wsd.status_code == 200, r_wsd.text
        hs = r_wsd.json()["hotspots"]

        locs = {h["locality"] for h in hs}
        assert loc_one not in locs
        assert loc_rec in locs

        rec_h = next(h for h in hs if h["locality"] == loc_rec)
        assert rec_h["episode_count"] == 3
        cited_refs = {c["reference_no"] for c in rec_h["cases"]}
        assert {ref_ep1, ref_ep2, ref_ep3} <= cited_refs
        assert rec_h["uncertainty"]
        assert rec_h["proposed_action"]["type"] == "PREVENTIVE_INSPECTION"
        assert rec_h["proposed_action"]["requires_officer_review"] is True

        # Department isolation: D001 officer does not see D002's recurring hotspot
        r_other = client.get("/api/analytics/recurring-hotspots?window_days=365", headers=_auth_header(off_other))
        assert r_other.status_code == 200
        assert all(h["locality"] != loc_rec for h in r_other.json()["hotspots"])


def test_recurring_hotspots_flag_off_returns_404(monkeypatch):
    init_db()
    monkeypatch.setattr(settings, "RECURRING_HOTSPOTS_ENABLED", False)
    with SessionLocal() as db:
        adm = _ensure_user(db, f"t12_adm_{uuid.uuid4().hex[:6]}", "ADMIN", None)
        client = TestClient(app)
        assert client.get("/api/analytics/recurring-hotspots", headers=_auth_header(adm)).status_code == 404
