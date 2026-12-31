"""Field-work translation and dispute details, and the integrity of the officer/worker dictionary."""
import re
from pathlib import Path

import pytest

from app.core.config import Settings, settings
from app.db.models import Attachment, FieldTask, StatusHistory, User
from app.services import field_work
from app.services.translation import translation_service
from tests.test_field_work import case, env, task_of, user  # noqa: F401  (env is a fixture)


def assign(db, dept, **kw):
    w, headers = user(db, "WORKER", dept)
    g = case(db, dept, **kw)
    field_work.sweep(db)
    return w, headers, g, task_of(db, g)


@pytest.fixture
def sent(monkeypatch):
    calls = []

    def fake(text, source, target, **k):
        calls.append(text)
        return {"translated": "अनुवाद", "verified": True}
    monkeypatch.setattr(translation_service, "translate", fake)
    return calls


def test_new_translation_is_off_by_default(env, sent):
    client, db, dept = env
    assert not Settings.model_fields["WORKER_TRANSLATE_ENABLED"].default
    assert not Settings.model_fields["NOTE_TRANSLATE_ENABLED"].default
    _, worker, g, task = assign(db, dept)
    _, officer = user(db, "JUNIOR", dept)
    body = {"what": "complaint", "target": "hi"}
    assert client.post(f"/api/field/tasks/{task.id}/translate", headers=worker, json=body).status_code == 404
    assert client.post(f"/api/field/cases/{g.reference_no}/translate-note", headers=officer,
                       json={"target": "hi"}).status_code == 404
    assert client.get("/api/field/tasks", headers=worker).json()["translate"] is False and not sent


def test_translation_is_scrubbed_own_task_only_and_never_confidential(env, sent, monkeypatch):
    client, db, dept = env
    monkeypatch.setattr(settings, "WORKER_TRANSLATE_ENABLED", True)
    monkeypatch.setattr(settings, "NOTE_TRANSLATE_ENABLED", True)
    _, worker, g, task = assign(db, dept, raw_text="Pipe burst, call 9876543210")
    _, officer = user(db, "JUNIOR", dept)
    _, stranger = user(db, "WORKER", dept)
    url, body = f"/api/field/tasks/{task.id}/translate", {"what": "complaint", "target": "mr"}
    assert client.post(url, headers=stranger, json=body).status_code == 404
    r = client.post(url, headers=worker, json=body)
    assert r.status_code == 200 and r.json()["machine_translated"] and "9876543210" not in sent[-1]
    task.status, task.note = "DONE", "Joint replaced"
    db.commit()
    note_url = f"/api/field/cases/{g.reference_no}/translate-note"
    assert client.post(note_url, headers=officer, json={"target": "mr"}).status_code == 200
    _, outsider = user(db, "JUNIOR", "D001" if dept != "D001" else "D002")
    assert client.post(note_url, headers=outsider, json={"target": "mr"}).status_code == 404
    photo = Attachment(grievance_id=g.reference_no, kind="RESOLUTION", content_type="image/jpeg", data=b"x")
    db.add(photo)
    g.identity_mask = True                     # becomes confidential after the work was submitted
    db.commit()
    before = len(sent)
    assert client.post(url, headers=worker, json=body).status_code == 404
    assert client.get(f"/api/field/tasks/{task.id}/photos/{photo.id}", headers=worker).status_code == 404
    assert client.post(note_url, headers=officer, json={"target": "mr"}).status_code == 403
    assert len(sent) == before


@pytest.mark.parametrize("reason, shown", [
    ("The pipe still leaks, call 9876543210", True),
    ("My name is Sunita and it is still broken", False),
    ("The worker asked me for money", False),
    ("कर्मचाऱ्याने पैसे मागितले", False),
])
def test_worker_sees_that_and_why_without_identity(env, reason, shown):
    client, db, dept = env
    citizen, _ = user(db, "CITIZEN")
    citizen.full_name = "Sunita Deshmukh"
    db.commit()
    _, worker, g, _ = assign(db, dept, citizen_id=f"citizen_{citizen.id}")
    db.add(StatusHistory(grievance_id=g.reference_no, from_status="RESOLVED", to_status="DISPUTED_REOPENED",
                         actor="CITIZEN_DISPUTE",
                         note=f"Citizen disputed resolution: '{reason}'. Reopened automatically."))
    db.commit()
    item = next(t for t in client.get("/api/field/tasks", headers=worker).json()["items"]
                if t["reference_no"] == g.reference_no)
    assert item["dispute"]["count"] == 1 and "cit" not in str(item["dispute"])
    if shown:
        assert "still leaks" in item["dispute"]["reason"] and "9876543210" not in item["dispute"]["reason"]
    else:
        assert item["dispute"]["reason"] is None
    named = field_work.safe_reason(db, g, "Deshmukh house pipe still leaks")
    assert "Deshmukh" not in named


def test_dictionary_is_complete_in_both_languages():
    js = (Path(__file__).parents[1] / "app/static/staff_i18n.js").read_text(encoding="utf-8")
    rows = [line.split("|") for line in js.split("var TABLE = `\n")[1].split("\n`;")[0].split("\n")]
    assert len(rows) > 600 and len({r[0] for r in rows}) == len(rows)
    for row in rows:
        assert len(row) == 3 and all(row), row
        english, hindi, marathi = row
        holes = len(re.findall(r"\{n?\}", english))
        for other in (hindi, marathi):
            assert {int(n) for n in re.findall(r"\{(\d)\}", other)} == set(range(holes)), row


def test_both_pages_load_the_dictionary_first():
    static = Path(__file__).parents[1] / "app/static"
    for page, script in (("staff.html", "staff_app.js"), ("worker.html", "worker.js")):
        html = (static / page).read_text(encoding="utf-8")
        assert html.index("staff_i18n.js") < html.index(script) and 'id="langSel"' in html
