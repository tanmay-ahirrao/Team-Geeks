"""v16: map tiles, distance-based hotspots, letter case, sensitive-case wording."""
from types import SimpleNamespace as NS

import pytest

from app.services.geo_analytics import _clusters
from app.services.safety_guard import safety_guard


def test_hotspot_cluster_ignores_grid_edges():
    pts = [NS(id=i, category_id="C009", latitude=lat, longitude=77.3) for i, lat in enumerate((19.1599, 19.1601, 19.1602))]
    assert [len(items) for _, items in _clusters(pts)] == [3]


@pytest.mark.parametrize("text", ["A man follows my daughter every day", "मेरी बच्ची को कोई रोज घूरता है",
                                  "someone is watching my sister from outside window"])
def test_following_and_staring_is_held(text):
    assert safety_guard.inspect(text).is_sensitive


@pytest.mark.parametrize("text", ["The bus stand has no seats for girls",
                                  "Street light not working near Hotel, child friendly park needed"])
def test_ordinary_civic_text_is_not_flagged(text):
    r = safety_guard.inspect(text)
    assert not r.is_sensitive and not r.identity_mask


@pytest.mark.parametrize("text", [
    "My husband beats me every night", "A man grabbed my hand on the road", "Someone sends me obscene messages and photos",
    "I am scared, a man waits outside my house every evening", "My in-laws are torturing me for dowry",
    "A man exposed himself near the women's hostel", "मेरा पति मुझे रोज मारता है", "माझा नवरा मला रोज मारहाण करतो",
    "ladkiyon ko ladke pareshan karte hai roz", "My ex is sharing my private pictures online",
])
def test_women_safety_is_held_under_c017(text):
    assert safety_guard.inspect(text).sensitive_category_id == "C017"


@pytest.mark.parametrize("text", ["Husband and wife both want a new water connection", "Women's toilet door is broken",
                                  "Our girls school has no safe drinking water"])
def test_civic_complaints_mentioning_women_are_not_held(text):
    assert not safety_guard.inspect(text).is_sensitive
