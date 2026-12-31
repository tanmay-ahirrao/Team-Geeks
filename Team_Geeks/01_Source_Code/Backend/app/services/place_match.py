"""Do two reports describe the same place? Distance, GPS accuracy and asset numbers decide.

Verdicts
  SEPARATE   clearly different places or different registered assets
  LIKELY     very close, both with good GPS (or the same registered asset)
  UNCERTAIN  close enough that only a person can tell: an officer decides
  UNKNOWN    one report has no position, so only the text and area name say anything

A match only ever suggests; urgency never rises and nothing is merged until an officer confirms.
Sensitive cases are never compared (callers exclude them, and their positions are coarse).
"""
from dataclasses import dataclass
from typing import Optional, Tuple

from app.core.config import settings
from app.services import geo, places


@dataclass(frozen=True)
class Verdict:
    kind: str
    reason: str = ""
    distance_m: Optional[float] = None


def _point(g) -> Optional[Tuple[float, float, Optional[float]]]:
    if g.latitude is None or g.longitude is None or (g.location_source or "").endswith("_COARSE") or g.identity_mask:
        return None
    return float(g.latitude), float(g.longitude), g.location_accuracy_m


def compare(a, b) -> Verdict:
    pa, pb = _point(a), _point(b)
    if pa is None or pb is None:
        return Verdict("UNKNOWN", "A report has no usable position")
    d = geo.haversine_m(pa[0], pa[1], pb[0], pb[1])
    known = pa[2] is not None and pb[2] is not None
    if known:
        gap = d - (pa[2] + pb[2])
        if gap > settings.MATCH_SEPARATE_M:
            return Verdict("SEPARATE", f"{int(round(d))} m apart, more than GPS error explains", d)
    elif d > settings.MATCH_MANUAL_NEARBY_M:
        return Verdict("SEPARATE", f"{int(round(d))} m apart (a pin has no accuracy)", d)

    ka, kb = places.normalize_asset(a.asset_number), places.normalize_asset(b.asset_number)
    if ka and kb:
        if ka == kb and a.asset_verified and b.asset_verified:
            return Verdict("LIKELY", f"Same registered asset {a.asset_number}", d)
        if ka != kb:
            if a.asset_verified and b.asset_verified:
                return Verdict("SEPARATE", f"Different registered assets ({a.asset_number}, {b.asset_number})", d)
            return Verdict("UNCERTAIN", f"Asset numbers differ ({a.asset_number}, {b.asset_number}) and are not both verified", d)

    if known and pa[2] <= settings.MATCH_AUTO_ACCURACY_M and pb[2] <= settings.MATCH_AUTO_ACCURACY_M \
            and d <= settings.MATCH_AUTO_M:
        return Verdict("LIKELY", f"{int(round(d))} m apart, both with good GPS", d)
    if known:
        why = f"{int(round(d))} m apart, within GPS error (about {int(round(pa[2]))} m and {int(round(pb[2]))} m)"
    else:
        why = f"{int(round(d))} m apart and at least one pin has no accuracy"
    return Verdict("UNCERTAIN", why, d)
