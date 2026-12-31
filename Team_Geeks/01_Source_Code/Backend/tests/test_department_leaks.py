"""History, agent runs, case-detail references and officers with no department."""
import io
import json
import uuid
from datetime import datetime, timezone

import pytest
from fastapi.routing import APIRoute

from app.agents.runtime.models import AgRun
from app.core.config import settings
from app.db.models import Attachment, AuditLog, Grievance, HistoryGrievance, StatusHistory
from app.main import app
from tests.test_department_permissions import A, B, C, _case, client, db, who  # noqa: F401

FOREIGN_WORDS = "another department's case"


@pytest.fixture(autouse=True)
def _agents_on(monkeypatch):
    """Agent routes are off by default and would answer 404 to everyone, proving nothing."""
    monkeypatch.setattr(settings, "AGENTS_ENABLED", True)
    monkeypatch.setattr(settings, "AGENT_ASSESSOR_ENABLED", True)
    monkeypatch.setattr(settings, "AGENT_DUPLICATE_ENABLED", True)
    monkeypatch.setattr(settings, "QUEUE_RANKING_ENABLED", True)
    monkeypatch.setattr(settings, "SILENT_CITIZEN_ENABLED", True)
    monkeypatch.setattr(settings, "MULTI_CATEGORY_ENABLED", True)
    monkeypatch.setattr(settings, "TASK_ROUTING_ENABLED", True)
    monkeypatch.setattr(settings, "RECURRING_HOTSPOTS_ENABLED", True)


def _walk(routes, prefix=""):
    for r in routes:
        if isinstance(r, APIRoute):
            yield prefix + r.path, r
        elif hasattr(r, "original_router"):
            yield from _walk(r.original_router.routes, prefix + (getattr(r.include_context, "prefix", "") or ""))


def _roles(dependant):
    for d in dependant.dependencies:
        yield from getattr(d.call, "allowed_roles", ())
        yield from _roles(d)


STAFF_ROUTES = sorted({(m, path) for path, r in _walk(app.routes) if "JUNIOR" in set(_roles(r.dependant))
                       for m in r.methods})


def _url(path, ref="GRV-X", number=1):
    for key, val in (("{ref_no}", ref), ("{ref}", ref), ("{member_id}", number), ("{approval_id}", number),
                     ("{photo_id}", number)):
        path = path.replace(key, str(val))
    return path


def _call(client, method, path, headers):
    kw = {}
    if path.endswith("resolution-photo"):
        kw["files"] = {"file": ("a.png", io.BytesIO(b"\x89PNG\r\n\x1a\n0000"), "image/png")}
    elif path.endswith("urgency/lower"):
        kw["json"] = {"level": "L1", "note": "because"}
    elif path.endswith("/status"):
        kw["json"] = {"status": "IN_PROGRESS"}
    elif path.endswith("request-sla-extension"):
        kw["json"] = {"extra_days": 3, "reason": "crew unavailable"}
    elif path.endswith("correct-category"):
        kw["json"] = {"category_id": "C002", "note": "wrong category"}
    elif path.endswith("flag-wrong-dept"):
        kw["json"] = {"department_id": C, "reason": "wrong department"}
    elif method in ("POST", "PATCH", "PUT"):
        kw["json"] = {}
    return client.request(method, path, headers=headers, **kw)


def _photo(db, ref):
    a = Attachment(grievance_id=ref, kind="CITIZEN", content_type="image/png", data=b"\x89PNG\r\n\x1a\n", phash="0")
    db.add(a)
    db.commit()
    return a.id


# ------------------------------------------------------------------ officers with no department
def test_route_list_was_found():
    assert len(STAFF_ROUTES) >= 22, STAFF_ROUTES


@pytest.mark.parametrize("method,path", STAFF_ROUTES)
def test_officer_without_department_is_denied_every_staff_route(client, who, db, method, path):
    ref = _case(db, A)
    r = _call(client, method, _url(path, ref), who["nodept"])
    assert r.status_code == 403, f"{method} {path}: {r.status_code} {r.text[:200]}"
    db.expire_all()
    g = db.query(Grievance).filter_by(reference_no=ref).one()
    assert (g.status, g.department_id) == ("TRIAGED", A)


@pytest.mark.parametrize("path", ["/api/grievances/{ref_no}", "/api/grievances/{ref_no}/photos", "/api/photos/{photo_id}"])
def test_shared_routes_deny_no_department_without_revealing_existence(client, who, db, path):
    ref = _case(db, A)
    pid = _photo(db, ref)
    real = client.get(_url(path, ref, pid), headers=who["nodept"])
    missing = client.get(_url(path, "GRV-NOPE", 999999), headers=who["nodept"])
    assert real.status_code == missing.status_code == 403
    assert client.get(_url(path, ref, pid), headers=who["admin"]).status_code == 200


def test_account_routes_still_work_without_department(client, who):
    assert client.get("/api/auth/me", headers=who["nodept"]).status_code == 200


# ------------------------------------------------------------------ foreign and secondary departments, by ID
CASE_ROUTES = [("GET", ""), ("GET", "/nearby"), ("GET", "/photos"), ("POST", "/translate"), ("PATCH", "/status"),
               ("POST", "/urgency/lower"), ("POST", "/flag-wrong-dept"), ("POST", "/request-sla-extension"),
               ("POST", "/resolution-photo"), ("POST", "/correct-category")]


@pytest.mark.parametrize("method,suffix", CASE_ROUTES)
def test_foreign_department_gets_404_on_case_routes(client, who, db, method, suffix):
    ref = _case(db, A)
    r = _call(client, method, f"/api/grievances/{ref}{suffix}", who["c"])
    assert r.status_code == 404, f"{r.status_code} {r.text[:200]}"
    db.expire_all()
    g = db.query(Grievance).filter_by(reference_no=ref).one()
    assert (g.status, g.department_id, g.category_id) == ("TRIAGED", A, "C001")


@pytest.mark.parametrize("method,suffix", CASE_ROUTES)
def test_secondary_department_is_let_through(client, who, db, method, suffix):
    ref = _case(db, A, secondary=B)
    r = _call(client, method, f"/api/grievances/{ref}{suffix}", who["b"])
    if suffix == "/flag-wrong-dept":
        assert r.status_code == 403, f"{r.status_code} {r.text[:200]}"
    else:
        assert r.status_code not in (401, 403, 404), f"{r.status_code} {r.text[:200]}"


def test_photo_by_id(client, who, db):
    pid = _photo(db, _case(db, A, secondary=B))
    assert client.get(f"/api/photos/{pid}", headers=who["b"]).status_code == 200
    assert client.get(f"/api/photos/{pid}", headers=who["c"]).status_code == 404


def test_queue_export_hotspots(client, who, db):
    mine, second, other = _case(db, A), _case(db, B, secondary=A), _case(db, B)
    for path in ("/api/grievances?limit=200&sort=newest", "/api/export/grievances.csv"):
        text = client.get(path, headers=who["a"]).text
        assert mine in text and second in text and other not in text


# ------------------------------------------------------------------ history
def _history(db, dept, sensitive=False):
    gid = f"GRV-H{uuid.uuid4().hex[:8].upper()}"
    db.add(HistoryGrievance(grievance_id=gid, complaint_text="zzhistory", category_id="C001", category="c",
                            subcategory="s", department_id=dept, broad_location_taluka=f"T-{gid}",
                            broad_location_locality="l", submission_date="2025-01-01", status="Resolved",
                            priority="LOW", sla_days=3, sensitive=sensitive, identity_hiding=sensitive))
    db.commit()
    return gid


def test_history_is_own_department_and_never_sensitive(client, who, db):
    rows = client.get("/api/grievances/history?limit=200", headers=who["a"]).json()
    assert rows and all(r["department_id"] == A and not r["sensitive"] and not r["identity_hiding"] for r in rows)
    mine, secret, other = _history(db, A), _history(db, A, sensitive=True), _history(db, B)

    def get(officer, gid):
        r = client.get(f"/api/grievances/history?taluka=T-{gid}", headers=who[officer])
        assert r.status_code == 200
        return [x["grievance_id"] for x in r.json()]

    assert get("a", mine) == [mine]
    assert get("a", other) == [] and get("a", secret) == []
    for gid in (mine, secret, other):
        assert get("admin", gid) == [gid]
    db.query(HistoryGrievance).filter(HistoryGrievance.complaint_text == "zzhistory").delete()
    db.commit()


# ------------------------------------------------------------------ agent runs
def _run(db, ref, actions=None):
    r = AgRun(agent="permtest", version="1", reference_no=ref, mode="live", outcome="done",
              started_at=datetime.now(timezone.utc), summary=f"looked at {ref}", actions_json=json.dumps(actions or []))
    db.add(r)
    db.commit()
    return r.id


def _runs(client, headers, query="?agent=permtest&limit=200"):
    r = client.get(f"/api/agents/runtime/runs{query}", headers=headers)
    assert r.status_code == 200, r.text
    return {x["id"]: x for x in r.json()["runs"]}


def test_runs_are_limited_to_own_department(client, who, db):
    ra, rb, shared = _case(db, A), _case(db, B), _case(db, B, secondary=A)
    a, b, s, system = _run(db, ra), _run(db, rb), _run(db, shared), _run(db, None)
    seen = _runs(client, who["a"])
    assert a in seen and s in seen and b not in seen and system not in seen
    assert rb not in json.dumps(seen)
    assert {a, b, s, system} <= set(_runs(client, who["admin"]))
    assert _runs(client, who["a"], f"?reference_no={rb}") == {}
    assert not {a, b, s, system} & set(_runs(client, who["c"]))


def test_runs_redact_foreign_references_inside_own_run(client, who, db):
    ra, rb = _case(db, A), _case(db, B)
    rid = _run(db, ra, [{"tool": "link", "args": {"other": rb, "own": ra}, "note": f"same as {rb}"}])
    mine = json.dumps(_runs(client, who["a"])[rid])
    assert rb not in mine and ra in mine and FOREIGN_WORDS in mine
    assert rb in json.dumps(_runs(client, who["admin"])[rid])


def test_run_limit_applies_after_department_filter(client, who, db):
    mine = _run(db, _case(db, C))
    for _ in range(3):
        _run(db, _case(db, A))
    assert mine in _runs(client, who["c"], "?agent=permtest&limit=1")


# ------------------------------------------------------------------ case detail
def _leak_case(db, ref, dept, status):
    g = db.query(Grievance).filter_by(reference_no=ref).one()
    g.status, g.taluka, g.locality = status, f"Tal-{dept}", f"Chowk-{dept}"
    g.raw_text = g.normalized_text = "water pipeline leaking badly near the chowk"
    db.commit()


def _detail(client, headers, ref):
    r = client.get(f"/api/grievances/{ref}", headers=headers)
    assert r.status_code == 200, r.text
    return r.json()


def test_recurrence_hint_only_names_own_department(client, who, db):
    spot = uuid.uuid4().hex[:6]
    current, foreign = _case(db, A), _case(db, B)
    _leak_case(db, current, spot, "TRIAGED")
    _leak_case(db, foreign, spot, "RESOLVED")
    out = _detail(client, who["a"], current)
    assert out["recurrence_hint"] is None and foreign not in json.dumps(out)
    assert _detail(client, who["admin"], current)["recurrence_hint"]["prior_reference_no"] == foreign
    own = _case(db, A)
    _leak_case(db, own, spot, "RESOLVED")
    hint = _detail(client, who["a"], current)["recurrence_hint"]
    assert hint["prior_reference_no"] == own and foreign not in json.dumps(hint)


def test_stored_notes_never_name_foreign_cases(client, who, db):
    ra, rb, old_b = _case(db, A), _case(db, B), _history(db, B)
    g = db.query(Grievance).filter_by(reference_no=ra).one()
    g.recurrence_note = f"Verified recurring issue: 2 prior report(s) ({rb}, {old_b})."
    db.add(StatusHistory(grievance_id=ra, from_status="TRIAGED", to_status="TRIAGED", actor="x",
                         note=f"(matches {rb} in town)"))
    db.commit()
    text = json.dumps(_detail(client, who["a"], ra))
    assert rb not in text and old_b not in text and FOREIGN_WORDS in text
    admin = json.dumps(_detail(client, who["admin"], ra))
    assert rb in admin and old_b in admin
    db.query(HistoryGrievance).filter_by(grievance_id=old_b).delete()
    db.commit()


@pytest.mark.parametrize("officer,dept", [("a", A), ("b", B)])
def test_precedents_come_only_from_own_department(client, who, db, officer, dept):
    ref = _case(db, A, secondary=B)
    g = db.query(Grievance).filter_by(reference_no=ref).one()
    g.raw_text = g.normalized_text = "road pothole water pipeline leakage street light garbage"
    db.commit()
    out = _detail(client, who[officer], ref)["precedents"]
    ids = [p["grievance_id"] for p in out["similar_precedents"]]
    rows = db.query(HistoryGrievance).filter(HistoryGrievance.grievance_id.in_(ids)).all()
    assert ids and all(r.department_id == dept and not r.sensitive for r in rows)
    other_ids = {r for (r,) in db.query(HistoryGrievance.grievance_id).filter(HistoryGrievance.department_id != dept)}
    assert not [i for i in other_ids if i in (out["suggested_resolution_note"] or "")]


def test_assessor_view_by_department(client, who, db):
    ref = _case(db, A, secondary=B)
    for officer, code in (("a", 200), ("b", 200), ("c", 404), ("nodept", 403), ("admin", 200)):
        assert client.get(f"/api/agents/assessor/{ref}", headers=who[officer]).status_code == code, officer
