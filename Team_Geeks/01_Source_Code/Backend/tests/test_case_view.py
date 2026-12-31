"""Officer case view: access limits, filters, ordering, grouping and counts."""
from account_helpers import portal_of
import uuid
from datetime import datetime, timedelta, timezone

import pytest
from fastapi.testclient import TestClient

from app.db import models as m
from app.db.session import SessionLocal
from app.main import app

NOW = datetime.now(timezone.utc).replace(tzinfo=None)


@pytest.fixture(scope="module")
def world():
    with TestClient(app) as c:
        def login(user, pw):
            r = c.post("/api/auth/login", json={"username": user, "password": pw, "portal": portal_of(user)})
            return {"Authorization": "Bearer " + r.json()["access_token"]}
        admin = login("admin", "Admin@12345")
        x, y = login("officer", "Officer@12345"), login("GOV-WSD-002", "Officer@12345")   # D001, D002
        db = SessionLocal()
        tag = "cv" + uuid.uuid4().hex[:8]
        plain = [r.category_id for r in db.query(m.Category).order_by(m.Category.category_id)
                 if not (r.sensitive or r.identity_hiding)]
        c1, c2 = plain[0], plain[1]
        made = []

        def add(key, dept="D001", cat=c1, level="L3", due=5, **kw):
            g = m.Grievance(reference_no=f"GRV-{tag}-{key}".upper(), citizen_id="citizen_0", raw_text="t",
                            department_id=dept, category_id=cat, priority=level, urgency_level=level,
                            status=kw.pop("status", "TRIAGED"), taluka=kw.pop("taluka", "Nanded"),
                            locality=f"{tag} road", due_date=NOW + timedelta(days=due),
                            created_at=kw.pop("created", NOW), **kw)
            db.add(g)
            db.flush()
            for d in ((dept,) if kw.get("identity_mask") else (dept, kw.get("secondary_department_id"))):
                if d and not db.query(m.GrievanceTask).filter_by(reference_no=g.reference_no, department_id=d).first():
                    db.add(m.GrievanceTask(reference_no=g.reference_no, category_id=cat, department_id=d,
                                           status=g.status, due_date=g.due_date))
            made.append(g.reference_no)
            return g

        cases = {
            "low": add("low", level="L2", due=1),
            "root": add("root", level="L3", due=9),
            "repeat": add("repeat", level="L5", due=8),
            "alone": add("alone", level="L4", due=-2),
            "other_cat": add("cat2", cat=c2, level="L6", due=3, taluka="Degloor"),
            "old": add("old", level="L1", created=datetime(2025, 3, 9, 20, 0)),      # 10 March in India
            "closed": add("closed", level="L6", status="RESOLVED"),
            "theirs": add("theirs", dept="D002", level="L6"),
            "shared": add("shared", dept="D002", secondary_department_id="D001", level="L2", due=20),
            "secret": add("secret", dept="D002", secondary_department_id="D001", identity_mask=True),
            "nobody": add("nobody", dept=None),
        }
        incident = m.Incident(root_grievance_id=cases["root"].reference_no, category_id=c1, taluka="Nanded",
                              locality=tag, status="SUGGESTED")
        db.add(incident)
        db.flush()
        for key in ("root", "repeat", "theirs"):          # one member belongs to another department
            db.add(m.IncidentMember(incident_id=incident.id, grievance_id=cases[key].reference_no, similarity=1.0))
        db.commit()
        ids = {k: g.id for k, g in cases.items()}
        refs = {k: g.reference_no for k, g in cases.items()}
        keys = {v: k for k, v in refs.items()}

        def get(who, path="cases", **params):
            params.setdefault("area", tag)
            return c.get(f"/api/case-view/{path}", headers=who, params=params)

        def names(who, **params):
            r = get(who, **params)
            assert r.status_code == 200, r.text
            return [keys[i["reference_no"]] for i in r.json()["items"]]

        yield dict(c=c, admin=admin, x=x, y=y, tag=tag, c1=c1, c2=c2, get=get, names=names, ids=ids,
                   refs=refs, incident=incident.id)
        db.query(m.IncidentMember).filter(m.IncidentMember.incident_id == incident.id).delete()
        db.query(m.Incident).filter(m.Incident.id == incident.id).delete()
        db.query(m.GrievanceTask).filter(m.GrievanceTask.reference_no.in_(made)).delete(synchronize_session=False)
        db.query(m.Grievance).filter(m.Grievance.reference_no.in_(made)).delete(synchronize_session=False)
        db.commit()
        db.close()


MINE = {"low", "root", "repeat", "alone", "other_cat", "old", "shared"}


def test_officer_gets_only_own_department_whatever_the_request_says(world):
    w = world
    assert set(w["names"](w["x"])) == MINE
    assert set(w["names"](w["x"], department_id="D001")) == MINE
    for path in ("cases", "departments"):
        for other in ("D002", "D999", "none"):
            assert w["get"](w["x"], path, department_id=other).status_code == 403
    for key in ("theirs", "secret", "nobody"):
        assert w["names"](w["x"], serial=w["ids"][key]) == []
    assert [d["department_id"] for d in w["get"](w["x"], "departments").json()["departments"]] == ["D001"]


def test_needs_a_staff_account(world):
    for path in ("cases", "departments"):
        assert world["c"].get(f"/api/case-view/{path}").status_code == 401


def test_admin_sees_every_department(world):
    w = world
    assert set(w["names"](w["admin"])) == MINE | {"theirs", "secret", "nobody"}
    assert set(w["names"](w["admin"], department_id="D002")) == {"theirs", "shared", "secret"}
    assert w["names"](w["admin"], department_id="none") == ["nobody"]
    listed = {d["department_id"] for d in w["get"](w["admin"], "departments").json()["departments"]}
    assert {"D001", "D002", "D020", "none"} <= listed


def test_sensitive_case_is_not_shown_to_a_secondary_department(world):
    w = world
    assert "secret" not in w["names"](w["x"]) and "secret" not in w["names"](w["y"]) and "secret" in w["names"](w["admin"])
    assert "secret" not in w["names"](w["admin"], department_id="D001")


def test_ordering_and_grouping(world):
    w = world
    # category with the L6 case first; then the incident (top L5), then L4, L2 (due sooner), L2, L1
    assert w["names"](w["x"]) == ["other_cat", "repeat", "root", "alone", "low", "shared", "old"]
    items = {i["reference_no"]: i for i in w["get"](w["x"]).json()["items"]}
    for key in ("root", "repeat"):
        assert items[w["refs"][key]]["incident_id"] == w["incident"]
        assert items[w["refs"][key]]["incident_size"] == 2          # the other department's member is not counted
    assert items[w["refs"]["alone"]]["incident_id"] is None


def test_pages_join_up_without_gaps_or_repeats(world):
    w = world
    joined = [n for off in range(0, 8, 2) for n in w["names"](w["x"], limit=2, offset=off)]
    assert joined == w["names"](w["x"])
    assert w["get"](w["x"], limit=2).json()["total"] == 7
    assert w["get"](w["x"], limit=500).status_code == 422


def test_filters(world):
    w = world
    assert w["names"](w["x"], category_id=w["c2"]) == ["other_cat"]
    assert w["names"](w["x"], area="degl", date_from=NOW.date().isoformat())[:1] == ["other_cat"]
    assert w["names"](w["x"], area="100%_nothing") == []
    assert w["names"](w["x"], date_from="2025-03-10", date_to="2025-03-10") == ["old"]
    assert w["names"](w["x"], date_to="2025-03-09") == []
    assert w["names"](w["x"], serial=w["ids"]["alone"]) == ["alone"]
    assert w["names"](w["x"], serial=w["ids"]["root"]) == ["repeat", "root"]   # reports sharing the root's token
    assert "closed" in w["names"](w["x"], include_closed=True)


def test_filters_use_columns_not_the_old_token(world):
    w = world
    db = SessionLocal()
    g = db.query(m.Grievance).filter(m.Grievance.reference_no == w["refs"]["shared"]).one()
    g.incident_token = f"WSD-XXXXXX-{w['c2']}-L6-20200101-1"
    db.commit()
    db.close()
    assert "shared" in w["names"](w["x"], category_id=w["c1"])
    assert "shared" not in w["names"](w["x"], category_id=w["c2"])


def test_sidebar_counts_match_the_list(world):
    w = world
    for who in ("x", "admin"):
        for d in w["get"](w[who], "departments").json()["departments"]:
            items = w["get"](w[who], department_id=d["department_id"], limit=200).json()["items"]
            assert d["open"] == len(items)
            assert d["overdue"] == sum(i["overdue"] for i in items)
            assert d["urgent"] == sum(i["level"] in ("L5", "L6") for i in items)


def test_sql_sensitivity_rule_matches_the_python_rule(world):
    from app.agents.runtime.caseview import is_sensitive
    from app.services import case_query
    db = SessionLocal()
    admin = db.query(m.User).filter(m.User.username == "admin").one()
    cats = {c.category_id: c for c in db.query(m.Category)}
    rows = case_query.case_query(db, admin, case_query.Filters(include_closed=True), ordered=False).all()
    assert rows and all(bool(r.sensitive) == is_sensitive(r[0], cats.get(r[0].category_id)) for r in rows)
    db.close()
