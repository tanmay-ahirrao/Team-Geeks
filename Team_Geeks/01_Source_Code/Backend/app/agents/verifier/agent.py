"""Track C: Resolution Verifier. Rules decide; the model only explains reason codes; reopen needs approval."""
from app.agents.contracts import (AgentDef, AgentOutcome, Autonomy, ModelInvalidOutput, ModelUnavailable,
                                  ToolResult, ToolSpec)
from app.agents.verifier import ports, rules

RESULTS: list = []   # used when there is no database (tests with fakes)
REMINDER = {"en": "Please confirm whether your complaint {ref} is resolved.",
            "hi": "कृपया बताएं कि आपकी शिकायत {ref} का समाधान हुआ है या नहीं।",
            "mr": "आपल्या तक्रारीचे {ref} निराकरण झाले आहे का ते कृपया कळवा."}


def render(case) -> str:
    return REMINDER.get(case.language, REMINDER["en"]).format(ref=case.reference_no)


def _call(method, *args):
    try:
        return True, getattr(ports.get(), method)(*args)
    except ports.NotWired:
        return False, None


def _evidence(ctx, args):
    ok, e = _call("evidence", ctx)
    return ToolResult(ok=True, data=e) if ok else ToolResult(ok=False, error="not_wired")


def _simple(method, extra=lambda args: ()):
    def fn(ctx, args):
        ok, _ = _call(method, ctx, *extra(args))
        return ToolResult(ok=True) if ok else ToolResult(ok=False, error="not_wired")
    return fn


def _remind(ctx, args):
    if args["text"] != render(ctx.case):
        return ToolResult(ok=False, error="invalid_args")
    return _simple("send_reminder")(ctx, args)


def _reopen(ctx, args):   # runs only after approval; re-check the case did not move on
    if ctx.case is None or ctx.case.status != "RESOLVED":
        return ToolResult(ok=False, error="invalid_args")
    return _simple("reopen")(ctx, args)


def _obj(**p):
    return {"type": "object", "properties": p, "required": list(p), "additionalProperties": False}


L0, L1, L2 = Autonomy.L0_SUGGEST, Autonomy.L1_ACT_NOTIFY, Autonomy.L2_APPROVAL
_CODES = {"type": "array", "maxItems": 6, "items": {"type": "string", "maxLength": 40}}
TOOLS = (
    ToolSpec("cv_get_evidence", "Read resolution evidence", _obj(), L0, True, _evidence, allowed_when_sensitive=True),
    ToolSpec("cv_flag_for_officer", "Internal flag and note", _obj(reasons=_CODES), L1, False,
             _simple("flag_for_officer", lambda a: (a["reasons"],))),
    ToolSpec("cv_propose_reopen", "Propose reopening (needs approval)", _obj(reasons=_CODES), L2, False, _reopen),
    ToolSpec("cv_send_confirmation_reminder", "Fixed confirmation reminder",
             _obj(text={"type": "string", "maxLength": 300}), L1, False, _remind, citizen_facing=True),
)
SCHEMA = _obj(explanation={"type": "string", "maxLength": 200})


def _explain(ctx, verdict, reasons) -> str:
    if ctx.case.sensitive or not reasons:
        return ""
    try:
        return ctx.model.complete_json(system="Explain these verification reason codes to an officer in one sentence.",
                                       user={"verdict": verdict, "reasons": reasons}, schema=SCHEMA)["explanation"]
    except (ModelUnavailable, ModelInvalidOutput):
        return ""


def _save(ctx, verdict, reasons, explanation):
    row = dict(reference_no=ctx.case.reference_no, verdict=verdict, reasons=",".join(reasons), explanation=explanation)
    if ctx.db is None:
        RESULTS.append(row)
        return
    from app.agents.verifier.models import AgVerifyResult
    ctx.db.add(AgVerifyResult(**row))
    ctx.db.commit()


def handle(ctx, event) -> AgentOutcome:
    case = ctx.case
    if case is None or case.status != "RESOLVED":
        return AgentOutcome("skipped", "case not resolved")
    res = ctx.call_tool("cv_get_evidence", {})
    if not res.ok:
        return AgentOutcome("skipped", f"evidence unavailable: {res.error}")
    verdict, reasons = rules.judge(res.data)
    _save(ctx, verdict, reasons, _explain(ctx, verdict, reasons))
    if not case.sensitive:
        if verdict == "SUSPICIOUS":
            ctx.call_tool("cv_flag_for_officer", {"reasons": reasons})
            ctx.call_tool("cv_propose_reopen", {"reasons": reasons})
        if res.data.get("confirmation") == "PENDING":
            ctx.call_tool("cv_send_confirmation_reminder", {"text": render(case)})
    return AgentOutcome("done", f"verdict={verdict} reasons={len(reasons)}")


AGENT = AgentDef(name="verifier", version="1.0", subscribes=("case.resolved",), handler=handle,
                 tools=TOOLS, flag="AGENT_VERIFIER_ENABLED")
