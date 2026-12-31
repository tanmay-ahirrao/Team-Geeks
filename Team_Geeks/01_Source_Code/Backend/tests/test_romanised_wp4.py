"""WP4: romanised (Latin-script) Hindi and Marathi. Concept tokens are single words from the category's English expansion that do
NOT occur in the test sentences, so a pass means the romanised word was understood. Sentences are written for this project (not
copied from any eval file) and still need a native-speaker check."""
import pytest

import app.services.normalizer as nz
from app.services.normalizer import normalize_to_english, romanised_concepts


def tokens(text: str) -> set:
    return set(normalize_to_english(text).lower().split())


# (group, concept token, [3 romanised Hindi], [3 romanised Marathi])
GROUPS = [
    ("road", "craters", ["sadak par bada gaddha ho gaya hai", "hamare mohalle ki sadak kharab hai", "rasta tut gaya hai aur gadde ho gaye hain"],
        ["rastyavar khadda zhala aahe", "amchya gallit khadde padle aahet", "rasta kharab aahe"]),
    ("footpath", "pedestrian", ["footpath tuta hua hai", "futpath par dukanen lagi hain", "footpath par chalna mushkil hai"],
        ["footpath tutla aahe", "fotpath var dukane aahet", "footpath var chalnyas jaga nahi aahe"]),
    ("water supply", "irregular", ["paani nahi aata hai", "nal mein pani nahi aa raha", "teen din se pani nhi aaya"],
        ["pani yet nahi aahe", "amchya bhagat pani nahi", "nal ala nahi"]),
    ("water quality", "turbid", ["ganda pani aa raha hai", "nal se gandi pani", "pani mein badbu hai"],
        ["pani gadul yete", "gande pani yete", "pani madhe durgandhi aahe"]),
    ("pipe leak", "gushing", ["pipeline mein risav ho raha hai", "risav ki wajah se sadak par pani", "mukhya line mein risav hai"],
        ["pipeline leak zhali aahe", "nal madhun leakage aahe", "risav chalu aahe"]),
    ("garbage not collected", "missed", ["kachra nahi uthaya gaya", "kooda uthane koi nahi aata", "kachra gadi nahi aati"],
        ["kachra uchalla jaat nahi", "ghantagadi aali nahi", "kachra gadi yet nahi"]),
    ("garbage dumping", "littering", ["kachra faila hai", "kachra kundi bhari hai", "sadak par kooda pada hai"],
        ["kachra padla aahe", "rastyavar kachra aahe", "kachrakundi bharli aahe"]),
    ("drainage", "wastewater", ["nali jam hai", "naali ka pani sadak par aa gaya", "gutter overflow ho raha hai"],
        ["gatar tumbli aahe", "nalyat gaad sachla aahe", "gatarat pani bharle aahe"]),
    ("streetlight", "fused", ["street light band hai", "batti band padi hai", "raat ko andhera rehta hai"],
        ["lights band aahet", "batti band aahe", "andhar aahe"]),
    ("toilet", "hygiene", ["shauchalay ka darwaza toota hai", "sandas bahut ganda hai", "toilet mein pani nahi hai"],
        ["sandas tutla aahe", "swachchatagruh band aahe", "mutari nahi aahe"]),
    ("certificate", "issuance", ["income certificate nahi mila", "dakhla abhi tak nahi mila", "praman patra mein der ho rahi hai"],
        ["dakhla milat nahi", "jaticha dakhla pahije", "certificate lavkar dya"]),
    ("land record", "mutation", ["satbara mein naam galat hai", "jamabandi ki nakal nahi mili", "bhulekh portal par nam galat hai"],
        ["satbara utara pahije", "ferfar nond zali nahi", "satbaara dusta kara"]),
    ("panchayat", "rural", ["panchayat mein sunwai nahi hoti", "sarpanch milte nahi", "gram panchayat office band hai"],
        ["grampanchayat band aahe", "sarpanch bhetat nahit", "gramsevak yet nahit"]),
    ("welfare scheme", "welfare", ["pension nahi mili", "scholarship ka paisa nahi aaya", "anudan abhi tak nahi mila"],
        ["pension milat nahi", "gharkul cha paisa ala nahi", "niradhar yojana cha paisa ala nahi"]),
    ("bus stop", "shelter", ["bus stop par chhat nahi hai", "bus stand bahut ganda hai", "bus adda dur hai"],
        ["bus thamba tutla aahe", "bus sthanak par pani nahi", "bus stop var shed nahi aahe"]),
    ("park", "playground", ["garden mein jhule tute hain", "udyan band hai", "baug ki safai nahi hoti"],
        ["baug madhe ghan aahe", "bagicha band aahe", "udyan madhe jhule tutle aahet"]),
    ("agriculture", "fertilizers", ["kisan ko beej nahi mila", "krishi adhikari nahi milte", "krushi vibhag madad nahi karta"],
        ["shetkari kendrawar biyane nahit", "krushi adhikari bhetat nahit", "shetkaryala biyane milale nahit"]),
    ("irrigation", "breach", ["nahar mein pani nahi aaya", "sinchai ka pani nahi mil raha", "canal toot gayi hai"],
        ["kalva fatla aahe", "bandhara futla aahe", "patbandhare vibhag pani sodat nahi"]),
    ("animals", "livestock", ["awara kutte kaat rahe hain", "janwar sadak par ghoomte hain", "kutta kaat gaya"],
        ["mokat kutre rastyavar aahet", "bhatke kutre chavtat", "mhashi rastyat basli aahe"]),
    ("ration", "distribution", ["ration dukan mein gehun nahi mila", "chawal kharab mil raha hai", "anaj time par nahi milta"],
        ["reshan dukan band aahe", "dhanya milat nahi", "tandul kharab aahe"]),
    ("flood", "inundated", ["nadi ka badh aaya hai", "ghar mein badh ka pani ghus gaya", "jalbharav ki samasya hai"],
        ["pani sachle aahe", "rastyavar pani sachun aahe", "jalbharav zala aahe"]),
]


@pytest.mark.parametrize("group,token,hindi,marathi", GROUPS, ids=[g[0] for g in GROUPS])
def test_romanised_hindi(group, token, hindi, marathi):
    for sentence in hindi:
        assert token in tokens(sentence), (group, sentence)


@pytest.mark.parametrize("group,token,hindi,marathi", GROUPS, ids=[g[0] for g in GROUPS])
def test_romanised_marathi(group, token, hindi, marathi):
    for sentence in marathi:
        assert token in tokens(sentence), (group, sentence)


# --- Spelling variants of the same word reach the same concept ----------------------------------------------------
@pytest.mark.parametrize("text", ["paani nahi aata", "pani nahi aata", "paaani nahin aata", "PANI NHI AATA", "pani  nahi  aata!"])
def test_water_spelling_variants(text):
    assert "irregular" in tokens(text)


@pytest.mark.parametrize("text", ["sadak par gaddha hai", "sadak par gadda hai", "sadak par gaddhaa hai", "sadak par khadda hai", "sadak par khadde hain", "sadak par gadde hain"])
def test_pothole_spelling_variants(text):
    assert "craters" in tokens(text)


@pytest.mark.parametrize("text", ["nali jam hai", "naali jam hai", "nala jam hai", "gatar jam aahe", "gutter jam hai"])
def test_drain_spelling_variants(text):
    assert "wastewater" in tokens(text)


def test_marathi_endings_are_tolerated():
    assert "wastewater" in tokens("gatarat pani sachla aahe")
    assert "wastewater" in tokens("nalyat gaad sachla aahe")


def without_roman_step(text: str) -> str:
    """normalize_to_english with the romanised step switched off, to prove the step added nothing."""
    saved = nz.romanised_concepts
    nz.romanised_concepts = lambda _t: []
    try:
        return normalize_to_english(text)
    finally:
        nz.romanised_concepts = saved


# --- English words that only look like variants; nothing may be added -----------------------------------------------
@pytest.mark.parametrize("text", [
    "I pan the camera slowly",
    "The rat sat on a bat near the nail",
    "The pan is on the table",
    "Please sit near the nail and bat",
    "The ration of sugar is fair",
    "No water supply for three days",
    "Our canal has a leak and the pension office is closed",
])
def test_english_text_is_untouched_by_the_romanised_step(text):
    assert normalize_to_english(text) == without_roman_step(text)


@pytest.mark.parametrize("text", ["I pan the camera slowly", "The rat sat on a bat near the nail", "The pan is on the table", "Please sit near the nail and bat"])
def test_english_lookalikes_get_no_expansion_at_all(text):
    assert normalize_to_english(text) == text


# --- Hindi/Marathi words with an everyday meaning must not trigger -------------------------------------------------
@pytest.mark.parametrize("text", [
    "ye meri galti hai", "kimat badh gayi hai", "woh chali gai", "gaadi park kiya hai", "ghanta bajta hai",
    "kuch praman nahi hai", "pani aata hai, light nahi hai", "bijli nahi hai since morning",
])
def test_everyday_words_do_not_trigger(text):
    assert romanised_concepts(text) == []


def test_pani_and_nahi_too_far_apart_do_not_match():
    assert romanised_concepts("pani khet tak jaata hai magar kabhi kabhi nahi") == []


# --- Caution gate: vulnerable person, harm, threat, bribery, medical or live-wire cue means no civic expansion --------
@pytest.mark.parametrize("text", [
    "chhote bachche ko kisan ne khet mein kaam par lagaya hai aur maarta hai",
    "bus stand par roz ladkiyon ko chhedte hain",
    "ration dukandar gehun dene ke liye paise maangta hai aur dhamki deta hai",
    "dakhla dene ke liye talathi rishwat maangta hai",
    "kalva ke paas bijli ka tar toot kar gira hai, shock lag sakta hai",
    "baug mein mahilaon ko sham ko ladke pareshan karte hain",
    "panchayat ke samne ek aadmi chaku lekar ghoom raha tha",
    "sarkari dawakhane mein medical report sabko bata di",
])
def test_caution_gate_adds_nothing(text):
    assert romanised_concepts(text) == []
    assert normalize_to_english(text) == without_roman_step(text)


# --- Devanagari path is untouched ------------------------------------------------------------------------------------
def test_devanagari_and_mixed_script_never_call_the_romanised_step(monkeypatch):
    def boom(_text):
        raise AssertionError("romanised step must not run")
    monkeypatch.setattr(nz, "romanised_concepts", boom)
    assert "irregular" in normalize_to_english("पाणी येत नाही").split()
    assert "dumping" in normalize_to_english("आमच्या भागात कचरा आहे").split()
    normalize_to_english("पानी नहीं आता, please fix")                 # Devanagari + Latin: Devanagari rules only
    normalize_to_english("पाणीपुरवठा बंद, paani nahi")


def test_romanised_step_never_raises_on_odd_input():
    for t in ["", "   ", "😡", "1234", None, "a" * 5000, "nahi " * 500]:
        romanised_concepts(t)
        normalize_to_english(t or "")


def test_every_rule_resolves_to_an_existing_expansion():
    assert len(nz._ROMAN_COMPILED) >= 30
    for expansion, groups in nz._ROMAN_COMPILED:
        assert any(expansion == exp for _s, exp in nz.CIVIC_STEM_MAP) and all(groups)


# --- Context: irrigation words win over a household water-supply reading -----------------------------------------------
@pytest.mark.parametrize("text", [
    "kalva kora aahe, pani sodle nahi",
    "nahar mein pani nahi aaya",
    "canal ka pani nahi mil raha",
])
def test_irrigation_context_drops_domestic_water_supply(text):
    t = tokens(text)
    assert "breach" in t and "irregular" not in t


def test_household_water_still_maps_to_supply():
    assert "irregular" in tokens("nal mein pani nahi aa raha")
