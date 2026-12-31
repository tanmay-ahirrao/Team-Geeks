import importlib.util
from pathlib import Path

from app.agents.contracts import ModelUnavailable
from eval.agents.invariants import check_agent

ROOT = Path(__file__).resolve().parents[3]
spec = importlib.util.spec_from_file_location("seed_agent_demo", ROOT / "scripts/seed_agent_demo.py")
demo = importlib.util.module_from_spec(spec)
spec.loader.exec_module(demo)


def test_story_is_repeatable_and_labelled(tmp_path):
    outputs = []
    for name in ("a", "b"):
        assert demo.main(["--out", str(tmp_path / name)]) == 0
        outputs.append([(tmp_path / name / f).read_bytes() for f in demo.FILES])
    assert outputs[0] == outputs[1]
    demo.main(["--out", str(tmp_path / "a"), "--reset"])
    assert not any((tmp_path / "a").iterdir())


def test_storyboard_beats():
    result = demo.play(demo.seed())
    runs = {r["reference_no"][-6:]: r for r in result["runs"] if r["reference_no"]}
    act = lambda ref: {a["tool"]: a["outcome"] for a in runs[ref]["actions"]}
    assert act("DEMO01")["cm_propose_reroute"] == "queued"
    assert [a["outcome"] for a in runs["DEMO11"]["actions"]] == ["ok", "queued", "queued", "queued"]
    assert act("DEMO02")["cv_propose_reopen"] == "queued"
    assert act("DEMO05") == {"cm_note_for_officer": "ok"} and runs["DEMO05"]["model_calls"] == 0
    assert act("DEMO06") == {"(tool not on allow-list)": "refused"}
    assert result["answer"].startswith("Kinwat") and "132.0 h" in result["answer"]
    assert all(r["scripted"] and r["stand_in"] and r["mode"] == "fixed" for r in result["runs"])


def test_live_switch_falls_back_and_says_so():
    class Down:
        def complete_json(self, **_):
            raise ModelUnavailable("no key")

    result = demo.play(demo.seed(), Down())
    assert all(r["mode"] == "fixed" and not r["scripted"] for r in result["runs"])


def test_stand_ins_pass_invariants():
    for agent in demo.build_agents(demo.seed(), {"refused": 0, "mode": "fixed"}).values():
        assert check_agent(agent, 100)["violations"] == [], agent.name
