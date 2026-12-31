"""Regression: Latin keywords matched as substrings misrouted ordinary complaints
("hiv" in "Shivaji" -> C030 confidential medical, identity-masked and hidden from joining)."""
import pytest
from fastapi.testclient import TestClient

from app.db.session import SessionLocal
from app.main import app
from app.services.classifier import classify_category, keyword_hits
from app.services.normalizer import normalize_to_english


@pytest.fixture(scope="module")
def db():
    with TestClient(app):
        s = SessionLocal()
        yield s
        s.close()


@pytest.mark.parametrize("text,bad", [
    ("Shivaji Nagar", "C030"), ("road damaged badly", "C023"), ("price too high", "C025"),
    ("currently no bus", "C010"), ("work has begun", "C026"),
])
def test_no_substring_hits(text, bad):
    assert keyword_hits(bad, text.lower()) == 0


@pytest.mark.parametrize("text,cid", [("HIV status leaked", "C030"), ("two potholes", "C001"), ("drains choked", "C008")])
def test_real_words_and_plurals_still_hit(text, cid):
    assert keyword_hits(cid, text.lower()) >= 1


def test_normalizer_does_not_inject_medical_terms():
    assert "HIV" not in normalize_to_english("Streetlight not working on Shivaji Nagar main lane")


def test_streetlight_in_shivaji_nagar_is_street_lighting(db):
    r = classify_category("Streetlight not working on Shivaji Nagar main lane for a week, very dark at night", db)
    assert r["category_id"] == "C009"


def test_devanagari_stems_still_match_with_endings(db):
    assert classify_category("पाण्याची पाईपलाईन फुटली आहे", db)["category_id"] == "C003"
