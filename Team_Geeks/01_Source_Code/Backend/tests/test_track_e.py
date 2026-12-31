"""Track E: officer raise, mark reviewed, department limits on agent runs, evaluation set."""
import json
import uuid
from pathlib import Path

import pytest

from app.agents.runtime.models import AgRun
from app.core.security_hash import hash_password
from app.db.models import AuditLog, Grievance, User
from app.db.session import SessionLocal
from app.services import urgency
from tests.conftest import ensure_department
from tests.test_quality_privacy import _login, admin, citizen, client, file_case, officer  # noqa: F401

ROOT = Path(__file__).resolve().parent.parent


def staff_in(client, department):
    name = f"off_{uuid.uuid4().hex[:8]}"
    db = SessionLocal()
    ensure_department(db, department)
    db.add(User(username=name, password_hash=hash_password("Passw0rd!x"), role="JUNIOR",
                full_name="O", department_id=department))
    db.commit()
    db.close()
    return _login(client, name, "Passw0rd!x")


def edit(ref, fn):
    db = SessionLocal()
    g = db.query(Grievance).filter_by(reference_no=ref).one()
    fn(db, g)
    db.commit()
    db.refresh(g)
    out = (g.priority, g.review_reason or "", g.incident_token, g.department_id)
    db.close()
    return out


def new_case(client):
    ref = file_case(client, citizen(client))
    edit(ref, lambda db, g: (setattr(g, "priority", "L2"), setattr(g, "urgency_level", "L2")))
    return ref


@pytest.mark.parametrize("action,body", [("urgency/raise", {"level": "L6", "note": "Seen on site"}),
                                         ("review/reviewed", {"code": "SAFETY_DOUBT", "note": "Checked"})])
def test_new_actions_are_department_only(client, admin, action, body):
    ref = new_case(client)
    edit(ref, lambda db, g: urgency.flag(db, g, (urgency.SAFETY_DOUBT,)))
    url = f"/api/grievances/{ref}/{action}"
    assert client.post(url, json=body, headers=citizen(client)).status_code == 403
    assert client.post(url, json=body, headers=staff_in(client, "D999")).status_code == 404
    assert client.post(url, json=body, headers=staff_in(client, None)).status_code == 403      # no department: no staff access
    assert client.post(url, json={**body, "note": "  "}, headers=admin).status_code == 422
    assert client.post(url, json=body, headers=staff_in(client, edit(ref, lambda *a: None)[3])).status_code == 200


def test_raise_is_audited_only_goes_up_and_survives_rescoring(client, admin, officer):
    ref = new_case(client)
    url = f"/api/grievances/{ref}/urgency"
    assert client.post(url + "/raise", json={"level": "L1", "note": "no"  * 2}, headers=officer).status_code == 422
    assert client.post(url + "/lower", json={"level": "L1", "note": "Minor"}, headers=officer).status_code == 200
    assert client.post(url + "/raise", json={"level": "L6", "note": "Now collapsing"}, headers=admin).status_code == 200

    def rescore(db, g):
        urgency.score(db, g, {k: 0 for k in urgency.FACTORS}, input_id="photo:9")
        urgency.step_up(db, g, input_id="report:Z", source="duplicate", reason="matching report")
        urgency.apply(db, g, input_id="complaint", source="category", floor="L2", reason="x")

    assert edit(ref, rescore)[0] == "L6"
    db = SessionLocal()
    row = db.query(AuditLog).filter_by(affected_record=ref, tool_action="urgency_raised_by_officer").one()
    assert row.actor == "admin" and "Now collapsing" in row.summary
    db.close()


def test_mark_reviewed_clears_one_flag_and_new_evidence_raises_it_again(client, officer):
    ref = new_case(client)

    def doubt(input_id):
        return lambda db, g: urgency.apply(db, g, input_id=input_id, source="safety_guard", floor="L2",
                                           reason="x", safety_doubt=True)

    edit(ref, doubt("answer:1"))
    before = edit(ref, lambda db, g: urgency.flag(db, g, (urgency.DUP_CHECK,)))
    url = f"/api/grievances/{ref}/review/reviewed"
    assert client.post(url, json={"code": urgency.NOT_SCORED, "note": "skip"}, headers=officer).status_code == 422
    r = client.post(url, json={"code": urgency.SAFETY_DOUBT, "note": "Visited"}, headers=officer)
    assert r.status_code == 200, r.text
    after = edit(ref, lambda *a: None)
    assert urgency.SAFETY_DOUBT not in after[1] and urgency.DUP_CHECK in after[1]
    assert (after[0], after[2]) == (before[0], before[2])                 # level and grouping untouched
    assert urgency.SAFETY_DOUBT not in edit(ref, doubt("answer:1"))[1]    # old evidence
    assert urgency.SAFETY_DOUBT in edit(ref, doubt("answer:2"))[1]        # new evidence


def test_runs_do_not_leak_other_departments(client, admin):
    mine, other = new_case(client), new_case(client)
    dept = edit(mine, lambda *a: None)[3]
    edit(other, lambda db, g: setattr(g, "department_id", "D999"))
    agent = f"t{uuid.uuid4().hex[:6]}"
    db = SessionLocal()
    for i, ref in enumerate((mine, other, None)):
        db.add(AgRun(event_id=900000 + i, agent=agent, version="1", reference_no=ref, outcome="done",
                     summary=f"matches {other} and {mine}"))
    db.commit()
    db.close()

    def runs(headers, extra=""):
        r = client.get(f"/api/agents/runtime/runs?agent={agent}{extra}", headers=headers)
        assert r.status_code == 200, r.text
        return r.json()["runs"]

    seen = runs(staff_in(client, dept))
    assert {x["reference_no"] for x in seen} == {mine}           # runs about no case are for admins only
    assert other not in json.dumps(seen) and mine in json.dumps(seen)
    assert runs(staff_in(client, dept), f"&reference_no={other}") == []
    assert client.get(f"/api/agents/runtime/runs?agent={agent}", headers=staff_in(client, None)).status_code == 403
    assert len(runs(admin)) == 3


def test_pages_escape_and_offline_cache_is_bumped():
    js = (ROOT / "app/static/staff_plugins/urgency.js").read_text(encoding="utf-8")
    assert "innerHTML" not in js and "insertAdjacentHTML" not in js
    block = (ROOT / "app/static/app/js/questions.js").read_text(encoding="utf-8")      # the follow-up questions screen code
    assert "innerHTML" not in block and "insertAdjacentHTML" not in block
    assert "shell-v12" in (ROOT / "app/static/app/sw.js").read_text(encoding="utf-8")


def test_evaluation_set_is_complete_and_draft():
    rows = [json.loads(x) for x in (ROOT / "eval/urgency_test.jsonl").read_text(encoding="utf-8").splitlines()]
    assert len(rows) == 50 and {r["language"] for r in rows} == {"en", "hi", "mr"}
    for r in rows:
        assert r["label_status"] == "draft" and set(urgency.known_factors(r["factors"])) == set(urgency.FACTORS)
        assert r["level"] == ("L6" if r["life_threatening"] else urgency.score_band(sum(r["factors"].values())))
