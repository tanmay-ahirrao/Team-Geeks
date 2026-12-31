"""The department code in a token must always match the department the ticket is really with."""
import uuid
from datetime import datetime, timezone
import pytest
from fastapi.testclient import TestClient

from app.main import app
from app.db.session import SessionLocal
from app.db.models import Grievance, Incident, AuditLog
from app.services.token_service import (
    build_incident_token, dept_code, parse_token, retarget_token_department,
    find_token_department_mismatches, repair_token_departments,
)


def _citizen(c):
    r = c.post("/api/auth/register", json={"username": f"td_{uuid.uuid4().hex[:8]}", "password": "Passw0rd!x", "full_name": "T"})
    return {"Authorization": f"Bearer {r.json()['access_token']}"}


def _admin(c):
    r = c.post("/api/auth/login", json={"username": "admin", "password": "Admin@12345", "portal": "admin"})
    return {"Authorization": f"Bearer {r.json()['access_token']}"}


def _submit(c, h, text, loc, taluka):
    # every test uses its own taluka: duplicate matching only looks inside one taluka, so tests never join each other's groups
    r = c.post("/api/grievances/submit", headers=h, data={"description": text, "taluka": taluka, "locality": loc, "pincode": "431601"})
    assert r.status_code == 200, r.text
    from tests.sync_helper import process_submitted
    return process_submitted(r.json())


def _reroute(c, adm, ref, dept):
    r = c.patch(f"/api/grievances/{ref}/assign", headers=adm, json={"department_id": dept, "assignee": "Officer"})
    assert r.status_code == 200, r.text
    from tests.sync_helper import process_submitted
    return process_submitted(r.json())


def test_unrouted_or_unknown_department_is_gen_never_pwd():
    assert dept_code(None) == "GEN" and dept_code("") == "GEN" and dept_code("D099") == "GEN"
    assert dept_code("d001") == "PWD"
    assert build_incident_token(None, "431601", "C001", "LOW", None, 5).startswith("GEN-")
    assert build_incident_token("D099", "431601", "C001", "LOW", None, 5).startswith("GEN-")


def test_retarget_changes_only_the_department_segment():
    tok = "PWD-431601-C001-U3-20261209-482"
    assert retarget_token_department(tok, "D002") == "WSD-431601-C001-U3-20261209-482"
    assert retarget_token_department("not-a-token", "D002") is None
    assert retarget_token_department(None, "D002") is None


def test_reroute_keeps_urgency_date_and_serial():
    with TestClient(app) as c:
        h, adm = _citizen(c), _admin(c)
        loc = f"TdOwn_{uuid.uuid4().hex[:6]}"
        a = _submit(c, h, "Something unusual happened near my house please check", loc, "Umri")
        before = parse_token(a["incident_token"])
        with SessionLocal() as db:                      # priority drifts later (dispute, escalation ...)
            g = db.query(Grievance).filter_by(reference_no=a["reference_no"]).first()
            g.priority = "CRITICAL"
            db.commit()
        after = parse_token(_reroute(c, adm, a["reference_no"], "D002")["incident_token"])
        assert after["department_code"] == "WSD"
        for k in ("geohash", "category_id", "urgency_code", "date", "serial"):
            assert after[k] == before[k], k


def test_reroute_to_same_department_changes_nothing():
    with TestClient(app) as c:
        h, adm = _citizen(c), _admin(c)
        a = _submit(c, h, "Ration shop dealer is refusing to give wheat and rice quota", f"TdSame_{uuid.uuid4().hex[:6]}", "Dharmabad")
        assert a["incident_token"].startswith("FCS-")
        with SessionLocal() as db:
            n = db.query(AuditLog).filter_by(tool_action="reissue_token_on_reroute", affected_record=a["reference_no"]).count()
        r = _reroute(c, adm, a["reference_no"], "D015")
        assert r["incident_token"] == a["incident_token"]
        with SessionLocal() as db:
            assert db.query(AuditLog).filter_by(tool_action="reissue_token_on_reroute", affected_record=a["reference_no"]).count() == n


def _pair(c, topic, taluka):
    h1, h2, adm = _citizen(c), _citizen(c), _admin(c)
    loc = f"TdInc_{uuid.uuid4().hex[:6]}"
    text = f"{topic} near {loc}"
    a = _submit(c, h1, text, loc, taluka)
    b = _submit(c, h2, text + " please fix", loc, taluka)
    assert a["incident_token"] != b["incident_token"], "before approval, tokens must stay separate"
    incs = c.get("/api/incidents?limit=200", headers=adm).json()
    m_id = next(m["member_id"] for i in incs for m in i["members"] if m["grievance_id"] == b["reference_no"])
    assert c.post(f"/api/incidents/members/{m_id}/confirm", headers=adm).status_code == 200
    b_det = c.get(f"/api/grievances/{b['reference_no']}", headers=adm).json()["grievance"]
    assert a["incident_token"] == b_det["incident_token"], "after officer approval, second complaint joins the first"
    return a, b_det


def test_rerouting_the_root_moves_the_incident_and_all_members_together():
    with TestClient(app) as c:
        adm = _admin(c)
        a, b = _pair(c, "Big pothole on the main road causing accidents", "Mudkhed")
        new = _reroute(c, adm, a["reference_no"], "D002")["incident_token"]
        assert new.startswith("WSD-")
        with SessionLocal() as db:
            ga = db.query(Grievance).filter_by(reference_no=a["reference_no"]).first()
            gb = db.query(Grievance).filter_by(reference_no=b["reference_no"]).first()
            inc = db.query(Incident).filter_by(root_grievance_id=a["reference_no"]).first()
            assert ga.incident_token == gb.incident_token == inc.incident_token == new


def test_rerouting_a_member_gives_it_its_own_token_and_leaves_the_incident_alone():
    with TestClient(app) as c:
        adm = _admin(c)
        a, b = _pair(c, "Streetlight is not working since many days and the lane is dark", "Ardhapur")
        new_b = _reroute(c, adm, b["reference_no"], "D003")["incident_token"]
        assert new_b.startswith("SAN-") and new_b != a["incident_token"]
        with SessionLocal() as db:
            ga = db.query(Grievance).filter_by(reference_no=a["reference_no"]).first()
            inc = db.query(Incident).filter_by(root_grievance_id=a["reference_no"]).first()
            assert ga.incident_token == inc.incident_token == a["incident_token"]


def test_repair_fixes_tokens_left_stale_by_older_versions():
    with TestClient(app) as c:
        h = _citizen(c)
        a = _submit(c, h, "Land record 7/12 extract not issued by tahsil office for two months", f"TdFix_{uuid.uuid4().hex[:6]}", "Himayatnagar")
        with SessionLocal() as db:                       # simulate an old re-route that changed the department only
            g = db.query(Grievance).filter_by(reference_no=a["reference_no"]).first()
            g.department_id = "D005"
            db.commit()
            assert a["reference_no"] in [x.reference_no for x in find_token_department_mismatches(db)]
            assert repair_token_departments(db) >= 1
            g = db.query(Grievance).filter_by(reference_no=a["reference_no"]).first()
            assert g.incident_token.startswith("ELE-")
            assert find_token_department_mismatches(db) == []
