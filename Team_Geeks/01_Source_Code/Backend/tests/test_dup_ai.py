"""AI duplicate suggestions. The model is a stand-in: these test the rules around it, not its accuracy."""
import uuid

import pytest
from fastapi.testclient import TestClient

from app.agents.contracts import ModelUnavailable
from app.core.config import settings
from app.core.security import create_token
from app.db.models import Grievance, IncidentMember, User
from app.db.session import SessionLocal, init_db
from app.main import app
from app.services import dup_ai

A = "Garbage has not been collected for a week"
HI = "एक हफ्ते से कचरा नहीं उठाया गया है"


class Fake:
    def __init__(self, verdict="same", down=False, hook=None):
        self.verdict, self.down, self.hook, self.seen = verdict, down, hook, []

    def complete_json(self, *, system, user, schema, **kw):
        self.seen.append(user)
        if self.down:
            raise ModelUnavailable("timeout")
        if self.hook:
            self.hook()
        return {"verdict": self.verdict, "quote_a": user["complaint_a"][:12], "quote_b": user["complaint_b"][:12]}


@pytest.fixture
def env(monkeypatch):
    init_db()
    db, tag, fake = SessionLocal(), uuid.uuid4().hex[:8], Fake()
    monkeypatch.setattr(settings, "DUP_AI_ENABLED", True)
    monkeypatch.setattr(dup_ai, "_client", fake)
    made = []

    def case(text, **kw):
        g = Grievance(**{"reference_no": f"DA-{uuid.uuid4().hex[:8]}", "citizen_id": "dupai", "raw_text": text,
                         "taluka": tag, "category_id": "C004", "department_id": "D002", "status": "TRIAGED", **kw})
        db.add(g); db.commit(); made.append(g.reference_no)
        return g

    def user(role="JUNIOR", dept="D002"):
        u = User(username=f"da_{uuid.uuid4().hex[:8]}", full_name="T", password_hash="x", role=role, department_id=dept)
        db.add(u); db.commit()
        return u

    yield db, case, user, fake
    db.query(IncidentMember).filter(IncidentMember.grievance_id.in_(made)).delete(synchronize_session=False)
    db.query(Grievance).filter(Grievance.reference_no.in_(made)).delete(synchronize_session=False)
    db.commit(); db.close()


def post(u, ref, path="/check", **kw):
    return TestClient(app).post(f"/api/dup-ai/cases/{ref}{path}", headers={"Authorization": f"Bearer {create_token(u, demo=False)}"}, **kw)


def test_off_by_default(env, monkeypatch):
    _, case, user, fake = env
    g = case(A)
    monkeypatch.setattr(settings, "DUP_AI_ENABLED", False)
    assert type(settings).model_fields["DUP_AI_ENABLED"].default is False
    assert post(user(), g.reference_no).status_code == 404 and not fake.seen


def test_suggests_only_then_officer_confirms(env):
    db, case, user, _ = env
    a, b, u = case(HI), case(A), user()
    res = post(u, b.reference_no).json()
    assert [s["reference_no"] for s in res["suggestions"]] == [a.reference_no]
    assert not db.query(IncidentMember).filter_by(grievance_id=b.reference_no).count()      # nothing grouped yet
    assert post(u, b.reference_no, "/decide", json={"other": a.reference_no, "same": True}).status_code == 200
    db.expire_all()
    assert db.query(IncidentMember).filter(IncidentMember.status == "CONFIRMED",
                                           IncidentMember.grievance_id.in_([a.reference_no, b.reference_no])).count() == 1


def test_not_the_same_is_remembered(env):
    _, case, user, fake = env
    a, b, u = case(HI), case(A), user()
    assert post(u, b.reference_no, "/decide", json={"other": a.reference_no, "same": False}).status_code == 200
    assert post(u, b.reference_no).json()["checked"] == 0 and not fake.seen


@pytest.mark.parametrize("kw", [{"identity_mask": True}, {"status": "SENSITIVE_HOLD"}, {"department_id": "D001"},
                                {"locality": "Cidco"}, {"taluka": "elsewhere"}])
def test_never_sent(env, kw):
    _, case, user, fake = env
    case(HI, **kw)
    b = case(A, locality="Vazirabad")
    assert post(user(), b.reference_no).json()["checked"] == 0 and not fake.seen


def test_sensitive_or_foreign_case_cannot_be_checked(env):
    _, case, user, fake = env
    s, other = case(A, identity_mask=True), case(A, department_id="D001")
    u = user()
    assert post(u, s.reference_no).status_code == post(u, other.reference_no).status_code == 404 and not fake.seen


def test_phone_numbers_removed_and_call_limit(env):
    _, case, user, fake = env
    for i in range(5):
        case(f"{HI} {i} 9876543210")
    b = case(A)
    assert post(user(), b.reference_no).json()["checked"] == settings.DUP_AI_MAX_CALLS
    assert "9876543210" not in str(fake.seen)


def test_failure_leaves_cases_alone(env):
    db, case, user, fake = env
    fake.down = True
    case(HI)
    b = case(A)
    assert post(user(), b.reference_no).json() == {"available": False, "checked": 1, "suggestions": []}
    assert not db.query(IncidentMember).filter_by(grievance_id=b.reference_no).count()


def test_case_turned_confidential_during_the_call_is_dropped(env):
    db, case, user, fake = env
    a, b = case(HI), case(A)

    def hide():
        other = SessionLocal()
        other.query(Grievance).filter_by(reference_no=a.reference_no).update({"identity_mask": True})
        other.commit(); other.close()

    fake.hook = hide
    assert post(user(), b.reference_no).json()["suggestions"] == []


@pytest.mark.parametrize("verdict", ["different", "unsure"])
def test_only_same_is_suggested(env, verdict):
    _, case, user, fake = env
    fake.verdict = verdict
    case(HI)
    assert post(user(), case(A).reference_no).json()["suggestions"] == []


def test_citizens_and_anonymous_are_refused(env):
    _, case, user, fake = env
    g = case(A)
    assert post(user(role="CITIZEN", dept=None), g.reference_no).status_code == 403
    assert TestClient(app).post(f"/api/dup-ai/cases/{g.reference_no}/check").status_code == 401 and not fake.seen
