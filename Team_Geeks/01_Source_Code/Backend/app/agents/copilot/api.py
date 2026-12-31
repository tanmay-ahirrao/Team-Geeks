"""Mounted by the loader at /api/agents/copilot/."""
from __future__ import annotations

from fastapi import APIRouter, HTTPException, Request

from . import ports
from .agent import AGENT

router = APIRouter()
ACTIONS = {"summary": "cp_summarize", "draft-reply": "cp_draft_reply",
           "next-steps": "cp_suggest_next",
           "precedents": "cp_precedents"}


@router.post("/{reference_no}/{action}")
def run(reference_no: str, action: str, request: Request):
    if not ports.PORTS.enabled() or action not in ACTIONS:
        raise HTTPException(404, "not_found")
    try:
        user = ports.PORTS.current_user(request)
        if user.role not in ("officer", "admin"):
            raise HTTPException(403, "forbidden")
        with ports.PORTS.open_db() as db:
            case = ports.PORTS.load_case(db, user, reference_no)
            if case is None:
                raise HTTPException(404, "not_found")
            ctx = ports.PORTS.make_context(db, case, AGENT)
            result = ctx.call_tool(ACTIONS[action], {})
            db.commit()      # keeps the platform's audit row
    except PermissionError:
        raise HTTPException(401, "not_signed_in")
    except ports.NotWired:
        raise HTTPException(503, "not_wired")
    if not result.ok:
        raise HTTPException(503 if result.error == "not_wired" else 409, result.error)
    return result.data
