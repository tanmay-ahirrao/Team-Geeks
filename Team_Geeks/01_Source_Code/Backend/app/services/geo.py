"""Location helpers: GPS sanity checks, privacy coarsening, and best-effort reverse geocoding.

Design rules
- No hard-coded taluka coordinates: a wrong auto-detected taluka would mis-route a complaint. The taluka
  is only *suggested* from a reverse-geocoded address; the citizen always sees and can change it.
- Reverse geocoding is optional. Offline / blocked / timeout -> returns no suggestion, never an error.
- Sensitive (identity-hidden) cases are stored with coarse coordinates only (about 1 km).
"""
import re
import time
import logging
from typing import Optional, Dict, Any, Tuple

import requests

from app.core.config import settings

logger = logging.getLogger(__name__)

# Generous box around Nanded district. It is a sanity check (catch swapped/garbage values or someone
# filing from another state), NOT a boundary: the real jurisdiction decision stays with the taluka.
DISTRICT_BOX = (18.0, 20.2, 76.6, 78.7)   # min_lat, max_lat, min_lon, max_lon

# Canonical taluka names exactly as the citizen app's dropdown lists them -> spellings seen in OSM / maps.
_TALUKA_ALIASES: Dict[str, Tuple[str, ...]] = {
    "Nanded": ("nanded",),
    "Ardhapur": ("ardhapur",),
    "Mudkhed": ("mudkhed",),
    "Bhokar": ("bhokar",),
    "Biloli": ("biloli",),
    "Degloor": ("degloor", "deglur"),
    "Kandhar": ("kandhar",),
    "Loha": ("loha",),
    "Naigaon": ("naigaon", "naigaon khairgaon", "khairgaon"),
    "Hadgaon": ("hadgaon",),
    "Kinwat": ("kinwat",),
    "Mahur": ("mahur", "mahoor", "mahurgad"),
    "Dharmabad": ("dharmabad",),
    "Umri": ("umri", "umari"),
    "Himayatnagar": ("himayatnagar",),
    "Mukhed": ("mukhed",),
}

# Address keys, most specific administrative level for a taluka first.
# NOTE: "state_district" is the DISTRICT (Nanded) and must never be read as a taluka.
_TALUKA_KEYS = ("county", "municipality", "city_district", "town", "city", "village", "suburb")
_LOCALITY_KEYS = ("neighbourhood", "suburb", "quarter", "hamlet", "village", "residential", "city_district", "town")


def valid_coords(lat: Optional[float], lon: Optional[float]) -> bool:
    try:
        return lat is not None and lon is not None and -90.0 <= float(lat) <= 90.0 and -180.0 <= float(lon) <= 180.0 \
            and not (float(lat) == 0.0 and float(lon) == 0.0)
    except (TypeError, ValueError):
        return False


def in_district(lat: float, lon: float) -> bool:
    a, b, c, d = DISTRICT_BOX
    return a <= lat <= b and c <= lon <= d


def coarsen(lat: float, lon: float, places: int = 2) -> Tuple[float, float]:
    """2 decimals is roughly 1.1 km: enough for an officer to find the ward, not the person's house."""
    return round(lat, places), round(lon, places)


def _word_match(text: str, alias: str) -> bool:
    return re.search(rf"(?<![a-z]){re.escape(alias)}(?![a-z])", text) is not None


def taluka_from_address(address: Dict[str, Any]) -> Optional[str]:
    """Pick the canonical taluka from an OSM-style address dict, or None if nothing matches."""
    if not isinstance(address, dict):
        return None
    for key in _TALUKA_KEYS:
        val = str(address.get(key) or "").lower()
        if not val:
            continue
        val = re.sub(r"\b(taluka|tehsil|tahsil|district|municipal council|municipal corporation)\b", " ", val)
        for canon, aliases in _TALUKA_ALIASES.items():
            if any(_word_match(val, a) for a in aliases):
                return canon
    return None


def locality_from_address(address: Dict[str, Any]) -> Optional[str]:
    if not isinstance(address, dict):
        return None
    for key in _LOCALITY_KEYS:
        v = str(address.get(key) or "").strip()
        if v:
            return v[:100]
    return None


_cache: Dict[Tuple[float, float], Tuple[float, Dict[str, Any]]] = {}
_CACHE_TTL = 3600
_CACHE_MAX = 2000


def reverse_geocode(lat: float, lon: float) -> Dict[str, Any]:
    """Best-effort {taluka, locality}. Never raises. Cached ~110 m cells to respect the provider's fair-use policy."""
    out: Dict[str, Any] = {"taluka": None, "locality": None, "source": None}
    if not settings.GEO_REVERSE_ENABLED:
        return out
    key = (round(lat, 3), round(lon, 3))
    hit = _cache.get(key)
    if hit and time.time() - hit[0] < _CACHE_TTL:
        return dict(hit[1])
    try:
        r = requests.get(
            settings.GEO_REVERSE_URL,
            params={"lat": f"{lat:.6f}", "lon": f"{lon:.6f}", "format": "jsonv2", "zoom": 14,
                    "addressdetails": 1, "accept-language": "en"},
            headers={"User-Agent": settings.GEO_USER_AGENT},
            timeout=settings.GEO_TIMEOUT_SECONDS,
        )
        if r.status_code == 200:
            addr = (r.json() or {}).get("address") or {}
            out = {"taluka": taluka_from_address(addr), "locality": locality_from_address(addr), "source": "reverse_geocode"}
        else:
            logger.warning("Reverse geocode HTTP %s", r.status_code)
    except Exception as e:  # network down, blocked, bad JSON, timeout: all just mean "no suggestion"
        logger.warning("Reverse geocode failed: %s", e)
        return out   # do not cache failures
    if len(_cache) >= _CACHE_MAX:
        _cache.clear()
    _cache[key] = (time.time(), dict(out))
    return out


def resolve(lat: float, lon: float) -> Dict[str, Any]:
    """Full answer for the citizen app after the pin button is pressed."""
    inside = in_district(lat, lon)
    res = {"in_district": inside, "taluka": None, "locality": None, "source": None}
    if inside:
        exact = taluka_from_point(lat, lon)           # official boundaries win when the file is present
        rg = reverse_geocode(lat, lon)                # still useful for the locality name
        res.update(taluka=exact or rg["taluka"], locality=rg["locality"],
                   source="boundary" if exact else rg["source"])
    return res


_last_search = [0.0]


def search_places(query: str) -> list:
    """Landmark search inside the district, only when the citizen presses the button. Never raises.
    At most one request a second, as the public OpenStreetMap service requires."""
    if not settings.GEO_REVERSE_ENABLED or time.time() - _last_search[0] < 1.0:
        return []
    _last_search[0] = time.time()
    a, b, c, d = DISTRICT_BOX
    try:
        r = requests.get(settings.GEO_SEARCH_URL,
                         params={"q": query, "format": "jsonv2", "limit": 5, "bounded": 1,
                                 "viewbox": f"{c},{b},{d},{a}", "accept-language": "en"},
                         headers={"User-Agent": settings.GEO_USER_AGENT}, timeout=settings.GEO_TIMEOUT_SECONDS)
        out = []
        for item in (r.json() if r.status_code == 200 else []):
            lat, lon = float(item["lat"]), float(item["lon"])
            if in_district(lat, lon):
                out.append({"name": str(item.get("display_name", ""))[:160], "latitude": lat, "longitude": lon})
        return out
    except Exception as e:
        logger.warning("Landmark search failed: %s", e)
        return []


# ---------------------------------------------------------------------------
# Distance
# ---------------------------------------------------------------------------
import math


def haversine_m(lat1: float, lon1: float, lat2: float, lon2: float) -> float:
    """Great-circle distance in metres."""
    r = 6371000.0
    p1, p2 = math.radians(lat1), math.radians(lat2)
    dp, dl = p2 - p1, math.radians(lon2 - lon1)
    a = math.sin(dp / 2) ** 2 + math.cos(p1) * math.cos(p2) * math.sin(dl / 2) ** 2
    return 2 * r * math.asin(min(1.0, math.sqrt(a)))


# ---------------------------------------------------------------------------
# Official taluka boundaries (optional). Drop a GeoJSON FeatureCollection at app/data/taluka_boundaries.geojson
# (or set GEO_BOUNDARIES_PATH). Each feature needs a name property (taluka / tehsil / NAME ...) and a Polygon or
# MultiPolygon geometry in lon/lat. Exact, offline, and the preferred source whenever it is present.
# ---------------------------------------------------------------------------
import json
import os

_NAME_PROPS = ("taluka", "TALUKA", "Taluka", "tehsil", "TEHSIL", "Tehsil", "tahsil", "TAHSIL", "Tahsil", "name", "NAME", "Name", "NAME_3", "sdtname", "SDT_NAME")
_boundaries: Optional[list] = None
_boundaries_src: Optional[str] = None


def canonical_taluka(name: Any) -> Optional[str]:
    t = re.sub(r"\b(taluka|tehsil|tahsil|sub-?district)\b", " ", str(name or "").lower())
    t = re.sub(r"[^a-z ]", " ", t)
    t = re.sub(r"\s+", " ", t).strip()
    if not t:
        return None
    for canon, aliases in _TALUKA_ALIASES.items():
        if t in aliases or any(_word_match(t, a) for a in aliases):
            return canon
    return None


def _ring_bbox(ring):
    xs = [p[0] for p in ring]
    ys = [p[1] for p in ring]
    return (min(xs), min(ys), max(xs), max(ys))


def _in_ring(lon: float, lat: float, ring) -> bool:
    inside = False
    n = len(ring)
    j = n - 1
    for i in range(n):
        xi, yi = ring[i][0], ring[i][1]
        xj, yj = ring[j][0], ring[j][1]
        if (yi > lat) != (yj > lat) and lon < (xj - xi) * (lat - yi) / ((yj - yi) or 1e-12) + xi:
            inside = not inside
        j = i
    return inside


def _in_polygon(lon: float, lat: float, poly) -> bool:
    """poly = [outer_ring, hole1, hole2, ...]"""
    if not poly or not _in_ring(lon, lat, poly[0]):
        return False
    return not any(_in_ring(lon, lat, h) for h in poly[1:])


def _boundaries_path() -> str:
    if settings.GEO_BOUNDARIES_PATH:
        return settings.GEO_BOUNDARIES_PATH
    return os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "data", "taluka_boundaries.geojson")


def load_boundaries(force: bool = False) -> list:
    """[(canonical_taluka, bbox, [polygon, ...]), ...]; empty list when no usable file exists."""
    global _boundaries, _boundaries_src
    path = _boundaries_path()
    if _boundaries is not None and not force and _boundaries_src == path:
        return _boundaries
    out: list = []
    try:
        if os.path.isfile(path):
            data = json.load(open(path, encoding="utf-8"))
            for f in (data.get("features") or []):
                props = f.get("properties") or {}
                name = next((canonical_taluka(props.get(k)) for k in _NAME_PROPS if props.get(k)), None)
                if not name:
                    name = next((canonical_taluka(v) for v in props.values() if isinstance(v, str)), None)
                g = f.get("geometry") or {}
                polys = [g["coordinates"]] if g.get("type") == "Polygon" else (g.get("coordinates") if g.get("type") == "MultiPolygon" else [])
                if name and polys:
                    bbox = _ring_bbox([p for poly in polys for p in poly[0]])
                    out.append((name, bbox, polys))
            logger.info("Loaded %d taluka boundary features from %s", len(out), path)
    except Exception as e:
        logger.warning("Could not load taluka boundaries (%s): %s", path, e)
        out = []
    _boundaries, _boundaries_src = out, path
    return out


def taluka_from_point(lat: float, lon: float) -> Optional[str]:
    """Exact taluka for a point from the official boundary file, or None (no file / not inside any polygon)."""
    for name, (x0, y0, x1, y1), polys in load_boundaries():
        if x0 <= lon <= x1 and y0 <= lat <= y1 and any(_in_polygon(lon, lat, p) for p in polys):
            return name
    return None
