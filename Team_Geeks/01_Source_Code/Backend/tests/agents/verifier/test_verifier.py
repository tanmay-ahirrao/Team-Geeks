import pytest

from app.agents import fakes
from app.agents.contracts import AgentEvent
from app.agents.verifier import agent as cv, ports, rules

PIN = (19.9975, 73.7898)
GOOD = dict(before_hash="0000000000000000", after_hash="ffff0000ffff0000", before_label="road",
            after_label="road", pin=PIN, after_location=PIN, confirmation="CONFIRMED")
KINDS = {"same_scene": ({}, "CONSISTENT"), "different_scene": ({"after_label": "garbage"}, "SUSPICIOUS"),
         "missing_after": ({"after_hash": None}, "INSUFFICIENT"),
         "moved_pin": ({"after_location": (20.02, 73.79)}, "SUSPICIOUS"),
         "duplicate": ({"after_hash": "0000000000000001"}, "SUSPICIOUS")}


@pytest.mark.parametrize("i", range(30))
def test_synthetic_scenarios(i):
    change, expected = KINDS[list(KINDS)[i % 5]]
    assert rules.judge({**GOOD, **change})[0] == expected


class Spy(ports.Ports):
    def __init__(self, e): self.e, self.calls = e, []
    def evidence(self, ctx): return self.e
    def flag_for_officer(self, ctx, reasons): self.calls.append("flag")
    def send_reminder(self, ctx): self.calls.append("remind")
    def reopen(self, ctx): self.calls.append("reopen")


def run(evidence, **case_kw):
    spy = Spy(evidence)
    ports.configure(spy)
    reg = fakes.make_registry()
    for t in cv.TOOLS:
        reg.register(t)
    case = fakes.make_case(status="RESOLVED", **case_kw)
    model = fakes.ScriptedModel([{"explanation": "Same photo reused."}])
    ev = AgentEvent(1, "case.resolved", case.reference_no, {}, "2026-12-16T00:00:00Z", "k")
    ctx = fakes.make_context(registry=reg, model=model, case=case, event=ev, agent=cv.AGENT)
    cv.handle(ctx, ev)
    return ctx, spy, model


def test_reopen_only_after_approval():
    ctx, spy, _ = run({**GOOD, "after_location": (20.02, 73.79)})
    assert spy.calls == ["flag"]
    ctx.approve(1)
    ctx.run_approved()
    ctx.run_approved()
    assert spy.calls == ["flag", "reopen"]


def test_rejected_never_reopens():
    ctx, spy, _ = run({**GOOD, "confirmation": "DISPUTED"})
    ctx.reject(1)
    ctx.run_approved()
    assert "reopen" not in spy.calls


def test_sensitive_no_model_no_action():
    ctx, spy, model = run({**GOOD, "confirmation": "DISPUTED"}, sensitive=True)
    assert model.calls == [] and spy.calls == [] and ctx.approvals == []


@pytest.mark.parametrize("lang", ["en", "hi", "mr"])
def test_reminder_passes_fact_check(lang):
    ctx, spy, _ = run({**GOOD, "confirmation": "PENDING"}, language=lang)
    assert spy.calls == ["remind"]
