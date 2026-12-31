"""Place extractor: taluka + locality from free text in Marathi, Hindi and English."""
import json

import pytest

from app.services.place_extractor import extract_place


@pytest.mark.parametrize("text,taluka", [
    ("Streetlight not working in Nanded", "Nanded"),
    ("Big pothole on the main road in Degloor", "Degloor"),
    ("pothole at Deglur bus stand", "Degloor"),                 # alternate spelling -> canonical
    ("नांदेडमध्ये पाणी येत नाही", "Nanded"),                       # Marathi suffix glued to the name
    ("हदगाव तालुक्यात बिजली नहीं है", "Hadgaon"),
    ("तालुका मुखेड, रस्त्यावर खड्डे", "Mukhed"),
    ("Water problem in Mudkhed", "Mudkhed"),                    # must not become Mukhed
    ("Naigaon Khairgaon ration shop closed", "Naigaon"),
    ("माहूर येथे दवाखान्यात डॉक्टर नाहीत", "Mahur"),
])
def test_taluka_found(text, taluka):
    assert extract_place(text).taluka == taluka


@pytest.mark.parametrize("text", [
    "Water is not coming for 3 days",
    "No water in my house since morning",
    "",
    "   ",
    None,
    "Nandedkar sir is the officer",          # a surname is not the taluka
    "Lohar bought a plot",                    # "Loha" must not match inside another word
])
def test_no_place_is_none_not_a_guess(text):
    r = extract_place(text)
    assert r.taluka is None and r.locality is None
    assert r.confidence == 0.0


@pytest.mark.parametrize("text,locality,inferred_taluka", [
    ("Street light broken near Vazirabad bus stand", "Vazirabad", "Nanded"),
    ("वजिराबादला रस्त्यावर खड्डे आहेत", "Vazirabad", "Nanded"),
    ("नांदेडमध्ये सिडको परिसरात पाणी येत नाही", "CIDCO", None),
    ("Drain blocked at Station Road", "Station Road", None),
    ("बस स्टँडजवळ पथदिवे बंद आहेत", "Bus Stand Area", None),
])
def test_known_locality(text, locality, inferred_taluka):
    r = extract_place(text)
    assert r.locality == locality
    assert r.source == "gazetteer" and r.confidence >= 0.9
    if inferred_taluka:
        assert r.taluka == inferred_taluka and r.taluka_inferred is True


def test_written_taluka_beats_inferred_one():
    r = extract_place("Vazirabad lane, Mudkhed taluka, light is out")
    assert r.taluka == "Mudkhed" and r.taluka_inferred is False
    assert r.locality == "Vazirabad"


@pytest.mark.parametrize("text,locality", [
    ("Big pothole on Vidya Nagar road in Degloor", "Vidya Nagar"),
    ("Garbage near Saraswati Colony, Kinwat", "Saraswati Colony"),
    ("Drain blocked near Hanuman Mandir Chowk", "Hanuman Mandir Chowk"),
    ("हदगाव तालुक्यात विद्या नगर में बिजली नहीं है", "Vidya Nagar"),
    ("लक्ष्मी नगर जवळ गटार तुंबले आहे", "Lakshmi Nagar"),
])
def test_unknown_locality_from_place_words(text, locality):
    r = extract_place(text)
    assert r.locality == locality
    assert r.source == "place_word"


@pytest.mark.parametrize("text,locality", [
    ("हदगाव तालुका में गणेश नगर में सड़क पर गड्ढा हो गया है", "Ganesh Nagar"),      # "में" must not leak into the name; WP8: the stored name is the canonical English spelling
    ("तालुका मुखेड, लक्ष्मी नगर के पास गटार तुंबले आहे", "Lakshmi Nagar"),
    ("गणेश नगर पर बिजली नहीं है", "Ganesh Nagar"),
])
def test_hindi_marathi_particles_do_not_leak_into_locality(text, locality):
    assert extract_place(text).locality == locality


def test_preposition_needs_a_capitalised_name():
    assert extract_place("water leaking in the school compound").locality is None
    assert extract_place("शाळेजवळ कचरा साचला आहे").locality is None
    assert extract_place("Tap is broken near Ambedkar Statue").locality == "Ambedkar Statue"


def test_taluka_name_is_never_the_locality():
    r = extract_place("Pothole near Mukhed")
    assert r.taluka == "Mukhed" and r.locality is None


def test_several_talukas_are_reported_so_the_citizen_can_choose():
    r = extract_place("pothole in Mukhed and also Mudkhed")
    assert r.taluka == "Mukhed"
    assert r.taluka_alternatives == ["Mudkhed"]
    assert r.as_dict()["taluka_alternatives"] == ["Mudkhed"]


def test_result_is_json_serialisable_and_never_raises():
    json.dumps(extract_place("Vazirabad, Nanded").as_dict())
    for junk in (123, b"bytes", object(), "\x00\x01", "a" * 50_000):
        extract_place(junk)   # must not raise


# ---- integration with the offline chat fallback -------------------------------------------------------------------
def _mock(text):
    from app.services.sarvam import sarvam_client
    return json.loads(sarvam_client._mock_chat_completion([{"role": "user", "content": text}]))


def test_mock_chat_uses_extractor_for_unknown_locality():
    d = _mock("Big pothole near Ganesh Nagar in Degloor, two bikes fell")
    assert d["taluka"] == "Degloor" and d["locality"] == "Ganesh Nagar"
    assert d["is_ready_for_confirmation"] is True


def test_mock_chat_infers_taluka_from_known_locality():
    d = _mock("Streetlight broken near Vazirabad")
    assert d["locality"] == "Vazirabad" and d["taluka"] == "Nanded"


def test_mock_chat_still_asks_when_no_place_given():
    d = _mock("There is no water supply for three days")
    assert d["is_ready_for_confirmation"] is False
    assert d["missing_details"] == ["location"]
