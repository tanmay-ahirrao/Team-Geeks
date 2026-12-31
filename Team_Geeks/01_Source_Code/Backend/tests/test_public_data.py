"""Public map and open data (app/api/public_data.py). The clock is fixed in 2001 and complaints use cells and
categories of their own, so rows left by other tests cannot change the counts."""
import csv
import io
import uuid
from datetime import datetime

import pytest
from fastapi.testclient import TestClient

from app.api import public_data
from app.core.config import Settings, settings
from app.core.ratelimit import limiter
from app.db.models import Category, Department, Grievance
from app.db.session import SessionLocal, init_db
from app.main import app

PATHS = ("/api/public/map", "/api/public/open-data.json", "/api/public/open-data.csv")
SECRET = "PRIVATE-TEXT-9f3a"
NOW = datetime(2001, 3, 15, 12)          # stored times are naive UTC
FEB, JAN = datetime(2001, 2, 10), datetime(2001, 1, 10)


@pytest.fixture
def world(monkeypatch):
    """add(n, ...) files n screened complaints in this test's own category and cell; all are removed afterwards."""
    init_db()
    monkeypatch.setattr(settings, "PUBLIC_MAP_ENABLED", True)
    monkeypatch.setattr(settings, "PUBLIC_INCLUDE_CURRENT_MONTH", False)
    monkeypatch.setattr(public_data, "_now", lambda: NOW)
    limiter._hits.clear()
    db, tag = SessionLocal(), uuid.uuid4().hex[:8]

    class World:
        refs, categories = [], []
        client = TestClient(app)
        dept = db.query(Department).first().department_id

        def category(self, name="Public test", **flags):
            cid = f"Z{uuid.uuid4().hex[:8]}"
            db.add(Category(category_id=cid, category=name, subcategory="s", default_assignee="a",
                            responsible_department_id=self.dept, **flags))
            db.commit()
            self.categories.append(cid)
            return cid

        def add(self, n, category_id, lat=-41.005, lon=12.005, **over):
            for _ in range(n):
                ref = f"PUB-{tag}-{len(self.refs)}"
                values = dict(reference_no=ref, citizen_id=f"citizen-{SECRET}", raw_text=SECRET, summary=SECRET,
                              normalized_text=SECRET, category_id=category_id, taluka="Nanded", locality=SECRET,
                              landmark=SECRET, assigned_to=SECRET, latitude=lat, longitude=lon,
                              status="TRIAGED", policy_verdict="HUMAN_REVIEW", identity_mask=False, created_at=FEB)
                values.update(over)
                db.add(Grievance(**values))
                self.refs.append(ref)
            db.commit()

        def get(self, months=3):
            r = self.client.get("/api/public/map", params={"months": months})
            assert r.status_code == 200, r.text
            return r.json()

        def rows(self, cid, months=3):
            return [r for r in self.get(months)["rows"] if r["category_id"] == cid]

        def cell(self, lat=-41.005, lon=12.005, months=3):
            return [c for c in self.get(months)["cells"] if (c["lat"], c["lon"]) == (lat, lon)]

    w = World()
    try:
        yield w
    finally:
        db.query(Grievance).filter(Grievance.reference_no.in_(w.refs)).delete(synchronize_session=False)
        db.query(Category).filter(Category.category_id.in_(w.categories)).delete(synchronize_session=False)
        db.commit()
        db.close()


def test_off_by_default_and_404(monkeypatch):
    assert Settings.model_fields["PUBLIC_MAP_ENABLED"].default is False
    assert Settings.model_fields["PUBLIC_MIN_CELL"].default == 5
    assert Settings.model_fields["PUBLIC_INCLUDE_CURRENT_MONTH"].default is False
    monkeypatch.setattr(settings, "PUBLIC_MAP_ENABLED", False)
    client = TestClient(app)
    for path in PATHS:
        for months in (3, 7, "x"):
            assert client.get(path, params={"months": months}).status_code == 404, (path, months)


def test_groups_under_five_are_dropped(world):
    cid = world.category()
    world.add(4, cid)
    assert world.rows(cid) == [] and world.cell() == []
    world.add(1, cid, status="RESOLVED")
    assert world.rows(cid) == [{"category_id": cid, "category": "Public test", "taluka": "Nanded",
                                "count": 5, "open": 4}]
    assert world.cell() == [{"lat": -41.005, "lon": 12.005, "count": 5, "open": 4}]


@pytest.mark.parametrize("over", [{"identity_mask": True}, {"status": "SENSITIVE_HOLD"},
                                  {"policy_verdict": "SENSITIVE_HOLD"}, {"policy_verdict": None}],
                         ids=["masked", "status-hold", "verdict-hold", "not-screened"])
def test_sensitive_or_unscreened_cases_never_count(world, over):
    cid = world.category()
    world.add(6, cid, **over)
    assert world.rows(cid) == [] and world.cell() == []
    world.add(5, cid)
    assert world.rows(cid)[0]["count"] == 5 and world.cell()[0]["count"] == 5


@pytest.mark.parametrize("flags", [{"sensitive": True}, {"identity_hiding": True}])
def test_sensitive_category_never_appears(world, flags):
    cid = world.category(**flags)
    world.add(6, cid)
    assert world.rows(cid) == [] and world.cell() == []


def test_no_personal_fields_in_any_output(world):
    cid = world.category()
    world.add(5, cid, taluka=f"near {SECRET} house")          # free text is not published as a taluka
    body = world.get()
    assert set(body) == {"months", "min_cell", "cells", "rows"}
    assert all(set(c) == {"lat", "lon", "count", "open"} for c in body["cells"])
    assert all(set(r) == {"category_id", "category", "taluka", "count", "open"} for r in body["rows"])
    assert world.rows(cid)[0]["taluka"] == "Unknown"
    for path in PATHS:
        text = world.client.get(path).text
        assert SECRET not in text and not any(ref in text for ref in world.refs), path


def test_exact_points_become_a_cell_centre(world):
    cid = world.category()
    world.add(5, cid, lat=-41.0012345, lon=12.0098765)
    assert world.cell()[0]["count"] == 5
    assert "0012345" not in world.client.get(PATHS[0]).text


def test_periods(world):
    cid = world.category()
    for when in (FEB, datetime(2000, 12, 10), datetime(2000, 3, 10)):
        world.add(5, cid, created_at=when)
    world.add(5, cid, created_at=datetime(2000, 2, 10))       # 13 months back: in no period
    assert [world.rows(cid, m)[0]["count"] for m in (1, 3, 12)] == [5, 10, 15]
    assert [world.cell(months=m)[0]["count"] for m in (1, 3, 12)] == [5, 10, 15]
    assert world.client.get(PATHS[0]).json()["months"] == 3


def test_month_boundaries_are_india_time(world):
    # February 2001 in India runs from 31 Jan 18:30 UTC up to, not including, 28 Feb 18:30 UTC
    cid = world.category()
    world.add(5, cid, created_at=datetime(2001, 1, 31, 18, 30))
    world.add(5, cid, created_at=datetime(2001, 2, 28, 18, 29, 59))
    world.add(6, cid, created_at=datetime(2001, 1, 31, 18, 29, 59))    # still January
    world.add(7, cid, created_at=datetime(2001, 2, 28, 18, 30))        # already March
    assert world.rows(cid, 1)[0]["count"] == 10
    assert world.rows(cid, 3)[0]["count"] == 16


def test_new_month_starts_at_india_midnight(world, monkeypatch):
    cid = world.category()
    world.add(5, cid)
    monkeypatch.setattr(public_data, "_now", lambda: datetime(2001, 2, 28, 18, 29, 59))
    assert world.rows(cid, 1) == []                                    # February is still running
    monkeypatch.setattr(public_data, "_now", lambda: datetime(2001, 2, 28, 18, 30))
    assert world.rows(cid, 1)[0]["count"] == 5


def test_minimum_applies_to_each_month(world):
    cid = world.category()
    world.add(4, cid, created_at=JAN)
    world.add(4, cid, created_at=FEB)
    for months in (1, 3, 12):
        assert world.rows(cid, months) == [] and world.cell(months=months) == []
    world.add(1, cid, created_at=JAN, status="RESOLVED")
    assert world.rows(cid, 1) == []
    assert (world.rows(cid)[0]["count"], world.rows(cid)[0]["open"]) == (5, 4)    # January only
    assert (world.cell()[0]["count"], world.cell()[0]["open"]) == (5, 4)


def test_current_month_only_with_flag(world, monkeypatch):
    cid = world.category()
    world.add(5, cid)
    world.add(6, cid, created_at=datetime(2001, 3, 5))
    assert world.rows(cid, 1)[0]["count"] == 5
    monkeypatch.setattr(settings, "PUBLIC_INCLUDE_CURRENT_MONTH", True)
    assert world.rows(cid, 1)[0]["count"] == 11 and world.cell(months=1)[0]["count"] == 11


@pytest.mark.parametrize("months", ["2", "0", "6", "13", "-3", "abc", ""])
def test_bad_months_is_rejected(world, months):
    for path in PATHS:
        assert world.client.get(path, params={"months": months}).status_code == 422, path


def test_downloads_and_csv_safety(world):
    cid = world.category(name="=पाणी पुरवठा")
    world.add(5, cid)
    assert world.client.get(PATHS[1]).json() == world.get()
    assert "attachment" in world.client.get(PATHS[1]).headers["content-disposition"]
    r = world.client.get(PATHS[2])
    assert r.content.startswith(b"\xef\xbb\xbf") and "attachment" in r.headers["content-disposition"]
    rows = list(csv.reader(io.StringIO(r.content.decode("utf-8-sig"))))
    assert rows[0] == ["category_id", "category", "taluka", "count", "open"]
    assert [cid, "'=पाणी पुरवठा", "Nanded", "5", "5"] in rows


def test_rate_limited(world, monkeypatch):
    monkeypatch.setattr(settings, "RATE_LIMIT_PUBLIC_PER_MIN", 2)
    assert [world.client.get(PATHS[0]).status_code for _ in range(3)] == [200, 200, 429]
