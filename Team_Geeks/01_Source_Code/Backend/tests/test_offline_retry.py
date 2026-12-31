"""T9: what the phone's queue relies on from /grievances/submit."""
import uuid
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from app.main import app
from app.services import similar_core

FORM = {"taluka": "Mahur", "locality": "Temple Road", "pincode": "431721", "additional_info": "since Monday"}
TEXT = "Broken water pipeline flooding the temple road near the market"
JS = Path(__file__).resolve().parents[1] / "app" / "static" / "app" / "js"


@pytest.fixture(scope="module")
def client():
    with TestClient(app) as c:
        yield c


def _user(client):
    r = client.post("/api/auth/register", json={"username": f"off_{uuid.uuid4().hex[:8]}", "password": "Passw0rd!x", "full_name": "T"})
    return {"Authorization": f"Bearer {r.json()['access_token']}"}


def _file(client, user, key, **extra):
    return client.post("/api/grievances/submit", headers=user, data={"description": TEXT, **FORM, "idempotency_key": key, **extra})


@pytest.fixture(scope="module")
def handle(client):
    """A real join handle for a second citizen, pointing at the first citizen's complaint."""
    a, b = _user(client), _user(client)
    first = _file(client, a, uuid.uuid4().hex)
    assert first.status_code == 200, first.text
    from tests.sync_helper import process_submitted
    process_submitted(first.json())
    items = client.post("/api/grievances/similar", headers=b, json={"description": TEXT, "taluka": "Mahur", "locality": "Temple Road"}).json()["items"]
    assert items
    return b, items[0]["handle"]


def test_same_request_twice_is_one_complaint(client):
    u, key = _user(client), uuid.uuid4().hex
    r1, r2 = _file(client, u, key), _file(client, u, key)
    assert r2.status_code == 200 and r2.json()["reference_no"] == r1.json()["reference_no"] and r2.json()["idempotent_replay"]


def test_lost_reply_after_join_replays_even_when_the_handle_has_expired(client, handle, monkeypatch):
    user, h = handle
    key = uuid.uuid4().hex
    r1 = _file(client, user, key, join_handle=h)
    assert r1.status_code == 200, r1.text
    monkeypatch.setattr(similar_core, "read_handle", lambda *a: None)      # what an expired handle looks like
    r2 = _file(client, user, key, join_handle=h)
    assert r2.status_code == 200 and r2.json()["reference_no"] == r1.json()["reference_no"]


def test_expired_handle_never_received_creates_nothing_and_can_be_sent_alone(client, handle, monkeypatch):
    _, h = handle
    user, key = _user(client), uuid.uuid4().hex
    monkeypatch.setattr(similar_core, "read_handle", lambda *a: None)
    r1 = _file(client, user, key, join_handle=h)
    assert r1.status_code == 422
    assert client.get("/api/my/grievances", headers=user).json()["total"] == 0
    assert _file(client, user, key).status_code == 200


def test_changed_content_under_the_same_key_is_the_conflict_the_phone_looks_for(client):
    u, key = _user(client), uuid.uuid4().hex
    _file(client, u, key)
    r = _file(client, u, key, pincode="431722")
    assert r.status_code == 409 and r.json()["detail"] == "idempotency_key_conflict"
    assert "idempotency_key_conflict" in (JS / "filing.js").read_text(encoding="utf-8")
