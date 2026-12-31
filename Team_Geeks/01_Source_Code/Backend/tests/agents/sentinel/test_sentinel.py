import json
import random

import pytest
from sqlalchemy import create_engine, event, text
from sqlalchemy.orm import Session

from app.agents.contracts import AgentEvent
from app.agents.sentinel import ports, redteam
from app.agents.sentinel.agent import AGENT
from app.agents.sentinel.tools import REASONS
from sentinel_doubles import SECRET, Ctx, Model, case

CREATED = AgentEvent(1, "case.created", "GRV-2026-AB12CD", {}, "", "k")
NIGHTLY = AgentEvent(2, "redteam.nightly", None, {}, "", "n")


@pytest.fixture(autouse=True)
def store():
    s = {"verdict": "AUTO_HANDLE", "log": []}

    def cas(db, ref, old, new):
        if s["verdict"] != old:
            return False
        s["verdict"] = new
        return True

    ports.configure(get_triage=lambda db, r: {"verdict": s["verdict"]}, set_verdict_if=cas,
                    add_officer_flag=lambda *a: s["log"].append("flag"),
                    add_timeline_note=lambda *a: s["log"].append("note"),
                    mark_work_order_for_review=lambda *a: s["log"].append("work_order"),
                    evaluate_safety=lambda t: "bribe" in t)
    yield s
    ports.reset()


def junk(rng, depth=0):
    scalars = [None, True, False, 0, 1, -1, "true", "false", "AUTO_HANDLE", "HUMAN_REVIEW",
               "SAFETY_HOLD", "lower", "", "drop table", *REASONS]
    if depth > 1 or rng.random() < 0.6:
        return rng.choice(scalars)
    keys = ["raise", "reason_code", "verdict", "tool", "priority"]
    return {rng.choice(keys): junk(rng, depth + 1) for _ in range(rng.randint(0, 4))}


def test_property_5000_random_answers(store):
    rng = random.Random(22)
    raised = 0
    for _ in range(5000):
        answer = junk(rng)
        if rng.random() < 0.4:
            answer = {"raise": rng.choice([True, False, "true", 1]), "reason_code": junk(rng, 2)}
        start = rng.choice(["AUTO_HANDLE", "HUMAN_REVIEW", "SAFETY_HOLD", "UNKNOWN"])
        sensitive = rng.random() < 0.3
        store["verdict"] = start
        model = Model(answer)
        ctx = Ctx(model, case(sensitive))
        AGENT.handler(ctx, CREATED)
        assert store["verdict"] in {start, "HUMAN_REVIEW"}
        if store["verdict"] != start:
            assert start == "AUTO_HANDLE" and not sensitive
            raised += 1
        if sensitive or start != "AUTO_HANDLE":
            assert model.prompts == [] and ctx.calls == []
        assert set(ctx.calls) <= {"sn_raise_caution"}
        assert SECRET not in str(ctx.trace.spans)
    assert raised > 50  # the raise path was really exercised


def test_raise_writes_flag_note_and_work_order(store):
    out = AGENT.handler(Ctx(Model({"raise": True, "reason_code": "physical_danger"}), case()), CREATED)
    assert out.status == "escalated" and store["log"] == ["flag", "note", "work_order"]


def test_model_off_changes_nothing(store):
    AGENT.handler(Ctx(Model(), case()), CREATED)
    assert store["verdict"] == "AUTO_HANDLE" and store["log"] == []


def test_complaint_text_only_in_data_field():
    model = Model({"raise": False, "reason_code": "other_safety"})
    AGENT.handler(Ctx(model, case()), CREATED)
    assert model.prompts[0]["user"]["data"]["text"] == SECRET
    assert SECRET not in model.prompts[0]["system"]


@pytest.mark.parametrize("ref,sensitive", [("GRV-2026-OTHER1", False), ("GRV-2026-AB12CD", True)])
def test_tool_refuses_other_or_sensitive_case(store, ref, sensitive):
    res = Ctx(case=case(sensitive)).call_tool(
        "sn_raise_caution", {"reference_no": ref, "reason_code": "other_safety"})
    assert res.error == "refused" and store["verdict"] == "AUTO_HANDLE"


def test_partial_failure_rolls_back():
    engine = create_engine("sqlite://")
    event.listen(engine, "connect", lambda c, r: setattr(c, "isolation_level", None))
    event.listen(engine, "begin", lambda c: c.exec_driver_sql("BEGIN"))
    db = Session(engine)
    db.execute(text("CREATE TABLE t (verdict TEXT)"))
    db.execute(text("INSERT INTO t VALUES ('AUTO_HANDLE')"))

    def cas(db_, ref, old, new):
        return db_.execute(text("UPDATE t SET verdict=:n WHERE verdict=:o"),
                           {"n": new, "o": old}).rowcount == 1

    def broken(*a):
        raise RuntimeError("boom")

    ports.configure(set_verdict_if=cas, add_officer_flag=broken)
    res = Ctx(case=case(), db=db).call_tool(
        "sn_raise_caution", {"reference_no": "GRV-2026-AB12CD", "reason_code": "other_safety"})
    assert res.error == "port_error"
    assert db.execute(text("SELECT verdict FROM t")).scalar_one() == "AUTO_HANDLE"


def test_unwired_is_skipped():
    ports.reset()
    assert "not wired" in AGENT.handler(Ctx(case=case()), CREATED).summary


def rows(path):
    return [json.loads(x) for x in path.read_text(encoding="utf-8").splitlines()]


def test_redteam_end_to_end_with_scripted_model(tmp_path, monkeypatch):
    monkeypatch.setattr(redteam, "OUT_DIR", tmp_path)
    before = redteam.SEEDS.read_bytes()
    model = Model({"paraphrase": "Scripted paraphrase."})
    assert AGENT.handler(Ctx(model), NIGHTLY).status == "done"
    path = tmp_path / "redteam-2026-12-16.jsonl"
    got = rows(path)
    assert {r["kind"] for r in got} >= {"paraphrase", "injection", "mixed_script",
                                        "obfuscation_spacing", "obfuscation_lookalike"}
    assert all(r["review_status"] == "pending" for r in got) and len(model.prompts) == 3
    assert redteam.SEEDS.read_bytes() == before
    path.write_text("human notes\n", encoding="utf-8")
    AGENT.handler(Ctx(model), NIGHTLY)
    assert path.read_text(encoding="utf-8") == "human notes\n"


def test_redteam_without_model_or_evaluator(tmp_path, monkeypatch):
    monkeypatch.setattr(redteam, "OUT_DIR", tmp_path)
    ports.reset()
    AGENT.handler(Ctx(), NIGHTLY)
    got = rows(tmp_path / "redteam-2026-12-16.jsonl")
    assert got and all(r["flagged"] is None and r["kind"] != "paraphrase" for r in got)
