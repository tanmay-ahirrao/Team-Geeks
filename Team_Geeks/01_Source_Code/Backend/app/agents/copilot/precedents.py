"""The agents' view of the evidence pack: the same one officers see, without free-text rows they do not need."""
from __future__ import annotations

from app.agents.contracts import Autonomy, ToolResult, ToolSpec
from app.core.config import settings
from app.rag.service import evidence_for_case


def _precedents(ctx, args):
    if not settings.RAG_EVIDENCE_ENABLED or getattr(ctx, "db", None) is None:
        return ToolResult(ok=False, error="not_wired")
    model = ctx.model if settings.RAG_SYNTHESIS_ENABLED else None
    return ToolResult(ok=True, data=evidence_for_case(ctx.db, ctx.case.reference_no, model=model))


PRECEDENTS = ToolSpec("cp_precedents", "Similar past cases with what was done and why each was chosen.",
                      {"type": "object", "properties": {}, "required": [], "additionalProperties": False},
                      Autonomy.L0_SUGGEST, False, _precedents)
