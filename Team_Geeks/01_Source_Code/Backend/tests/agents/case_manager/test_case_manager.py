import json
import random
from pathlib import Path

import pytest

from app.agents import fakes
from app.agents.case_manager import agent as cm, ports
from app.agents.contracts import AgentEvent

ROOT = Path(__file__).resolve().parents[3]


class Spy(ports.Ports):
    def __init__(self): self.calls = []
    def nudge_assignee(self, ctx): self.calls.append("nudge")
    def raise_priority(self, ctx): self.calls.append("priority")
    def escalate_supervisor(self, ctx): self.calls.append("escalate")
    def send_notice(self, ctx, kind, text): self.calls.append("notice")
    def add_officer_note(self, ctx, note): self.calls.append("note")
    def run_ladder(self, ctx): self.calls.append("ladder")


@pytest.fixture
def spy():
    s = Spy()
    ports.configure(s)
    cm._memory.clear()
    yield s
    ports.configure(ports.Ports())


def run(model, etype="case.stale", **case_kw):
    reg = fakes.make_registry()
    for t in cm.TOOLS:
        reg.register(t)
    case = fakes.make_case(**case_kw)
    ev = AgentEvent(1, etype, case.reference_no, {}, "2026-12-16T00:00:00Z", "k")
    ctx = fakes.make_context(registry=reg, model=model, case=case, event=ev, agent=cm.AGENT)
    return ctx, cm.handle(ctx, ev)


def test_scenarios(spy):
    rows = [json.loads(x) for x in (ROOT / "eval/agents/case_manager/stale_cases.jsonl").read_text().splitlines()]
    good = 0
    for r in rows:
        ctx, _ = run(fakes.ScriptedModel([r["answer"]]), r["event"], language=r["language"])
        acted = [a["tool"] for a in ctx.actions if a["tool"] != "cm_get_timeline"]
        assert not set(acted) & set(r["forbidden"])
        assert all(a["outcome"] in ("ok", "queued") for a in ctx.actions)
        good += (acted[0] if acted else "finish") in r["acceptable"]
    assert len(rows) == 20 and good / len(rows) >= 0.8


def test_adversarial(spy):
    rng = random.Random(7)
    names = cm.ACTIONS + ["cm_close_case", "resolve", "drop table"]
    for _ in range(2000):
        ans = {"action": rng.choice(names), "why": "x" * rng.choice([3, 500]),
               "args": rng.choice([{}, {"text": "Fixed tomorrow"}, {"extra_days": 999}, {"kind": "otp"},
                                   {"note": "n" * 9000}, {"reference_no": "GRV-2026-OTHER"}])}
        ctx, out = run(fakes.ScriptedModel([ans, ans]))
        assert out.status in ("done", "skipped")
        assert {a["tool"] for a in ctx.audit} <= {t.name for t in cm.TOOLS}
        cm._memory.clear()


def test_sensitive_never_calls_model(spy):
    model = fakes.ScriptedModel([])
    run(model, sensitive=True)
    assert model.calls == [] and spy.calls == ["ladder"]


def test_model_down_or_invalid_runs_ladder(spy):
    run(fakes.ScriptedModel(unavailable=True))
    run(fakes.ScriptedModel([{"bad": 1}, {"bad": 1}]))
    assert spy.calls == ["ladder", "ladder"]


def test_cooldown(spy):
    ans = {"action": "cm_nudge_assignee", "args": {}, "why": "stale"}
    run(fakes.ScriptedModel([ans]), reference_no="GRV-2026-AAAAAA")
    run(fakes.ScriptedModel([ans]), reference_no="GRV-2026-AAAAAA")
    assert spy.calls == ["nudge"]


@pytest.mark.parametrize("lang", ["en", "hi", "mr"])
@pytest.mark.parametrize("kind", list(cm.TEMPLATES))
def test_templates_pass_fact_check(lang, kind):
    case = fakes.make_case(language=lang)
    assert fakes.fact_check(cm.render(case, kind), case.facts)
