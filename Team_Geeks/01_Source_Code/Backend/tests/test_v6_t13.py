"""PRD v6 Track 13: dashboards, inbox and the admin's edit. Written but not yet run."""
import uuid
from datetime import datetime, timedelta, timezone

import pytest
from fastapi import HTTPException
from fastapi.testclient import TestClient

from app.core import roles
from app.db.models import AuditLog, Grievance, Notification, User
from app.db.session import SessionLocal
from app.main import app
from app.services import admin_edit, dashboards


def _now():
    return datetime.now(timezone.utc).replace(tzinfo=None)


@pytest.fixture(scope="module")
def client():
    with TestClient(app) as c:
        yield c


@pytest.fixture
def world(client):
    tag = uuid.uuid4().hex[:8]
    with SessionLocal() as db:
        def user(name, role, **kw):
            u = User(username=f"t13_{name}_{tag}", full_name=name, password_hash="x", role=role, **kw)
            db.add(u)
            db.flush()
            return u
        senior = user("senior", roles.SENIOR)
        junior = user("junior", roles.JUNIOR, department_id="D001", reports_to=senior.id)
        other = user("other", roles.JUNIOR, department_id="D002", reports_to=senior.id)
        admin = user("admin", roles.ADMIN)
        case = Grievance(reference_no=f"GRV-T13-{tag}", citizen_id="citizen_1", raw_text="secret words",
                         department_id="D001", status="TRIAGED", priority="L3", created_at=_now(),
                         due_date=_now() - timedelta(hours=1))
        db.add(case)
        db.commit()
        ids = {"senior": senior.id, "junior": junior.id, "other": other.id, "admin": admin.id}
        return {"ref": case.reference_no, **ids}


def test_junior_sees_own_department_only(world):
    with SessionLocal() as db:
        mine = dashboards.junior(db, db.get(User, world["junior"]))
        theirs = dashboards.junior(db, db.get(User, world["other"]))
    assert world["ref"] in [w["reference_no"] for w in mine["work"]] or mine["counts"]["overdue"] > 15
    assert world["ref"] not in [w["reference_no"] for w in theirs["work"]]
    assert "secret words" not in str(mine)


def test_senior_filter_refuses_an_outside_junior(world):
    with SessionLocal() as db:
        senior = db.get(User, world["senior"])
        data = dashboards.senior(db, senior, junior_id=world["junior"])
        assert [j["id"] for j in data["juniors"]] == [world["junior"]]
        with pytest.raises(HTTPException) as err:
            dashboards.senior(db, senior, junior_id=world["admin"])
        assert err.value.status_code == 404


def test_inbox_counts_and_marks_only_own_rows(world):
    with SessionLocal() as db:
        junior, other = db.get(User, world["junior"]), db.get(User, world["other"])
        note = Notification(grievance_id=world["ref"], channel="IN_APP", recipient=junior.username,
                            message="hello", status="DELIVERED")
        db.add(note)
        db.commit()
        assert dashboards.inbox(db, junior)["unread"] == 1
        dashboards.mark_read(db, other, [note.id])
        assert dashboards.inbox(db, junior)["unread"] == 1
        assert dashboards.mark_read(db, junior)["unread"] == 0


def test_confidential_case_message_is_masked(world):
    with SessionLocal() as db:
        admin = db.get(User, world["admin"])
        db.query(Grievance).filter(Grievance.reference_no == world["ref"]).one().identity_mask = True
        db.add(Notification(grievance_id=world["ref"], channel="IN_APP", recipient=admin.username,
                            message="private detail", status="DELIVERED"))
        db.commit()
        assert "private detail" not in dashboards.inbox(db, admin)["items"][0]["message"]


def test_admin_edit_respects_the_cap_and_closes_as_invalid(world):
    with SessionLocal() as db:
        admin = db.get(User, world["admin"])
        with pytest.raises(HTTPException) as err:
            admin_edit.apply(db, admin, world["ref"], "too long", due_date=_now() + timedelta(days=15))
        assert err.value.status_code == 422
        db.rollback()
        admin_edit.apply(db, admin, world["ref"], "filed by mistake", state="INVALID")
        g = db.query(Grievance).filter(Grievance.reference_no == world["ref"]).one()
        assert g.status == "CLOSED"
        assert db.query(AuditLog).filter(AuditLog.affected_record == world["ref"],
                                         AuditLog.tool_action == "closed_invalid").count() == 1
