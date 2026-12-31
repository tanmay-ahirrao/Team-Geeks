"""Step 0 tests: different-locality ranked_matches, empty taluka, landmark conflicts/aliases, and Hindi/Marathi/romanised negations."""
from __future__ import annotations

import csv
import uuid
from datetime import datetime, timezone
from pathlib import Path

import pytest

from app.db.models import Grievance
from app.db.session import SessionLocal, init_db
from app.services.clustering import areas_conflict, clustering_engine
from app.services.normalizer import normalize_to_english

ROOT = Path(__file__).resolve().parent.parent


def test_different_locality_pairs_do_not_group_in_ranked_matches():
    init_db()
    now = datetime.now(timezone.utc).replace(tzinfo=None)
    with open(ROOT / "eval" / "e5" / "pairs.csv", encoding="utf-8") as f:
        diff_pairs = [r for r in csv.DictReader(f) if r["type"] == "different_locality"]
    assert len(diff_pairs) == 5

    with SessionLocal() as db:
        try:
            for i, r in enumerate(diff_pairs):
                t = uuid.uuid4().hex[:6]
                g1 = Grievance(
                    reference_no=f"S0A-{t}-{i}", citizen_id="c1",
                    raw_text=r["text_a"], normalized_text=normalize_to_english(r["text_a"]),
                    taluka=r["taluka_a"], locality=r["locality_a"],
                    category_id="C001", department_id="D001", status="RECEIVED", created_at=now,
                )
                g2 = Grievance(
                    reference_no=f"S0B-{t}-{i}", citizen_id="c2",
                    raw_text=r["text_b"], normalized_text=normalize_to_english(r["text_b"]),
                    taluka=r["taluka_b"], locality=r["locality_b"],
                    category_id="C001", department_id="D001", status="RECEIVED", created_at=now,
                )
                db.add_all([g1, g2])
                db.flush()
                hits = [c.reference_no for c, _s in clustering_engine.ranked_matches(g2, db) if c.reference_no == g1.reference_no]
                assert not hits, f"Different-locality pair {i} wrongly grouped: {r}"
        finally:
            db.rollback()


def test_empty_taluka_does_not_match_named_taluka():
    init_db()
    now = datetime.now(timezone.utc).replace(tzinfo=None)
    with SessionLocal() as db:
        try:
            t = uuid.uuid4().hex[:6]
            g_empty = Grievance(
                reference_no=f"S0E1-{t}", citizen_id="c1",
                raw_text="Big pothole on main road", normalized_text="Big pothole on main road",
                taluka="", locality="Main Road",
                category_id="C001", department_id="D001", status="RECEIVED", created_at=now,
            )
            g_kinwat = Grievance(
                reference_no=f"S0E2-{t}", citizen_id="c2",
                raw_text="Big pothole on main road", normalized_text="Big pothole on main road",
                taluka="Kinwat", locality="Main Road",
                category_id="C001", department_id="D001", status="RECEIVED", created_at=now,
            )
            db.add_all([g_empty, g_kinwat])
            db.flush()
            hits = [c.reference_no for c, _s in clustering_engine.ranked_matches(g_empty, db) if c.reference_no == g_kinwat.reference_no]
            assert not hits
        finally:
            db.rollback()


@pytest.mark.parametrize("a,b,conflict", [
    ("Station Road", "Airport Road", True),
    ("Station Road", "Bus Stand Area", True),
    ("Station Road", "Railway Station Area", False),
    ("Station Road", "स्टेशन रोड", False),
    ("Station Road", "Vazirabad", False),
])
def test_station_road_vs_airport_road_and_aliases(a, b, conflict):
    assert areas_conflict(a, b) is conflict


@pytest.mark.parametrize("pos,neg", [
    # Hindi
    ("हमारे मोहल्ले में कचरा गाड़ी रोज़ आ रही है", "हमारे मोहल्ले में कचरा गाड़ी तीन दिन से नहीं आई"),
    # Marathi
    ("कचरा गाडी रोज येत आहे", "कचरा गाडी तीन दिवसांपासून आली नाही"),
    # Romanised
    ("paani aa raha hai subah se", "paani nahi aa raha hai subah se"),
])
def test_normalizer_preserves_negation_across_languages(pos, neg):
    n_pos = normalize_to_english(pos)
    n_neg = normalize_to_english(neg)
    assert n_pos != n_neg
    assert "not_coming" in n_neg
    assert "not_coming" not in n_pos


@pytest.mark.parametrize("text,expected_terms", [
    ("नल से गंदा पानी आ रहा है", ("contaminated", "dirty")),
    ("नाली से रोज़ बदबू आ रही है", ("blocked drainage", "foul smell")),
    ("रस्त्यावर गटाराचे पाणी येत आहे", ("blocked drainage", "sewage")),
    ("sadak par naali ka paani aa raha hai", ("blocked drainage", "sewage")),
    ("रास्ता बंद है", ("रास्ता बंद है",)),
])
def test_fault_complaints_are_never_marked_working_normally(text, expected_terms):
    norm = normalize_to_english(text)
    assert "working_normally" not in norm
    assert "service_active_regularly" not in norm
    for term in expected_terms:
        assert term in norm
