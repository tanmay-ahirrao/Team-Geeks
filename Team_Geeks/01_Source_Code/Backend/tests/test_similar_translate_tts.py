"""API tests: similar complaints + join, idempotency, translation endpoint, voice output endpoint."""
import base64
import uuid
import pytest
import requests
from fastapi.testclient import TestClient
from app.main import app
from app.services.sarvam import sarvam_client
from app.services.translation import translation_service

POTHOLE = "Large pothole on Station Road near the bus stand, two bikes have already fallen"
# Own taluka for this module: other test files also file potholes on Station Road, Nanded in the shared test DB,
# which made "own complaint is never suggested" and the report counts depend on test order.
FORM = {"taluka": "Ardhapur", "locality": "Station Road"}


@pytest.fixture(scope="module")
def client():
    with TestClient(app) as c:
        yield c


def _user(client):
    r = client.post("/api/auth/register", json={"username": f"sj_{uuid.uuid4().hex[:8]}", "password": "Passw0rd!x", "full_name": "T"})
    assert r.status_code == 200, r.text
    return {"Authorization": f"Bearer {r.json()['access_token']}"}


def _admin(client):
    r = client.post("/api/auth/login", json={"username": "admin", "password": "Admin@12345", "portal": "admin"})
    return {"Authorization": f"Bearer {r.json()['access_token']}"}


def _file(client, h, text=POTHOLE, **extra):
    r = client.post("/api/grievances/submit", headers=h, data={"description": text, **FORM, **extra})
    if r.status_code == 200 and not r.json().get("idempotent_replay"):
        from tests.sync_helper import process_submitted
        r._ev = process_submitted(r.json(), join_handle=extra.get("join_handle"))
    return r


@pytest.fixture(scope="module")
def world(client):
    a, b, c = _user(client), _user(client), _user(client)
    ra = _file(client, a)
    assert ra.status_code == 200, ra.text
    return {"a": a, "b": b, "c": c, "ref_a": ra.json()["reference_no"]}


def _similar(client, h, text=POTHOLE, **extra):
    return client.post("/api/grievances/similar", headers=h, json={"description": text, **FORM, **extra})


# ---------------- similar complaints ----------------
def test_similar_requires_login(client):
    assert client.post("/api/grievances/similar", json={"description": POTHOLE}).status_code == 401

def test_other_citizen_sees_candidate_without_pii(client, world):
    r = _similar(client, world["b"])
    assert r.status_code == 200
    items = r.json()["items"]
    assert items, "an identical open complaint nearby must be suggested"
    it = items[0]
    assert it["handle"] and it["report_count"] >= 1 and it["locality"]
    blob = str(it)
    assert world["ref_a"] not in blob and "Large pothole" not in blob          # no ref number, no other citizen's text
    assert not {"reference_no", "latitude", "longitude", "citizen_id", "raw_text"} & set(it)

def test_own_complaint_is_never_suggested_to_its_owner(client, world):
    assert _similar(client, world["a"]).json()["items"] == []

def test_unrelated_text_gets_no_suggestion(client, world):
    r = _similar(client, world["b"], text="Tap water supply stopped for three days in the village school", locality="Kandhar", taluka="Kandhar")
    assert r.json()["items"] == []

def test_validation(client, world):
    assert client.post("/api/grievances/similar", headers=world["b"], json={"description": "x"}).status_code == 422
    assert _similar(client, world["b"], latitude=999, longitude=0).status_code == 422


# ---------------- join ----------------
def test_join_creates_own_reference_counts_once_and_is_idempotent(client, world):
    h = _similar(client, world["b"]).json()["items"][0]["handle"]
    key = uuid.uuid4().hex
    r1 = _file(client, world["b"], join_handle=h, idempotency_key=key)
    assert r1.status_code == 200, r1.text
    j = r1.json()
    assert j["reference_no"] != world["ref_a"]                                   # own receipt
    assert r1._ev["duplicate_grouping"]["joined"] is True and r1._ev["duplicate_grouping"]["report_count"] == 1
    # replay (double tap / retry): same complaint, nothing new
    r2 = _file(client, world["b"], join_handle=h, idempotency_key=key)
    assert r2.status_code == 200 and r2.json()["reference_no"] == j["reference_no"] and r2.json()["idempotent_replay"] is True
    inc = client.get("/api/incidents", headers=_admin(client)).json()
    items = inc["items"] if isinstance(inc, dict) else inc
    mine = [i for i in items if j["reference_no"] in str(i)]
    assert mine and all(i.get("report_count", 1) == 1 for i in mine)

def test_second_join_by_same_citizen_is_refused(client, world):
    items = _similar(client, world["b"]).json()["items"]
    if items:                                                                     # still suggested: joining again must fail
        r = _file(client, world["b"], join_handle=items[0]["handle"])
        assert r.status_code == 409

def test_third_citizen_joins_and_count_goes_to_three(client, world):
    h = _similar(client, world["c"]).json()["items"][0]["handle"]
    r = _file(client, world["c"], join_handle=h)
    assert r.status_code == 200
    # joins are suggestions: the officer approves both, then three citizens are counted
    adm = _admin(client)
    inc_id = r._ev["duplicate_grouping"]["incident_id"]
    pending = [m for i in client.get("/api/incidents", headers=adm).json() if i["incident_id"] == inc_id
               for m in i["members"] if m["grievance_id"] != world["ref_a"]]
    assert len(pending) == 2
    for m in pending:
        assert client.post(f"/api/incidents/members/{m['member_id']}/confirm", headers=adm).status_code == 200
    from app.db.session import SessionLocal
    from app.db.models import Incident
    with SessionLocal() as db:
        assert db.get(Incident, inc_id).report_count == 3

def test_forged_or_foreign_handle_rejected(client, world):
    assert _file(client, world["b"], join_handle="not-a-real-handle-1234567").status_code == 422
    other = _user(client)
    h = _similar(client, other).json()["items"][0]["handle"]
    assert _file(client, world["b"], join_handle=h).status_code == 422           # bound to the account it was issued to

def test_cannot_join_resolved_incident(client):
    a, b = _user(client), _user(client)
    text = "Streetlight not working on Shivaji Nagar main lane for a week, very dark at night"
    ra = client.post("/api/grievances/submit", headers=a, data={"description": text, "taluka": "Nanded", "locality": "Shivaji Nagar"})
    from tests.sync_helper import process_submitted
    process_submitted(ra.json())
    ref = ra.json()["reference_no"]
    h = client.post("/api/grievances/similar", headers=b, json={"description": text, "taluka": "Nanded", "locality": "Shivaji Nagar"}).json()["items"][0]["handle"]
    adm = _admin(client)
    client.patch(f"/api/grievances/{ref}/status", headers=adm, json={"status": "RESOLVED", "note": "done"})
    r = client.post("/api/grievances/submit", headers=b, data={"description": text, "taluka": "Nanded", "locality": "Shivaji Nagar", "join_handle": h})
    assert r.status_code == 409

def test_not_the_same_issue_hides_it_for_that_citizen(client):
    a, b = _user(client), _user(client)
    text = "Garbage not collected near Taroda market for many days, bad smell everywhere"
    d = {"taluka": "Nanded", "locality": "Taroda"}
    client.post("/api/grievances/submit", headers=a, data={"description": text, **d})
    # process so it has category_id & department_id for similar_complaints lookup
    from app.db.session import SessionLocal
    from app.db.models import Grievance
    with SessionLocal() as db:
        g = db.query(Grievance).order_by(Grievance.created_at.desc()).first()
        if g and g.category_id is None:
            from tests.sync_helper import process_submitted
            process_submitted({"reference_no": g.reference_no})
    it = client.post("/api/grievances/similar", headers=b, json={"description": text, **d}).json()["items"]
    assert it
    assert client.post("/api/grievances/similar/not-same", headers=b, json={"handle": it[0]["handle"]}).status_code == 200
    assert client.post("/api/grievances/similar", headers=b, json={"description": text, **d}).json()["items"] == []

def test_idempotency_without_join(client):
    u = _user(client)
    key = uuid.uuid4().hex
    r1 = client.post("/api/grievances/submit", headers=u, data={"description": "Broken drain cover near Cidco bus stop is dangerous", **FORM, "idempotency_key": key})
    r2 = client.post("/api/grievances/submit", headers=u, data={"description": "Broken drain cover near Cidco bus stop is dangerous", **FORM, "idempotency_key": key})
    assert r1.json()["reference_no"] == r2.json()["reference_no"]
    mine = client.get("/api/my/grievances?limit=100", headers=u).json()["items"]
    assert len(mine) == 1


# ---------------- translation endpoint ----------------
@pytest.fixture
def live_translator(monkeypatch):
    translation_service.clear()
    monkeypatch.setattr(sarvam_client, "api_key", "test-key-123456")
    def fake(messages, temperature=0.2, max_tokens=500):
        sarvam_client.last_ai_mode = "live"
        txt = messages[-1]["content"]
        return "खड्डा " + (txt[txt.index("\u27e6"):] if "\u27e6" in txt else "")
    monkeypatch.setattr(sarvam_client, "chat_completion", fake)

def test_translate_requires_login(client):
    assert client.post("/api/translate", json={"text": "hi", "target": "mr"}).status_code == 401

def test_translate_returns_translation_keeps_numbers_and_marks_machine(client, live_translator):
    h = _user(client)
    r = client.post("/api/translate", headers=h, json={"text": "Pothole 25 cm deep, ref GRV-2026-0042", "source": "en", "target": "mr"})
    assert r.status_code == 200, r.text
    j = r.json()
    assert "25" in j["translated"] and "GRV-2026-0042" in j["translated"] and j["machine_translated"] is True and j["verified"]
    assert client.post("/api/translate", headers=h, json={"text": "Pothole 25 cm deep, ref GRV-2026-0042", "source": "en", "target": "mr"}).json()["cached"] is True

@pytest.mark.parametrize("body,code", [({"text": "hi", "target": "fr"}, 422), ({"text": "", "target": "hi"}, 422), ({"text": "x" * 2001, "target": "hi"}, 422)])
def test_translate_validation(client, live_translator, body, code):
    assert client.post("/api/translate", headers=_user(client), json=body).status_code == code

def test_translate_not_configured_is_503_not_fake(client, monkeypatch):
    translation_service.clear()
    monkeypatch.setattr(sarvam_client, "api_key", "")
    assert client.post("/api/translate", headers=_user(client), json={"text": "Water leakage", "source": "en", "target": "hi"}).status_code == 503


# ---------------- voice output ----------------
class _R:
    def __init__(self, code, body): self.status_code, self._b = code, body
    def json(self): return self._b

def test_tts_returns_audio_when_configured(client, monkeypatch):
    monkeypatch.setattr(sarvam_client, "api_key", "test-key-123456")
    seen = {}
    def fake_post(url, headers=None, json=None, timeout=None):
        seen["body"] = json
        return _R(200, {"audios": [base64.b64encode(b"RIFF" + b"\0" * 300).decode()]})
    monkeypatch.setattr(requests, "post", fake_post)
    r = client.post("/api/tts", headers=_user(client), json={"text": "तुमची तक्रार नोंदवली आहे", "language": "mr"})
    assert r.status_code == 200 and r.headers["content-type"].startswith("audio/") and len(r.content) > 100
    assert seen["body"]["language_code"] == "mr-IN" and "inputs" not in seen["body"] and seen["body"]["text"]
    assert seen["body"]["model"] == "bulbul:v3" and seen["body"]["speaker"] == "shubh"

def test_tts_failures_are_clean(client, monkeypatch):
    h = _user(client)
    monkeypatch.setattr(sarvam_client, "api_key", "")
    assert client.post("/api/tts", headers=h, json={"text": "hello", "language": "en"}).status_code == 503
    assert client.post("/api/tts", headers=h, json={"text": "hello", "language": "fr"}).status_code == 422
    monkeypatch.setattr(sarvam_client, "api_key", "test-key-123456")
    monkeypatch.setattr(requests, "post", lambda *a, **k: _R(500, {}))
    assert client.post("/api/tts", headers=h, json={"text": "hello", "language": "en"}).status_code == 503


# ---------------- enhancement endpoint ----------------
def test_enhance_endpoint(client, monkeypatch):
    h = _user(client)
    assert client.post("/api/intake/enhance", json={"text": "pothole near school", "language": "en"}).status_code == 401
    monkeypatch.setattr(sarvam_client, "api_key", "")
    assert client.post("/api/intake/enhance", headers=h, json={"text": "pothole near school", "language": "en"}).status_code == 503
    monkeypatch.setattr(sarvam_client, "api_key", "test-key-123456")
    def fake(messages, temperature=0.2, max_tokens=500):
        sarvam_client.last_ai_mode = "live"
        return "There is a pothole near the school."
    monkeypatch.setattr(sarvam_client, "chat_completion", fake)
    r = client.post("/api/intake/enhance", headers=h, json={"text": "pothole near school", "language": "en"})
    assert r.status_code == 200 and r.json()["enhanced"] and r.json()["original"] == "pothole near school"
    monkeypatch.setattr(sarvam_client, "chat_completion", lambda *a, **k: (setattr(sarvam_client, "last_ai_mode", "live"), "A 40 cm pothole near the school.")[1])
    assert client.post("/api/intake/enhance", headers=h, json={"text": "pothole near school", "language": "en"}).json()["enhanced"] is None
    assert client.post("/api/intake/enhance", headers=h, json={"text": "pothole near school", "language": "fr"}).status_code == 422


# ---------------- civic knowledge endpoint ----------------
def test_knowledge_endpoint(client):
    assert client.post("/api/knowledge", json={"question": "Which department handles water leakage?"}).status_code == 401
    h = _user(client)
    r = client.post("/api/knowledge", headers=h, json={"question": "Which department handles water leakage?", "language": "en"})
    assert r.status_code == 200 and r.json()["matched"] and r.json()["items"][0]["department"] == "Water Supply Department"
    assert "score" not in r.json()["items"][0]
    r2 = client.post("/api/knowledge", headers=h, json={"question": "How do I get a passport?"})
    assert r2.json() == {"matched": False, "items": []}
    assert client.post("/api/knowledge", headers=h, json={"question": "x"}).status_code == 422

def test_knowledge_does_not_file_anything(client):
    h = _user(client)
    client.post("/api/knowledge", headers=h, json={"question": "Which department handles potholes?"})
    assert client.get("/api/my/grievances?limit=100", headers=h).json()["items"] == []

def test_knowledge_hindi_and_marathi_questions(client):
    h = _user(client)
    for q in ("पाणी गळती कोणत्या विभागाकडे येते?", "पानी की पाइपलाइन लीकेज कौन सा विभाग देखता है?"):
        r = client.post("/api/knowledge", headers=h, json={"question": q})
        assert r.status_code == 200
        assert r.json()["matched"] is False or r.json()["items"][0]["department"]
