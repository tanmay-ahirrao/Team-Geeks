"""Complaint location (Track 1): what was captured, how sure we are, and the sensitive-case protection.

Shared format: latitude, longitude, accuracy_m, source (GPS | MANUAL_PIN | PHOTO_EXIF, "_COARSE" when protected),
confirmed_by, landmark, needs_review, captured_at. In the database some carry a location_ prefix, because
`needs_review` already belongs to urgency.
"""
from datetime import datetime, timedelta, timezone
from typing import Optional

from sqlalchemy.orm import Session

from app.core.config import settings
from app.db.models import Grievance, LocationHistory
from app.services import geo

_DRAG_TOLERANCE_M = 3


def _number(value, low, high) -> Optional[float]:
    try:
        v = float(value)
    except (TypeError, ValueError):
        return None
    return v if low <= v <= high else None


def captured_time(text: Optional[str]) -> Optional[datetime]:
    """The phone's capture time. Ignored if unreadable, in the future, or over 7 days old (offline queue)."""
    try:
        when = datetime.fromisoformat((text or "").replace("Z", "+00:00"))
    except ValueError:
        return None
    if when.tzinfo is None:
        when = when.replace(tzinfo=timezone.utc)
    now = datetime.now(timezone.utc)
    return when if now - timedelta(days=7) <= when <= now + timedelta(minutes=5) else None


def shared_pin(latitude, longitude, accuracy, source, device_lat, device_lon):
    """(lat, lon, accuracy_m, source) for a position the citizen shared, or None if unusable.
    A manual pin never carries an accuracy, and a "GPS" pin that was moved off the device reading is manual."""
    if not geo.valid_coords(latitude, longitude) or not geo.in_district(float(latitude), float(longitude)):
        return None
    lat, lon = float(latitude), float(longitude)
    manual = source == "MANUAL_PIN" or (
        geo.valid_coords(device_lat, device_lon)
        and geo.haversine_m(lat, lon, float(device_lat), float(device_lon)) > _DRAG_TOLERANCE_M)
    if manual:
        return lat, lon, None, "MANUAL_PIN"
    acc = _number(accuracy, 0, 100000)
    return lat, lon, round(acc, 1) if acc is not None else None, "GPS"


def review_reasons(g: Grievance) -> list:
    """Why the position is uncertain, in words for an officer. Empty when an officer has reviewed it."""
    if g.location_reviewed_by:
        return []
    if g.latitude is None or g.longitude is None:
        return ["No position was shared"]
    out = []
    if (g.location_source or "").startswith("MANUAL"):
        out.append("Pin placed by hand, so there is no GPS accuracy")
    elif g.location_accuracy_m is None:
        out.append("Accuracy unknown")
    elif g.location_accuracy_m > settings.LOCATION_MAX_ACCURACY_M:
        out.append(f"GPS accuracy about {int(round(g.location_accuracy_m))} m is worse than {settings.LOCATION_MAX_ACCURACY_M} m")
    if g.location_flag and g.location_flag.startswith("PHOTO_PIN_MISMATCH_"):
        out.append("A photo was taken about " + g.location_flag[len("PHOTO_PIN_MISMATCH_"):-1] + " m from the pin")
    elif g.location_flag:
        out.append(g.location_flag)
    return out


def needs_review(g: Grievance) -> bool:
    """Uncertain: no position, a manual pin, unknown or poor accuracy, or a photo that disagrees.
    A position an officer has confirmed or corrected on site is no longer uncertain."""
    return getattr(g, "taluka", None) == "Unknown" or bool(review_reasons(g))


def usable_position(g: Grievance, max_accuracy: Optional[float] = None) -> bool:
    """A position good enough to compare places or look up ward and landmark: not protected, and either a GPS
    reading no worse than `max_accuracy`, or a pin placed by a person (a manual or officer pin has no accuracy)."""
    if g.latitude is None or g.longitude is None or (g.location_source or "").endswith("_COARSE"):
        return False
    if g.location_accuracy_m is None:
        return g.location_source in ("MANUAL_PIN", "OFFICER_PIN")
    return g.location_accuracy_m <= (settings.LOCATION_MAX_ACCURACY_M if max_accuracy is None else max_accuracy)


def check_photo(g: Grievance, gps: Optional[dict]) -> None:
    """Flag (never move the pin) when a photo was taken far from it. Skipped for protected positions."""
    if not gps or g.latitude is None or (g.location_source or "").endswith("_COARSE") \
            or g.location_source == "PHOTO_EXIF" or not geo.valid_coords(gps.get("lat"), gps.get("lon")):
        return
    dist = geo.haversine_m(g.latitude, g.longitude, float(gps["lat"]), float(gps["lon"]))
    if dist > settings.PHOTO_PIN_MISMATCH_M:
        g.location_flag = f"PHOTO_PIN_MISMATCH_{int(round(dist))}M"
        g.location_needs_review = True


def record(db: Session, g: Grievance, kind: str, lat, lon, accuracy, source: str, captured_at=None) -> None:
    """History is only ever added to. Call protect() afterwards so protected cases keep coarse rows only."""
    db.add(LocationHistory(grievance_id=g.reference_no, kind=kind, latitude=float(lat), longitude=float(lon),
                           accuracy_m=accuracy, source=source, actor="CITIZEN", captured_at=captured_at))


def protect(db: Session, g: Grievance) -> None:
    """Sensitive cases keep only the approximate (~1 km) area. Safe to repeat; run it again after anything
    that can mark a case sensitive, including after exact coordinates were already stored."""
    if not g.identity_mask:
        return
    if g.latitude is not None:
        g.latitude, g.longitude = geo.coarsen(g.latitude, g.longitude)
        g.location_accuracy_m = None
        if g.location_source and not g.location_source.endswith("_COARSE"):
            g.location_source += "_COARSE"
    g.landmark = None
    g.ward_or_village = g.nearby_landmark = g.nearby_landmark_m = g.asset_number = None
    g.asset_verified = False
    if g.original_latitude is not None:
        g.original_latitude, g.original_longitude = geo.coarsen(g.original_latitude, g.original_longitude)
        g.original_accuracy_m = None
        if g.original_source and not g.original_source.endswith("_COARSE"):
            g.original_source += "_COARSE"
    g.location_captured_at = None
    g.capture_seconds = None
    db.flush()
    for row in db.query(LocationHistory).filter(LocationHistory.grievance_id == g.reference_no):
        row.latitude, row.longitude = geo.coarsen(row.latitude, row.longitude)
        row.accuracy_m = row.captured_at = None
        if not row.source.endswith("_COARSE"):
            row.source += "_COARSE"


# ---------------------------------------------------------------------------------- officer view and correction
class CorrectionError(Exception):
    def __init__(self, status: int, message: str):
        super().__init__(message)
        self.status, self.message = status, message


def _point(latitude, longitude, accuracy, source, confirmed_by=None) -> dict:
    return {"latitude": latitude, "longitude": longitude, "accuracy_m": accuracy, "source": source,
            "confirmed_by": confirmed_by}


def directions_url(g: Grievance) -> Optional[str]:
    if g.latitude is None or g.longitude is None:
        return None
    return f"https://www.google.com/maps/dir/?api=1&destination={g.latitude:.6f},{g.longitude:.6f}&travelmode=driving"


def staff_view(db: Session, g: Grievance) -> dict:
    """Everything an officer needs to reach the spot and judge how far to trust it. For a protected case the
    stored position is already the approximate area, and so is everything derived from it."""
    corrected = g.original_source is not None or g.original_latitude is not None
    history = (db.query(LocationHistory).filter(LocationHistory.grievance_id == g.reference_no)
               .order_by(LocationHistory.id).all())
    return {
        "reference_no": g.reference_no,
        "has_location": g.latitude is not None,
        "protected": bool(g.identity_mask),
        "current": _point(g.latitude, g.longitude, g.location_accuracy_m, g.location_source, g.location_confirmed_by),
        "original": _point(g.original_latitude, g.original_longitude, g.original_accuracy_m, g.original_source)
        if corrected else None,
        "captured_at": g.location_captured_at.isoformat() if g.location_captured_at else None,
        "needs_review": bool(review_reasons(g)),      # worked out now, so cases from before the flag existed are right too
        "review_reasons": review_reasons(g),
        "reviewed_by": g.location_reviewed_by,
        "reviewed_at": g.location_reviewed_at.isoformat() if g.location_reviewed_at else None,
        "citizen_landmark": g.landmark,
        "place": {"ward_or_village": g.ward_or_village, "nearby_landmark": g.nearby_landmark,
                  "nearby_landmark_m": g.nearby_landmark_m, "asset_number": g.asset_number,
                  "asset_verified": bool(g.asset_verified)},
        "directions_url": directions_url(g),
        "history": [{"kind": h.kind, "latitude": h.latitude, "longitude": h.longitude, "accuracy_m": h.accuracy_m,
                     "source": h.source, "actor": h.actor, "note": h.note,
                     "at": h.created_at.isoformat() if h.created_at else None} for h in history],
    }


def officer_correct(db: Session, g: Grievance, officer, latitude, longitude, accuracy, note) -> dict:
    """An officer on site confirms the position as it is, or moves it. The citizen's own position is copied aside
    the first time it moves and never changed; every step is added to the history and the audit log."""
    from app.db.models import AuditLog
    from app.services import places
    note = " ".join((note or "").split())
    if len(note) < 5:
        raise CorrectionError(422, "Add a note of at least 5 characters saying what you found on site.")
    moving = latitude is not None or longitude is not None
    if moving and (not geo.valid_coords(latitude, longitude) or not geo.in_district(float(latitude), float(longitude))):
        raise CorrectionError(422, "That position is outside the district.")
    if not moving and g.latitude is None:
        raise CorrectionError(422, "This case has no position to confirm. Place a pin instead.")
    now = datetime.now(timezone.utc)
    moved_m = None
    if moving:
        if g.latitude is not None:
            moved_m = geo.haversine_m(g.latitude, g.longitude, float(latitude), float(longitude))
            if g.original_latitude is None:
                g.original_latitude, g.original_longitude = g.latitude, g.longitude
                g.original_accuracy_m, g.original_source = g.location_accuracy_m, g.location_source
        g.latitude, g.longitude = float(latitude), float(longitude)
        g.location_source = "OFFICER_PIN"
        g.location_accuracy_m = round(_number(accuracy, 0, 100000), 1) if _number(accuracy, 0, 100000) is not None else None
        g.location_confirmed_by = "OFFICER"
    g.location_reviewed_by, g.location_reviewed_at = officer.username, now
    g.location_needs_review = False
    db.add(LocationHistory(grievance_id=g.reference_no, kind="OFFICER_CORRECTION" if moving else "OFFICER_CONFIRM",
                           latitude=g.latitude, longitude=g.longitude, accuracy_m=g.location_accuracy_m,
                           source=g.location_source, actor=officer.username, note=note[:300], captured_at=now))
    protected = bool(g.identity_mask)
    db.add(AuditLog(actor=officer.username, tool_action="correct_location" if moving else "confirm_location",
                    affected_record=g.reference_no, policy_rule="RULE_OFFICER_LOCATION_CORRECTION",
                    summary=(f"Officer {officer.username} moved the position by about {int(round(moved_m))} m. " if moved_m is not None
                             else f"Officer {officer.username} {'placed' if moving else 'confirmed'} the position. ")
                    + ("Protected case: only the approximate area is kept. " if protected else "") + f"Note: {note[:300]}"))
    db.flush()
    protect(db, g)
    places.enrich(g)
    g.location_needs_review = needs_review(g)
    return {"moved_m": None if moved_m is None or protected else round(moved_m), "protected": protected}
