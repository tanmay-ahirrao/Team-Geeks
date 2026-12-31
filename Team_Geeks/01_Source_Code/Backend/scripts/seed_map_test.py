"""Complaints at known positions for checking the staff map and hotspots (PRD Phase 4). Local demo only.

    python -m scripts.seed_map_test             # replace the test rows and print what to expect
    python -m scripts.seed_map_test --remove    # delete only those rows

Needs DEMO_MODE=true and ENV=dev. Rows are marked screened; no real complaint or model is involved.
"""
import math
import sys
from datetime import datetime, timedelta, timezone

from app.core.demo import demo_mode
from app.db.models import Grievance, GrievanceTask, GrievanceTaskHistory
from app.db.session import SessionLocal, init_db
from app.services import geo

PREFIX = "MAPTEST-"
M_PER_DEG = 111195.0        # metres in one degree of latitude (same sphere as haversine, R = 6371 km)

ROADS = ("C001", "D001")        # the demo accounts "officer" and GOV-PWD-001
WATER = ("C003", "D002")        # GOV-WSD-002
HARASSMENT = ("C017", "D017")


def _offset(lat, lon, north_m, east_m):
    return (round(lat + north_m / M_PER_DEG, 6),
            round(lon + east_m / (M_PER_DEG * math.cos(math.radians(lat))), 6))


def _together(lat, lon, n):
    """n pins on a ring of 8 m radius: one spot on screen, still separate positions."""
    return [_offset(lat, lon, 8 * math.cos(2 * math.pi * i / n), 8 * math.sin(2 * math.pi * i / n))
            for i in range(n)]


def _trail(lat, lon, n=16, step_m=22):
    """A west-to-east line. 22 m steps give every 100 m circle at least 5 pins, away from the 100 m edge."""
    return [_offset(lat, lon, 0, i * step_m) for i in range(n)]


# (name, taluka, centre lat, centre lon, [((category, department), position)], expected)
def spots():
    four, six, twelve = (18.9600, 77.1300), (18.8750, 77.2000), (19.2180, 77.6660)
    trail, split, harass = (19.1600, 77.5100), (19.2950, 77.3750), (19.4960, 77.6600)
    trail_points = _trail(*trail)
    mid = (trail[0], round((trail_points[0][1] + trail_points[-1][1]) / 2, 6))
    coarse = geo.coarsen(*harass)     # sensitive cases are only ever stored to about 1 km
    return [
        ("4 together", "Loha", *four, [(ROADS, p) for p in _together(*four, 4)],
         "No colour, no hotspot (4 is under 5). Each complaint mode (Roads): 4 markers."),
        ("6 together", "Kandhar", *six, [(WATER, p) for p in _together(*six, 6)],
         "GREEN, count 6. Water hotspot of 6."),
        ("12 together", "Bhokar", *twelve, [(ROADS, p) for p in _together(*twelve, 12)],
         "RED, count 12. Roads hotspot of 12."),
        ("Trail of 16", "Mudkhed", *mid, [(WATER, p) for p in trail_points],
         "One RED shape about 500 m long (pins span 330 m), count 16. Water hotspot of 16."),
        ("5 split 3 + 2", "Ardhapur", *split,
         [(ROADS if i < 3 else WATER, p) for i, p in enumerate(_together(*split, 5))],
         "All departments: GREEN, count 5. No hotspot. Roads only or Water only: no colour."),
        ("Harassment x1", "Hadgaon", *coarse, [(HARASSMENT, coarse)],
         "No colour, hotspot or marker, including Each complaint mode for Women Support Cell."),
    ]


def _delete(db):
    like = PREFIX + "%"
    db.query(GrievanceTaskHistory).filter(GrievanceTaskHistory.reference_no.like(like)).delete(synchronize_session=False)
    db.query(GrievanceTask).filter(GrievanceTask.reference_no.like(like)).delete(synchronize_session=False)
    return db.query(Grievance).filter(Grievance.reference_no.like(like)).delete(synchronize_session=False)


def _add(db, layout):
    now = datetime.now(timezone.utc).replace(tzinfo=None)
    n = 0
    for _name, taluka, _lat, _lon, pins, _expected in layout:
        for (category, department), (lat, lon) in pins:
            n += 1
            private = (category, department) == HARASSMENT
            status = "SENSITIVE_HOLD" if private else "TRIAGED"
            db.add(Grievance(
                reference_no=f"{PREFIX}{n:03d}", citizen_id="map_test", raw_text="Synthetic map test entry",
                language="English", category_id=category, department_id=department, taluka=taluka,
                locality="Map test", status=status, identity_mask=private,
                policy_verdict=status if private else "AUTO_HANDLE",     # set = screened
                latitude=lat, longitude=lon, location_source="GPS_COARSE" if private else "GPS",
                location_accuracy_m=1100.0 if private else 10.0,
                created_at=now - timedelta(days=n % 7, minutes=n), due_date=now + timedelta(days=5)))
    return n


def _nearby_others(db, layout, within_m=500):
    """Located complaints that are not ours but close enough to change a spot's expected count."""
    pins = [p for spot in layout for _, p in spot[4]]
    rows = (db.query(Grievance.reference_no, Grievance.latitude, Grievance.longitude)
            .filter(~Grievance.reference_no.like(PREFIX + "%"), Grievance.latitude.isnot(None),
                    Grievance.longitude.isnot(None)))
    return [ref for ref, lat, lon in rows
            if any(math.hypot((lat - a) * M_PER_DEG, (lon - b) * M_PER_DEG * math.cos(math.radians(a))) <= within_m
                   for a, b in pins)]


def main() -> None:
    if not demo_mode():
        sys.exit("Refusing to run: set DEMO_MODE=true (with ENV=dev). Nothing was changed.")
    init_db()
    db = SessionLocal()
    try:
        removed = _delete(db)
        if "--remove" in sys.argv:
            db.commit()
            print(f"Removed {removed} map test complaints.")
            return
        layout = spots()
        total = _add(db, layout)
        db.commit()
        print(f"Added {total} map test complaints ({PREFIX}*).\n")
        for name, taluka, lat, lon, pins, expected in layout:
            print(f"{name:<14} {taluka:<9} {lat:.6f}, {lon:.6f}\n    {expected}")
        others = _nearby_others(db, layout)
        if others:
            print(f"\nWARNING: {len(others)} other complaints are near a test spot and may change the counts: "
                  + " ".join(others[:10]))
    finally:
        db.close()


if __name__ == "__main__":
    main()
