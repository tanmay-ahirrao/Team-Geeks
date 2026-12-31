"""Pure helpers for "similar complaints nearby" and the join-existing-incident flow.

No database or web imports here so they can be unit-tested in isolation.

Privacy rules enforced here
- A candidate is never identified to the browser by its reference number. The citizen gets an opaque,
  signed, short-lived `handle` bound to *their own* user id, so a handle cannot be replayed by another
  account and cannot be used to probe arbitrary complaints (no IDOR / enumeration).
- Only coarse facts are shown: category label, locality, age in days, status label, report count,
  distance in a rounded band. Other citizens' text, names and exact coordinates are never returned.
"""
import math
from datetime import datetime, timedelta, timezone
from typing import Any, Dict, List, Optional

import jwt

OPEN_STATUSES = ("RECEIVED", "TRIAGED", "IN_PROGRESS", "ESCALATED", "DISPUTED_REOPENED")
HANDLE_MINUTES = 45
MAX_SUGGESTIONS = 3
NEAR_M = 150.0         # same spot
FAR_M = 2000.0         # beyond this a GPS pair is evidence AGAINST being the same issue


def haversine_m(lat1: float, lon1: float, lat2: float, lon2: float) -> float:
    r = 6371000.0
    p1, p2 = math.radians(lat1), math.radians(lat2)
    dp, dl = p2 - p1, math.radians(lon2 - lon1)
    a = math.sin(dp / 2) ** 2 + math.cos(p1) * math.cos(p2) * math.sin(dl / 2) ** 2
    return 2 * r * math.asin(math.sqrt(a))


def distance_band(m: Optional[float]) -> Optional[str]:
    """Rounded, never exact: 'under 100 m', 'about 300 m', 'about 1.5 km'."""
    if m is None:
        return None
    if m < 100:
        return "under 100 m"
    if m < 1000:
        return f"about {int(round(m / 100.0) * 100)} m"
    return f"about {round(m / 1000.0 * 2) / 2:g} km"


def distance_round(m: Optional[float]) -> Optional[int]:
    """Rounded metres for display (nearest 100 m under 1 km, else nearest 500 m). Never the exact distance."""
    if m is None:
        return None
    return max(100, int(round(m / 100.0) * 100)) if m < 1000 else int(round(m / 500.0) * 500)


def adjust_with_distance(score: float, dist_m: Optional[float]) -> float:
    """GPS proximity nudges the existing composite score; it never creates a match by itself."""
    if dist_m is None:
        return score
    if dist_m <= NEAR_M:
        return min(1.0, score + 0.10)
    if dist_m > FAR_M:
        return max(0.0, score - 0.15)
    return score


def confidence_label(score: float) -> str:
    return "likely" if score >= 0.70 else "possible"


def reasons(text_sim: float, same_category: bool, locality_sim: float, dist_m: Optional[float], age_days: float) -> List[str]:
    out = []
    if text_sim >= 0.45:
        out.append("similar_description")
    if same_category:
        out.append("same_category")
    if locality_sim >= 0.8:
        out.append("same_locality")
    if dist_m is not None and dist_m <= NEAR_M * 3:
        out.append("very_close")
    if age_days <= 3:
        out.append("recent")
    return out


def rank(cands: List[Dict[str, Any]], threshold: float, limit: int = MAX_SUGGESTIONS) -> List[Dict[str, Any]]:
    """Keep candidates at/above threshold, best first. Ties: closer, then newer."""
    ok = [c for c in cands if c["score"] >= threshold]
    ok.sort(key=lambda c: (-c["score"], c.get("dist_m") if c.get("dist_m") is not None else 1e9, c.get("age_days", 1e9)))
    return ok[:limit]


# ---- opaque handle -------------------------------------------------------------------------------
def make_handle(secret: str, user_id: int, grievance_ref: str, score: float) -> str:
    now = datetime.now(timezone.utc)
    return jwt.encode({"typ": "similar", "u": int(user_id), "g": grievance_ref, "s": round(float(score), 3),
                       "iat": now, "exp": now + timedelta(minutes=HANDLE_MINUTES)}, secret, algorithm="HS256")


def read_handle(secret: str, token: str, user_id: int) -> Optional[Dict[str, Any]]:
    """Return {'ref','score'} or None if the handle is forged, expired, or belongs to another user."""
    try:
        d = jwt.decode(token or "", secret, algorithms=["HS256"])
    except Exception:
        return None
    if d.get("typ") != "similar" or int(d.get("u", -1)) != int(user_id) or not d.get("g"):
        return None
    return {"ref": str(d["g"]), "score": float(d.get("s", 0.0))}


def valid_idempotency_key(k: Optional[str]) -> Optional[str]:
    """Client-generated request id: 8-64 chars of [A-Za-z0-9_-]. Anything else is ignored (treated as absent)."""
    import re
    return k if k and re.fullmatch(r"[A-Za-z0-9_-]{8,64}", k) else None
