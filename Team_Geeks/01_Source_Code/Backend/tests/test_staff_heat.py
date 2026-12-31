"""Staff heat map data (GET /api/analytics/heat). Each test uses its own departments, category and coordinates,
so rows left by other tests cannot change what it looks for."""
import uuid
from datetime import datetime, timedelta, timezone

import pytest
from fastapi.testclient import TestClient

from app.core.security import create_token, hash_password
from app.db.models import Category, Grievance, GrievanceTask, User
from app.db.session import SessionLocal, init_db
from app.main import app
from tests.conftest import ensure_department

URL = "/api/analytics/heat"
SECRET = "PRIVATE-TEXT-heat"


@pytest.fixture
def world():
    init_db()
    db, tag = SessionLocal(), uuid.uuid4().hex[:8]
    mine, other = f"HA-{tag}", f"HB-{tag}"
    for d in (mine, other):
        ensure_department(db, d)
    db.commit()

    class World:
        refs, categories, users = [], [], []
        client = TestClient(app)
        dept, other_dept = mine, other

        def category(self, **flags):
            cid = f"H{uuid.uuid4().hex[:8]}"
            db.add(Category(category_id=cid, category="Heat test", subcategory="s", default_assignee="a",
                            responsible_department_id=mine, **flags))
            db.commit()
            self.categories.append(cid)
            return cid

        def point(self, **over):
            """File one screened complaint at its own spot; returns that spot."""
            n = len(self.refs)
            spot = {"lat": -30 - int(tag[:4], 16) / 100000 - n / 1000000, "lon": 17.12345}
            values = dict(reference_no=f"HEAT-{tag}-{n}", citizen_id=SECRET, raw_text=SECRET, summary=SECRET,
                          normalized_text=SECRET, locality=SECRET, assigned_to=SECRET, department_id=mine,
                          latitude=spot["lat"], longitude=spot["lon"], status="TRIAGED",
                          policy_verdict="HUMAN_REVIEW", identity_mask=False,
                          created_at=datetime.now(timezone.utc).replace(tzinfo=None) - timedelta(days=1))
            values.update(over)
            values.setdefault("category_id", self.plain)
            db.add(Grievance(**values))
            db.flush()
            for dept in {values.get("department_id"), values.get("secondary_department_id")}:
                if dept and not db.query(GrievanceTask).filter_by(reference_no=values["reference_no"], department_id=dept).first():
                    db.add(GrievanceTask(reference_no=values["reference_no"], category_id=values.get("category_id"),
                                         department_id=dept, status=values["status"]))
            db.commit()
            self.refs.append(values["reference_no"])
            return spot

        def token(self, role, department_id=None):
            u = User(username=f"heat-{uuid.uuid4().hex[:10]}", password_hash=hash_password("Heat-pass-123"),
                     role=role, department_id=department_id)
            db.add(u)
            db.commit()
            self.users.append(u.id)
            return {"Authorization": f"Bearer {create_token(u)}"}

        def points(self, headers, **params):
            r = self.client.get(URL, headers=headers, params=params)
            assert r.status_code == 200, r.text
            return r.json()["points"]

    w = World()
    w.plain = w.category()
    try:
        yield w
    finally:
        db.query(GrievanceTask).filter(GrievanceTask.reference_no.in_(w.refs)).delete(synchronize_session=False)
        db.query(Grievance).filter(Grievance.reference_no.in_(w.refs)).delete(synchronize_session=False)
        db.query(Category).filter(Category.category_id.in_(w.categories)).delete(synchronize_session=False)
        db.query(User).filter(User.id.in_(w.users)).delete(synchronize_session=False)
        db.commit()
        db.close()


def test_anonymous_and_citizen_are_refused(world):
    assert world.client.get(URL).status_code == 401
    assert world.client.get(URL, headers=world.token("CITIZEN")).status_code == 403


def test_officer_sees_own_department_only_and_admin_sees_all(world):
    own = world.point()
    secondary = world.point(department_id=world.other_dept, secondary_department_id=world.dept)
    foreign = world.point(department_id=world.other_dept)

    seen = world.points(world.token("JUNIOR", world.dept))
    assert sorted(seen, key=lambda p: p["lat"]) == sorted([own, secondary], key=lambda p: p["lat"])
    everything = world.points(world.token("ADMIN"))
    assert all(p in everything for p in (own, secondary, foreign))


@pytest.mark.parametrize("role", ["ADMIN", "JUNIOR"])
def test_sensitive_and_unscreened_cases_never_returned(world, role):
    shown = world.point()
    hidden = [
        world.point(identity_mask=True),
        world.point(status="SENSITIVE_HOLD"),
        world.point(policy_verdict="SENSITIVE_HOLD"),
        world.point(policy_verdict=None),                                   # not screened yet
        world.point(category_id=world.category(sensitive=True)),
        world.point(category_id=world.category(identity_hiding=True)),
        world.point(category_id=None),
    ]
    seen = world.points(world.token(role, world.dept if role == "JUNIOR" else None))
    assert shown in seen
    assert not [p for p in hidden if p in seen]


def test_response_holds_only_coordinates(world):
    world.point()
    r = world.client.get(URL, headers=world.token("JUNIOR", world.dept))
    assert r.json() == {"days": 90, "points": [r.json()["points"][0]]}
    assert set(r.json()["points"][0]) == {"lat", "lon"}
    assert SECRET not in r.text and "HEAT-" not in r.text


def test_days_choices(world):
    old = world.point(created_at=datetime.now(timezone.utc).replace(tzinfo=None) - timedelta(days=60))
    headers = world.token("JUNIOR", world.dept)
    assert old not in world.points(headers, days=30)
    assert old in world.points(headers, days=90)
    assert old in world.points(headers, days=365)
    for bad in ("0", "7", "91", "abc"):
        assert world.client.get(URL, headers=headers, params={"days": bad}).status_code == 422
