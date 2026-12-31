"""
Incident Token & Geohash System (hybrid of shikayat-sarathi-portal and the Nanded descriptive format).
Token format (built ONCE, never rebuilt):
    DEPT-AREA-CAT-URGENCY-DATE-SERIAL
Example:
    PWD-431601-C001-L4-20261209-482

- AREA     : GPS geohash if known at creation, else pincode, else taluka+locality code
- URGENCY  : L1-L6 AT CREATION (old tokens carry U1-U4 = L2, L3, L4, L6)
- DATE     : creation date of the root complaint
- SERIAL   : database id of the root complaint -> guarantees uniqueness

Live values (report count / frequency, current priority, refined geohash) are database
columns and are deliberately NOT part of the token.

Lifecycle: every grievance gets its own token at submission. When it is grouped into an
incident it ADOPTS the incident's token once (audited). The incident's token is the root
complaint's token and never changes. If an officer rejects the grouping, the grievance gets
its own token back.
"""
import hashlib
import re
from datetime import datetime, timezone
from typing import Optional, Dict, Any

from app.services import urgency as urgency_levels
from app.services.clustering import normalize_locality

BASE32 = "0123456789bcdefghjkmnpqrstuvwxyz"

# Human-readable department codes aligned 1:1 with data/department_directory.csv (D001-D020)
DEPT_SHORT_CODES = {
    "D001": "PWD",   # Public Works Department
    "D002": "WSD",   # Water Supply Department
    "D003": "SAN",   # Sanitation Department
    "D004": "HLT",   # Public Health Department
    "D005": "ELE",   # Electricity Distribution Department
    "D006": "REV",   # Revenue Department
    "D007": "RUR",   # Rural Development Department
    "D008": "MNC",   # Municipal Administration
    "D009": "WCD",   # Women and Child Development Department
    "D010": "SOC",   # Social Justice Department
    "D011": "EDU",   # Education Department
    "D012": "TRN",   # Transport Department
    "D013": "AGR",   # Agriculture Department
    "D014": "VET",   # Animal Husbandry Department
    "D015": "FCS",   # Food and Civil Supplies Department
    "D016": "POL",   # Police / Public Safety Liaison
    "D017": "WSC",   # District Women Support Cell
    "D018": "CHD",   # District Child Protection Unit
    "D019": "DIS",   # Disaster Management Cell
    "D020": "GEN",   # District Grievance Coordination Cell
}


UNROUTED_CODE = "GEN"   # District Grievance Coordination Cell (D020): the safe home for "department unknown"


def dept_code(department_id: Optional[str]) -> str:
    """Short code for a department id. A missing or unknown department is GEN, never a guessed department."""
    return DEPT_SHORT_CODES.get((department_id or "").strip().upper(), UNROUTED_CODE)


def encode_geohash(lat: float, lon: float, precision: int = 6) -> str:
    """Standard base32 geohash from GPS coordinates."""
    lat_interval = [-90.0, 90.0]
    lon_interval = [-180.0, 180.0]
    geohash = []
    bits = [16, 8, 4, 2, 1]
    bit = 0
    ch = 0
    even = True
    while len(geohash) < precision:
        if even:
            mid = (lon_interval[0] + lon_interval[1]) / 2
            if lon > mid:
                ch |= bits[bit]
                lon_interval[0] = mid
            else:
                lon_interval[1] = mid
        else:
            mid = (lat_interval[0] + lat_interval[1]) / 2
            if lat > mid:
                ch |= bits[bit]
                lat_interval[0] = mid
            else:
                lat_interval[1] = mid
        even = not even
        if bit < 4:
            bit += 1
        else:
            geohash.append(BASE32[ch])
            bit = 0
            ch = 0
    return "".join(geohash).upper()


def compute_area_geohash(
    taluka: Optional[str],
    locality: Optional[str],
    lat: Optional[float] = None,
    lon: Optional[float] = None,
    pincode: Optional[str] = None,
) -> str:
    """Uses GPS geohash when EXIF/GPS is available; otherwise pincode or deterministic taluka+locality code."""
    if lat is not None and lon is not None:
        return encode_geohash(lat, lon, precision=6)
    if pincode and re.fullmatch(r"\d{6}", pincode.strip()):
        return pincode.strip()
    tal = re.sub(r"[^a-z0-9]", "", (taluka or "nanded").lower())[:3].upper().ljust(3, "X")
    loc_norm = normalize_locality(locality or "general")
    loc_slug = re.sub(r"[^a-z0-9]", "", loc_norm)[:3].upper().ljust(3, "X")
    digest = hashlib.sha1(f"{tal}:{loc_norm}".encode("utf-8")).hexdigest()[:2].upper()
    return f"{tal}{loc_slug}{digest}"


def build_incident_token(
    department_id: Optional[str],
    geohash: str,
    category_id: Optional[str],
    urgency: Optional[str],
    created_at: Optional[datetime],
    serial: int,
) -> str:
    """Build a token. Call once per root complaint; the serial makes it globally unique."""
    dept = dept_code(department_id)
    cat = (category_id or "C001").upper()
    urg = urgency_levels.normalize(urgency) or urgency_levels.DEFAULT_LEVEL
    dt = (created_at or datetime.now(timezone.utc)).strftime("%Y%m%d")
    return f"{dept}-{geohash}-{cat}-{urg}-{dt}-{int(serial)}"


def ensure_grievance_token(g, db=None) -> str:
    """Give a grievance its own token if it has none. Never overwrites an existing token."""
    if g.incident_token:
        return g.incident_token
    if g.id is None and db is not None:
        db.flush()
    if g.id is None:
        raise ValueError("grievance must be flushed before a token can be built")
    if not g.geohash:
        g.geohash = compute_area_geohash(g.taluka, g.locality)
    g.incident_token = build_incident_token(
        g.department_id, g.geohash, g.category_id, g.priority, g.created_at, g.id,
    )
    return g.incident_token


def adopt_incident_token(g, incident, db) -> bool:
    """One-time move from a grievance's own token to its incident's token (audited)."""
    from app.db.models import AuditLog
    if not incident or not incident.incident_token or g.incident_token == incident.incident_token:
        return False
    old = g.incident_token
    g.incident_token = incident.incident_token
    db.add(AuditLog(
        actor="TOKEN_SERVICE", tool_action="adopt_incident_token",
        affected_record=g.reference_no, policy_rule="RULE_TOKEN_ADOPTION",
        summary=f"{g.reference_no} adopted incident token {incident.incident_token} (previous own token: {old}).",
    ))
    return True


def release_incident_token(g, db) -> bool:
    """Give a grievance its own token again after an officer rejects its grouping (audited).
    The token it was first issued comes back if the audit log still has it: urgency in a token is the one
    at creation, so rebuilding from today's priority would change the number the citizen was given."""
    from app.db.models import AuditLog
    old = g.incident_token
    db.flush()
    adopted = (db.query(AuditLog.summary)
               .filter(AuditLog.affected_record == g.reference_no, AuditLog.tool_action == "adopt_incident_token")
               .order_by(AuditLog.id.desc()).first())
    found = re.search(r"previous own token: ([^\s)]+)\)", adopted[0] or "") if adopted else None
    first = found.group(1) if found else None
    g.incident_token = (retarget_token_department(first, g.department_id)
                        if parse_token(first).get("serial") == g.id else None)
    ensure_grievance_token(g, db)
    if g.incident_token == old:
        return False
    db.add(AuditLog(
        actor="TOKEN_SERVICE", tool_action="release_incident_token",
        affected_record=g.reference_no, policy_rule="RULE_TOKEN_RELEASE",
        summary=f"{g.reference_no} left incident token {old}; own token {g.incident_token}.",
    ))
    return True


def retarget_token_department(token: Optional[str], department_id: Optional[str]) -> Optional[str]:
    """Swap ONLY the department code of an existing token. Area, category, urgency-at-creation, date and
    serial are kept, so the token stays unique and keeps meaning what it said when it was created.
    Returns None when the token cannot be parsed."""
    if not parse_token(token):
        return None
    parts = token.split("-")
    parts[0] = dept_code(department_id)
    return "-".join(parts)


def reissue_token_on_reroute(g, db, actor: str = "TOKEN_SERVICE") -> str:
    """Brings a grievance's token in line with its (new) department after a re-route. Audited.

    - Own token: only the department code changes; urgency, date and serial are preserved.
    - Root of an incident: the incident token and every ticket still holding it follow the new department,
      so a group never splits into tickets carrying different tokens.
    - Member of an incident re-routed to a different department: leaves the shared token and gets its own
      (the incident link in the database is kept).
    - Already correct: nothing changes and nothing is written.
    """
    from app.db.models import AuditLog, Incident, Grievance
    old = g.incident_token
    if not g.geohash:
        g.geohash = compute_area_geohash(g.taluka, g.locality)
    new_code = dept_code(g.department_id)

    parsed = parse_token(old)
    if parsed and parsed["department_code"] == new_code:
        return old

    shared = (db.query(Incident).filter(Incident.incident_token == old).first()) if old else None
    is_root = bool(shared and shared.root_grievance_id == g.reference_no)

    if shared and not is_root:
        # member leaving the shared token
        g.incident_token = build_incident_token(
            g.department_id, g.geohash, g.category_id, g.priority, g.created_at, g.id or 1)
        db.add(AuditLog(
            actor=actor, tool_action="reissue_token_on_reroute",
            affected_record=g.reference_no, policy_rule="RULE_TOKEN_REROUTE",
            summary=f"Re-routed to {g.department_id}: left shared incident token {old}, own token {g.incident_token}.",
        ))
        return g.incident_token

    new = retarget_token_department(old, g.department_id) or build_incident_token(
        g.department_id, g.geohash, g.category_id, g.priority, g.created_at, g.id or 1)
    g.incident_token = new
    moved = []
    if is_root:
        shared.incident_token = new
        for other in db.query(Grievance).filter(Grievance.incident_token == old,
                                                 Grievance.reference_no != g.reference_no).all():
            other.incident_token = new
            moved.append(other.reference_no)
    db.add(AuditLog(
        actor=actor, tool_action="reissue_token_on_reroute",
        affected_record=g.reference_no, policy_rule="RULE_TOKEN_REROUTE",
        summary=(f"Re-issued token on re-route: {old} -> {new}."
                 + (f" Incident token and {len(moved)} linked ticket(s) followed: {', '.join(moved)}." if is_root else "")),
    ))
    return new


def find_token_department_mismatches(db) -> list:
    """Tokens whose department code disagrees with the ticket's department, for tickets that own their token
    or are the root of an incident. Members that deliberately share a lead-department incident token are not listed."""
    from app.db.models import Incident, Grievance
    roots = {i.incident_token: i.root_grievance_id for i in db.query(Incident).filter(Incident.incident_token.isnot(None)).all()}
    out = []
    for g in db.query(Grievance).filter(Grievance.incident_token.isnot(None)).all():
        if g.incident_token in roots and roots[g.incident_token] != g.reference_no:
            continue
        p = parse_token(g.incident_token)
        if p and p["department_code"] != dept_code(g.department_id):
            out.append(g)
    return out


def repair_token_departments(db, actor: str = "TOKEN_REPAIR") -> int:
    """One-off cleanup for tokens left stale by earlier re-routes. Returns how many tickets were fixed."""
    fixed = 0
    for g in find_token_department_mismatches(db):
        before = g.incident_token
        reissue_token_on_reroute(g, db, actor=actor)
        fixed += int(g.incident_token != before)
    db.commit()
    return fixed


def parse_token(token: Optional[str]) -> Dict[str, Any]:
    """Parse a token. Understands the current format and the legacy '...-DATE-F{n}' format."""
    if not token:
        return {}
    parts = token.split("-")
    if len(parts) != 6:
        return {}
    out = {
        "department_code": parts[0],
        "geohash": parts[1],
        "category_id": parts[2],
        "urgency_code": parts[3],
        "urgency_level": urgency_levels.token_level(parts[3]),
        "date": parts[4],
    }
    if re.fullmatch(r"F\d+", parts[5]):
        out.update({"legacy": True, "frequency": parts[5]})
    elif parts[5].isdigit():
        out.update({"legacy": False, "serial": int(parts[5])})
    else:
        return {}
    return out
