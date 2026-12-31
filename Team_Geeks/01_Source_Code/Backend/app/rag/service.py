"""The evidence pack officers and agents both receive."""
from __future__ import annotations

from sqlalchemy.orm import Session

from app.core.config import settings
from app.core.observability import redact_pii
from app.db.models import Grievance
from app.rag import retriever as R
from app.rag.synthesis import synthesise
from app.services.clustering import is_sensitive_case
from app.services.safety_guard import case_may_use_ai

NOTE = "Supporting evidence only. It does not set category, priority or status."


def _why(h: dict, case: Grievance, dense: bool) -> list:
    why = []
    if h["category_id"] == case.category_id:
        why.append("Same category")
    if h["matched"]:
        why.append("Shared words: " + ", ".join(h["matched"]))
    elif not dense:
        why.append("Similar spelling")
    if dense:
        why.append(f"Meaning similarity {h['dense']:.2f}")
    if h["same_locality"]:
        why.append("Same locality")
    elif h["same_taluka"]:
        why.append("Same taluka")
    return why


def evidence_for_case(db: Session, reference_no: str, *, allow=None, model=None, retriever=None) -> dict:
    """allow(record) limits which history a viewer may see. model (optional) re-ranks and summarises."""
    base = {"status": "not_available", "mode": None, "precedents": [], "summary": [], "outcomes": None, "note": NOTE}
    g = db.query(Grievance).filter(Grievance.reference_no == reference_no).first()
    if g is None or is_sensitive_case(g, db) or not case_may_use_ai(g):
        return base                                   # confidential text is neither searched nor sent out
    engine = retriever or R.default_retriever()
    # normalized_text holds the intake translation when there was one; searching both covers a failed translation.
    original = g.raw_text or ""
    translated = g.normalized_text or ""
    query = original if translated.startswith(original) else f"{original}. {translated}"
    query = str(redact_pii(query))                # this text may go to the embedding provider
    found = engine.search(db, query, top_k=8, taluka=g.taluka, locality=g.locality, allow=allow)
    hits, points = found["hits"], []
    if hits and model is not None:
        result = synthesise(model, original, hits)
        if result is not None:
            hits, points = [h for h in hits if h["id"] in result["relevant"]], result["points"]
    hits = hits[:settings.RAG_TOP_K]
    shown = {h["id"] for h in hits}
    points = [p for p in points if set(p["ids"]) <= shown]
    dense = found["mode"] == "dense+keyword"
    return {**base, "status": "ok" if hits else "no_close_precedent", "mode": found["mode"],
            "summary": points, "outcomes": R.outcome_summary(hits) if hits else None,
            "precedents": [{"id": h["id"], "subcategory": h["subcategory"], "taluka": h["taluka"],
                            "action_taken": h["resolution"] or None, "days_to_resolve": h["days"],
                            "citizen_feedback": h["feedback"] or None, "similar_cases": h["similar_cases"],
                            "why": _why(h, g, dense)} for h in hits]}
