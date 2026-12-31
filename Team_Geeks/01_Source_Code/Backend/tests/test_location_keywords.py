"""A keyword that only names a place must not outvote the keyword that names the problem."""
import pytest
from fastapi.testclient import TestClient
from app.main import app
from app.db.session import SessionLocal
from app.services.classifier import classify_category


@pytest.fixture(scope="module")
def db():
    with TestClient(app):          # runs the lifespan: tables + seed data
        s = SessionLocal()
        yield s
        s.close()


@pytest.mark.parametrize("text,expected", [
    ("Street light broken near bus stand", "C009"),
    ("Street light not working near the bus stop for a week", "C009"),
    ("Streetlight not working on Shivaji Nagar main lane for a week, very dark at night", "C009"),
    ("Street lamp is out near the bus stand", "C009"),
    ("बस स्टँडजवळ पथदिवे बंद आहेत", "C009"),
    ("Large pothole on Station Road near the bus stand, two bikes have already fallen", None),   # must not become streetlight
    ("Bus shelter at the bus stand is broken", "C021"),                                         # place-only match still counts alone
    ("Bus stand has no drinking water", None),
])
def test_place_keywords_do_not_decide_category(db, text, expected):
    got = classify_category(text, db)["category_id"]
    if expected:
        assert got == expected, (text, got)
    else:
        assert got != "C009", (text, got)
