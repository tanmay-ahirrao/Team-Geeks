"""WP8: one canonical English name per place, whatever script the citizen typed. Places here are either in the project's gazetteer
(talukas, Vazirabad, CIDCO ...) or written "<Name> Nagar" by the citizen; no place was added to any table."""
import csv
import re
from datetime import datetime, timezone
from pathlib import Path

import pytest

from app.db.models import Grievance
from app.services.clustering import compute_composite_similarity, fuzzy_locality_sim
from app.services.normalizer import normalize_to_english
from app.services.place_extractor import _TALUKAS, _dev_word_to_latin, extract_place

ROOT = Path(__file__).resolve().parent.parent
DEV = re.compile(r"[\u0900-\u097F]")

# canonical name -> spellings a citizen might type (each placed in a sentence that also has other words)
LOCALITY_SPELLINGS = {
    "Ganesh Nagar": ["Ganesh Nagar", "ganesh nagar", "GANESH NAGAR", "ganeshnagar", "गणेश नगर", "गणेशनगर", "गणेशनगरमध्ये", "गणेश नगरात", "Ganesh Nagar road"],
    "Ram Nagar": ["Ram Nagar", "ram nagar", "RAM NAGAR", "ramnagar", "राम नगर", "रामनगर", "रामनगरला"],
    "Lakshmi Nagar": ["Lakshmi Nagar", "lakshmi nagar", "LAKSHMI NAGAR", "लक्ष्मी नगर", "लक्ष्मीनगर"],
    "Vazirabad": ["Vazirabad", "vazirabad", "VAZIRABAD", "wazirabad", "वजिराबाद", "वझिराबाद", "वज़ीराबाद", "वजिराबादमध्ये"],
    "Shivaji Nagar": ["Shivaji Nagar", "shivaji nagar", "SHIVAJI NAGAR", "shivajinagar", "शिवाजी नगर", "शिवाजीनगर"],
    "CIDCO": ["CIDCO", "cidco", "Cidco", "सिडको", "सिडकोला"],
    "Taroda": ["Taroda", "taroda", "TARODA", "तरोडा", "तरोडा येथे"],
    "Vishnupuri": ["Vishnupuri", "vishnupuri", "VISHNUPURI", "विष्णुपुरी", "विष्णुपुरि"],
}
SENTENCES = ["{} madhe pani nahi", "{} मध्ये रस्ता खराब आहे", "streetlight not working at {}"]


@pytest.mark.parametrize("canonical", list(LOCALITY_SPELLINGS))
def test_every_spelling_stores_the_one_canonical_name(canonical):
    for spelling in LOCALITY_SPELLINGS[canonical]:
        for tmpl in SENTENCES:
            r = extract_place(tmpl.format(spelling))
            assert r.locality == canonical, (spelling, tmpl, r.locality)


def test_each_important_place_has_five_or_more_spellings():
    assert all(len(v) >= 5 for v in LOCALITY_SPELLINGS.values())


@pytest.mark.parametrize("canonical", list(_TALUKAS))
def test_taluka_in_every_alias_and_case(canonical):
    latin, dev = _TALUKAS[canonical]
    for alias in list(latin) + list(dev) + [a.upper() for a in latin] + [a.title() for a in latin]:
        r = extract_place(f"{alias} madhe pani nahi")
        assert r.taluka == canonical, (alias, r.taluka)


def test_stored_locality_is_never_devanagari():
    texts = ["गणेश नगर मध्ये पाणी येत नाही", "लक्ष्मी नगर जवळ गटार तुंबले आहे", "महात्मा गांधी रोड वर खड्डा", "रामनगरला दिवे नाहीत", "वजिराबादमध्ये कचरा"]
    for t in texts:
        r = extract_place(t)
        assert r.locality and not DEV.search(r.locality), (t, r.locality)


# --- transliteration (fixed rules) -------------------------------------------------------------------------------------
@pytest.mark.parametrize("dev,latin", [
    ("गणेश", "ganesh"), ("शिवाजी", "shivaji"), ("नगर", "nagar"), ("महात्मा", "mahatma"), ("गांधी", "gandhi"), ("लक्ष्मी", "lakshmi"),
    ("विष्णुपुरी", "vishnupuri"), ("संभाजी", "sambhaji"), ("ज्ञानेश्वर", "dnyaneshvar"), ("नांदेड", "nanded"), ("टिळक", "tilak"),
    ("अशोक", "ashok"), ("इंदिरा", "indira"), ("फुले", "phule"), ("राम", "ram"), ("शाहू", "shahu"), ("अंबिका", "ambika"), ("क्रांती", "kranti"),
])
def test_transliteration(dev, latin):
    assert _dev_word_to_latin(dev) == latin


def test_small_spelling_differences_still_group_by_similarity():
    # "Lakshmi" vs "Laxmi" cannot be one canonical string without a verified list, but the similarity used for grouping covers it
    assert fuzzy_locality_sim("Lakshmi Nagar", "Laxmi Nagar") >= 0.8
    assert fuzzy_locality_sim("Ambedakar Nagar", "Ambedkar Nagar") >= 0.8


# --- ordinary words after "near" / "in" / "at" are not places ---------------------------------------------------------------
@pytest.mark.parametrize("text", [
    "pothole near the school", "garbage in front of my house", "light not working opposite the temple", "water leak near the hospital gate",
    "I am writing in Marathi because it is easier", "The complaint was filed in India last year", "Please call me at Night", "Reported in January and again in March",
    "He works at Government office", "garbage is not collected at Home",
    "माझ्या घराजवळ पाणी येत नाही", "शाळेजवळ खड्डा आहे", "दुकानाजवळ कचरा आहे", "रस्त्यावर खड्डा आहे", "पाणी साचले आहे",
    "हमारे घर के पास बिजली नहीं है", "स्कूल के सामने गड्ढा है", "अस्पताल के पास कचरा है", "नगरपालिका कार्यालय बंद आहे", "महापालिकेचे नगरसेवक भेटत नाहीत",
])
def test_ordinary_words_are_not_places(text):
    assert extract_place(text).locality is None, text


# --- named place beats a generic landmark; other rules ---------------------------------------------------------------------
@pytest.mark.parametrize("text,expected", [
    ("near Ganesh Nagar bus stop", "Ganesh Nagar"),
    ("गणेश नगर बस स्टँड जवळ कचरा आहे", "Ganesh Nagar"),
    ("bus stop at Ganesh Nagar has no roof", "Ganesh Nagar"),
])
def test_named_place_beats_generic_landmark(text, expected):
    assert extract_place(text).locality == expected


@pytest.mark.parametrize("text,expected", [("Station Road pothole", "Station Road"), ("बस स्टँड जवळ कचरा", "Bus Stand Area"), ("railway station la light nahi", "Railway Station Area")])
def test_generic_landmark_is_kept_when_nothing_better_is_named(text, expected):
    assert extract_place(text).locality == expected


@pytest.mark.parametrize("text,expected", [
    ("My application has not been updated at the service office in Narsi.", "Narsi"),
    ("Sanitation conditions around the public facility at Sindhi need inspection.", "Sindhi"),
    ("pothole at Narsi", "Narsi"),
])
def test_capitalised_village_after_a_preposition(text, expected):
    assert extract_place(text).locality == expected


def test_taluka_is_never_stored_as_locality():
    r = extract_place("Hadgaon Town ration problem")
    assert r.taluka == "Hadgaon" and r.locality is None


def test_extractor_never_raises():
    for t in [None, "", "   ", "😡", "१२३", "ganesh nagar" * 500, "नगर", "road", "near"]:
        extract_place(t)


# --- two complaints about the same place in different scripts are grouped as possible duplicates -------------------------
def _g(text):
    return Grievance(raw_text=text, normalized_text=normalize_to_english(text), locality=extract_place(text).locality,
                     category_id="C001", department_id="D001", created_at=datetime.now(timezone.utc))


THRESHOLD = 0.52          # settings.CLUSTER_SIMILARITY_THRESHOLD


@pytest.mark.parametrize("a,b", [
    ("गणेश नगर मध्ये रस्त्यावर मोठा खड्डा पडला आहे", "Big pothole on the road in Ganesh Nagar"),
    ("गणेश नगर में सड़क पर बड़ा गड्ढा हो गया है", "Big pothole on the road in Ganesh Nagar"),
    ("गणेशनगर मध्ये रस्त्यावर खड्डा आहे", "ganesh nagar road pothole"),
])
def test_same_place_in_different_scripts_is_a_possible_duplicate(a, b):
    ga, gb = _g(a), _g(b)
    assert ga.locality == gb.locality == "Ganesh Nagar"
    assert compute_composite_similarity(ga, gb) >= THRESHOLD


def test_different_places_are_not_grouped():
    ga, gb = _g("गणेश नगर मध्ये रस्त्यावर मोठा खड्डा पडला आहे"), _g("Big pothole on the road in Shivaji Nagar")
    assert compute_composite_similarity(ga, gb) < THRESHOLD


def test_threshold_in_this_file_matches_the_setting():
    from app.core.config import settings
    assert settings.CLUSTER_SIMILARITY_THRESHOLD == THRESHOLD


# --- the silent default (no place found) on the project's own text ---------------------------------------------------------
def test_silent_default_rate_on_history_texts_stays_low():
    rows = list(csv.DictReader(open(ROOT / "data" / "mock_grievance_history.csv", encoding="utf-8")))
    neither = sum(1 for r in rows if extract_place(r["complaint_text"]).taluka is None and extract_place(r["complaint_text"]).locality is None)
    assert neither / len(rows) <= 0.05, neither / len(rows)      # 3.1% when measured in WP8 (it was 11.9% before)


# --- 5. Verified Nanded localities from Tanmay's list (WP8 step 1) ---------------------------------------------------------
@pytest.mark.parametrize("text,expected_locality,expected_taluka", [
    ("तरोडा खुर्द भागात पाणी नाही", "Taroda Khurd", "Nanded"),
    ("Taroda Bk road has a huge pothole", "Taroda Budruk", "Nanded"),
    ("हैदरबाग मध्ये कचरा उचलला नाही", "Haider Bagh", "Nanded"),
    ("चौफाळा परिसरात दिवा बंद आहे", "Chaufala", "Nanded"),
    ("इस्लापूर येथे वीज पुरवठा बंद आहे", "Islapur", "Kinwat"),
    ("नरसी गावात रस्ता खराब आहे", "Narsi", "Naigaon"),
    ("मरखेल मध्ये नाली तुंबली आहे", "Markhel", "Degloor"),
    ("मालेगाव येथे पाणी टंचाई आहे", "Malegaon", None),  # ambiguous: Ardhapur & Degloor
])
def test_verified_tanmay_localities(text, expected_locality, expected_taluka):
    r = extract_place(text)
    assert r.locality == expected_locality
    assert r.taluka == expected_taluka
