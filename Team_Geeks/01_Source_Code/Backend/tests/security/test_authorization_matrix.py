"""Table-driven authorization matrix built from tests/security/route_matrix.py (fail-closed)."""
import re
import pytest
from fastapi.testclient import TestClient

from app.main import app
from tests.security.route_matrix import ROUTES
from tests.security.conftest_world import World

ACTORS = ["anonymous", "citizenA", "citizenB", "officerX", "officerY", "officerNoDept", "admin"]
STAFF_ACTORS = {"officerX", "officerY", "admin"}


def _live_routes():
    def flat(rs):
        for r in rs:
            if hasattr(r, "effective_route_contexts"):
                yield from flat(list(r.effective_route_contexts()))
            else:
                yield r
    out = {}
    for r in flat(app.routes):
        path = getattr(r, "path", "")
        if not path:
            continue
        for m in (getattr(r, "methods", None) or {"MOUNT"}) - {"HEAD", "OPTIONS"}:
            out[(m, path)] = r
    return out


def test_every_route_is_classified_and_nothing_stale():
    """Fail-closed: a new route must be added to route_matrix.py (with its auth class) or this test fails."""
    live = set(_live_routes())
    listed = {(m, r["path"]) for r in ROUTES for m in r["method"].split(",")}
    assert live - listed == set(), f"unclassified routes: {sorted(live - listed)}"
    assert listed - live == set(), f"classified but gone: {sorted(listed - live)}"


def test_declared_auth_matches_real_dependencies():
    from app.core import security
    live = _live_routes()
    for r in ROUTES:
        if r["kind"] != "api" or r["auth"].startswith("manual"):
            continue
        m = r["method"].split(",")[0]
        route = live[(m, r["path"])]
        names, roles = [], None

        def walk(dep):
            nonlocal roles
            for d in dep.dependencies:
                names.append(getattr(d.call, "__name__", ""))
                roles = getattr(d.call, "allowed_roles", roles)
                walk(d)
        walk(route.dependant)
        actual = ("roles:" + "/".join(roles)) if roles else "case_viewer" if "current_case_viewer" in names else \
                 "any_user" if "get_current_user" in names else "none"
        assert actual == r["auth"], f'{m} {r["path"]}: declared {r["auth"]}, actual {actual}'


@pytest.fixture(scope="module")
def world():
    with TestClient(app) as c:
        yield World(c)


def _fill(path, w):
    path = re.sub(r"\{(ref_no|ref|reference_no)\}", w.ref, path)
    path = re.sub(r"\{action\}", "summary", path)
    return re.sub(r"\{[a-z_]+\}", "999999", path)


API = [(m, r) for r in ROUTES if r["kind"] == "api" for m in r["method"].split(",")]
FLAGGED = {(m, r["path"]) for r in ROUTES if r.get("flag") for m in r["method"].split(",")}
FLAGS = ["AGENTS_ENABLED", "AGENT_ASSESSOR_ENABLED", "AGENT_DUPLICATE_ENABLED", "QUEUE_RANKING_ENABLED",
         "POLICY_VERSIONS_ENABLED", "SILENT_CITIZEN_ENABLED", "PUBLIC_MAP_ENABLED", "MULTI_CATEGORY_ENABLED",
         "TASK_ROUTING_ENABLED", "POLICY_APPLY_ENABLED", "POLICY_FIELDS_ENABLED", "RECURRING_HOTSPOTS_ENABLED"]
CASES = [(m, r["path"], r["auth"], a, fl) for m, r in API for a in ACTORS for fl in (("off", "on") if (m, r["path"]) in FLAGGED else ("off",))]


@pytest.mark.parametrize("method,path,auth,actor,flags", CASES, ids=[f"{m} {p} [{a}] flags-{fl}" for m, p, _, a, fl in CASES])
def test_role_matrix(world, monkeypatch, method, path, auth, actor, flags):
    if flags == "on":
        from app.core.config import settings
        for f in FLAGS:
            monkeypatch.setattr(settings, f, True)
    elif (method, path) in FLAGGED:
        from app.core.config import settings
        for f in FLAGS:
            monkeypatch.setattr(settings, f, False)
    if auth.startswith("manual"):
        pytest.skip("handler authenticates through ports; unwired, covered in test_manual_auth_routes")
    if path in ("/api/auth/login", "/api/auth/register", "/api/auth/login/verify", "/api/auth/login/resend"):
        pytest.skip("credential endpoints are covered by test_core_hardening")
    if method == "POST" and path in ("/api/auth/logout", "/api/auth/logout-all", "/api/auth/change-password"):
        pytest.skip("they end the caller's sessions, which would break the shared actors; see test_session_routes")
    w = world
    r = w.c.request(method, _fill(path, w), headers=w.actors[actor])
    s = r.status_code
    if (method, path) in FLAGGED and flags == "off":
        assert s == 404, (s, r.text[:100])          # a switched-off feature answers 404 to everyone and leaks nothing
        return
    if auth == "none":
        assert s not in (401, 403), (s, r.text[:100])
        return
    if actor == "anonymous":
        assert s == 401, (s, r.text[:100])
        return
    if actor == "officerNoDept":
        assert s in (401, 403) if auth != "any_user" else s != 401, (s, r.text[:100])
        if auth.startswith("roles:") and "JUNIOR" in auth or auth == "case_viewer":
            assert s == 403
        return
    if auth.startswith("roles:"):
        allowed = set(auth[6:].split("/"))
        role = {"citizenA": "CITIZEN", "citizenB": "CITIZEN", "officerX": "JUNIOR", "officerY": "JUNIOR", "admin": "ADMIN"}[actor]
        if role in allowed:
            if role == "JUNIOR" and method == "POST" and path in (
                "/api/grievances/{ref_no}/tasks", "/api/tasks/{task_id}/cancel",
                "/api/tasks/{task_id}/share", "/api/tasks/{task_id}/forward", "/api/tasks/{task_id}/depend"
            ):
                assert s == 403, (s, r.text[:100])
            else:
                assert s not in (401, 403), (s, r.text[:100])
        else:
            assert s == 403, (s, r.text[:100])
    else:                                   # any_user / case_viewer
        assert s != 401 and s != 403 or (auth == "case_viewer" and s == 403 and actor == "officerNoDept"), (s, r.text[:100])


def test_manual_auth_routes_are_closed_in_this_build(world):
    """copilot/insight check the caller through ports that nothing wires up: everyone gets 404, nobody gets data."""
    w = world
    for m, p in (("POST", f"/api/agents/copilot/{w.ref}/summary"), ("POST", "/api/agents/insight/ask"), ("GET", "/api/agents/insight/questions")):
        for a in ACTORS:
            r = w.c.request(m, p, json={"question": "x"} if "ask" in p else None, headers=w.actors[a])
            assert r.status_code in (404, 401, 403), (m, p, a, r.status_code)
            assert w.ref not in r.text
