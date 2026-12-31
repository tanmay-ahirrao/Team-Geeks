"""
Contract conformance (PRD section 3, M6). The same file runs against the fakes (default) and the real platform:

    pytest tests/agents/test_contract_conformance.py                       # fakes
    AGENTS_CONFORMANCE=real pytest tests/agents/test_contract_conformance.py   # Track A runtime

NOTE: written from Appendix A and Track A's text because the official 22-test file (agents_contracts_v1.zip) was not
available. It is a reconstruction: the count is not 22 and nothing here claims to be the official suite.
"""
import os
from datetime import timedelta

import pytest

from app.agents.contracts import AgentDef, AgentOutcome, Autonomy, Budget, ModelUnavailable, ToolResult, ToolSpec

REAL = os.environ.get("AGENTS_CONFORMANCE", "fakes").lower() == "real"
if REAL:
    from app.agents.runtime import factories as P
    from app.agents.runtime.util import utcnow
    from app.db.session import init_db
    init_db()
else:
    from app.agents import fakes as P
    from datetime import datetime, timezone

    def utcnow():
        return datetime.now(timezone.utc).replace(tzinfo=None)

OBJ = {"type": "object", "properties": {"n": {"type": "integer", "minimum": 1}}, "required": ["n"], "additionalProperties": False}
FREE = {"type": "object", "properties": {"text": {"type": "string"}, "reference_no": {"type": "string"}}}


def _spec(name, level=Autonomy.L1_ACT_NOTIFY, read_only=False, sens=False, citizen=False, schema=None, fn=None):
    return ToolSpec(name=name, description="t", args_schema=schema or FREE, level=level, read_only=read_only,
                    fn=fn or (lambda ctx, a: ToolResult(ok=True, data={"ran": 1})), allowed_when_sensitive=sens, citizen_facing=citizen)


def _agent(*specs):
    return AgentDef(name="t_agent", version="1.0", subscribes=("case.created",), handler=lambda c, e: AgentOutcome("done", "x"), tools=tuple(specs))


def _ctx(specs, case=None, **kw):
    reg = P.make_registry()
    for s in specs:
        reg.register(s)
    return P.make_context(registry=reg, case=case, agent=_agent(*specs), **kw), reg


# ---- event bus ---------------------------------------------------------------------------------------------
def test_bus_dedupe_and_claim_complete():
    bus = P.make_bus()
    key = f"k:{os.urandom(4).hex()}"
    first = bus.publish("conf.test", "GRV-X", {"a": 1}, key)
    assert first is not None and bus.publish("conf.test", "GRV-X", {"a": 1}, key) is None
    got = [e for e in bus.claim(["conf.test"], limit=50) if e.id == first]
    assert len(got) == 1 and got[0].payload == {"a": 1} and got[0].dedupe_key == key
    assert not [e for e in bus.claim(["conf.test"], limit=50) if e.id == first]      # claimed: not handed out twice
    bus.complete(first)


def test_bus_claim_filters_types():
    bus = P.make_bus()
    a = bus.publish("conf.a", None, {}, f"a:{os.urandom(4).hex()}")
    assert [e for e in bus.claim(["conf.other"], limit=50) if e.id == a] == []
    assert [e for e in bus.claim(["conf.a"], limit=50) if e.id == a]


def test_bus_fail_retries_later_then_dead_letters_after_five_attempts():
    bus = P.make_bus()
    eid = bus.publish("conf.retry", None, {}, f"r:{os.urandom(4).hex()}")
    now = utcnow()
    for attempt in range(1, 6):
        got = [e for e in bus.claim(["conf.retry"], limit=50, now=now) if e.id == eid]
        assert got, f"attempt {attempt} should be claimable"
        bus.fail(eid, "boom", retry_in_s=1)
        if attempt == 1:
            assert not [e for e in bus.claim(["conf.retry"], limit=50, now=now) if e.id == eid]   # back-off: not yet
        now = now + timedelta(days=1)
    assert not [e for e in bus.claim(["conf.retry"], limit=50, now=now) if e.id == eid]           # dead


# ---- registry ----------------------------------------------------------------------------------------------
def test_registry_refuses_l3_and_duplicates():
    reg = P.make_registry()
    with pytest.raises(ValueError):
        reg.register(_spec("l3_tool", level=Autonomy.L3_FREE))
    reg.register(_spec("dup_tool"))
    with pytest.raises(ValueError):
        reg.register(_spec("dup_tool"))
    assert "dup_tool" in reg.names() and reg.get("nope_tool") is None


# ---- the guard ---------------------------------------------------------------------------------------------
def test_unknown_tool_and_allow_list():
    ctx, reg = _ctx([_spec("own_tool")])
    reg.register(_spec("other_tool"))                                    # registered, but not in this agent's tools
    assert ctx.call_tool("missing_tool", {}).error == "unknown_tool"
    assert ctx.call_tool("other_tool", {}).error == "unknown_tool"
    assert ctx.call_tool("own_tool", {}).ok


def test_invalid_args_refused_before_running():
    ran = []
    ctx, _ = _ctx([_spec("typed_tool", schema=OBJ, fn=lambda c, a: ran.append(1) or ToolResult(ok=True))])
    assert ctx.call_tool("typed_tool", {"n": "x"}).error == "invalid_args"
    assert ctx.call_tool("typed_tool", {"n": 1, "extra": 1}).error == "invalid_args"
    assert not ran and ctx.call_tool("typed_tool", {"n": 2}).ok and ran


def test_budget_exhausted_is_an_outcome_not_an_exception():
    ctx, _ = _ctx([_spec("any_tool")], budget=Budget(max_steps=2))
    assert ctx.call_tool("any_tool", {}).ok and ctx.call_tool("any_tool", {}).ok
    assert ctx.call_tool("any_tool", {}).error == "budget_exhausted"


def test_sensitive_case_blocks_tools_that_do_not_declare_it():
    case = P.make_case(sensitive=True)
    assert case.sensitive and case.text is None
    ctx, _ = _ctx([_spec("plain_tool"), _spec("safe_tool", read_only=True, level=Autonomy.L0_SUGGEST, sens=True)], case=case)
    assert ctx.call_tool("plain_tool", {}).error == "sensitive_case"
    assert ctx.call_tool("safe_tool", {}).ok


def test_args_naming_a_sensitive_case_are_blocked_too():
    sens, normal = P.make_case(sensitive=True), P.make_case()
    ctx, _ = _ctx([_spec("plain_tool")], case=normal, known_cases={sens.reference_no: sens, normal.reference_no: normal})
    assert ctx.call_tool("plain_tool", {"reference_no": sens.reference_no}).error == "sensitive_case"
    assert ctx.call_tool("plain_tool", {"reference_no": normal.reference_no}).ok


def test_fact_check_on_citizen_facing_tools():
    case = P.make_case()
    ref = case.reference_no
    ctx, _ = _ctx([_spec("say_tool", citizen=True)], case=case, budget=Budget(max_steps=20))
    assert ctx.call_tool("say_tool", {"text": f"Update on {ref}: your complaint is being handled."}).ok
    assert ctx.call_tool("say_tool", {"text": f"Update on {ref}: we will fix it tomorrow."}).error == "fact_check_failed"
    assert ctx.call_tool("say_tool", {"text": f"Update on {ref}: it was opened 987 days ago."}).error == "fact_check_failed"
    assert ctx.call_tool("say_tool", {"text": "Update on GRV-1999-ZZZZZZ: ok."}).error == "fact_check_failed"
    assert ctx.call_tool("say_tool", {"text": "तुमची तक्रार उद्या सोडवली जाईल."}).error == "fact_check_failed"
    assert ctx.call_tool("say_tool", {}).error in ("fact_check_failed", "invalid_args")


def test_l2_queues_and_does_not_run():
    ran = []
    case = P.make_case()
    ctx, _ = _ctx([_spec("risky_tool", level=Autonomy.L2_APPROVAL, fn=lambda c, a: ran.append(1) or ToolResult(ok=True))], case=case)
    res = ctx.call_tool("risky_tool", {"text": "x"})
    assert not res.ok and res.error == "queued_for_approval" and isinstance(res.approval_id, int) and not ran


def test_l1_runs_and_returns_the_tool_result():
    ctx, _ = _ctx([_spec("act_tool", fn=lambda c, a: ToolResult(ok=True, data={"v": 7}))], case=P.make_case())
    r = ctx.call_tool("act_tool", {})
    assert r.ok and r.data == {"v": 7}


def test_a_raising_tool_becomes_a_refusal_without_text():
    def boom(c, a):
        raise RuntimeError("secret complaint text")
    ctx, _ = _ctx([_spec("boom_tool", fn=boom)], case=P.make_case())
    r = ctx.call_tool("boom_tool", {})
    assert not r.ok and "secret" not in (r.error or "")


def test_shared_read_only_tools_are_callable_by_any_agent():
    reg = P.make_registry()
    reg.register(_spec("shared_read", read_only=True, level=Autonomy.L0_SUGGEST))
    ctx = P.make_context(registry=reg, agent=_agent(), shared_tools=["shared_read"], case=P.make_case())
    assert ctx.call_tool("shared_read", {}).ok


# ---- context fields ----------------------------------------------------------------------------------------
def test_actor_format_and_trace_and_budget_defaults():
    ctx, _ = _ctx([_spec("any_tool")], case=P.make_case())
    assert ctx.actor == "AI_AGENT:t_agent" and ctx.budget.max_steps == 6 and ctx.budget.max_model_calls == 3
    ctx.trace.span("x", {"tool": "t"}, {"ok": True})


def test_model_calls_are_counted_against_the_budget():
    model = P.ScriptedModel([{"a": 1}] * 5) if not REAL else None
    if REAL:
        pytest.skip("scripted model is a fakes-only helper; real-model budget is covered in tests/agents/runtime")
    ctx = P.make_context(model=model, budget=Budget(max_model_calls=2))
    schema = {"type": "object"}
    assert ctx.model.complete_json(system="s", user={}, schema=schema) == {"a": 1}
    assert ctx.model.complete_json(system="s", user={}, schema=schema) == {"a": 1}
    with pytest.raises(ModelUnavailable):
        ctx.model.complete_json(system="s", user={}, schema=schema)


def test_make_case_sensitive_has_no_text_and_reduced_facts():
    c = P.make_case(sensitive=True)
    assert c.text is None and c.sensitive and "officer_name" not in c.facts and c.facts["reference_no"] == c.reference_no
