"""A place typed in one script finds it written in another; it never widens a search."""
from app.services import case_search as s


def m(query, text, locality, category=None):
    words = s.words(text) + ["|"] * (s.WINDOW + 1) + s.words(locality)
    return s._match(s.parse(query), 1, "GRV-X", "", words, category, "x")


def test_place_across_scripts():
    assert m("वजिराबाद", "Tap water is dirty", "Vazirabad")
    assert m("Vazirabad", "पाणी गढूळ आहे", "वजिराबादमध्ये")
    assert m("पाणी वजिराबाद", "Water is dirty", "Vazirabad")


def test_wrong_place_is_not_found():
    assert not m("वजिराबाद", "Tap water is dirty", "Cidco")
    assert not m("pothole वजिराबाद", "Road has a pothole", "Cidco", "C001")
