import json
import re
import shutil
import subprocess
from contextlib import contextmanager
from pathlib import Path

import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient

from app.agents.copilot import api, ports
from app.agents.copilot.agent import AGENT
from copilot_doubles import TIMELINE, Ctx, ScriptedModel, case

ROOT = Path(__file__).resolve().parents[3]
CASES = [json.loads(x) for x in
         (ROOT / "eval/agents/copilot/cases.jsonl").read_text(encoding="utf-8").splitlines()]


@pytest.fixture(autouse=True)
def wired():
    ports.configure(timeline=lambda db, ref: TIMELINE)
    yield
    ports.reset()


def test_thirty_cases():
    assert len(CASES) == 30


@pytest.mark.parametrize("c", CASES, ids=[c["id"] for c in CASES])
def test_scripted_drafts(c):
    ctx = Ctx(case(c["language"], c["sensitive"], c["text"]), ScriptedModel(body=c["model_body"]))
    data = ctx.call_tool("cp_draft_reply", {}).data
    assert data["source"] == c["expect_source"]
    assert data["rejected"] == c["expect_rejected"]
    draft = data["draft"]
    # independent check: no figure outside the reference, no listed promise words
    rest = draft.replace(ctx.case.reference_no, "")
    assert not re.search(r"\d", rest)
    assert not re.search(r"tomorrow|within|guarantee|उद्या|कल ", rest, re.I)


@pytest.mark.parametrize("language", ["en", "hi", "mr"])
def test_sensitive_never_calls_model(language):
    model = ScriptedModel(body="x", summary="x", steps=[])
    for tool in ("cp_summarize", "cp_draft_reply", "cp_suggest_next"):
        assert Ctx(case(language, True), model).call_tool(tool, {}).ok
    assert model.calls == []


def test_model_off_is_template_only():
    for tool in ("cp_summarize", "cp_draft_reply"):
        assert Ctx(case()).call_tool(tool, {}).data["source"] == "template"
    assert Ctx(case()).call_tool("cp_suggest_next", {}).data["source"] == "rules"


def test_summary_rejects_invented_number():
    ctx = Ctx(case(), ScriptedModel(summary="Water has been off for 12 days."))
    assert "model_note" not in ctx.call_tool("cp_summarize", {}).data


def test_steps_need_real_evidence():
    model = ScriptedModel(steps=[{"code": "verify_on_site", "evidence": ["t2"]},
                                 {"code": "record_update", "evidence": ["made-up"]},
                                 {"code": "close_case", "evidence": ["t1"]}])
    data = Ctx(case(), model).call_tool("cp_suggest_next", {}).data
    assert [(s["code"], s["evidence"]) for s in data["steps"]] == [("verify_on_site", ["t2"])]


def test_timeline_not_wired():
    ports.reset()
    assert Ctx(case()).call_tool("cp_suggest_next", {}).error == "not_wired"


def test_tools_are_l0_and_flag_named():
    assert [t.level for t in AGENT.tools] == [0, 0, 0, 0]
    assert AGENT.flag == "AGENT_COPILOT_ENABLED"


class _Db:
    def commit(self):
        pass


def client():
    app = FastAPI()
    app.include_router(api.router, prefix="/api/agents/copilot")
    return TestClient(app)


def test_api_off_by_default():
    ports.reset()
    assert client().post("/api/agents/copilot/X/summary").status_code == 404


def test_api_roles_scope_and_run():
    @contextmanager
    def db():
        yield _Db()
    wiring = dict(enabled=lambda: True, open_db=db,
                  load_case=lambda d, u, r: case() if r == "mine" else None,
                  make_context=lambda d, c, a: Ctx(c))
    url = "/api/agents/copilot/mine/summary"
    ports.reset()          # the app wires current_user when an earlier test imports it
    ports.configure(**wiring)
    assert client().post(url).status_code == 503
    ports.configure(current_user=lambda r: ports.User("u", "citizen", None))
    assert client().post(url).status_code == 403
    ports.configure(current_user=lambda r: ports.User("u", "officer", "d1"))
    assert client().post(url).status_code == 200
    assert client().post("/api/agents/copilot/other/summary").status_code == 404


@pytest.mark.skipif(not shutil.which("node"), reason="node not installed")
def test_panel_escapes_output():
    subprocess.run(["node", str(Path(__file__).with_name("panel_check.js"))], check=True, timeout=30)
