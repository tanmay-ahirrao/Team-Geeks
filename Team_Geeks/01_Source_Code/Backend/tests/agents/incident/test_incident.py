import json
from dataclasses import replace

import pytest
from sqlalchemy import text

from app.agents.contracts import AgentEvent
from app.agents.incident import ports
from app.agents.incident.agent import AGENT
from app.agents.incident.templates import CLOSURE
from incident_doubles import Ctx, Model, enqueue, load_groups, make_db

GROUPS = load_groups()


@pytest.fixture(autouse=True)
def wired():
    groups = dict(GROUPS)
    merged = []
    ports.configure(get_group=lambda db, i: groups[i],
                    incident_for_reference=lambda db, r: next(
                        (i for i, ms in groups.items() if any(m.reference_no == r for m in ms)), None),
                    merge_candidates=lambda db, i: ["g2"] if i == "g1" else [],
                    merge_incidents=lambda db, a, b: merged.append((a, b)),
                    enqueue_update=enqueue)
    yield groups, merged
    ports.reset()


def changed(i):
    return AgentEvent(1, "incident.changed", None, {"incident_id": i, "members": 3}, "", "k")


def resolved(ref):
    return AgentEvent(2, "case.resolved", ref, {}, "", "r")


def resolve(groups, i):
    groups[i] = [replace(m, status="RESOLVED") for m in groups[i]]


def outbox(db):
    return db.execute(text("SELECT ref, lang, body FROM outbox")).fetchall()


def saved_brief(db):
    return json.loads(db.execute(text("SELECT body FROM ag_incident_briefs")).scalar_one())


@pytest.mark.parametrize("gid", sorted(GROUPS))
def test_brief_names_every_visible_member_only(gid):
    db, ctx_model = make_db(), Model()
    assert AGENT.handler(Ctx(db, ctx_model), changed(gid)).status == "done"
    brief = saved_brief(db)
    assert brief["members"] == sorted(m.reference_no for m in GROUPS[gid] if not m.sensitive)
    assert brief["how_many"] == len(brief["members"]) and brief["root_cause"] is None
    hidden = [m.reference_no for m in GROUPS[gid] if m.sensitive]
    assert not any(r in str(ctx_model.prompts) + str(brief) for r in hidden)


def test_model_hypothesis_needs_real_citations():
    good = {"hypothesis": "Likely a damaged main.", "cited_refs": ["GRV-2026-AA0101"], "merge_with": ""}
    db = make_db()
    AGENT.handler(Ctx(db, Model(good)), changed("g1"))
    assert saved_brief(db)["root_cause"]["cites"] == ["GRV-2026-AA0101"]
    for bad in ({**good, "cited_refs": []}, {**good, "cited_refs": ["GRV-2026-ZZ9999"]},
                {**good, "hypothesis": "See GRV-2026-ZZ9999"}):
        AGENT.handler(Ctx(db, Model(bad)), changed("g1"))
        assert saved_brief(db)["root_cause"] is None


def test_merge_waits_for_approval(wired):
    _, merged = wired
    ctx = Ctx(make_db(), Model({"hypothesis": "", "cited_refs": [], "merge_with": "g2"}))
    AGENT.handler(ctx, changed("g1"))
    assert merged == [] and ctx.queue[0][0] == "inc_propose_merge"
    assert ctx.call_tool(*ctx.queue[0], approved=True).ok and merged == [("g1", "g2")]


def test_merge_with_non_candidate_is_ignored():
    ctx = Ctx(make_db(), Model({"hypothesis": "", "cited_refs": [], "merge_with": "g5"}))
    AGENT.handler(ctx, changed("g1"))
    assert ctx.queue == []


def test_closure_needs_approval_and_sends_once(wired):
    groups, _ = wired
    resolve(groups, "g1")
    db = make_db()
    ctx = Ctx(db)
    assert AGENT.handler(ctx, resolved("GRV-2026-AA0101")).status == "done"
    assert outbox(db) == [] and {a["language"] for _, a in ctx.queue} == {"mr", "hi", "en"}
    for call in ctx.queue + ctx.queue:
        assert ctx.call_tool(*call, approved=True).ok
    assert sorted(r[1] for r in outbox(db)) == ["en", "hi", "mr"]


@pytest.mark.parametrize("language", sorted(CLOSURE))
def test_templates_pass_stand_in_fact_check(language):
    res = Ctx(make_db()).call_tool("inc_send_group_update", {
        "incident_id": "g1", "language": language, "text": CLOSURE[language]})
    assert res.ok and res.approval_id


def test_one_message_per_citizen_and_none_to_sensitive(wired):
    groups, _ = wired
    db = make_db()
    for gid in ("g2", "g4"):
        resolve(groups, gid)
        for lang in CLOSURE:
            Ctx(db).call_tool("inc_send_group_update",
                              {"incident_id": gid, "language": lang, "text": CLOSURE[lang]},
                              approved=True)
    refs = {r[0] for r in outbox(db)}
    assert len(refs) == 2 + 3 and "GRV-2026-DD0111" not in refs


def test_reopened_group_is_not_sent(wired):
    groups, _ = wired
    res = Ctx(make_db()).call_tool("inc_send_group_update", {
        "incident_id": "g1", "language": "en", "text": CLOSURE["en"]}, approved=True)
    assert res.error == "group_not_resolved"


def test_free_text_is_refused():
    res = Ctx(make_db()).call_tool("inc_send_group_update", {
        "incident_id": "g1", "language": "en", "text": "Fixed, promise."}, approved=True)
    assert res.error == "not_template"


def test_failed_send_can_be_retried(wired):
    groups, _ = wired
    resolve(groups, "g1")
    db = make_db()
    args = {"incident_id": "g1", "language": "en", "text": CLOSURE["en"]}

    def broken(db_, *a):
        enqueue(db_, *a)
        raise RuntimeError("smtp detail")

    ports.configure(enqueue_update=broken)
    res = Ctx(db).call_tool("inc_send_group_update", args, approved=True)
    assert res.error == "send_failed" and outbox(db) == []
    ports.configure(enqueue_update=enqueue)
    assert Ctx(db).call_tool("inc_send_group_update", args, approved=True).data["sent"] == 1


def test_unwired_is_skipped_not_crashed():
    ports.reset()
    out = AGENT.handler(Ctx(make_db()), changed("g1"))
    assert out.status == "skipped" and "not wired" in out.summary


def test_no_text_in_spans():
    ctx = Ctx(make_db())
    AGENT.handler(ctx, changed("g1"))
    assert "water supply" not in str(ctx.trace.spans)
