"""Deterministic part of the brief, and the checks on the model's answer."""
from __future__ import annotations

import re
from collections import Counter
from typing import Any, Dict, List

from .ports import Member

RESOLVED = "RESOLVED"
_REF = re.compile(r"\b[A-Z]{2,5}-\d{4}-[A-Z0-9]{4,}\b")


def visible(members: List[Member]) -> List[Member]:
    """The platform already excludes sensitive members; this is a second check."""
    return [m for m in members if not m.sensitive]


def build_brief(members: List[Member]) -> Dict[str, Any]:
    def uniq(values):
        return sorted({v for v in values if v})

    return {
        "what": uniq(m.category_id for m in members),
        "where": {"taluka": uniq(m.taluka for m in members),
                  "locality": uniq(m.locality for m in members)},
        "how_many": len(members),
        "since": min((m.created_at for m in members), default=None),
        "status_mix": dict(Counter(m.status for m in members)),
        "members": sorted(m.reference_no for m in members),
        "root_cause": None,
    }


def checked_hypothesis(answer: Dict[str, Any], refs: List[str]):
    """Return {"text", "cites"} only if every citation is a real member, else None."""
    text, cites = answer.get("hypothesis"), answer.get("cited_refs")
    if not isinstance(text, str) or not text.strip() or len(text) > 400:
        return None
    if not isinstance(cites, list) or not cites:
        return None
    known = set(refs)
    if not all(isinstance(c, str) and c in known for c in cites):
        return None
    if set(_REF.findall(text)) - known:
        return None
    return {"text": text.strip(), "cites": sorted(set(cites))}
