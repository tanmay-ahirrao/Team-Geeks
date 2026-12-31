"""Mounted by the loader at /api/agents/insight/. Admin only."""
from __future__ import annotations

from fastapi import APIRouter, HTTPException, Request
from pydantic import BaseModel, Field

from . import planner, ports
from .agent import AGENT

router = APIRouter()


class Question(BaseModel):
    question: str = Field(min_length=1, max_length=500)


def _admin(request: Request) -> None:
    if not ports.PORTS.enabled():
        raise HTTPException(404, "not_found")
    try:
        user = ports.PORTS.current_user(request)
    except PermissionError:
        raise HTTPException(401, "not_signed_in")
    except ports.NotWired:
        raise HTTPException(503, "not_wired")
    if user.role != "admin":
        raise HTTPException(403, "forbidden")


@router.get("/questions")
def questions(request: Request):
    _admin(request)
    return planner.menu("Choose a question.")


@router.post("/ask")
def ask(body: Question, request: Request):
    _admin(request)
    try:
        with ports.PORTS.open_db() as db:
            ctx = ports.PORTS.make_context(db, None, AGENT)
            answer = planner.ask(ctx, body.question)
            db.commit()      # keeps the platform's audit rows
    except ports.NotWired:
        raise HTTPException(503, "not_wired")
    return answer
