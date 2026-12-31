"""Inputs that SQLite accepts but Postgres refuses, and the startup lock. Meaningful on both databases."""
from account_helpers import portal_of
from fastapi.testclient import TestClient

from app.db.models import Grievance
from app.db.session import SessionLocal
from app.main import app


def test_nul_character_is_not_a_server_error():
    with TestClient(app, raise_server_exceptions=False) as c:
        r = c.post("/api/auth/login", json={"username": "a\x00b", "password": "Passw0rd!x", "portal": portal_of("a\x00b")})
        assert r.status_code < 500


def test_overlong_language_is_cut_to_the_column_size():
    with TestClient(app, raise_server_exceptions=False) as c:
        r = c.post("/api/auth/register", json={"username": "pg_lang_user", "password": "Passw0rd!x"})
        headers = {"Authorization": f"Bearer {r.json()['access_token']}"}
        r = c.post("/api/grievances/submit", headers=headers, data={
            "description": "Broken road near the bus stand", "taluka": "Nanded", "locality": "Station",
            "consent": "true", "language": "x" * 400})
        assert r.status_code == 200
        with SessionLocal() as db:
            g = db.query(Grievance).filter(Grievance.reference_no == r.json()["reference_no"]).one()
            assert len(g.language) <= 20
