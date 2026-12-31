"""Code decides the place first: similar wording in different places is not a duplicate."""
import re

from app.services import place_match
from app.services.clustering import fuzzy_locality_sim, normalize_locality

_DEVANAGARI = re.compile(r"[\u0900-\u097F]")


def compare(a, b) -> str:
    """'same' | 'different' | 'unknown'. Positions decide first (distance, GPS accuracy, registered assets: the same rules
    the clustering engine and the officer view use); area names decide only when positions cannot."""
    by_position = place_match.compare(a, b).kind
    if by_position == "SEPARATE":
        return "different"
    if by_position == "LIKELY":
        return "same"
    ta, tb = (a.taluka or "").strip().lower(), (b.taluka or "").strip().lower()
    if ta and tb and ta != tb:
        return "different"
    x, y = normalize_locality(a.locality), normalize_locality(b.locality)
    if not x or not y or "general area" in (x, y) or "unknown" in (x, y):
        return "unknown"
    nx, ny = [int(n) for n in re.findall(r"\d+", x)], [int(n) for n in re.findall(r"\d+", y)]
    if nx and ny and nx != ny:                      # sector 1 is not sector 12
        return "different"
    if x == y:
        return "same"
    if bool(_DEVANAGARI.search(x)) != bool(_DEVANAGARI.search(y)):
        return "unknown"                            # a name we cannot transliterate
    return "same" if fuzzy_locality_sim(x, y) >= 0.85 else "different"
