"""The recurrence hint must not treat different areas as one, and must still see one area written two ways."""
import uuid
from datetime import datetime, timedelta, timezone

import pytest

from app.db.models import Grievance
from app.db.session import SessionLocal, init_db
from app.services.clustering import _same_recurrence_area, clustering_engine

SAME = [
    ("Ward 3", "ward 3"), ("Ward 3", "Ward No. 3"), ("Ward 3", "Ward 03"), ("Ward 3", "वॉर्ड ३"),
    ("Ward 3", "प्रभाग क्रमांक ३"), ("Vazirabad", "Wazirabad"), ("Vazirabad", "वजिराबादमध्ये"), ("Kautha", "कौठा"),
    ("CIDCO Ward 3", "सिडको वॉर्ड ३"), ("Gandhi Nagar", "गांधी नगर"), ("Indira Nagar", "इंदिरा नगर"),
    ("Anand Colony", "आनंद कॉलनी"), ("Station Road", "स्टेशन रोड"), ("Shivaji Nagar", "Shivajinagar"),
    ("Shivaji Nagar", "Shivaji Nagar Ward 3"), ("Taroda", "Taroda Khurd"),
]
DIFFERENT = [
    ("Ward 3", "Ward 8"), ("Ward 3", "वॉर्ड ८"), ("Sector 1", "Sector 11"), ("CIDCO Ward 3", "CIDCO Ward 8"),
    ("Ward 3 CIDCO", "Ward 3 Vazirabad"), ("Gandhi Nagar", "Indira Nagar"), ("Gandhi Nagar", "इंदिरा नगर"),
    ("Shivaji Nagar", "Ganesh Nagar"), ("Vazirabad", "Station Road"), ("Vazirabad", "Ward 3"), ("Vazirabad", ""),
]


@pytest.mark.parametrize("a,b", SAME)
def test_variants_of_one_area_match(a, b):
    assert _same_recurrence_area(a, b) and _same_recurrence_area(b, a)


@pytest.mark.parametrize("a,b", DIFFERENT)
def test_different_areas_do_not_match(a, b):
    assert not _same_recurrence_area(a, b) and not _same_recurrence_area(b, a)


@pytest.mark.parametrize("earlier,hint_expected", [("Ward 8", False), ("वॉर्ड ३", True)])
def test_detect_recurrence_checks_the_area(earlier, hint_expected):
    init_db()
    now = datetime.now(timezone.utc)
    taluka = f"T{uuid.uuid4().hex[:8]}"                      # keeps other tests' cases out
    fields = dict(citizen_id="cit_ra", raw_text="Blocked drainage overflowing", language="English", category_id="C008",
                  normalized_text="blocked drainage overflowing sewage water", taluka=taluka)
    with SessionLocal() as db:
        prev = Grievance(reference_no=f"RA-{uuid.uuid4().hex[:8]}", locality=earlier, status="RESOLVED",
                         updated_at=now - timedelta(days=2), **fields)
        curr = Grievance(reference_no=f"RA-{uuid.uuid4().hex[:8]}", locality="Ward 3", status="IN_PROGRESS", **fields)
        db.add_all([prev, curr])
        db.commit()
        try:
            assert (clustering_engine.detect_recurrence(curr, db) is not None) is hint_expected
        finally:
            db.delete(prev)
            db.delete(curr)
            db.commit()
