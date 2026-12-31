""""This keeps recurring": one level up, only for the same problem at the same place, resolved recently."""
import uuid
from datetime import datetime, timedelta, timezone

import pytest
from fastapi.testclient import TestClient

from app.core.config import settings
from app.db.models import Grievance, HistoryGrievance, StatusHistory
from app.db.session import SessionLocal
from app.main import app
from app.services.clustering import clustering_engine

TEXT = "Street light outside the temple is not working at night"
LAT, LON = 19.1600, 77.3100


@pytest.fixture(scope="module", autouse=True)
def _started():
    with TestClient(app):
        yield


@pytest.fixture
def db():
    s = SessionLocal()
    yield s
    s.close()


@pytest.fixture
def place():
    return f"Chowk {uuid.uuid4().hex[:8]}"


def _now():
    return datetime.now(timezone.utc)


def _case(db, place, status="TRIAGED", resolved_days_ago=None, filed_days_ago=0, **kw):
    ref = f"GRV-REC-{uuid.uuid4().hex[:8].upper()}"
    fields = dict(reference_no=ref, citizen_id="citizen_1", raw_text=TEXT, normalized_text=TEXT, category_id="C001",
                  department_id="D001", taluka="Nanded", locality=place, priority="L2", urgency_level="L2",
                  status=status, created_at=_now() - timedelta(days=filed_days_ago))
    fields.update(kw)
    g = Grievance(**fields)
    db.add(g)
    if resolved_days_ago is not None:
        db.add(StatusHistory(grievance_id=ref, from_status="IN_PROGRESS", to_status="RESOLVED", actor="o",
                             timestamp=_now() - timedelta(days=resolved_days_ago)))
    db.commit()
    return g


def _solved(db, place, days=5, **kw):
    kw.setdefault("status", "RESOLVED")
    return _case(db, place, resolved_days_ago=days, filed_days_ago=days + 3, **kw)


def _claim(db, g):
    out = clustering_engine.verify_recurrence_claim(g, db)
    db.refresh(g)
    return out


def _assert_recorded_only(db, g, level="L2"):
    out = _claim(db, g)
    assert (out["verified"], out["raised"], out["prior_reference_nos"]) == (False, False, [])
    assert g.priority == level and g.citizen_flagged_recurring and not g.recurrence_verified
    assert "urgency not raised" in g.recurrence_note


@pytest.mark.parametrize("status", ["RESOLVED", "CITIZEN_SATISFIED"])
def test_recently_resolved_same_problem_raises_one_level(db, place, status):
    old = _solved(db, place, status=status)
    g = _case(db, place)
    out = _claim(db, g)
    assert out["verified"] and out["raised"] and out["prior_reference_nos"] == [old.reference_no]
    assert g.priority == "L3" and old.reference_no in g.recurrence_note


def test_only_once_per_case(db, place):
    _solved(db, place)
    _solved(db, place, days=9)
    g = _case(db, place)
    assert _claim(db, g)["raised"]
    again = _claim(db, g)
    assert again["verified"] and not again["raised"] and g.priority == "L3"


@pytest.mark.parametrize("start,end,raised", [("L4", "L5", True), ("L5", "L5", False), ("L6", "L6", False)])
def test_never_above_l5_and_never_down(db, place, start, end, raised):
    _solved(db, place)
    g = _case(db, place, priority=start, urgency_level=start)
    assert _claim(db, g)["raised"] is raised and g.priority == end


def test_outside_the_window_does_not_count(db, place):
    _solved(db, place, days=settings.CLUSTER_RECURRENCE_DAYS + 2)
    _assert_recorded_only(db, _case(db, place))


def test_resolved_after_this_report_was_filed_does_not_count(db, place):
    _case(db, place, status="RESOLVED", resolved_days_ago=1, filed_days_ago=10)
    _assert_recorded_only(db, _case(db, place, filed_days_ago=4))


def test_no_resolution_record_does_not_count(db, place):
    _case(db, place, status="RESOLVED")
    _assert_recorded_only(db, _case(db, place))


@pytest.mark.parametrize("status", ["TRIAGED", "IN_PROGRESS", "DISPUTED"])
def test_own_and_others_open_reports_do_not_count(db, place, status):
    _case(db, place, status=status)                       # the citizen's own duplicate
    _case(db, place, status=status, citizen_id="citizen_2")
    _case(db, place, status=status, resolved_days_ago=2)  # resolved once, open again
    _assert_recorded_only(db, _case(db, place))


def test_citizens_own_resolved_report_does_count(db, place):
    _solved(db, place, citizen_id="citizen_1")
    assert _claim(db, _case(db, place))["raised"]


def test_history_corpus_does_not_count(db, place):
    hid = f"GRV-H{uuid.uuid4().hex[:8].upper()}"
    db.add(HistoryGrievance(grievance_id=hid, complaint_text=TEXT, category_id="C001", category="c", subcategory="s",
                            department_id="D001", broad_location_taluka="Nanded", broad_location_locality=place,
                            submission_date="2026-12-01", status="Resolved", priority="LOW", sla_days=3, sensitive=False, identity_hiding=False))
    db.commit()
    _assert_recorded_only(db, _case(db, place))
    db.query(HistoryGrievance).filter_by(grievance_id=hid).delete()
    db.commit()


@pytest.mark.parametrize("change", [{"category_id": "C002"}, {"taluka": "Kinwat"}, {"locality": "Station Road"}])
def test_different_problem_or_place_does_not_count(db, place, change):
    _solved(db, place, **change)
    _assert_recorded_only(db, _case(db, place))


@pytest.mark.parametrize("name", ["General Area", "Nanded", ""])
def test_vague_area_name_is_not_a_place(db, name):
    _solved(db, name)
    _assert_recorded_only(db, _case(db, name))


def test_same_area_but_different_wording_about_something_else(db, place):
    _solved(db, place, raw_text="Borewell motor burnt", normalized_text="Borewell motor burnt")
    _assert_recorded_only(db, _case(db, place))


@pytest.mark.parametrize("metres,raised", [(20, True), (200, False)])
def test_positions_decide_when_both_are_usable(db, place, metres, raised):
    _solved(db, place, latitude=LAT, longitude=LON, location_accuracy_m=8, location_source="GPS")
    g = _case(db, place, latitude=LAT + metres / 111_320, longitude=LON, location_accuracy_m=8,
              location_source="GPS")
    assert _claim(db, g)["raised"] is raised


@pytest.mark.parametrize("field", ["current", "previous"])
def test_sensitive_cases_are_not_matched(db, place, field):
    _solved(db, place, identity_mask=field == "previous")
    _assert_recorded_only(db, _case(db, place, identity_mask=field == "current"))


@pytest.mark.parametrize("first,second", [("Ward 3", "Ward 8"), ("Shivaji Chowk", "Gandhi Chowk"),
                                          ("Shivaji Nagar", "Nagar"), ("Ram Nagar", "Sham Nagar")])
def test_similar_area_names_are_different_places(db, first, second):
    tag = uuid.uuid4().hex[:6]
    _solved(db, f"{first} {tag}")
    _assert_recorded_only(db, _case(db, f"{second} {tag}"))


@pytest.mark.parametrize("first,second", [("Vazirabad", "Wazirabad"), ("Shivaji Chowk", "near Shivaji Chowk")])
def test_spelling_variants_are_the_same_place(db, first, second):
    tag = uuid.uuid4().hex[:6]
    _solved(db, f"{first} {tag}")
    assert _claim(db, _case(db, f"{second} {tag}"))["raised"]
