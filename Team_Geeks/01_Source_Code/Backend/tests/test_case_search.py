"""Officer search: same limits as the list, confidential rule, no cap, counts and CSV follow the results."""
from account_helpers import portal_of
import csv
import io
import uuid
from datetime import datetime, timedelta, timezone

import pytest
from fastapi.testclient import TestClient

from app.db import models as m
from app.db.session import SessionLocal
from app.main import app
from app.services import case_search
from app.services.sarvam import sarvam_client
from app.services.translation import translation_service

WATER = {"en", "mr", "hi"}


@pytest.fixture(scope="module")
def world():
    with TestClient(app) as c:
        def login(user, pw):
            r = c.post("/api/auth/login", json={"username": user, "password": pw, "portal": portal_of(user)})
            return {"Authorization": "Bearer " + r.json()["access_token"]}
        admin, x = login("admin", "Admin@12345"), login("officer", "Officer@12345")          # x is D001
        db = SessionLocal()
        tag = "zq" + uuid.uuid4().hex[:6]
        cat = next(r.category_id for r in db.query(m.Category).order_by(m.Category.category_id.desc())
                   if not (r.sensitive or r.identity_hiding))
        made = []

        def add(key, text, dept="D001", **kw):
            g = m.Grievance(reference_no=f"GRV-{tag}-{key}".upper(), citizen_id="citizen_0", raw_text=text,
                            department_id=dept, category_id=cat, status=kw.pop("status", "TRIAGED"),
                            locality=tag, taluka="Nanded", due_date=datetime.now(timezone.utc).replace(tzinfo=None) + timedelta(days=3), **kw)
            db.add(g)
            db.flush()
            for d in (dept, kw.get("secondary_department_id")):
                if d and not db.query(m.GrievanceTask).filter_by(reference_no=g.reference_no, department_id=d).first():
                    db.add(m.GrievanceTask(reference_no=g.reference_no, category_id=cat, department_id=d,
                                           status=g.status, due_date=g.due_date))
            made.append(g.reference_no)
            return g

        cases = {
            "en": add("en", "Water is leaking from the pipe"),
            "mr": add("mr", "पाणी गळती होत आहे"),
            "hi": add("hi", "पानी का रिसाव हो रहा है"),
            "other": add("other", "Street light is not working"),
            "theirs": add("theirs", "water leak here", dept="D002"),
            "shared": add("shared", "water leak at the border", dept="D002", secondary_department_id="D001"),
            "secret": add("secret", "water leak and private matter", identity_mask=True, incident_token=f"TOK-{tag}-777"),
            "closed": add("closed", "water leak fixed", status="RESOLVED"),
        }
        db.commit()
        refs = {k: g.reference_no for k, g in cases.items()}
        keys = {v: k for k, v in refs.items()}

        def get(who, path="cases", **params):
            params.setdefault("area", tag)
            r = c.get(f"/api/case-view/{path}", headers=who, params=params)
            assert r.status_code == 200, r.text
            return r

        def found(who, q, **params):
            return {keys[i["reference_no"]] for i in get(who, q=q, **params).json()["items"]}

        yield dict(c=c, db=db, admin=admin, x=x, tag=tag, refs=refs, keys=keys, get=get, found=found, add=add,
                   made=made)
        db.query(m.GrievanceTask).filter(m.GrievanceTask.reference_no.in_(made)).delete(synchronize_session=False)
        db.query(m.Grievance).filter(m.Grievance.reference_no.in_(made)).delete(synchronize_session=False)
        db.commit()
        db.close()


@pytest.mark.parametrize("q", ["water leak", "पाणी गळती", "पानी का रिसाव", "pani leak", "watr leek"])
def test_three_languages_find_the_same_cases_within_the_officers_limits(world, q):
    assert world["found"](world["x"], q) == WATER | {"shared"}
    assert world["found"](world["admin"], q) == WATER | {"shared", "theirs"}


def test_exact_comes_first_and_every_result_has_a_reason(world):
    items = world["get"](world["x"], q="पाणी गळती").json()["items"]
    assert items[0]["reference_no"] == world["refs"]["mr"] and items[0]["match"] == "exact"
    assert [i["match"] for i in items] == sorted((i["match"] for i in items), key=["exact", "related"].index)
    assert all(i["match_reason"] for i in items)


def test_filters_still_apply(world):
    assert "closed" in world["found"](world["x"], "water leak", include_closed=True)
    r = world["c"].get("/api/case-view/cases", headers=world["x"], params={"q": "water", "department_id": "D002"})
    assert r.status_code == 403


def test_confidential_only_by_exact_reference_or_token(world):
    ref, token, admin = world["refs"]["secret"], f"TOK-{world['tag']}-777", world["admin"]
    for q in (ref, ref.lower(), token):
        assert "secret" in world["found"](admin, q)
    for q in ("private matter", ref[:-2], token[:-1], "777"):
        assert "secret" not in world["found"](admin, q)


def test_token_and_part_of_a_reference(world):
    assert world["found"](world["x"], world["refs"]["en"]) == {"en"}
    assert world["found"](world["x"], world["tag"] + "-hi") == {"hi"}


def test_totals_sidebar_and_csv_follow_the_search(world):
    body = world["get"](world["x"], q="water leak").json()
    assert body["total"] == 4 == body["exact"] + body["related"]
    assert sum(u["count"] for u in body["summary"]["urgency"]) == 4
    assert [d["open"] for d in body["departments"]] == [4]
    assert world["get"](world["x"], "departments", q="water leak").json()["departments"] == body["departments"]
    paged = [i["reference_no"] for off in (0, 3) for i in
             world["get"](world["x"], q="water leak", limit=3, offset=off).json()["items"]]
    assert paged == [i["reference_no"] for i in body["items"]]
    rows = list(csv.DictReader(io.StringIO(
        world["get"](world["x"], "export.csv", q="water leak").content.decode("utf-8-sig"))))
    assert [r["reference_no"] for r in rows] == paged and all(r["match_reason"] for r in rows)


def test_no_ai_and_no_confidential_text_read(world, monkeypatch):
    def boom(*a, **k):
        raise AssertionError("AI called")
    monkeypatch.setattr(sarvam_client, "chat_completion", boom)
    seen = []
    real = case_search.words
    monkeypatch.setattr(case_search, "words", lambda t: seen.append(t) or real(t))
    assert world["found"](world["x"], "water leak")
    assert not any("private matter" in t for t in seen)


def test_confidential_case_is_never_sent_to_translation(world, monkeypatch):
    monkeypatch.setattr(translation_service, "translate", lambda *a, **k: pytest.fail("sent to the provider"))
    for body in ({}, {"text": "we are on it"}):
        r = world["c"].post(f"/api/grievances/{world['refs']['secret']}/translate", headers=world["admin"], json=body)
        assert r.status_code == 403


def test_queue_search_has_no_2000_cap_and_its_csv_follows(world):
    needle = "zzneedle" + world["tag"]
    world["add"]("oldest", needle, created_at=datetime(2001, 1, 1), priority="L1")
    for i in range(2100):
        world["add"](f"bulk{i}", "filler", priority="L5")
    world["db"].commit()
    c, x = world["c"], world["x"]
    r = c.get("/api/grievances", headers=x, params={"q": needle}).json()
    assert r["total"] == 1 and r["items"][0]["match"] == "exact"
    text = c.get("/api/export/grievances.csv", headers=x, params={"q": needle}).content.decode("utf-8-sig")
    assert len(list(csv.DictReader(io.StringIO(text)))) == 1
    hidden = c.get("/api/grievances", headers=x, params={"q": "private matter"}).json()
    assert world["refs"]["secret"] not in {i["reference_no"] for i in hidden["items"]}
