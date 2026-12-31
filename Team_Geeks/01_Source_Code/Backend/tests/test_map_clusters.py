"""Staff map (PRD Phase 4). Each test uses its own departments, category and patch of ground, so rows left by
other tests cannot change what it looks for. STEP is a latitude step in degrees (0.001 is about 111 m)."""
import uuid
from datetime import datetime, timedelta, timezone

import pytest
from fastapi.testclient import TestClient

from app.core.config import settings
from app.core.security import create_token, hash_password
from app.db.models import Category, Grievance, GrievanceTask, User
from app.db.session import SessionLocal, init_db
from app.main import app
from app.services import map_clusters
from tests.conftest import ensure_department

CLUSTERS, POINTS = "/api/analytics/map/clusters", "/api/analytics/map/points"
SECRET = "PRIVATE-TEXT-map"
STEP = 0.0015                       # about 167 m: neighbouring circles overlap but do not hold each other


def _now():
    return datetime.now(timezone.utc).replace(tzinfo=None)


@pytest.fixture
def world():
    init_db()
    db, tag = SessionLocal(), uuid.uuid4().hex[:8]
    mine, other = f"MA-{tag}", f"MB-{tag}"
    for d in (mine, other):
        ensure_department(db, d)
    db.commit()
    base_lat, base_lon = -40 - int(tag[:4], 16) / 10000, 20 + int(tag[4:], 16) / 10000

    class World:
        refs, categories, users = [], [], []
        client = TestClient(app)
        dept, other_dept = mine, other

        def category(self, name="Map test", **flags):
            cid = f"M{uuid.uuid4().hex[:8]}"
            db.add(Category(category_id=cid, category=name, subcategory="s", default_assignee="a",
                            responsible_department_id=mine, **flags))
            db.commit()
            self.categories.append(cid)
            return cid

        def file(self, n=1, north=0.0, **over):
            """File n screened complaints at one spot, `north` degrees from this test's base."""
            made = []
            for _ in range(n):
                values = dict(reference_no=f"MAP-{tag}-{len(self.refs)}", citizen_id=SECRET, raw_text=SECRET,
                              department_id=mine, latitude=base_lat + north, longitude=base_lon,
                              status="TRIAGED", policy_verdict="HUMAN_REVIEW", identity_mask=False,
                              location_source="GPS", location_accuracy_m=12.0,
                              created_at=_now() - timedelta(days=1))
                values.update(over)
                values.setdefault("category_id", self.plain)
                db.add(Grievance(**values))
                db.commit()
                self.refs.append(values["reference_no"])
                made.append(values["reference_no"])
            return made

        def task(self, ref, department_id, category_id):
            db.add(GrievanceTask(reference_no=ref, department_id=department_id, category_id=category_id))
            db.commit()

        def token(self, role, department_id=None):
            u = User(username=f"map-{uuid.uuid4().hex[:10]}", password_hash=hash_password("Map-pass-123"),
                     role=role, department_id=department_id)
            db.add(u)
            db.commit()
            self.users.append(u.id)
            return {"Authorization": f"Bearer {create_token(u)}"}

        def officer(self):
            return self.token("JUNIOR", mine)

        def get(self, url, headers, **params):
            r = self.client.get(url, headers=headers, params=params)
            assert r.status_code == 200, r.text
            return r.json()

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


def test_four_pins_show_nothing_and_five_show_one_group(world):
    world.file(4)
    data = world.get(CLUSTERS, world.officer())
    assert data["groups"] == [] and data["hotspots"] == []
    world.file(1, status="RESOLVED")
    data = world.get(CLUSTERS, world.officer())
    assert (data["days"], data["min"], data["radius_m"], data["without_location"]) == (90, 5, 100, 0)
    [group], [hot] = data["groups"], data["hotspots"]
    assert (group["count"], group["open"], len(group["circles"])) == (5, 4, 1)
    assert hot == {"department_id": world.dept, "department_name": f"Test {world.dept}", "count": 5, "open": 4,
                   "top_category": "Map test", "circles": group["circles"]}


def test_radius_is_100_metres():
    near, far = 0.00089, 0.00091          # about 99 m and 101 m
    four = [(i, 19.0, 77.0) for i in range(4)]
    assert len(map_clusters.cluster(four + [(4, 19.0 + near, 77.0)])) == 1
    assert map_clusters.cluster(four + [(4, 19.0 + far, 77.0)]) == []


def test_chain_makes_one_trail_and_counts_each_complaint_once(world):
    for i in range(3):
        world.file(5, north=i * STEP)
    world.file(1, north=2 * STEP + 0.0006)       # about 67 m past the last spot, so inside that circle
    data = world.get(CLUSTERS, world.officer())
    [group] = data["groups"]
    assert group["count"] == 16
    assert len(group["circles"]) == 4            # its own circle holds six, so it shows too


def test_overlapping_circles_do_not_count_a_complaint_twice():
    items = [(i, 19.0 + (i % 3) * 0.0004, 77.0) for i in range(9)]     # every circle holds all nine
    [group] = map_clusters.cluster(items)
    assert len(group["members"]) == 9 and len(group["circles"]) == 3


def test_separate_spots_stay_separate(world):
    world.file(5)
    world.file(7, north=0.01)
    assert [g["count"] for g in world.get(CLUSTERS, world.officer())["groups"]] == [7, 5]


def test_split_across_departments_is_a_group_but_no_hotspot(world):
    world.file(3)
    world.file(2, department_id=world.other_dept)
    admin = world.token("ADMIN")
    mine = [g for g in world.get(CLUSTERS, admin)["hotspots"] if g["department_id"] in (world.dept, world.other_dept)]
    assert mine == []
    assert world.get(CLUSTERS, admin, department_id=world.dept)["groups"] == []
    spot = world.get(POINTS, admin, department_id=world.dept)["points"][0]
    assert [g["count"] for g in world.get(CLUSTERS, admin)["groups"]
            if any(c["lat"] == spot["lat"] for c in g["circles"])] == [5]


def test_two_department_complaint_appears_under_both(world):
    for ref in world.file(5, secondary_department_id=world.other_dept):
        world.task(ref, world.other_dept, world.plain)      # departments come from task rows
    admin = world.token("ADMIN")
    for dept in (world.dept, world.other_dept):
        data = world.get(CLUSTERS, admin, department_id=dept)
        assert [h["department_id"] for h in data["hotspots"]] == [dept]
        assert [g["count"] for g in data["groups"]] == [5]
    officer = world.get(CLUSTERS, world.officer())       # never shown the other department's row
    assert [h["department_id"] for h in officer["hotspots"]] == [world.dept]


def test_task_departments_are_used_when_tasks_are_the_source(world, monkeypatch):
    monkeypatch.setattr(settings, "TASKS_AS_SOURCE_OF_TRUTH", True)
    task_category = world.category("Task category")
    for ref in world.file(5):
        world.task(ref, world.other_dept, task_category)
    admin = world.token("ADMIN")
    [hot] = world.get(CLUSTERS, admin, department_id=world.other_dept)["hotspots"]
    assert hot["top_category"] == "Task category"
    # the complaint columns never name other_dept, so only the added task can have put them there
    assert len(world.get(POINTS, admin, department_id=world.other_dept)["points"]) == 5


def test_officer_403_on_another_department_and_others_refused(world):
    for url in (CLUSTERS, POINTS):
        assert world.client.get(url).status_code == 401
        assert world.client.get(url, headers=world.token("CITIZEN")).status_code == 403
        r = world.client.get(url, headers=world.officer(), params={"department_id": world.other_dept})
        assert r.status_code == 403
        assert world.client.get(url, headers=world.officer(), params={"department_id": world.dept}).status_code == 200
    assert world.client.get(POINTS, headers=world.token("ADMIN")).status_code == 422
    assert world.client.get(CLUSTERS, headers=world.officer(), params={"days": 7}).status_code == 422


@pytest.mark.parametrize("role", ["ADMIN", "JUNIOR"])
def test_sensitive_and_unscreened_never_returned(world, role):
    shown = world.file(4)
    hidden = []
    for over in ({"identity_mask": True}, {"status": "SENSITIVE_HOLD"}, {"policy_verdict": "SENSITIVE_HOLD"},
                 {"policy_verdict": None}, {"category_id": world.category(sensitive=True)},
                 {"category_id": world.category(identity_hiding=True)}, {"category_id": None}):
        hidden += world.file(**over)
    headers = world.token(role, world.dept if role == "JUNIOR" else None)
    data = world.get(CLUSTERS, headers, department_id=world.dept)
    assert data["groups"] == [] and data["hotspots"] == []        # hidden ones do not make up the five
    pins = world.get(POINTS, headers, department_id=world.dept)["points"]
    assert sorted(p["reference_no"] for p in pins) == sorted(shown)
    if role == "ADMIN":
        shown += world.file(1)
        r = world.client.get("/api/export/hotspots.csv", headers=headers)
        words = set(r.text.replace(",", " ").replace('"', " ").split())
        assert set(shown) <= words and not set(hidden) & words


def test_points_any_age_unresolved_only_and_no_location_counted(world):
    old = world.file(created_at=_now() - timedelta(days=900))
    for done in ("RESOLVED", "CITIZEN_SATISFIED", "CLOSED", "REJECTED"):
        world.file(status=done)
    world.file(latitude=None, longitude=None)
    data = world.get(POINTS, world.officer())
    assert data["without_location"] == 1
    [pin] = data["points"]
    assert pin["reference_no"] == old[0]
    assert set(pin) == {"reference_no", "lat", "lon", "category", "status", "source", "accuracy_m", "filed_at"}
    assert (pin["source"], pin["accuracy_m"], pin["category"]) == ("GPS", 12.0, "Map test")
    assert SECRET not in str(data)
    clusters = world.get(CLUSTERS, world.officer(), days=30)
    assert clusters["without_location"] == 1 and clusters["groups"] == []
