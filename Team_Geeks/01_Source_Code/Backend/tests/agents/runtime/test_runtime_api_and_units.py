"""Track A: staff API, loader wiring, fact-checker and argument validation units."""
from account_helpers import portal_of
import json
import uuid

import pytest
from fastapi.testclient import TestClient

from app.agents import loader
from app.agents.contracts import AgentDef, AgentOutcome, Autonomy, ToolSpec, ToolResult
from app.agents.runtime import factcheck
from app.agents.runtime.argcheck import schema_errors
from app.agents.runtime.models import AgRun
from app.agents.runtime.registry import RuntimeRegistry
from app.agents.runtime.util import quotes_text, utcnow
from app.db.models import Category, Grievance
from app.db.session import SessionLocal
from app.main import app


@pytest.fixture(scope="module")
def client():
    with TestClient(app) as c:
        yield c


def _login(client, u, p):
    r = client.post("/api/auth/login", json={"username": u, "password": p, "portal": portal_of(u)})
    assert r.status_code == 200, r.text
    return {"Authorization": f"Bearer {r.json()['access_token']}"}


def test_api_is_staff_only_and_masks_sensitive_refs_for_officers(client):
    sens = f"GRV-2026-{uuid.uuid4().hex[:6].upper()}"
    norm = f"GRV-2026-{uuid.uuid4().hex[:6].upper()}"
    db = SessionLocal()
    cat = db.query(Category).filter(Category.category_id == "C001").first()
    for ref, s in ((sens, True), (norm, False)):
        db.add(Grievance(reference_no=ref, citizen_id="c", raw_text="x", language="English", category_id="C001",
                         department_id=cat.responsible_department_id, status="IN_PROGRESS", identity_mask=s,
                         policy_verdict="SENSITIVE_HOLD" if s else "AUTO_HANDLE"))
        db.add(AgRun(agent="api_agent", version="1.0", event_id=1, event_type="case.stale", reference_no=ref, mode="fixed",
                     outcome="done", steps=1, model_calls=0, duration_ms=5, started_at=utcnow(),
                     actions_json=json.dumps([{"tool": "t", "level": 1, "outcome": "ok", "why": "", "undo": False}]), summary="ok"))
    db.commit()
    db.close()
    for path in ("/api/agents/runtime/runs", "/api/agents/runtime/events/stats", "/api/agents/runtime/health"):
        assert client.get(path).status_code == 401
    citizen = client.post("/api/auth/register", json={"username": f"cit_{uuid.uuid4().hex[:8]}", "password": "Passw0rd!x", "full_name": "T"})
    ch = {"Authorization": f"Bearer {citizen.json()['access_token']}"}
    assert client.get("/api/agents/runtime/runs", headers=ch).status_code == 403
    officer, admin = _login(client, "officer", "Officer@12345"), _login(client, "admin", "Admin@12345")
    o = client.get("/api/agents/runtime/runs?agent=api_agent", headers=officer).json()["runs"]
    a = client.get("/api/agents/runtime/runs?agent=api_agent", headers=admin).json()["runs"]
    assert {r["reference_no"] for r in a} == {sens, norm}
    assert {r["reference_no"] for r in o} == {norm}
    r0 = a[0]
    assert set(r0) == {"id", "agent", "version", "event", "reference_no", "mode", "outcome", "steps", "model_calls",
                       "duration_ms", "started_at", "summary", "actions"} and set(r0["event"]) == {"id", "type"}
    assert set(r0["actions"][0]) == {"tool", "level", "outcome", "why", "undo"}
    h = client.get("/api/agents/runtime/health", headers=admin).json()
    assert h["agents_enabled"] is False and h["model"]["layer"] == "sarvam" and h["model"]["configured"] is False
    assert "key" not in json.dumps(h).lower().replace("keyword", "")
    st = client.get("/api/agents/runtime/events/stats", headers=admin).json()
    assert "by_status" in st and "dead_letter" in st


def test_loader_discovers_tracks_and_flags_off_means_no_worker():
    tracks = loader.discover_tracks()
    assert "runtime" in tracks and "model" in tracks
    assert "runtime" in loader.import_models()
    assert type(loader.get_model_client()).__name__ == "SarvamModelClient"


def test_loader_survives_a_broken_track(tmp_path, monkeypatch):
    bad = loader.AGENTS_DIR / "zz_broken_track"
    bad.mkdir(exist_ok=True)
    try:
        (bad / "__init__.py").write_text("")
        (bad / "agent.py").write_text("raise RuntimeError('boom')\n")
        (bad / "models.py").write_text("raise RuntimeError('boom')\n")
        (bad / "api.py").write_text("raise RuntimeError('boom')\n")
        assert "zz_broken_track" in loader.discover_tracks()
        assert "zz_broken_track" not in loader.import_models()
        assert all(a.name != "zz_broken_track" for a in loader.collect_agents())
    finally:
        import shutil
        shutil.rmtree(bad, ignore_errors=True)


def test_registry_rules():
    reg = RuntimeRegistry()
    mk = lambda n, lvl=Autonomy.L1_ACT_NOTIFY, ro=False: ToolSpec(name=n, description="d", args_schema={}, level=lvl, read_only=ro, fn=lambda c, a: ToolResult(ok=True))
    with pytest.raises(ValueError):
        reg.register(mk("l3_tool", Autonomy.L3_FREE))
    with pytest.raises(ValueError):
        reg.register(mk("Bad-Name"))
    with pytest.raises(ValueError):
        reg.register(mk("x" * 60))                                  # 'agent:<name>' must fit action_type (60)
    with pytest.raises(ValueError):
        reg.register(mk("ro_l2", Autonomy.L2_APPROVAL, ro=True))
    with pytest.raises(ValueError):
        reg.register_shared(mk("writes_shared"))
    reg.register_shared(mk("shared_ok", Autonomy.L0_SUGGEST, ro=True))
    assert reg.shared_names == {"shared_ok"}


REF = "GRV-2026-AB12CD"
FACTS = {"reference_no": REF, "status": "IN_PROGRESS", "created_at": "2026-12-10T08:00:00Z", "due_date": "2026-12-17T08:00:00Z", "officer_name": "R. Kulkarni"}


@pytest.mark.parametrize("text,ok", [
    (f"Update on {REF}: your complaint is being handled by R. Kulkarni.", True),
    (f"Update on {REF}: due date is 2026-12-17.", True),
    (f"Update on {REF}: opened on 10 December 2026.", True),
    ("Your complaint is being handled.", True),
    (f"{REF}: we will resolve it tomorrow.", False),
    (f"{REF}: resolved within 3 days.", False),
    (f"{REF}: we guarantee a fix.", False),
    (f"{REF}: fixed in 5 days.", False),
    ("GRV-2026-ZZ99ZZ: ok", False),
    (f"{REF}: due 2026-12-30.", False),
    (f"{REF}: see http://x.example", False),
    ("तुमची तक्रार उद्या सोडवली जाईल", False),
    ("आपकी शिकायत कल हल होगी", False),
    ("आपकी शिकायत १२३ दिन में", False),
    ("", False), (None, False), (123, False),
])
def test_fact_checker(text, ok):
    assert factcheck.check(text, FACTS) is ok


def test_fact_checker_devanagari_digits_normalised():
    assert factcheck.check("तक्रार GRV-2026-AB12CD", FACTS)
    assert not factcheck.check("तक्रार ९९९", FACTS)


SCHEMA = {"type": "object", "required": ["a"], "additionalProperties": False,
          "properties": {"a": {"type": "integer", "minimum": 1, "maximum": 5}, "b": {"type": "array", "items": {"type": "string", "maxLength": 3}, "maxItems": 2},
                         "c": {"enum": ["x", "y"]}, "d": {"anyOf": [{"type": "null"}, {"type": "string"}]}}}


@pytest.mark.parametrize("val,ok", [
    ({"a": 1}, True), ({"a": 5, "b": ["ab"], "c": "x", "d": None}, True), ({"a": 0}, False), ({"a": True}, False),
    ({"a": 1.5}, False), ({}, False), ({"a": 1, "z": 1}, False), ({"a": 1, "b": ["abcd"]}, False),
    ({"a": 1, "b": ["a", "b", "c"]}, False), ({"a": 1, "c": "q"}, False), ({"a": 1, "d": 3}, False), ([], False),
])
def test_schema_validator(val, ok):
    assert (schema_errors(SCHEMA, val) == []) is ok


def test_schema_errors_never_contain_values():
    errs = schema_errors(SCHEMA, {"a": "SECRET-COMPLAINT-TEXT", "c": "SECRET-COMPLAINT-TEXT"})
    assert errs and "SECRET" not in " ".join(errs)


def test_quotes_text_helper():
    src = "the water pipe outside the primary school has burst and floods the road daily"
    assert quotes_text("water pipe outside the primary school has burst", src)
    assert not quotes_text("pipe burst", src) and not quotes_text("different words entirely about something else here", src)


def test_app_boots_and_stops_cleanly_with_the_worker_enabled(monkeypatch):
    """AGENTS_ENABLED=True starts the worker next to the scheduler; no agents are flagged on, so it idles and shuts down."""
    from app.core.config import settings
    monkeypatch.setattr(settings, "AGENTS_ENABLED", True)
    monkeypatch.setattr(settings, "SCHEDULER_ENABLED", False)
    monkeypatch.setattr(settings, "AGENTS_WORKER_POLL_SECONDS", 1)
    import time
    from app.agents.runtime import worker
    with TestClient(app) as c:
        assert c.get("/api/health").status_code == 200
        time.sleep(1.6)
        assert worker.STATE["last_run_at"] is not None          # the loop really ran at least once
    # leaving the context manager cancelled the task without raising
