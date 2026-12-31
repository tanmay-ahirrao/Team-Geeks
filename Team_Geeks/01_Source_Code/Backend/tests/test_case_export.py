"""Totals, pages and CSV of the case view must describe the same cases, however many there are."""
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

N = 5203                                     # above the old 5,000-row limit
NASTY = ["=1+1", "+91 12345", "-2", "@SUM(A1)", "\t=x", "＝1+1"]
MARATHI, HINDI = "रस्त्यावर मोठा खड्डा आहे", "पानी की पाइप टूट गई है"


@pytest.fixture(scope="module")
def world():
    with TestClient(app) as c:
        def login(user, pw):
            r = c.post("/api/auth/login", json={"username": user, "password": pw, "portal": portal_of(user)})
            return {"Authorization": "Bearer " + r.json()["access_token"]}
        admin, officer = login("admin", "Admin@12345"), login("officer", "Officer@12345")     # D001
        db = SessionLocal()
        tag = "ex" + uuid.uuid4().hex[:8]
        cats = [x.category_id for x in db.query(m.Category).order_by(m.Category.category_id)
                if not (x.sensitive or x.identity_hiding)][:3]
        now = datetime.now(timezone.utc).replace(tzinfo=None)
        rows = []
        for i in range(N):
            level = f"L{1 + i % 6}"
            text = NASTY[i] if i < len(NASTY) else (MARATHI if i % 2 else HINDI)
            rows.append(m.Grievance(
                reference_no=f"GRV-{tag}-{i}".upper(), citizen_id="citizen_0", raw_text=text,
                department_id="D002" if i % 10 == 9 else "D001", category_id=cats[i % 3], priority=level,
                urgency_level=level, status="IN_PROGRESS" if i % 4 == 0 else "TRIAGED", taluka="Nanded",
                locality=f"={tag}", identity_mask=(i == 100), due_date=now + timedelta(days=i % 9), created_at=now))
        db.add_all(rows)
        db.commit()
        yield dict(c=c, admin=admin, officer=officer, tag=tag, db=db)
        db.query(m.Grievance).filter(m.Grievance.reference_no.like(f"GRV-{tag}-%".upper())).delete(
            synchronize_session=False)
        db.commit()
        db.close()


def _get(w, who, path, **params):
    params.setdefault("area", w["tag"])
    r = w["c"].get(f"/api/case-view/{path}", headers=w[who], params=params)
    assert r.status_code == 200, r.text[:300]
    return r


def _csv(w, who, **params):
    r = _get(w, who, "export.csv", **params)
    assert r.content.startswith(b"\xef\xbb\xbf")
    rows = list(csv.reader(io.StringIO(r.content.decode("utf-8-sig"), newline="")))
    return [dict(zip(rows[0], x)) for x in rows[1:]]


@pytest.mark.parametrize("who,expected", [("admin", N), ("officer", N - N // 10 - 1)])
def test_total_pages_and_csv_match(world, who, expected):
    listed, offset = [], 0
    while True:
        body = _get(world, who, "cases", limit=200, offset=offset).json()
        listed += [i["reference_no"] for i in body["items"]]
        offset += 200
        if offset >= body["total"]:
            break
    exported = [r["reference_no"] for r in _csv(world, who)]
    assert body["total"] == expected == len(listed) == len(set(listed)) > 4000
    assert exported == listed                                    # same cases, same order
    for part in ("urgency", "status", "department"):
        assert sum(x["count"] for x in body["summary"][part]) == expected


def test_totals_cover_the_whole_result_not_the_page(world):
    a = _get(world, "admin", "cases", limit=1).json()
    b = _get(world, "admin", "cases", limit=200, offset=400).json()
    assert a["summary"] == b["summary"] and a["total"] == N
    assert {x["label"]: x["count"] for x in a["summary"]["status"]}["IN_PROGRESS"] == len(range(0, N, 4))


def test_csv_follows_the_filters(world):
    cat = _get(world, "admin", "cases", limit=1).json()["items"][0]["category_id"]
    rows = _csv(world, "admin", category_id=cat, department_id="D002")
    total = _get(world, "admin", "cases", category_id=cat, department_id="D002").json()["total"]
    assert len(rows) == total > 0
    assert {(r["category_id"], r["department_id"]) for r in rows} == {(cat, "D002")}
    assert rows[0]["department_name"]


def test_officer_cannot_export_another_department(world):
    r = world["c"].get("/api/case-view/export.csv", headers=world["officer"], params={"department_id": "D002"})
    assert r.status_code == 403
    assert {r["department_id"] for r in _csv(world, "officer")} == {"D001"}


def test_text_is_readable_guarded_and_confidential_text_is_left_out(world):
    rows = {int(r["reference_no"].rsplit("-", 1)[1]): r for r in _csv(world, "admin")}
    for i, text in enumerate(NASTY):
        assert rows[i]["complaint_text"] == "'" + text
    assert rows[7]["complaint_text"] == MARATHI and rows[8]["complaint_text"] == HINDI
    assert rows[7]["locality"].startswith("'=")
    hidden = rows[100]
    assert hidden["sensitive"] == "True" and hidden["complaint_text"].startswith("[confidential") and not hidden["locality"]


def test_every_export_is_audited_without_complaint_or_area_words(world):
    db = world["db"]
    before = db.query(m.AuditLog).filter(m.AuditLog.tool_action.like("export_%")).count()
    _csv(world, "officer")
    assert world["c"].get("/api/export/grievances.csv", headers=world["admin"]).status_code == 200
    db.expire_all()
    log = db.query(m.AuditLog).filter(m.AuditLog.tool_action.like("export_%")).order_by(m.AuditLog.id).all()
    assert len(log) == before + 2
    assert log[-2].actor == "JUNIOR:officer" and log[-2].summary.startswith(f"{N - N // 10 - 1} cases")
    assert world["tag"] not in log[-2].summary


def test_old_export_has_no_row_limit(world):
    r = world["c"].get("/api/export/grievances.csv", headers=world["admin"])
    refs = {x[0] for x in csv.reader(io.StringIO(r.content.decode("utf-8-sig")))}
    assert sum(1 for ref in refs if world["tag"].upper() in ref) == N
