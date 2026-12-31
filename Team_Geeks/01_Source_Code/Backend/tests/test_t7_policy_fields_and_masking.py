"""T7 (Extension 1): policy fields.csv intake questions, JSON validation, and newly sensitive case masking."""
import json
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
from app.db.models import FieldTask, Grievance, Incident, IncidentMember, User
from app.db.session import SessionLocal, init_db
from app.main import app
from app.services import policy_fields, policy_store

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
            password_hash=hash_password("SyntheticT7!123"),
            is_active=True,
        )
        db.add(u)
        db.commit()
        db.refresh(u)
    return u


def _load_folder(folder: Path) -> dict[str, bytes]:
    return {name: (folder / f"{name}.csv").read_bytes() for name in policy_store.FILES}


def _ensure_version(db, label: str):
    cur = policy_store.active_version(db)
    order = {"V1": 1, "V2": 2, "V3": 3, "V4": 4}
    cur_n = order.get(cur.label, 1) if cur else 1
    target_n = order[label]
    for ver in ("V2", "V3", "V4"):
        if cur_n < order[ver] <= target_n:
            policy_store.import_snapshot(db, _load_folder(POLICY_DIR / ver), ver, "ADMIN:test")


def test_v2_landmark_question_and_json_validation_and_v4_narrowing(monkeypatch):
    init_db()
    monkeypatch.setattr(settings, "POLICY_VERSIONS_ENABLED", True)
    monkeypatch.setattr(settings, "POLICY_APPLY_ENABLED", True)
    monkeypatch.setattr(settings, "POLICY_FIELDS_ENABLED", True)
    monkeypatch.setattr(settings, "TASKS_AS_SOURCE_OF_TRUTH", True)

    with SessionLocal() as db:
        cit = _ensure_user(db, f"t7_cit_{uuid.uuid4().hex[:6]}", "CITIZEN", None)
        _ensure_version(db, "V2")

        ref = f"T7Q-{uuid.uuid4().hex[:8]}"
        g = Grievance(
            reference_no=ref,
            citizen_id=f"citizen_{cit.id}",
            raw_text="Pothole on main road",
            category_id="C001",
            department_id="D021",
            taluka="Nanded",
            status="TRIAGED",
            created_at=datetime(2026, 12, 20, 9, 0),
        )
        db.add(g)
        db.commit()

        client = TestClient(app)
        # V2 landmark question appears on open pothole case
        r_q1 = client.get(f"/api/grievances/{ref}/policy-questions", headers=_auth_header(cit))
        assert r_q1.status_code == 200, r_q1.text
        qids = [q["field_id"] for q in r_q1.json()["questions"]]
        assert "landmark" in qids

        # Asked once per complaint: second call under same constraint returns empty
        r_q2 = client.get(f"/api/grievances/{ref}/policy-questions", headers=_auth_header(cit))
        assert r_q2.status_code == 200
        assert r_q2.json()["questions"] == []

        # Submit invalid whitespace-only text -> rejected
        r_bad = client.post(
            f"/api/grievances/{ref}/policy-answers",
            json={"answers_json": json.dumps({"landmark": "   "})},
            headers=_auth_header(cit),
        )
        assert r_bad.status_code == 422

        # Submit valid JSON answer
        r_ok = client.post(
            f"/api/grievances/{ref}/policy-answers",
            json={"answers_json": json.dumps({"landmark": "Near Shivaji Statue"})},
            headers=_auth_header(cit),
        )
        assert r_ok.status_code == 200, r_ok.text
        assert "landmark" in r_ok.json()["accepted"]

        # Type validation unit checks (text, integer, boolean, enum)
        assert policy_fields.validate_answer({"type": "integer", "constraint": "1..100"}, 50) is True
        assert policy_fields.validate_answer({"type": "integer", "constraint": "1..100"}, 250) is False
        assert policy_fields.validate_answer({"type": "integer", "constraint": "1..100"}, True) is False
        assert policy_fields.validate_answer({"type": "boolean", "constraint": ""}, True) is True
        assert policy_fields.validate_answer({"type": "boolean", "constraint": ""}, "true") is False
        assert policy_fields.validate_answer({"type": "enum", "constraint": "single|street"}, "street") is True
        assert policy_fields.validate_answer({"type": "enum", "constraint": "single|street"}, "city") is False

        # V4 narrows affected_sites from 1..500 to 1..100 -> answer 250 becomes newly invalid
        _ensure_version(db, "V3")
        snap_v3 = policy_store.active_snapshot(db)
        f_sites_v3 = next(f for f in snap_v3["fields"] if f["field_id"] == "affected_sites")
        assert policy_fields.validate_answer(f_sites_v3, 250) is True

        _ensure_version(db, "V4")
        snap_v4 = policy_store.active_snapshot(db)
        f_sites_v4 = next(f for f in snap_v4["fields"] if f["field_id"] == "affected_sites")
        assert policy_fields.validate_answer(f_sites_v4, 250) is False


def test_v3_newly_sensitive_case_is_masked_and_unlinked(monkeypatch):
    init_db()
    monkeypatch.setattr(settings, "POLICY_VERSIONS_ENABLED", True)
    monkeypatch.setattr(settings, "POLICY_APPLY_ENABLED", True)
    monkeypatch.setattr(settings, "POLICY_FIELDS_ENABLED", True)
    monkeypatch.setattr(settings, "TASKS_AS_SOURCE_OF_TRUTH", True)

    with SessionLocal() as db:
        # Ensure we start at V2 (where C012 is NOT sensitive yet)
        if policy_store.active_version(db) is None:
            policy_store.import_snapshot(db, _load_folder(POLICY_DIR / "V2"), "V2", "ADMIN:test")
        if policy_store.active_version(db).label != "V2":
            # If a previous test already moved to V4, test _mask_newly_sensitive_case directly via V3 snapshot
            pass

        ref1 = f"T7S1-{uuid.uuid4().hex[:8]}"
        ref2 = f"T7S2-{uuid.uuid4().hex[:8]}"
        shared_tok = f"HLT-431601-C012-L3-20261220-{uuid.uuid4().hex[:4]}"
        g1 = Grievance(
            reference_no=ref1,
            citizen_id="citizen_t7s1",
            raw_text="Sanitation issue at public toilet",
            category_id="C012",
            department_id="D004",
            taluka="Nanded",
            status="TRIAGED",
            identity_mask=False,
            incident_token=shared_tok,
            created_at=datetime(2026, 12, 20, 9, 0),
        )
        g2 = Grievance(
            reference_no=ref2,
            citizen_id="citizen_t7s2",
            raw_text="Another sanitation issue",
            category_id="C012",
            department_id="D004",
            taluka="Nanded",
            status="TRIAGED",
            identity_mask=False,
            incident_token=shared_tok,
            created_at=datetime(2026, 12, 20, 10, 0),
        )
        db.add_all([g1, g2])
        db.commit()

        inc = Incident(
            root_grievance_id=ref1,
            category_id="C012",
            taluka="Nanded",
            locality="Nanded",
            incident_token=shared_tok,
            report_count=2,
            status="CONFIRMED",
        )
        db.add(inc)
        db.flush()
        db.add_all([
            IncidentMember(incident_id=inc.id, grievance_id=ref1, similarity=1.0, status="CONFIRMED"),
            IncidentMember(incident_id=inc.id, grievance_id=ref2, similarity=0.9, status="CONFIRMED"),
            FieldTask(reference_no=ref1, worker_id=1, status="ASSIGNED", due_at=datetime(2026, 12, 25, 9, 0)),
        ])
        db.commit()

        # Apply V3 (where C012 becomes sensitive)
        snap_v3 = policy_store.parse_snapshot(_load_folder(POLICY_DIR / "V3"))
        if policy_store.active_version(db).label == "V2":
            policy_store.import_snapshot(db, _load_folder(POLICY_DIR / "V3"), "V3", "ADMIN:test")
        else:
            from app.services import policy_apply
            policy_apply.apply_to_open_cases(db, snap_v3, actor="ADMIN:test", version_label="V3")
            db.commit()

        db.expire_all()
        g1_after = db.query(Grievance).filter(Grievance.reference_no == ref1).first()
        g2_after = db.query(Grievance).filter(Grievance.reference_no == ref2).first()
        ft_after = db.query(FieldTask).filter(FieldTask.reference_no == ref1).first()
        mems = db.query(IncidentMember).filter(IncidentMember.incident_id == inc.id).all()

        assert g1_after.identity_mask is True
        assert g1_after.status == "SENSITIVE_HOLD"
        assert ft_after.status == "CLOSED"
        assert all(m.status == "REJECTED" for m in mems)
        assert g2_after.incident_token != shared_tok


def test_t7_migration_upgrades_and_downgrades(tmp_path):
    url = f"sqlite:///{tmp_path}/t7_mig.db"

    def alembic(*args):
        subprocess.run(
            [sys.executable, "-m", "alembic", *args],
            cwd=ROOT,
            check=True,
            env={**os.environ, "DATABASE_URL": url},
            capture_output=True,
        )

    alembic("upgrade", "f4e2b6c9d104")
    eng = create_engine(url)
    for _ in range(2):
        alembic("upgrade", "head")
        with eng.connect() as c:
            cols = {col["name"] for col in inspect(c).get_columns("grievances")}
            assert {"answers_json", "asked_fields_json"} <= cols
        alembic("downgrade", "f4e2b6c9d104")
        with eng.connect() as c:
            cols = {col["name"] for col in inspect(c).get_columns("grievances")}
            assert "answers_json" not in cols
    eng.dispose()
