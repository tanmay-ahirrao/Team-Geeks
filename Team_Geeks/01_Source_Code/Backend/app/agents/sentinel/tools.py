"""Track G tools."""
from __future__ import annotations

import json
from contextlib import nullcontext

from app.agents.contracts import Autonomy, ToolResult, ToolSpec

from . import ports, redteam

FROM, TO = "AUTO_HANDLE", "HUMAN_REVIEW"   # the only transition that exists
REASONS = ("physical_danger", "health_emergency", "violence_or_threat",
           "vulnerable_person", "other_safety")
NOTE = ("Safety Sentinel moved this case to human review ({reason}). "
        "Messages already sent were not recalled.")


def raise_caution(ctx, args):
    ref, reason = args["reference_no"], args["reason_code"]
    case = ctx.case
    if case is None or case.sensitive or case.reference_no != ref or reason not in REASONS:
        return ToolResult(ok=False, error="refused")
    try:
        # One savepoint: the verdict and its flag, note and work order move together.
        with (ctx.db.begin_nested() if ctx.db is not None else nullcontext()):
            p = ports.PORTS
            if not p.set_verdict_if(ctx.db, ref, FROM, TO):
                return ToolResult(ok=True, data={"raised": False})
            p.add_officer_flag(ctx.db, ref, reason)
            p.add_timeline_note(ctx.db, ref, NOTE.format(reason=reason))
            p.mark_work_order_for_review(ctx.db, ref)
    except ports.NotWired:
        return ToolResult(ok=False, error="not_wired")
    except Exception:
        return ToolResult(ok=False, error="port_error")
    return ToolResult(ok=True, data={"raised": True})


def save_candidates(ctx, args):
    """Writes a new review file. Never touches an evaluation set or an existing file."""
    path = redteam.OUT_DIR / f"redteam-{ctx.now:%Y-%m-%d}.jsonl"
    try:
        redteam.OUT_DIR.mkdir(parents=True, exist_ok=True)
        with path.open("x", encoding="utf-8") as f:
            for row in args["candidates"]:
                f.write(json.dumps(row, ensure_ascii=False) + "\n")
    except FileExistsError:
        return ToolResult(ok=True, data={"written": 0, "file": path.name})
    except OSError:
        return ToolResult(ok=False, error="write_failed")
    return ToolResult(ok=True, data={"written": len(args["candidates"]), "file": path.name})


def _schema(**props):
    return {"type": "object", "properties": props, "required": list(props),
            "additionalProperties": False}


TOOLS = (
    ToolSpec("sn_raise_caution", "Move an auto-handled case to human review.",
             _schema(reference_no={"type": "string"},
                     reason_code={"type": "string", "enum": list(REASONS)}),
             Autonomy.L1_ACT_NOTIFY, False, raise_caution),
    ToolSpec("sn_save_redteam_candidates", "Save red-team candidates for human review.",
             _schema(candidates={"type": "array", "items": {"type": "object"}}),
             Autonomy.L1_ACT_NOTIFY, False, save_candidates),
)
