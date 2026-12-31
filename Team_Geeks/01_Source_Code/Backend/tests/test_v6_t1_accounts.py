"""PRD v6 Track 1: roles, portals, hierarchy, demo seed, migration and what each role can reach."""
import os
import re
import sqlite3
import subprocess
import sys
import uuid
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from account_helpers import junior_without_department
from app.core import roles
from app.core.config import settings
from app.core.security import create_token
from app.core.security_hash import hash_password
from app.db.models import AuditLog, Grievance, User
from app.db.session import SessionLocal, seed_users
from app.main import app
from app.services import email_otp, email_sender
from tests.security.route_matrix import ROUTES

ROOT = Path(__file__).resolve().parent.parent
PW = "Track1-Pass-word-9"
BAD = "Incorrect username or password"
OLD_NAMES = ("officer", "GOV-PWD-001", "GOV-WSD-002")


@pytest.fixture(scope="module")
def client():
    with TestClient(app) as c:
        yield c


@pytest.fixture
def db(client):
    s = SessionLocal()
    yield s
    s.close()


def make(role, **kw):
    with SessionLocal() as s:
        u = User(username=f"v6_{role.lower()}_{uuid.uuid4().hex[:8]}", full_name=role, role=role,
                 password_hash=hash_password(PW), **kw)
        s.add(u)
        s.commit()
        s.refresh(u)
        s.expunge(u)
        return u


def bearer(u):
    return {"Authorization": f"Bearer {create_token(u, demo=False)}"}


def login(c, u, portal=None, password=PW):
    body = {"username": u.username, "password": password}
    if portal is not None:
        body["portal"] = portal
    return c.post("/api/auth/login", json=body)


@pytest.fixture(scope="module")
def people(client):
    senior = make(roles.SENIOR)
    return {roles.CITIZEN: make(roles.CITIZEN), roles.WORKER: make(roles.WORKER, department_id="D001"),
            roles.JUNIOR: make(roles.JUNIOR, department_id="D001", reports_to=senior.id),
            roles.SENIOR: senior, roles.ADMIN: make(roles.ADMIN)}


@pytest.fixture
def admin(client):
    return bearer(make(roles.ADMIN))


# ---------------------------------------------------------------- portals
@pytest.mark.parametrize("portal", list(roles.PORTALS))
@pytest.mark.parametrize("role", roles.ROLES)
def test_only_the_matching_portal_signs_in(client, people, role, portal):
    r = login(client, people[role], portal)
    if roles.PORTALS[portal] == role:
        assert r.status_code == 200 and r.json()["user"]["role"] == role
    else:
        assert r.status_code == 401 and r.json()["detail"] == BAD


@pytest.mark.parametrize("portal", [None, "", "officer", "JUNIOR"])
def test_missing_or_unknown_portal_looks_like_a_wrong_password(client, people, portal):
    r = login(client, people[roles.JUNIOR], portal)
    wrong = login(client, people[roles.JUNIOR], "junior", password="not-the-password")
    assert (r.status_code, r.json()) == (wrong.status_code, wrong.json()) == (401, {"detail": BAD})


@pytest.mark.parametrize("portal", ["junior", "senior", "admin"])
def test_email_code_sign_in_keeps_the_portal_through_both_steps(client, db, monkeypatch, portal):
    monkeypatch.setattr(settings, "EMAIL_BACKEND", "memory")
    monkeypatch.setattr(settings, "STAFF_EMAIL_2FA", "optional")
    email_sender.outbox.clear()
    u = make(roles.PORTALS[portal], **({"department_id": "D001"} if portal == "junior" else {}))
    email_otp.set_trusted_email(db, u, f"{u.username}@example.org", "ADMIN")
    db.commit()
    first = login(client, u, portal).json()
    assert first.get("mfa_required") is True, first
    code = re.search(r"\b\d{6}\b", email_sender.outbox[-1].get_content()).group()
    body = {"mfa_token": first["mfa_token"], "code": code}
    for wrong in ({}, {"portal": "citizen"}, {"portal": "senior" if portal != "senior" else "admin"}):
        assert client.post("/api/auth/login/verify", json={**body, **wrong}).status_code == 401
        assert client.post("/api/auth/login/resend", json={"mfa_token": first["mfa_token"], **wrong}).status_code == 401
    r = client.post("/api/auth/login/verify", json={**body, "portal": portal})
    assert r.status_code == 200 and r.json()["user"]["role"] == roles.PORTALS[portal]


@pytest.mark.parametrize("path", ["request", "verify"])
def test_citizen_email_sign_in_needs_the_citizen_portal(client, monkeypatch, path):
    monkeypatch.setattr(settings, "CITIZEN_EMAIL_LOGIN", True)
    monkeypatch.setattr(settings, "EMAIL_BACKEND", "memory")
    for extra in ({}, {"portal": "junior"}):
        r = client.post(f"/api/auth/email/{path}", json={"email": "a@example.org", "code": "123456", **extra})
        assert r.status_code == 401 and r.json()["detail"] == BAD


# ---------------------------------------------------------------- hierarchy and admin rules
def create(client, admin, role, **kw):
    return client.post("/api/admin/users", headers=admin,
                       json={"username": f"v6n_{uuid.uuid4().hex[:8]}", "password": PW, "role": role, **kw})


def patch(client, admin, uid, **kw):
    return client.patch(f"/api/admin/users/{uid}", headers=admin, json=kw)


def test_a_junior_needs_one_department_and_an_active_senior(client, admin):
    senior = create(client, admin, "SENIOR").json()["id"]
    off = create(client, admin, "SENIOR").json()["id"]
    assert patch(client, admin, off, is_active=False).status_code == 200
    junior = create(client, admin, "JUNIOR", department_id="D003", reports_to=senior)
    assert junior.status_code == 200 and junior.json()["reports_to"] == senior
    for kw in ({"reports_to": senior}, {"department_id": "D003"}, {"department_id": "D003", "reports_to": off},
               {"department_id": "D003", "reports_to": junior.json()["id"]}, {"department_id": "D003", "reports_to": 10 ** 9},
               {"department_id": "NOPE", "reports_to": senior}):
        assert create(client, admin, "JUNIOR", **kw).status_code == 422, kw
    jid = junior.json()["id"]
    assert patch(client, admin, jid, department_id="").status_code == 422
    assert patch(client, admin, jid, reports_to=off).status_code == 422
    assert create(client, admin, "SENIOR", department_id="D001").status_code == 422
    assert create(client, admin, "WORKER").status_code == 422
    assert create(client, admin, "ADMIN", reports_to=senior).status_code == 422
    assert create(client, admin, "OFFICER").status_code == 422


def test_senior_with_active_juniors_cannot_be_disabled_or_demoted(client, admin, db):
    s1, s2 = (create(client, admin, "SENIOR").json()["id"] for _ in range(2))
    j = create(client, admin, "JUNIOR", department_id="D004", reports_to=s1).json()["id"]
    assert patch(client, admin, s1, is_active=False).status_code == 409
    assert patch(client, admin, s1, role="ADMIN").status_code == 409
    assert patch(client, admin, j, reports_to=s2).status_code == 200
    assert patch(client, admin, s1, is_active=False).status_code == 200
    assert patch(client, admin, j, is_active=False).status_code == 200
    assert patch(client, admin, s2, is_active=False).status_code == 200
    assert db.get(User, j).reports_to is None                      # never left pointing at an inactive senior
    assert patch(client, admin, j, is_active=True).status_code == 422
    s3 = create(client, admin, "SENIOR").json()["id"]
    assert patch(client, admin, j, is_active=True, reports_to=s3).status_code == 200


def test_reset_ends_sessions_and_every_change_is_audited(client, admin, db):
    senior = create(client, admin, "SENIOR").json()["id"]
    made = create(client, admin, "JUNIOR", department_id="D005", reports_to=senior).json()
    token = bearer(db.get(User, made["id"]))
    assert client.get("/api/auth/me", headers=token).status_code == 200
    assert patch(client, admin, made["id"], password="Another-Pass-word-7").status_code == 200
    assert client.get("/api/auth/me", headers=token).status_code == 401
    assert patch(client, admin, made["id"], department_id="D006").status_code == 200
    rows = db.query(AuditLog).filter(AuditLog.affected_record == made["username"]).order_by(AuditLog.id).all()
    assert [r.tool_action for r in rows] == ["create_user", "update_user", "update_user"]
    assert "password reset" in rows[1].summary and "Another-Pass" not in rows[1].summary
    assert "department_id: D005 -> D006" in rows[2].summary


def test_only_admin_manages_accounts(client, people):
    for role in (roles.CITIZEN, roles.WORKER, roles.JUNIOR, roles.SENIOR):
        h = bearer(people[role])
        assert client.get("/api/admin/users", headers=h).status_code == 403
        assert patch(client, h, people[role].id, role="ADMIN").status_code == 403


# ---------------------------------------------------------------- demo seed
def test_demo_hierarchy_and_seeding_twice(client, db):
    seed_users(db)
    names = list(OLD_NAMES) + [f"junior-d{n:03d}" for n in range(3, 21)] + [f"senior{n}" for n in range(1, 5)]
    before = db.query(User).count()
    seed_users(db)
    seed_users(db)
    assert db.query(User).count() == before
    by = {u.username: u for u in db.query(User).filter(User.username.in_(names))}
    assert len(by) == len(names)
    groups = {n: sorted({u.department_id for u in by.values() if u.reports_to == by[f"senior{n}"].id}) for n in range(1, 5)}
    assert groups == {1: ["D001", "D002", "D003", "D005", "D008", "D012"],
                      2: ["D004", "D009", "D010", "D011", "D017", "D018"],
                      3: ["D006", "D007", "D013", "D014", "D015"], 4: ["D016", "D019", "D020"]}


# ---------------------------------------------------------------- what junior and senior reach
FLAGS = ["AGENTS_ENABLED", "AGENT_ASSESSOR_ENABLED", "AGENT_DUPLICATE_ENABLED", "QUEUE_RANKING_ENABLED",
         "POLICY_VERSIONS_ENABLED", "SILENT_CITIZEN_ENABLED", "PUBLIC_MAP_ENABLED", "MULTI_CATEGORY_ENABLED",
         "TASK_ROUTING_ENABLED", "POLICY_APPLY_ENABLED", "POLICY_FIELDS_ENABLED", "RECURRING_HOTSPOTS_ENABLED"]


@pytest.mark.parametrize("flags", [False, True])
def test_senior_is_refused_on_every_signed_in_route(client, people, db, monkeypatch, flags):
    for f in FLAGS:
        monkeypatch.setattr(settings, f, flags)
    senior = db.get(User, people[roles.SENIOR].id)
    senior.department_id = "D001"            # a converted SUPERVISOR keeps a department; it must still see nothing
    db.commit()
    h = bearer(senior)
    ref = f"GRV-V6-{uuid.uuid4().hex[:8].upper()}"
    db.add(Grievance(reference_no=ref, citizen_id="citizen_0", raw_text="v6 secret text", department_id="D001",
                     taluka="Nanded", locality="v6 secret place", status="TRIAGED"))
    db.commit()
    seen = 0
    senior_allowed = roles.SENIOR_ALLOWED_PATHS | {p for _, p in roles.SENIOR_ALLOWED_ROUTES}
    for r in ROUTES:
        if r["kind"] != "api" or r["auth"] == "none" or r["path"] in senior_allowed:
            continue
        path = re.sub(r"\{(ref_no|ref|reference_no)\}", ref, r["path"]).replace("{action}", "summary")
        path = re.sub(r"\{[a-z_]+\}", "1", path)
        for method in r["method"].split(","):
            res = client.request(method, path, headers=h, json={})
            # 401/403 refused; 404 switched off; 422 body rejected before the handler ran
            assert res.status_code in (401, 403, 404, 422), (method, path, res.status_code, res.text[:200])
            assert "v6 secret" not in res.text
            seen += 1
    assert seen > 50
    assert client.get("/api/auth/me", headers=h).status_code == 200


def test_junior_sees_own_department_only(client, people, db):
    refs = {}
    for dept in ("D001", "D002"):
        refs[dept] = f"GRV-V6-{uuid.uuid4().hex[:8].upper()}"
        db.add(Grievance(reference_no=refs[dept], citizen_id="citizen_0", raw_text="x", department_id=dept,
                         taluka="Nanded", locality="Area", status="TRIAGED"))
    db.commit()
    h = bearer(people[roles.JUNIOR])
    assert client.get(f"/api/grievances/{refs['D001']}", headers=h).status_code == 200
    assert client.get(f"/api/grievances/{refs['D002']}", headers=h).status_code in (403, 404)
    name = f"v6_nodept_{uuid.uuid4().hex[:8]}"
    junior_without_department(name, PW)
    blocked = bearer(db.query(User).filter(User.username == name).one())
    assert client.get("/api/grievances", headers=blocked).status_code == 403


# ---------------------------------------------------------------- pages
@pytest.mark.parametrize("portal,title", [("junior", "Junior Officer"), ("senior", "Senior Officer"), ("admin", "Admin")])
def test_staff_pages(client, portal, title):
    r = client.get(f"/{portal}")
    assert f"<title>Shikayat Sarathi — {title} Desk</title>" in r.text and f'data-portal="{portal}"' in r.text
    assert "Content-Security-Policy" in r.headers and r.headers["cache-control"] == "no-cache"


@pytest.mark.parametrize("path", ["/officer", "/staff"])
def test_chooser(client, path):
    r = client.get(path)
    assert 'href="/junior"' in r.text and 'href="/senior"' in r.text and "Content-Security-Policy" in r.headers


# ---------------------------------------------------------------- migration
def alembic(url, *args):
    r = subprocess.run([sys.executable, "-m", "alembic", *args], cwd=ROOT, capture_output=True, text=True,
                       env={**os.environ, "DATABASE_URL": url})
    assert r.returncode == 0, r.stderr


def test_migration_up_and_down_with_old_roles(tmp_path):
    path = tmp_path / "old.db"
    url = f"sqlite:///{path}"
    alembic(url, "upgrade", "f4f8d2a3c106")
    old = [("o", "OFFICER"), ("s", "SUPERVISOR"), ("so", "SENIOR_OFFICER"), ("c", "CITIZEN"), ("a", "ADMIN")]

    def query(sql, rows=None):
        con = sqlite3.connect(path)
        try:
            if rows:
                con.executemany(sql, rows)
                con.commit()
            return con.execute("SELECT username, role FROM users").fetchall(), \
                [c[1] for c in con.execute("PRAGMA table_info(users)")]
        finally:
            con.close()

    insert = "INSERT INTO users (username, full_name, password_hash, role, is_active) VALUES (?, '', 'x', ?, 1)"
    _, cols = query(insert, old)
    assert "reports_to" not in cols
    for _ in range(2):                                       # up, down, and up and down again
        alembic(url, "upgrade", "head")
        rows, cols = query(insert)
        assert dict(rows) == {"o": "JUNIOR", "s": "SENIOR", "so": "SENIOR", "c": "CITIZEN", "a": "ADMIN"}
        assert "reports_to" in cols
        alembic(url, "downgrade", "f4f8d2a3c106")
        rows, cols = query(insert)
        assert dict(rows) == dict(old) and "reports_to" not in cols
