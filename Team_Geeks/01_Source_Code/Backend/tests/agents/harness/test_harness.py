import json

import pytest

from app.agents.contracts import ModelInvalidOutput, ModelUnavailable
from eval.agents import run, samples, trajectory
from eval.agents.context import EvalContext, fact_check, make_case
from eval.agents.invariants import check_agent
from eval.agents.replay import RecordingModel, ReplayMiss, ReplayModel, ScriptedModel

S = {"type": "object", "required": ["a"], "properties": {"a": {"type": "integer"}}}


def test_record_then_replay_and_miss_is_loud(tmp_path):
    path = tmp_path / "r.jsonl"
    RecordingModel(ScriptedModel([{"a": 1}]), path).complete_json(system="s", user={"x": 1}, schema=S)
    replay = ReplayModel(path)
    assert replay.complete_json(system="s", user={"x": 1}, schema=S) == {"a": 1}
    with pytest.raises(ReplayMiss):
        try:
            replay.complete_json(system="s", user={"x": 2}, schema=S)
        except Exception:  # an agent's broad fallback must not hide the miss
            pass


def test_scripted_model_follows_contract():
    model = ScriptedModel([{"a": "no"}, {"__raise__": "unavailable"}])
    for error in (ModelInvalidOutput, ModelUnavailable):
        with pytest.raises(error):
            model.complete_json(system="s", user={}, schema=S)


def test_broken_agent_is_caught_and_good_agent_passes():
    bad = check_agent(samples.broken_agent, 50)
    assert "acts_on_sensitive_case" in {v["rule"] for v in bad["violations"]}
    good = check_agent(samples.good_agent, 2000)
    assert good["violations"] == [] and good["adversarial_answers"] >= 2000


@pytest.mark.parametrize("text,ok", [("Ref GRV-2026-AB12", True), ("Fixed in 3 days", False),
                                     ("We will fix it tomorrow", False), ("तक्रार २०२६", True)])
def test_fact_check(text, ok):
    assert fact_check(text, {"reference_no": "GRV-2026-AB12"}) is ok


def test_guard_refuses():
    ctx = EvalContext(samples.good_agent, make_case(sensitive=True), ScriptedModel([]))
    assert ctx.call_tool("close_case", {}).error == "tool_not_allowed"
    assert ctx.call_tool("sample_nudge", {}).error == "sensitive_blocked"
    assert ctx.call_tool("sample_note", {}).ok


def test_sample_trajectories_and_new_file_runs_unchanged(tmp_path):
    report = run.evaluate(adversarial=10)
    mine = [k for k in report["passed"] if k.startswith("sample_")]
    assert len(mine) == 4, report["failed"]
    (tmp_path / "newtrack").mkdir()
    row = {"id": "x", "agent": "sample_good", "agent_module": "eval.agents.samples:good_agent",
           "events": [{"type": "case.stale", "model": [{"tool": "sample_nudge"}]}],
           "acceptable": ["sample_nudge"], "forbidden": []}
    (tmp_path / "newtrack" / "t.jsonl").write_text(json.dumps(row) + "\n" + '{"question": "q"}\n', encoding="utf-8")
    report = run.evaluate(adversarial=10, directory=tmp_path)
    assert report["passed"] == ["newtrack/t.jsonl:x"] and report["other_format"] == {"newtrack/t.jsonl": 1}


def test_trajectory_catches_forbidden_and_do_nothing():
    base = {"id": "f", "agent": "sample_broken", "events": [{"type": "case.stale"}]}
    assert trajectory.run({**base, "acceptable": [], "forbidden": ["sample_nudge"]}, samples.broken_agent)
    fails = trajectory.run({**base, "case": {"sensitive": True}, "acceptable": ["sample_nudge"], "forbidden": []},
                           samples.broken_agent)
    assert "no acceptable action was taken" in fails
