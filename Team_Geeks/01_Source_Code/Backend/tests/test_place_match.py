"""Track 2: nearby reports compared by distance, GPS accuracy, asset numbers and category."""
import uuid
from datetime import datetime, timezone

import pytest
from fastapi.testclient import TestClient

from app.core.config import settings
from app.db.models import (Category, Grievance, Incident, IncidentMember, LocationHistory, Notification,
                           StatusHistory, WorkOrder)
from app.db.session import SessionLocal
from app.main import app
from app.services import place_match, similar
from app.services.clustering import clustering_engine

LAT, LON = 19.15387, 77.30591
M = 1 / 111_320                      # one metre in degrees of latitude
_state = {"n": 0, "tag": "", "lat": LAT}
TEXT = "Large pothole on the road near the temple is dangerous for bikes"


@pytest.fixture(scope="module", autouse=True)
def _started():
    with TestClient(app):
        yield


@pytest.fixture(autouse=True)
def _own_corner_of_the_map():
    """Every test gets its own spot and area names, so cases left by other tests cannot be matched."""
    _state["n"] += 1
    _state["tag"] = uuid.uuid4().hex[:6]
    _state["lat"] = LAT + _state["n"] * 0.004


@pytest.fixture
def db():
    s = SessionLocal()
    yield s
    s.rollback()
    like = "GRV-PM-%"      # remove what the test made: a report with no position matches any identical text
    mine = [r for (r,) in s.query(Grievance.reference_no).filter(Grievance.reference_no.like(like))]
    ids = [i for (i,) in s.query(Incident.id).filter(Incident.root_grievance_id.in_(mine))] if mine else []
    if ids:
        s.query(IncidentMember).filter(IncidentMember.incident_id.in_(ids)).delete(synchronize_session=False)
    s.query(IncidentMember).filter(IncidentMember.grievance_id.like(like)).delete(synchronize_session=False)
    if ids:
        s.query(Incident).filter(Incident.id.in_(ids)).delete(synchronize_session=False)
    for model in (Notification, WorkOrder, LocationHistory, StatusHistory):
        s.query(model).filter(model.grievance_id.like(like)).delete(synchronize_session=False)
    s.query(Grievance).filter(Grievance.reference_no.like(like)).delete(synchronize_session=False)
    s.commit()
    s.close()


def _g(db, metres=0.0, acc=8, source="GPS", place="Gate Road", text=TEXT, asset=None, verified=False, citizen="c1",
       cat="C001", mask=False, commit=True, **kw):
    ref = f"GRV-PM-{uuid.uuid4().hex[:8].upper()}"
    g = Grievance(reference_no=ref, citizen_id=citizen, raw_text=text, normalized_text=text, category_id=cat,
                  department_id="D001", taluka="Nanded", locality=f"{place} {_state['tag']}", priority="L2", urgency_level="L2",
                  status="TRIAGED", created_at=datetime.now(timezone.utc), identity_mask=mask,
                  latitude=None if metres is None else _state["lat"] + metres * M, longitude=None if metres is None else LON,
                  location_accuracy_m=acc, location_source=source if metres is not None else None,
                  asset_number=asset, asset_verified=verified, **kw)
    db.add(g)
    if commit:
        db.commit()
    return g


# ------------------------------------------------------------------ the verdict, pair by pair
@pytest.mark.parametrize("metres,acc_a,acc_b,source_b,kind", [
    (10, 8, 8, "GPS", "LIKELY"),                 # very close, both good
    (25, 15, 15, "GPS", "LIKELY"),               # exactly at the limits
    (26, 8, 8, "GPS", "UNCERTAIN"),              # just outside "very close"
    (10, 8, 40, "GPS", "UNCERTAIN"),             # one reading is poor
    (40, 8, 8, "GPS", "UNCERTAIN"),              # nearby, within what GPS error allows
    (66, 8, 8, "GPS", "UNCERTAIN"),              # gap after error is exactly 50 m
    (67, 8, 8, "GPS", "SEPARATE"),               # more than error explains
    (250, 100, 100, "GPS", "UNCERTAIN"),         # two poor readings can still overlap
    (251, 100, 100, "GPS", "SEPARATE"),
    (60, 8, None, "MANUAL_PIN", "UNCERTAIN"),    # a pin by hand has no accuracy: nearby goes to an officer
    (100, 8, None, "MANUAL_PIN", "UNCERTAIN"),
    (101, 8, None, "MANUAL_PIN", "SEPARATE"),
    (50, 8, None, "OFFICER_PIN", "UNCERTAIN"),
    (500, 8, None, "OFFICER_PIN", "SEPARATE"),
])
def test_verdict_by_distance_and_accuracy(db, metres, acc_a, acc_b, source_b, kind):
    a = _g(db, 0, acc_a)
    b = _g(db, metres, acc_b, source_b)
    assert place_match.compare(a, b).kind == kind
    assert place_match.compare(b, a).kind == kind


def test_a_report_without_a_position_is_unknown(db):
    assert place_match.compare(_g(db, 0), _g(db, None)).kind == "UNKNOWN"


def test_protected_positions_are_never_compared(db):
    assert place_match.compare(_g(db, 0), _g(db, 0, mask=True)).kind == "UNKNOWN"
    assert place_match.compare(_g(db, 0), _g(db, 0, source="GPS_COARSE")).kind == "UNKNOWN"


def test_limits_are_settings(db, monkeypatch):
    a, b = _g(db, 0), _g(db, 40)
    assert place_match.compare(a, b).kind == "UNCERTAIN"
    monkeypatch.setattr(settings, "MATCH_AUTO_M", 45)
    assert place_match.compare(a, b).kind == "LIKELY"
    monkeypatch.setattr(settings, "MATCH_AUTO_M", 25)
    assert place_match.compare(a, _g(db, 70)).kind == "SEPARATE"          # 70 - 16 = 54 > 50
    monkeypatch.setattr(settings, "MATCH_SEPARATE_M", 60)
    assert place_match.compare(a, _g(db, 70)).kind == "UNCERTAIN"
    monkeypatch.setattr(settings, "MATCH_AUTO_ACCURACY_M", 5)
    assert place_match.compare(a, _g(db, 10)).kind == "UNCERTAIN"         # 8 m readings are no longer "good"
    pin_a, pin_b = _g(db, 0, None, "MANUAL_PIN"), _g(db, 40, None, "MANUAL_PIN")
    assert place_match.compare(pin_a, pin_b).kind == "UNCERTAIN"
    monkeypatch.setattr(settings, "MATCH_MANUAL_NEARBY_M", 30)
    assert place_match.compare(pin_a, pin_b).kind == "SEPARATE"


# ------------------------------------------------------------------ asset numbers
def test_unverified_different_assets_go_to_an_officer_not_apart(db):
    v = place_match.compare(_g(db, 0, asset="SL-12"), _g(db, 5, asset="SL-99"))
    assert v.kind == "UNCERTAIN" and "differ" in v.reason


def test_one_verified_and_one_not_still_goes_to_an_officer(db):
    assert place_match.compare(_g(db, 0, asset="SL-12", verified=True), _g(db, 5, asset="SL-99")).kind == "UNCERTAIN"


def test_two_verified_different_assets_stay_separate(db):
    v = place_match.compare(_g(db, 0, asset="SL-12", verified=True), _g(db, 5, asset="SL-99", verified=True))
    assert v.kind == "SEPARATE" and "registered" in v.reason


def test_same_verified_asset_is_likely_even_with_poor_gps(db):
    assert place_match.compare(_g(db, 0, 40, asset="SL-12", verified=True),
                               _g(db, 30, 40, asset="sl 12", verified=True)).kind == "LIKELY"


def test_same_unverified_number_proves_nothing(db):
    assert place_match.compare(_g(db, 0, 40, asset="SL-12"), _g(db, 30, 40, asset="SL-12")).kind == "UNCERTAIN"


def test_distance_still_separates_whatever_the_assets_say(db):
    assert place_match.compare(_g(db, 0, asset="SL-12"), _g(db, 500, asset="SL-12")).kind == "SEPARATE"


# ------------------------------------------------------------------ suggestions, officers and urgency
def _cluster(db, a, b, **kw):
    inc = clustering_engine.check_and_cluster(b, db, **kw)
    db.expire_all()
    return inc


def _grouped(db, a, b):
    """Is this pair in one incident? (Other cases in the shared test database are not the question.)"""
    ids = lambda ref: {m.incident_id for m in db.query(IncidentMember).filter_by(grievance_id=ref)}
    return bool(ids(a.reference_no) & ids(b.reference_no))


def _shared(db, a, b):
    """Members of the incident that holds both reports."""
    ids = lambda ref: {m.incident_id for m in db.query(IncidentMember).filter_by(grievance_id=ref)}
    both = ids(a.reference_no) & ids(b.reference_no)
    assert both, "the two reports were not grouped"
    return db.query(IncidentMember).filter_by(incident_id=sorted(both)[0]).order_by(IncidentMember.id).all()


def _members(db, inc):
    return db.query(IncidentMember).filter_by(incident_id=inc.id).order_by(IncidentMember.id).all()


def test_close_same_problem_is_suggested_and_urgency_does_not_move(db):
    a = _g(db, 0, place="Gate Road A")
    b = _g(db, 12, place="Gate Road A")
    _cluster(db, a, b)
    m = [x for x in _shared(db, a, b) if x.grievance_id == b.reference_no][0]
    assert (m.location_verdict, m.raise_on_confirm, m.status) == ("LIKELY", True, "SUGGESTED")
    for g in (a, b):
        assert db.query(Grievance).filter_by(reference_no=g.reference_no).one().priority == "L2"


def test_confirming_raises_each_report_one_level_once(db):
    a, b = _g(db, 0, place="Mill Road"), _g(db, 12, place="Mill Road", citizen="c2")
    _cluster(db, a, b)
    new = [x for x in _shared(db, a, b) if x.grievance_id == b.reference_no][0]
    assert clustering_engine.confirm_member(new.id, "officer1", db)
    db.expire_all()
    assert [db.query(Grievance).filter_by(reference_no=g.reference_no).one().priority for g in (a, b)] == ["L3", "L3"]
    clustering_engine.confirm_member(new.id, "officer1", db)             # confirming again changes nothing
    db.expire_all()
    assert db.query(Grievance).filter_by(reference_no=b.reference_no).one().priority == "L3"


def test_close_but_uncertain_is_marked_for_the_officer(db):
    a, b = _g(db, 0, 20, place="Canal Road"), _g(db, 30, 20, place="Canal Road")
    _cluster(db, a, b)
    m = [x for x in _shared(db, a, b) if x.grievance_id == b.reference_no][0]
    assert m.location_verdict == "UNCERTAIN" and "within GPS error" in m.match_reason


def test_same_area_name_but_far_apart_is_not_suggested(db):
    a, b = _g(db, 0, place="Station Road"), _g(db, 400, place="Station Road")
    _cluster(db, a, b)
    assert not _grouped(db, a, b)


def test_same_wording_with_different_verified_poles_is_not_suggested(db):
    text = "Street light is not working on this pole"
    a = _g(db, 0, place="Lane 4", text=text, asset="SL-12", verified=True)
    b = _g(db, 8, place="Lane 4", text=text, asset="SL-99", verified=True)
    _cluster(db, a, b)
    assert not _grouped(db, a, b)


def test_same_wording_with_unverified_different_pole_numbers_goes_to_an_officer(db):
    text = "Street light is not working on this pole"
    a = _g(db, 0, place="Lane 5", text=text, asset="SL-12")
    b = _g(db, 8, place="Lane 5", text=text, asset="SL-99")
    _cluster(db, a, b)
    m = [x for x in _shared(db, a, b) if x.grievance_id == b.reference_no][0]
    assert m.location_verdict == "UNCERTAIN" and "Asset numbers differ" in m.match_reason


def test_nearby_but_different_problem_stays_separate(db):
    a = _g(db, 0, place="Temple Road")
    b = _g(db, 5, place="Temple Road", text="Street light has been off for a week", cat="C009")
    _cluster(db, a, b)
    assert not _grouped(db, a, b)


def test_pin_without_position_falls_back_to_text_and_area(db):
    a, b = _g(db, 0, place="Bazar Lane"), _g(db, None, place="Bazar Lane")
    _cluster(db, a, b)
    m = [x for x in _shared(db, a, b) if x.grievance_id == b.reference_no][0]
    assert m.location_verdict == "UNKNOWN"


# ------------------------------------------------------------------ sensitive cases are never grouped
@pytest.mark.parametrize("which", ["new", "existing"])
def test_sensitive_cases_are_never_grouped(db, which):
    a = _g(db, 0, place="Quiet Lane", mask=which == "existing")
    b = _g(db, 3, place="Quiet Lane", mask=which == "new")
    _cluster(db, a, b)
    assert not _grouped(db, a, b)


def test_sensitive_category_is_never_grouped(db):
    sens = db.query(Category).filter((Category.sensitive == True) | (Category.identity_hiding == True)).first()  # noqa: E712
    a = _g(db, 0, place="Quiet Lane 2", cat=sens.category_id)
    b = _g(db, 3, place="Quiet Lane 2", cat=sens.category_id)
    _cluster(db, a, b)
    assert not _grouped(db, a, b)
    assert similar.find_similar(db, 1, "other", TEXT, "Nanded", f"Quiet Lane 2 {_state['tag']}", sens.category_id, _state["lat"], LON, 8, "GPS") == []


# ------------------------------------------------------------------ the citizen's "is this the same problem?"
def _similar(db, metres, accuracy=8, source="GPS", asset=None, place="Cross Road"):
    """What the citizen is offered, limited to this test's own area (the shared database holds other cases)."""
    items = similar.find_similar(db, 999999, "citizen_new", TEXT, "Nanded", f"{place} {_state['tag']}", "C001",
                                _state["lat"] + metres * M, LON, accuracy, source, asset)
    return [i for i in items if i["locality"].endswith(_state["tag"])]


def test_citizen_is_offered_a_close_report_and_not_a_far_one(db):
    _g(db, 0, place="Cross Road", citizen="someone_else")
    assert len(_similar(db, 10)) == 1
    assert _similar(db, 400) == []


def test_citizen_is_not_offered_a_different_verified_asset(db, monkeypatch):
    _g(db, 0, place="Cross Road 2", citizen="someone_else", asset="SL-12", verified=True)
    assert _similar(db, 5, asset="SL-12", place="Cross Road 2")
    from app.services import places
    monkeypatch.setattr(places, "asset_verified", lambda *a: True)
    # a typed number that differs from a verified one is for an officer, so it is still offered
    assert _similar(db, 5, asset="SL-99", place="Cross Road 2")


def test_citizen_join_waits_for_an_officer(db):
    target = _g(db, 0, place="Join Road", citizen="owner")
    mine = _g(db, 6, place="Join Road", citizen="joiner")
    inc = similar.join_incident(db, mine, target, 0.8, "joiner")
    db.commit()
    db.expire_all()
    m = [x for x in _members(db, inc) if x.grievance_id == mine.reference_no][0]
    assert (m.raise_on_confirm, m.location_verdict) == (True, "LIKELY")
    assert db.query(Grievance).filter_by(reference_no=mine.reference_no).one().priority == "L2"
    clustering_engine.confirm_member(m.id, "officer1", db)
    db.expire_all()
    assert db.query(Grievance).filter_by(reference_no=mine.reference_no).one().priority == "L3"
