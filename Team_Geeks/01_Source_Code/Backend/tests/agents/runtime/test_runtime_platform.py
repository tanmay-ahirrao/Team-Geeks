"""Track A acceptance tests (real runtime, real sqlite test DB, scripted/no model). Nothing here calls a live model."""
import json
import threading
import uuid
from datetime import datetime, timedelta, timezone

import pytest

from app.agents.contracts import AgentDef, AgentOutcome, Autonomy, ToolResult, ToolSpec
from app.agents.runtime import detectors, worker
from app.agents.runtime.bus import DbEventBus
from app.agents.runtime.models import AgEvent, AgPending, AgRun
from app.agents.runtime.poller import run_pending
from app.agents.runtime.util import utcnow
from app.core.config import settings
from app.db.models import ApprovalRequest, AuditLog, Category, Department, Grievance, StatusHistory
from app.db.session import SessionLocal, init_db
from app.services.autonomy import resolve_approval_request

init_db()
FREE = {"type": "object", "properties": {"text": {"type": "string"}, "target_department_id": {"type": "string"},
                                         "extra_days": {"type": "integer"}, "reason": {"type": "string"}}}


def _case(status="IN_PROGRESS", sensitive=False, text=None, created_hours_ago=1, due_in_hours=48, assigned="R. Kulkarni"):
    db = SessionLocal()
    try:
        cat = db.query(Category).filter(Category.category_id == "C001").first()
        ref = f"GRV-2026-{uuid.uuid4().hex[:6].upper()}"
        created = utcnow() - timedelta(hours=created_hours_ago)
        g = Grievance(reference_no=ref, citizen_id="citizen_x", raw_text=text or f"Broken pipe near the school {uuid.uuid4().hex}",
                      language="English", category_id="C001", department_id=cat.responsible_department_id, status=status,
                      priority="MEDIUM", created_at=created, updated_at=created, due_date=utcnow() + timedelta(hours=due_in_hours),
                      assigned_to=assigned, identity_mask=sensitive, policy_verdict="SENSITIVE_HOLD" if sensitive else "AUTO_HANDLE")
        db.add(g)
        db.commit()
        return ref
    finally:
        db.close()


def _agent(name, subs, handler, tools=(), flag="AGENT_CASE_MANAGER_ENABLED"):
    return AgentDef(name=name, version="1.0", subscribes=tuple(subs), handler=handler, tools=tuple(tools), flag=flag)


def _on(agent):
    return True


@pytest.fixture(autouse=True)
def _clean_events():
    db = SessionLocal()
    db.query(AgEvent).delete()
    db.query(AgRun).delete()
    db.query(AgPending).delete()
    db.commit()
    db.close()
    yield


def test_handler_that_raises_does_not_stop_the_worker_then_dead_letters():
    def bad(ctx, ev):
        raise RuntimeError("complaint text must not leak")
    calls = []

    def good(ctx, ev):
        calls.append(ev.id)
        return AgentOutcome("done", "ok")
    ref = _case()
    bus = DbEventBus(SessionLocal)
    eid = bus.publish("unit.boom", ref, {}, f"unit.boom:{ref}")
    gid = bus.publish("unit.fine", ref, {}, f"unit.fine:{ref}")
    agents = [_agent("boom_agent", ["unit.boom"], bad), _agent("fine_agent", ["unit.fine"], good)]
    now = utcnow()
    for i in range(5):
        stats = worker.run_once(now=now + timedelta(days=i), agents=agents, enabled_fn=_on, detect=False, bus=bus)
        assert stats["events"] >= 1
    ev = bus.get(eid)
    assert ev["status"] == "DEAD" and ev["attempts"] == 5 and "complaint" not in (ev["error"] or "")
    assert bus.get(gid)["status"] == "DONE" and len(calls) == 1            # the neighbour agent was never affected
    db = SessionLocal()
    runs = db.query(AgRun).filter(AgRun.agent == "boom_agent").all()
    assert len(runs) == 5 and all(r.outcome == "error" for r in runs)
    assert all("complaint text" not in (r.summary or "") for r in runs)     # exception class only, never its message
    db.close()


def test_two_agents_on_one_event_and_retry_does_not_rerun_the_finished_one():
    done_calls, flaky_calls = [], []

    def done(ctx, ev):
        done_calls.append(1)
        return AgentOutcome("done", "ok")

    def flaky(ctx, ev):
        flaky_calls.append(1)
        return AgentOutcome("retry", "later", 1) if len(flaky_calls) == 1 else AgentOutcome("done", "ok")
    ref = _case()
    bus = DbEventBus(SessionLocal)
    eid = bus.publish("unit.multi", ref, {}, f"unit.multi:{ref}")
    agents = [_agent("agent_a", ["unit.multi"], done), _agent("agent_b", ["unit.multi"], flaky)]
    now = utcnow()
    worker.run_once(now=now, agents=agents, enabled_fn=_on, detect=False, bus=bus)
    assert bus.get(eid)["status"] == "PENDING"
    worker.run_once(now=now + timedelta(hours=1), agents=agents, enabled_fn=_on, detect=False, bus=bus)
    assert bus.get(eid)["status"] == "DONE"
    assert len(done_calls) == 1 and len(flaky_calls) == 2


def test_dedupe_1000_repeated_scans_create_no_duplicate_events():
    refs = [_case(created_hours_ago=1) for _ in range(3)]
    bus = DbEventBus(SessionLocal)
    db = SessionLocal()
    now = utcnow()
    first = detectors.run_detectors(db, bus, ["case.created"], now)
    for _ in range(1000):
        again = detectors.run_detectors(db, bus, ["case.created"], now)
        assert again["case.created"] == 0
    db.close()
    d = SessionLocal()
    keys = [k for (k,) in d.query(AgEvent.dedupe_key).filter(AgEvent.type == "case.created").all()]
    d.close()
    assert len(keys) == len(set(keys)) and all(f"case.created:{r}" in keys for r in refs) and first["case.created"] >= 3


def test_burst_of_500_new_cases_no_duplicate_runs_no_lost_events():
    seen = []

    def h(ctx, ev):
        seen.append(ev.reference_no)
        return AgentOutcome("done", "ok")
    db = SessionLocal()
    cat = db.query(Category).filter(Category.category_id == "C001").first()
    refs = []
    for i in range(500):
        ref = f"GRV-2026-Z{i:05d}"
        refs.append(ref)
        db.add(Grievance(reference_no=ref, citizen_id="c", raw_text="pipe", language="English", category_id="C001",
                         department_id=cat.responsible_department_id, status="RECEIVED", created_at=utcnow(), updated_at=utcnow()))
    db.commit()
    db.close()
    bus = DbEventBus(SessionLocal)
    agents = [_agent("burst_agent", ["case.created"], h)]
    old = settings.AGENTS_DETECT_MAX_PER_SCAN
    settings.AGENTS_DETECT_MAX_PER_SCAN = 1000
    try:
        for i in range(120):
            worker.run_once(agents=agents, enabled_fn=_on, detect=(i == 0), bus=bus)
            if len(set(seen)) >= 500 and i > 55:
                break
    finally:
        settings.AGENTS_DETECT_MAX_PER_SCAN = old
    assert set(refs) <= set(seen), "an event was lost"
    mine = [r for r in seen if r.startswith("GRV-2026-Z")]
    assert len(mine) == len(set(mine)) == 500, "a run was duplicated"
    d = SessionLocal()
    assert d.query(AgRun).filter(AgRun.agent == "burst_agent").count() >= 500
    d.close()


def test_two_workers_claiming_at_once_never_share_an_event():
    bus = DbEventBus(SessionLocal)
    ids = {bus.publish("unit.race", None, {}, f"race:{i}:{uuid.uuid4().hex}") for i in range(40)}
    got, lock = [], threading.Lock()

    def work():
        for _ in range(20):
            for e in bus.claim(["unit.race"], limit=3):
                with lock:
                    got.append(e.id)
    ts = [threading.Thread(target=work) for _ in range(4)]
    [t.start() for t in ts]
    [t.join() for t in ts]
    assert sorted(got) == sorted(ids) and len(got) == len(set(got))


def test_stale_claim_is_reclaimed_after_lease_but_not_before():
    bus = DbEventBus(SessionLocal, lease_seconds=60)
    eid = bus.publish("unit.lease", None, {}, f"lease:{uuid.uuid4().hex}")
    now = utcnow()
    assert bus.claim(["unit.lease"], now=now)
    assert not bus.claim(["unit.lease"], now=now + timedelta(seconds=30))
    assert [e.id for e in bus.claim(["unit.lease"], now=now + timedelta(seconds=90))] == [eid]


# ---- L2 bridge ----------------------------------------------------------------------------------------------
def _l2_tool(log):
    def fn(ctx, args):
        log.append(args)
        return ToolResult(ok=True)
    return ToolSpec(name="x_do_thing", description="d", args_schema=FREE, level=Autonomy.L2_APPROVAL, read_only=False, fn=fn)


def _run_agent_calling(tool_name, args, tools, ref):
    out = {}

    def handler(ctx, ev):
        out["res"] = ctx.call_tool(tool_name, args)
        return AgentOutcome("done", "ok")
    agent = _agent("l2_agent", ["unit.l2"], handler, tools)
    bus = DbEventBus(SessionLocal)
    bus.publish("unit.l2", ref, {}, f"unit.l2:{ref}:{uuid.uuid4().hex}")
    worker.run_once(agents=[agent], enabled_fn=_on, detect=False, bus=bus)
    return agent, out["res"]


def test_agent_l2_queues_then_executes_exactly_once_after_approval_even_if_poller_runs_twice_and_never_after_rejection():
    log = []
    tool = _l2_tool(log)
    ref = _case()
    agent, res = _run_agent_calling("x_do_thing", {"text": "hello"}, [tool], ref)
    assert res.error == "queued_for_approval" and res.approval_id and not log          # nothing happened yet
    reg = worker.build_registry([agent])
    for _ in range(2):                                                                  # not approved: still nothing
        run_pending(SessionLocal, reg, {agent.name: agent}, _on, DbEventBus(SessionLocal), None)
    assert not log
    db = SessionLocal()
    req = db.get(ApprovalRequest, res.approval_id)
    assert req.action_type == "agent:x_do_thing" and req.status == "PENDING_APPROVAL" and req.requested_by == "AI_AGENT:l2_agent"
    resolve_approval_request(res.approval_id, True, "OFFICER:test", db)
    db.close()
    totals = [run_pending(SessionLocal, reg, {agent.name: agent}, _on, DbEventBus(SessionLocal), None)["executed"] for _ in range(3)]
    assert sum(totals) == 1 and len(log) == 1 and log[0]["text"] == "hello"
    d = SessionLocal()
    assert d.query(AgPending).filter(AgPending.approval_id == res.approval_id).one().status == "EXECUTED"
    assert d.query(AuditLog).filter(AuditLog.tool_action == "approved:x_do_thing", AuditLog.actor == "AI_SYSTEM", AuditLog.agent_name == "l2_agent").count() == 1
    d.close()

    log2 = []
    tool2 = _l2_tool(log2)
    agent2, res2 = _run_agent_calling("x_do_thing", {"text": "no"}, [tool2], _case())
    d = SessionLocal()
    resolve_approval_request(res2.approval_id, False, "OFFICER:test", d)
    d.close()
    for _ in range(2):
        run_pending(SessionLocal, worker.build_registry([agent2]), {agent2.name: agent2}, _on, DbEventBus(SessionLocal), None)
    assert not log2
    d = SessionLocal()
    assert d.query(AgPending).filter(AgPending.approval_id == res2.approval_id).one().status == "REJECTED"
    d.close()


def test_concurrent_pollers_execute_once():
    log = []
    tool = _l2_tool(log)
    agent, res = _run_agent_calling("x_do_thing", {"text": "race"}, [tool], _case())
    d = SessionLocal()
    resolve_approval_request(res.approval_id, True, "OFFICER:test", d)
    d.close()
    reg = worker.build_registry([agent])
    ts = [threading.Thread(target=lambda: run_pending(SessionLocal, reg, {agent.name: agent}, _on, DbEventBus(SessionLocal), None)) for _ in range(4)]
    [t.start() for t in ts]
    [t.join() for t in ts]
    assert len(log) == 1


def test_native_reroute_and_sla_proposals_use_existing_action_types_and_poller_never_runs_them():
    ran = []
    reroute = ToolSpec(name="cm_propose_reroute", description="d", args_schema=FREE, level=Autonomy.L2_APPROVAL, read_only=False,
                       fn=lambda c, a: ran.append("reroute") or ToolResult(ok=True))
    sla = ToolSpec(name="cm_propose_extend_sla", description="d", args_schema=FREE, level=Autonomy.L2_APPROVAL, read_only=False,
                   fn=lambda c, a: ran.append("sla") or ToolResult(ok=True))
    db = SessionLocal()
    target = [d.department_id for d in db.query(Department).all()][1]
    ref = _case()
    g = db.query(Grievance).filter(Grievance.reference_no == ref).first()
    if g.department_id == target:
        target = [d.department_id for d in db.query(Department).all()][0]
    due_before = g.due_date
    db.close()
    agent, r1 = _run_agent_calling("cm_propose_reroute", {"target_department_id": target, "reason": "wrong dept"}, [reroute, sla], ref)
    _, r2 = _run_agent_calling("cm_propose_extend_sla", {"extra_days": 3}, [reroute, sla], ref)
    assert r1.error == r2.error == "queued_for_approval"
    db = SessionLocal()
    q1, q2 = db.get(ApprovalRequest, r1.approval_id), db.get(ApprovalRequest, r2.approval_id)
    assert (q1.action_type, json.loads(q1.payload_json)) == ("reroute_department", {"target_department_id": target})
    assert (q2.action_type, json.loads(q2.payload_json)) == ("extend_sla", {"extra_days": 3})
    assert db.query(AgPending).filter(AgPending.approval_id.in_([r1.approval_id, r2.approval_id])).count() == 0
    resolve_approval_request(r1.approval_id, True, "OFFICER:test", db)       # the EXISTING code executes them
    resolve_approval_request(r2.approval_id, True, "OFFICER:test", db)
    g = db.query(Grievance).filter(Grievance.reference_no == ref).first()
    assert g.department_id == target and g.due_date > due_before
    db.close()
    reg = worker.build_registry([agent])
    for _ in range(2):
        assert run_pending(SessionLocal, reg, {agent.name: agent}, _on, DbEventBus(SessionLocal), None)["executed"] == 0
    assert ran == []                                                           # tool bodies never ran: no second execution


def test_native_proposals_reject_bad_payloads_and_dedupe():
    reroute = ToolSpec(name="cm_propose_reroute", description="d", args_schema=FREE, level=Autonomy.L2_APPROVAL, read_only=False,
                       fn=lambda c, a: ToolResult(ok=True))
    ref = _case()
    _, bad = _run_agent_calling("cm_propose_reroute", {"target_department_id": "D999"}, [reroute], ref)
    assert bad.error == "invalid_args"
    db = SessionLocal()
    target = [d.department_id for d in db.query(Department).all() if d.department_id != db.query(Grievance).filter(Grievance.reference_no == ref).first().department_id][0]
    db.close()
    _, a = _run_agent_calling("cm_propose_reroute", {"target_department_id": target}, [reroute], ref)
    _, b = _run_agent_calling("cm_propose_reroute", {"target_department_id": target}, [reroute], ref)
    assert a.approval_id == b.approval_id and b.data.get("deduped")


# ---- redaction ----------------------------------------------------------------------------------------------
def test_sensitive_case_redaction_text_none_no_model_leak_no_span_or_audit_leak():
    secret = "Raju beats his wife every night near Hanuman temple lane " + uuid.uuid4().hex
    ref = _case(sensitive=True, text=secret)
    spans, prompts = [], []

    class Spy:
        def complete_json(self, **kw):
            prompts.append(json.dumps(kw["user"]) + kw["system"])
            return {"ok": True}
    seen = {}

    def handler(ctx, ev):
        seen["case"] = ctx.case
        for name in ("plain_tool", "safe_tool"):
            ctx.call_tool(name, {})
        try:                                                                        # an agent that tries to leak the text anyway
            ctx.model.complete_json(system="s", user={"complaint": secret}, schema={"type": "object"})
        except Exception as e:
            seen["model_err"] = type(e).__name__
        return AgentOutcome("done", "declined")
    plain = ToolSpec(name="plain_tool", description="d", args_schema=FREE, level=Autonomy.L1_ACT_NOTIFY, read_only=False, fn=lambda c, a: ToolResult(ok=True))
    safe = ToolSpec(name="safe_tool", description="d", args_schema=FREE, level=Autonomy.L0_SUGGEST, read_only=True,
                    fn=lambda c, a: ToolResult(ok=True), allowed_when_sensitive=True)
    agent = _agent("red_agent", ["unit.red"], handler, [plain, safe])
    bus = DbEventBus(SessionLocal)
    bus.publish("unit.red", ref, {}, f"unit.red:{ref}")
    worker.run_once(agents=[agent], enabled_fn=_on, detect=False, bus=bus, model=Spy(), tracer_sink=lambda n, i, o: spans.append((n, i, o)))
    assert seen["case"].sensitive and seen["case"].text is None and "officer_name" not in seen["case"].facts
    assert seen["model_err"] == "ModelUnavailable" and not prompts                  # blocked before reaching the model
    blob = json.dumps(spans, default=str)
    assert secret not in blob and "Hanuman" not in blob and "tool_refused" in blob
    db = SessionLocal()
    dump = json.dumps([[r.summary, r.actions_json] for r in db.query(AgRun).all()] +
                      [[a.summary, a.tool_action] for a in db.query(AuditLog).all()] +
                      [[e.payload_json, e.error] for e in db.query(AgEvent).all()], default=str)
    assert secret not in dump and "Hanuman" not in dump
    db.close()


def test_run_record_shape_and_why_never_quotes_the_complaint():
    text = "The water pipe outside the primary school in Vazirabad has burst and floods the road daily"
    ref = _case(text=text)

    def handler(ctx, ev):
        ctx.call_tool("act_tool", {"why": text})                                    # model quoting the complaint
        ctx.call_tool("act_tool", {"why": "No update for 26 h on a high priority case"})
        return AgentOutcome("done", "ok")
    tool = ToolSpec(name="act_tool", description="d", args_schema=FREE, level=Autonomy.L1_ACT_NOTIFY, read_only=False,
                    fn=lambda c, a: ToolResult(ok=True, data={"undo": True}))
    agent = _agent("shape_agent", ["unit.shape"], handler, [tool])
    bus = DbEventBus(SessionLocal)
    bus.publish("unit.shape", ref, {}, f"unit.shape:{ref}")
    worker.run_once(agents=[agent], enabled_fn=_on, detect=False, bus=bus)
    db = SessionLocal()
    run = db.query(AgRun).filter(AgRun.agent == "shape_agent").one()
    acts = json.loads(run.actions_json)
    assert acts[0]["why"] == "" and "burst" not in run.actions_json
    assert acts[1] == {"tool": "act_tool", "level": 1, "outcome": "ok", "why": "No update for 26 h on a high priority case", "undo": True}
    assert run.mode == "fixed" and run.steps == 2 and run.model_calls == 0 and run.outcome == "done"
    audit = db.query(AuditLog).filter(AuditLog.actor == "AI_SYSTEM", AuditLog.agent_name == "shape_agent").all()
    assert len(audit) == 2 and audit[0].agent_name == "shape_agent" and "v1.0" in audit[0].summary and audit[0].trace_id
    db.close()


def test_model_unavailable_is_an_outcome_and_budget_miss_is_not_an_exception():
    def handler(ctx, ev):
        outcomes = []
        for _ in range(5):
            try:
                ctx.model.complete_json(system="s", user={}, schema={"type": "object"})
            except Exception as e:
                outcomes.append(type(e).__name__)
        assert set(outcomes) == {"ModelUnavailable"}
        return AgentOutcome("done", "fallback used")

    class Ok:
        def complete_json(self, **kw):
            return {}
    agent = _agent("fb_agent", ["unit.fb"], handler)
    bus = DbEventBus(SessionLocal)
    bus.publish("unit.fb", None, {}, f"unit.fb:{uuid.uuid4().hex}")
    worker.run_once(agents=[agent], enabled_fn=_on, detect=False, bus=bus, model=Ok())
    db = SessionLocal()
    run = db.query(AgRun).filter(AgRun.agent == "fb_agent").one()
    assert run.outcome == "done" and run.model_calls == 3 and run.mode == "fallback"
    db.close()


# ---- flags: model off / flags off means v21 -------------------------------------------------------------------
def test_flags_off_publish_nothing_and_run_nothing():
    ran = []
    agent = _agent("off_agent", ["case.created"], lambda c, e: ran.append(1) or AgentOutcome("done", "x"))
    _case()
    assert settings.AGENTS_ENABLED is False
    stats = worker.run_once(agents=[agent])                      # default enabled_fn reads the real flags: all OFF
    assert stats == {"events": 0, "runs": 0, "detected": {}, "approved": {}} and not ran
    d = SessionLocal()
    assert d.query(AgEvent).count() == 0
    d.close()


def test_agent_without_a_flag_never_runs(monkeypatch):
    monkeypatch.setattr(settings, "AGENTS_ENABLED", True)
    assert worker.agent_enabled(_agent("noflag", ["case.created"], lambda c, e: None, flag="")) is False
    monkeypatch.setattr(settings, "AGENT_CASE_MANAGER_ENABLED", True)
    assert worker.agent_enabled(_agent("flagged", ["case.created"], lambda c, e: None)) is True
    monkeypatch.setattr(settings, "AGENTS_ENABLED", False)
    assert worker.agent_enabled(_agent("flagged", ["case.created"], lambda c, e: None)) is False


# ---- detectors ----------------------------------------------------------------------------------------------
def test_detectors_publish_expected_events_and_payloads():
    stale = _case(created_hours_ago=30)
    fresh = _case(created_hours_ago=2)
    breached = _case(due_in_hours=-5)
    noresp = _case(status="IN_PROGRESS", created_hours_ago=60)
    resolved = _case(status="RESOLVED", created_hours_ago=5)
    disputed = _case(status="DISPUTED_REOPENED", created_hours_ago=5)
    db = SessionLocal()
    db.add(StatusHistory(grievance_id=disputed, from_status="RESOLVED", to_status="DISPUTED_REOPENED", actor="citizen"))
    db.commit()
    bus = DbEventBus(SessionLocal)
    types = ["case.stale", "sla.breached", "dept.no_response", "case.resolved", "case.disputed", "digest.due", "redteam.nightly"]
    now = utcnow()
    out = detectors.run_detectors(db, bus, types, now)
    assert set(out) == set(types)
    rows = {(e.type, e.reference_no): json.loads(e.payload_json) for e in db.query(AgEvent).all()}
    assert rows[("case.stale", stale)]["hours"] >= 29 and ("case.stale", fresh) not in rows
    assert rows[("sla.breached", breached)]["hours_over"] >= 4
    assert ("dept.no_response", noresp) in rows and ("dept.no_response", fresh) not in rows
    assert ("case.resolved", resolved) in rows and rows[("case.disputed", disputed)] == {"count": 1}
    keys = {e.dedupe_key for e in db.query(AgEvent).all()}
    y, w, _ = now.isocalendar()
    assert f"digest:{y}-{w:02d}" in keys and f"redteam:{now:%Y-%m-%d}" in keys and f"case.stale:{stale}:{now:%Y-%m-%d}" in keys
    again = detectors.run_detectors(db, bus, types, now)
    assert sum(again.values()) == 0
    only = detectors.run_detectors(db, bus, ["case.created"], now)               # unrequested types are never scanned
    assert set(only) == {"case.created"}
    db.close()
