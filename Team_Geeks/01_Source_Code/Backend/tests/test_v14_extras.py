"""v14: encryption at rest, area notices, demo console."""
from account_helpers import portal_of
import uuid
from datetime import datetime, timedelta, timezone

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import text

from app.core import crypto
from app.core.config import settings
from app.db.session import SessionLocal, engine
from app.main import app

DRAFT = {"category_id": "C009", "category_confidence": 0.9, "safety_risk": False, "description": "Street lights are not working near Vazirabad Nanded",
         "taluka": "Nanded", "locality": "Vazirabad", "urgency": "MEDIUM", "language": "English",
         "is_ready_for_confirmation": True, "engine": "mock", "degraded": False}


@pytest.fixture(scope="module")
def client():
    with TestClient(app) as c:
        yield c


def _h(client, u, p):
    r = client.post("/api/auth/login", json={"username": u, "password": p, "portal": portal_of(u)})
    assert r.status_code == 200, r.text
    return {"Authorization": f"Bearer {r.json()['access_token']}"}


def _citizen(client):
    r = client.post("/api/auth/register", json={"username": "c_" + uuid.uuid4().hex[:8], "password": "Passw0rd!x"})
    return {"Authorization": f"Bearer {r.json()['access_token']}"}


@pytest.fixture
def admin(client):
    return _h(client, "admin", "Admin@12345")


# ---------------------------------------------------------------- encryption at rest
def test_complaint_text_is_encrypted_in_the_database_but_readable_through_the_api(client):
    h = _citizen(client)
    secret = f"Private complaint {uuid.uuid4().hex} about my neighbour"
    ref = client.post("/api/intake/confirm", headers=h, json={"draft": {**DRAFT, "description": secret}}).json()["reference_no"]
    with engine.connect() as c:
        stored = c.execute(text("SELECT raw_text FROM grievances WHERE reference_no=:r"), {"r": ref}).scalar()
    assert stored.startswith("enc:v1:") and secret not in stored
    assert client.get(f"/api/grievances/{ref}", headers=h).json()["grievance"]["raw_text"] == secret


def test_plaintext_legacy_rows_still_read_and_wrong_key_does_not_crash(monkeypatch):
    assert crypto.decrypt_text("an old plaintext complaint") == "an old plaintext complaint"
    token = crypto.encrypt_text("hello")
    monkeypatch.setattr(settings, "DATA_ENCRYPTION_KEY", crypto.Fernet.generate_key().decode())
    assert crypto.decrypt_text(token) == crypto.UNREADABLE              # different key: safe placeholder, no exception


def test_key_rotation_new_key_first_old_key_still_decrypts(monkeypatch):
    old = crypto.Fernet.generate_key().decode()
    new = crypto.Fernet.generate_key().decode()
    monkeypatch.setattr(settings, "DATA_ENCRYPTION_KEY", old)
    token = crypto.encrypt_text("rotate me")
    monkeypatch.setattr(settings, "DATA_ENCRYPTION_KEY", f"{new},{old}")
    assert crypto.decrypt_text(token) == "rotate me"
    assert crypto.decrypt_text(crypto.encrypt_text("fresh")) == "fresh"


def test_encryption_can_be_turned_off(monkeypatch):
    monkeypatch.setattr(settings, "ENCRYPT_AT_REST", False)
    assert crypto.encrypt_text("plain") == "plain"


def test_staff_text_search_still_finds_encrypted_complaints(client, admin):
    h = _citizen(client)
    word = "zebra" + uuid.uuid4().hex[:6]
    ref = client.post("/api/intake/confirm", headers=h, json={"draft": {**DRAFT, "description": f"Street light broken {word} lane"}}).json()["reference_no"]
    r = client.get("/api/grievances", params={"q": word}, headers=admin).json()
    assert r["total"] >= 1 and any(i["reference_no"] == ref for i in r["items"])
    assert client.get("/api/grievances", params={"q": "no-such-word-" + uuid.uuid4().hex}, headers=admin).json()["total"] == 0


# ---------------------------------------------------------------- area notices
def _notice(**kw):
    base = {"title_en": "Water supply off", "body_en": "No water 10am to 2pm", "title_mr": "पाणीपुरवठा बंद", "body_mr": "सकाळी १० ते दुपारी २"}
    base.update(kw)
    return base


def test_notice_lifecycle_and_matching(client, admin):
    loc = "Loc" + uuid.uuid4().hex[:6]
    r = client.post("/api/admin/announcements", headers=admin, json=_notice(taluka="Nanded", locality=loc, category_id="C003"))
    assert r.status_code == 200, r.text
    nid = r.json()["id"]
    pub = client.get("/api/announcements").json()                        # public, no login
    assert any(n["id"] == nid for n in pub)
    assert any(n["id"] == nid for n in client.get("/api/announcements", params={"taluka": "nanded", "locality": loc, "category_id": "C003"}).json())
    assert not any(n["id"] == nid for n in client.get("/api/announcements", params={"locality": "Elsewhere" + loc}).json())
    assert not any(n["id"] == nid for n in client.get("/api/announcements", params={"category_id": "C009", "locality": loc}).json())
    assert client.patch(f"/api/admin/announcements/{nid}", headers=admin, json={"active": False}).status_code == 200
    assert not any(n["id"] == nid for n in client.get("/api/announcements").json())


def test_expired_and_future_notices_are_hidden(client, admin):
    now = datetime.now(timezone.utc)
    past = client.post("/api/admin/announcements", headers=admin, json=_notice(starts_at=(now - timedelta(days=3)).isoformat(), ends_at=(now - timedelta(days=1)).isoformat())).json()["id"]
    future = client.post("/api/admin/announcements", headers=admin, json=_notice(starts_at=(now + timedelta(days=1)).isoformat())).json()["id"]
    ids = [n["id"] for n in client.get("/api/announcements").json()]
    assert past not in ids and future not in ids


def test_notice_validation_and_permissions(client, admin):
    assert client.post("/api/admin/announcements", headers=admin, json={"title_en": "", "body_en": "x"}).status_code == 422
    assert client.post("/api/admin/announcements", headers=admin, json=_notice(category_id="NOPE")).status_code == 422
    now = datetime.now(timezone.utc)
    assert client.post("/api/admin/announcements", headers=admin, json=_notice(starts_at=now.isoformat(), ends_at=(now - timedelta(hours=1)).isoformat())).status_code == 422
    assert client.post("/api/admin/announcements", json=_notice()).status_code == 401
    assert client.post("/api/admin/announcements", headers=_citizen(client), json=_notice()).status_code == 403
    assert client.post("/api/admin/announcements", headers=_h(client, "officer", "Officer@12345"), json=_notice()).status_code == 403


# ---------------------------------------------------------------- demo console
def test_demo_console_is_admin_only(client):
    for path in ("/api/admin/demo/load", "/api/admin/demo/reset"):
        assert client.post(path).status_code == 401
        assert client.post(path, headers=_citizen(client)).status_code == 403
        assert client.post(path, headers=_h(client, "officer", "Officer@12345")).status_code == 403
    assert client.get("/api/admin/demo/status", headers=_citizen(client)).status_code == 403


def test_demo_load_reset_and_real_data_is_untouched(client, admin):
    real_h = _citizen(client)
    real_ref = client.post("/api/intake/confirm", headers=real_h, json={"draft": DRAFT}).json()["reference_no"]
    client.post("/api/admin/demo/reset", headers=admin)
    out = client.post("/api/admin/demo/load", headers=admin).json()
    assert out["already_loaded"] is False and out["demo_cases"] == 4
    verdicts = {i["scenario"][:7]: i.get("verdict") for i in out["items"]}
    assert all("error" not in i for i in out["items"])
    routine = next(i for i in out["items"] if i["scenario"].startswith("Routine"))
    assert routine["verdict"] == "AUTO_HANDLE"                               # scenario 1 of the judging brief works out of the box
    assert any(i.get("duplicate_group_suggested") for i in out["items"])     # scenario 3: a duplicate group is suggested
    sensitive = next(i for i in out["items"] if i["scenario"].startswith("Sensitive"))
    assert sensitive["verdict"] == "SENSITIVE_HOLD"                          # the safety rule is visible in the demo
    again = client.post("/api/admin/demo/load", headers=admin).json()
    assert again["already_loaded"] is True and again["demo_cases"] == 4       # pressing twice does not duplicate
    assert client.get("/api/admin/demo/status", headers=admin).json()["demo_cases"] == 4
    assert client.post("/api/admin/demo/reset", headers=admin).json()["deleted_cases"] == 4
    assert client.get("/api/admin/demo/status", headers=admin).json()["demo_cases"] == 0
    assert client.get(f"/api/grievances/{real_ref}", headers=real_h).status_code == 200     # real citizen's complaint survived
    assert client.post("/api/admin/demo/reset", headers=admin).json()["deleted_cases"] == 0
