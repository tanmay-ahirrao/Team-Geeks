"""Synthetic map data so the Map & Equity tab has something to show. Local demo only.

    python -m scripts.seed_map_demo            # add 14 located complaints (two hotspots)
    python -m scripts.seed_map_demo --remove   # delete only those rows
"""
import sys
from datetime import datetime, timedelta, timezone

from app.core.config import settings
from app.db.models import Grievance, GrievanceTask, GrievanceTaskHistory
from app.db.session import SessionLocal, init_db

PREFIX = "MAPDEMO-"
# (category, taluka, locality, lat, lon, how many) - approximate points, not real complaints
SPOTS = [
    ("C009", "Nanded", "Vazirabad", 19.1580, 77.3100, 4),
    ("C003", "Nanded", "Shivaji Nagar", 19.1530, 77.3300, 4),
    ("C006", "Degloor", "Degloor Town", 18.5480, 77.5770, 2),
    ("C003", "Kinwat", "Kinwat Town", 19.6250, 78.2000, 2),
    ("C009", "Bhokar", "Bhokar Town", 19.2180, 77.6660, 2),
]


def main() -> None:
    if settings.ENV == "prod":
        sys.exit("Refusing to add demo data with ENV=prod.")
    init_db()
    db = SessionLocal()
    db.query(GrievanceTaskHistory).filter(GrievanceTaskHistory.reference_no.like(PREFIX + "%")).delete(synchronize_session=False)
    db.query(GrievanceTask).filter(GrievanceTask.reference_no.like(PREFIX + "%")).delete(synchronize_session=False)
    removed = db.query(Grievance).filter(Grievance.reference_no.like(PREFIX + "%")).delete(synchronize_session=False)
    if "--remove" not in sys.argv:
        now = datetime.now(timezone.utc).replace(tzinfo=None)
        n = 0
        for cat, taluka, locality, lat, lon, count in SPOTS:
            for i in range(count):
                n += 1
                db.add(Grievance(reference_no=f"{PREFIX}{n:03d}", citizen_id="map_demo", raw_text="Synthetic map demo entry",
                                 language="English", category_id=cat, taluka=taluka, locality=locality, status="RECEIVED",
                                 latitude=lat + i * 0.0012, longitude=lon + i * 0.0012, location_source="DEMO",
                                 created_at=now - timedelta(days=i), due_date=now + timedelta(days=3 - i)))
        print(f"Added {n} demo complaints.")
    else:
        print(f"Removed {removed} demo complaints.")
    db.commit()
    db.close()


if __name__ == "__main__":
    main()
