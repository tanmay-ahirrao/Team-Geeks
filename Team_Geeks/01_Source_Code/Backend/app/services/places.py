"""Ward or village, nearby landmark and asset numbers, from files we are given. Nothing is ever guessed:
with no files, or for a position that is not usable, every field stays blank."""
import csv
import json
import logging
import re
from pathlib import Path
from typing import Dict, List, Optional, Tuple

from app.core.config import settings
from app.services import geo, location

logger = logging.getLogger(__name__)
_cache: Dict[str, tuple] = {}


def normalize_asset(text: Optional[str]) -> str:
    """Exact comparison key: upper case, without spaces, dashes, dots or a leading "pole no"."""
    t = re.sub(r"^(pole|asset|no|number|#|\s|\.|:)+", "", (text or "").strip(), flags=re.I)
    return re.sub(r"[\s\-_./]", "", t).upper()


def clean_asset(text: Optional[str]) -> Optional[str]:
    t = " ".join((text or "").split())[:40]
    return t or None


def _stamp(path: Path):
    return path.stat().st_mtime_ns if path.exists() else None


def _file(name: str, parse):
    path = Path(settings.PLACES_DIR) / name
    key = str(path.resolve())
    stamp = _stamp(path)
    hit = _cache.get(key)
    if hit and hit[0] == stamp:
        return hit[1]
    data = []
    if stamp is not None:
        try:
            data = parse(path)
        except Exception as e:                       # a bad file must never break complaint handling
            logger.warning("Place file %s ignored: %s", path, e)
    _cache[key] = (stamp, data)
    return data


def _wards(path: Path) -> List[dict]:
    out = []
    for f in json.loads(path.read_text(encoding="utf-8")).get("features", []):
        name = str((f.get("properties") or {}).get("name") or "").strip()
        geom = f.get("geometry") or {}
        polys = [geom["coordinates"]] if geom.get("type") == "Polygon" else \
            geom["coordinates"] if geom.get("type") == "MultiPolygon" else []
        if name and polys:
            out.append({"name": name, "polygons": polys})
    return out


def _rows(path: Path, key: str) -> List[dict]:
    out = []
    with path.open(encoding="utf-8-sig", newline="") as fh:
        for r in csv.DictReader(fh):
            try:
                out.append({**r, "lat": float(r["latitude"]), "lon": float(r["longitude"])})
            except (KeyError, TypeError, ValueError):
                continue
    return [r for r in out if (r.get(key) or "").strip()]


def _in_ring(lon: float, lat: float, ring) -> bool:
    inside = False
    for i in range(len(ring)):
        (x1, y1), (x2, y2) = ring[i][:2], ring[i - 1][:2]
        if (y1 > lat) != (y2 > lat) and lon < (x2 - x1) * (lat - y1) / (y2 - y1) + x1:
            inside = not inside
    return inside


def ward_for(lat: float, lon: float) -> Optional[str]:
    for w in _file("wards.geojson", _wards):
        for poly in w["polygons"]:
            if poly and _in_ring(lon, lat, poly[0]) and not any(_in_ring(lon, lat, h) for h in poly[1:]):
                return w["name"][:100]
    return None


def nearest_landmark(lat: float, lon: float) -> Optional[Tuple[str, float]]:
    best = None
    for r in _file("landmarks.csv", lambda p: _rows(p, "name")):
        d = geo.haversine_m(lat, lon, r["lat"], r["lon"])
        if d <= settings.LANDMARK_RADIUS_M and (best is None or d < best[1]):
            best = (r["name"].strip()[:160], d)
    return best


def asset_verified(number: Optional[str], lat: float, lon: float) -> bool:
    key = normalize_asset(number)
    if not key:
        return False
    return any(normalize_asset(r["asset_id"]) == key and geo.haversine_m(lat, lon, r["lat"], r["lon"]) <= settings.ASSET_VERIFY_M
               for r in _file("assets.csv", lambda p: _rows(p, "asset_id")))


def enrich(g) -> None:
    """Fill the place fields from the files. Safe to repeat (also after an officer moves the pin)."""
    g.ward_or_village = g.nearby_landmark = g.nearby_landmark_m = None
    g.asset_verified = False
    if g.identity_mask or not location.usable_position(g):
        return
    g.ward_or_village = ward_for(g.latitude, g.longitude)
    near = nearest_landmark(g.latitude, g.longitude)
    if near:
        g.nearby_landmark, g.nearby_landmark_m = near[0], round(near[1])
    g.asset_verified = asset_verified(g.asset_number, g.latitude, g.longitude)
