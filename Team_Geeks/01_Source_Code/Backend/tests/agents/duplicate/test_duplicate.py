import pytest
from fastapi.testclient import TestClient

from app.agents.contracts import ModelUnavailable
from app.agents.duplicate import agent as D
from app.agents.duplicate import service
from app.core.config import settings
from app.db.models import Grievance
from app.db.session import SessionLocal
from app.main import app
from app.services import urgency
from app.services.clustering import clustering_engine
from app.services.similar import join_incident
from tests.agents.track_c import (POTHOLE, POTHOLE_MR, Model, case, cluster, decide, get, lower, member, run, same,
                                  taluka)


@pytest.fixture(autouse=True)
def _app():
    with TestClient(app):
        yield


def pair_of(a, b):
    db = SessionLocal()
    row = service.find_pair(db, a, b)
    db.close()
    return row


def count(incident_id):
    db = SessionLocal()
    n = service.distinct_extra_citizens(db, incident_id)
    db.close()
    return n


def suggested_before_area_rule(monkeypatch):
    """Clustering no longer groups two named areas. These tests cover groups that were suggested before that."""
    monkeypatch.setattr("app.services.clustering.areas_conflict", lambda a, b: False)


def test_same_words_different_place_is_marked_and_urgency_kept(monkeypatch):
    suggested_before_area_rule(monkeypatch)
    t = taluka()
    a, b = case(t, locality="CIDCO"), case(t, locality="Taroda Naka")
    inc = cluster(b)
    assert inc                                              # the engine does suggest this false duplicate
    before = get(b)["level"]
    model = Model()
    run(monkeypatch, [D.AGENT], model, b)
    assert model.calls == 0 and pair_of(a, b).verdict == "different"
    assert get(b)["level"] == before and "DUP_CHECK" in get(b)["review_reason"]
    assert member(b)[2] == "SUGGESTED"                      # only the officer removes it
    decide(b, confirm=False)
    assert "DUP_CHECK" not in get(b)["review_reason"]


def test_different_pair_is_remembered_only_while_flag_is_on(monkeypatch):
    suggested_before_area_rule(monkeypatch)
    t = taluka()
    a, b = case(t, locality="CIDCO"), case(t, locality="Taroda Naka")
    run(monkeypatch, [D.AGENT], Model(), b)                 # before any clustering
    assert pair_of(a, b).verdict == "different" and member(b) is None
    assert cluster(b) is None                               # never suggested again
    monkeypatch.setattr(settings, "AGENT_DUPLICATE_ENABLED", False)
    assert cluster(b) is not None                           # flag off: old behaviour


def test_other_language_is_suggested_and_raised_only_on_confirm(monkeypatch):
    t = taluka()
    a = case(t)
    b = case(t, text=POTHOLE_MR, locality="सिडको", language="Marathi")
    assert cluster(b) is None                               # below the clustering threshold
    model = Model(same)
    run(monkeypatch, [D.AGENT], model, b)
    assert model.calls == 1 and member(b)[2] == "SUGGESTED"
    assert get(a)["level"] == get(b)["level"] == "L2"
    assert count(member(b)[1]) == 0                         # not confirmed yet
    decide(b)
    assert get(a)["level"] == get(b)["level"] == "L3"
    decide(b)
    assert get(a)["level"] == get(b)["level"] == "L3"       # counted once
    assert count(member(b)[1]) == 1


def test_rejected_agent_suggestion_never_raises(monkeypatch):
    t = taluka()
    a, b = case(t), case(t, text=POTHOLE_MR, locality="सिडको")
    run(monkeypatch, [D.AGENT], Model(same), b)
    decide(b, confirm=False)
    decide(b)
    assert get(a)["level"] == get(b)["level"] == "L2"


def test_repeat_filing_by_one_citizen(monkeypatch):
    t = taluka()
    a, b = case(t, citizen="citizen_one"), case(t, citizen="citizen_one")
    inc = cluster(b)
    decide(a)
    decide(b)
    assert count(inc) == 0
    c = case(t, citizen="citizen_two")
    assert cluster(c) == inc and count(inc) == 0            # suggested members do not count
    decide(c)
    assert count(inc) == 1


def test_no_second_escalation_after_clustering(monkeypatch):
    t = taluka()
    a, b = case(t), case(t)
    cluster(b)
    assert get(a)["level"] == get(b)["level"] == "L2"       # a match only suggests: nothing is raised yet
    run(monkeypatch, [D.AGENT], Model(same), b)
    assert get(a)["level"] == get(b)["level"] == "L2"
    decide(b)
    assert get(a)["level"] == get(b)["level"] == "L3"       # raised once, when the officer confirms
    run(monkeypatch, [D.AGENT], Model(same), b)
    assert get(a)["level"] == get(b)["level"] == "L3"


def test_officer_override_is_respected_on_confirm(monkeypatch):
    t = taluka()
    a, b = case(t), case(t, text=POTHOLE_MR, locality="सिडको")
    run(monkeypatch, [D.AGENT], Model(same), b)
    lower(a)
    decide(b)
    assert get(a)["level"] == "L1" and get(b)["level"] == "L3"


def test_sensitive_cases_never_group_or_reach_the_model(monkeypatch):
    t = taluka()
    a, b = case(t, identity_mask=True), case(t, identity_mask=True)
    for on in (False, True):                                # the fix does not depend on flags
        monkeypatch.setattr(settings, "AGENTS_ENABLED", on)
        assert cluster(b) is None
    model = Model(same)
    run(monkeypatch, [D.AGENT], model, b)
    plain = case(t)
    run(monkeypatch, [D.AGENT], model, plain)
    assert model.calls == 0 and member(a) is None and member(b) is None
    db = SessionLocal()
    g = {r: db.query(Grievance).filter_by(reference_no=r).first() for r in (a, plain)}
    assert join_incident(db, g[plain], g[a], 0.9, "citizen_x") is None
    assert clustering_engine.suggest_pair(g[plain], g[a], db) is None
    db.close()


def test_model_failure_changes_nothing_but_flags(monkeypatch):
    t = taluka()
    a, b = case(t), case(t, text=POTHOLE_MR, locality="सिडको")
    run(monkeypatch, [D.AGENT], Model(ModelUnavailable("x")), b)
    assert member(b) is None and pair_of(a, b) is None and get(b)["level"] == "L2"
    assert {"DUP_CHECK", "AI_DOWN"} <= set(get(b)["review_reason"])


def test_unverified_quote_goes_to_officer(monkeypatch):
    t = taluka()
    a, b = case(t), case(t, text=POTHOLE_MR, locality="सिडको")
    run(monkeypatch, [D.AGENT],
        Model({"verdict": "same", "quote_a": "not in the text", "quote_b": "also not"}), b)
    assert pair_of(a, b).verdict == "unsure" and member(b) is None
    assert "DUP_CHECK" in get(b)["review_reason"]


def test_flag_off_runs_nothing(monkeypatch):
    t = taluka()
    case(t)
    b = case(t, text=POTHOLE_MR, locality="सिडको")
    model = Model(same)
    stats = run(monkeypatch, [D.AGENT], model, b, flags=[])
    assert stats["runs"] == 0 and model.calls == 0 and member(b) is None


@pytest.mark.parametrize("x,y,want", [("Sector 1", "Sector 12", "different"), ("CIDCO", "सिडको", "same"),
                                      ("Shivaji Nagar", "Shivaji Chowk", "different"), ("CIDCO", "", "unknown"),
                                      ("CIDCO", "हडको", "unknown")])
def test_place_rule(x, y, want):
    from app.agents.duplicate import place
    assert place.compare(Grievance(taluka="N", locality=x), Grievance(taluka="N", locality=y)) == want


def test_members_added_without_case_created_are_judged_on_incident_changed(monkeypatch):
    t = taluka()
    a, b = case(t), case(t)
    inc = cluster(b)
    model = Model(same)
    run(monkeypatch, [D.AGENT], model, None, kind="incident.changed", payload={"incident_id": inc})
    assert model.calls == 1 and pair_of(a, b).verdict == "same"


def test_officer_view(monkeypatch):
    suggested_before_area_rule(monkeypatch)
    t = taluka()
    a, b = case(t, locality="CIDCO"), case(t, locality="Taroda Naka")
    inc = cluster(b)
    run(monkeypatch, [D.AGENT], Model(), b)
    with TestClient(app) as c:
        r = c.post("/api/auth/login", json={"username": "admin", "password": "Admin@12345", "portal": "admin"})
        head = {"Authorization": f"Bearer {r.json()['access_token']}"}
        url = f"/api/agents/duplicate/incidents/{inc}"
        monkeypatch.setattr(settings, "AGENT_DUPLICATE_ENABLED", True)
        assert [m["label"] for m in c.get(url, headers=head).json()["members"]] == ["AI says different"]
        assert c.get(f"/api/agents/duplicate/cases/{b}", headers=head).json()["pairs"][0]["other"] == a
        monkeypatch.setattr(settings, "AGENT_DUPLICATE_ENABLED", False)
        assert c.get(url, headers=head).status_code == 404


def test_positions_decide_the_place_before_area_names():
    from app.agents.duplicate import place as P
    from app.db.models import Grievance
    lat, lon, m = 19.3, 77.5, 1 / 111_320

    def at(metres, name, acc=8, source="GPS"):
        return Grievance(reference_no=f"X{metres}{name}", taluka="Nanded", locality=name, latitude=lat + metres * m,
                         longitude=lon, location_accuracy_m=acc, location_source=source)

    assert P.compare(at(0, "Station Road"), at(400, "Station Road")) == "different"      # same name, far apart
    assert P.compare(at(0, "Station Road"), at(10, "Railway Station")) == "same"         # different name, same spot
    assert P.compare(at(0, "Station Road"), at(40, "Station Road")) == "same"            # uncertain: names decide
    assert P.compare(at(0, "Station Road"), Grievance(reference_no="Y", taluka="Nanded", locality="Station Road")) == "same"
