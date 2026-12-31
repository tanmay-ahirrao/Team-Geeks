"""WP2: language and script detection. detect_language keeps returning 'English' / 'Marathi' / 'Hindi'
(romanised text is reported as English there); detect_script_info adds the script and a romanised hint."""
import pytest

from app.services.normalizer import detect_language, detect_script_info


# --- Devanagari Marathi -------------------------------------------------------------------------------------------
@pytest.mark.parametrize("text", [
    "वजिराबादमध्ये रस्त्यावर मोठा खड्डा पडला आहे",
    "आमच्या भागात पाणी येत नाही",
    "गटार तुंबले आहे आणि पाणी रस्त्यावर साचले आहे",
    "शाळेच्या समोर पथदिवा बंद आहे",
    "आमच्या गल्लीत दिवे नाहीत",
    "माझ्या गावात रस्ता नाही",
    "कचरा उचलला जात नाही",
    "मुलींना त्रास दिला जातो",
])
def test_devanagari_marathi(text):
    assert detect_language(text) == "Marathi"


# --- Devanagari Hindi ---------------------------------------------------------------------------------------------
@pytest.mark.parametrize("text", [
    "हमारे मोहल्ले में पानी नहीं आ रहा है",
    "सड़क पर बड़ा गड्ढा हो गया है",
    "नाली जाम है और गंदा पानी सड़क पर बह रहा है",
    "बिजली का तार लटक रहा है",
    "राशन की दुकान में अनाज नहीं मिल रहा",
    "मेरे गाँव में सड़क नहीं है",
    "लड़कियों को परेशान किया जाता है",
    "कचरा कई दिनों से नहीं उठाया गया है",
])
def test_devanagari_hindi(text):
    assert detect_language(text) == "Hindi"


# --- English and non-language input -------------------------------------------------------------------------------
@pytest.mark.parametrize("text", [
    "There is no water supply for three days",
    "Garbage not collected near the school",
    "pothole",
    "Street light not working since 2 weeks 123456",
    "https://example.com/a/b",
])
def test_english(text):
    assert detect_language(text) == "English"
    assert detect_script_info(text)["romanised"] is False


@pytest.mark.parametrize("text", ["", "   ", "😡😡", "👍", "१२३४५", "123", "!!!"])
def test_empty_short_emoji_digits_do_not_crash_and_default_to_english(text):
    assert detect_language(text) == "English"
    info = detect_script_info(text)
    assert info["romanised"] is False and info["language"] == "English"


def test_none_input_does_not_crash():
    assert detect_language(None) == "English"
    assert detect_script_info(None)["script"] == "none"


# --- Devanagari digits --------------------------------------------------------------------------------------------
def test_devanagari_digits_only_is_not_a_language():
    assert detect_language("१२३ ४५") == "English"


def test_devanagari_digits_inside_marathi_sentence():
    assert detect_language("रस्ता खराब आहे १२३ ४५") == "Marathi"


def test_devanagari_digits_inside_hindi_sentence():
    assert detect_language("पोल नंबर १४ पर बत्ती नहीं है") == "Hindi"


# --- Devanagari with English words --------------------------------------------------------------------------------
def test_marathi_with_english_word():
    info = detect_script_info("पाइपलाइन leak झाली आहे")
    assert info["language"] == "Marathi" and info["script"] == "mixed" and info["mixed"] is True


def test_hindi_with_english_word():
    info = detect_script_info("पानी नहीं आता, please fix")
    assert info["language"] == "Hindi" and info["script"] == "mixed" and info["mixed"] is True


def test_hindi_with_english_words_no_marker_defaults_to_marathi_not_crash():
    # No Marathi or Hindi marker at all: the long-standing default for Devanagari text applies.
    assert detect_language("स्ट्रीट लाइट बंद पड़ी") in ("Marathi", "Hindi")


# --- Marathi vs Hindi majority / mixed marking --------------------------------------------------------------------
def test_majority_hindi_when_both_markers_appear():
    info = detect_script_info("हमारे मोहल्ले में पानी नहीं आ रहा है, आहे")
    assert info["language"] == "Hindi" and info["mixed"] is True


def test_majority_marathi_when_both_markers_appear():
    info = detect_script_info("आमच्या भागात पाणी येत नाही आणि नाली जाम है")
    assert info["language"] == "Marathi" and info["mixed"] is True


def test_tie_goes_to_marathi_as_before():
    assert detect_language("पानी नाही नहीं") == "Marathi"


def test_marathi_letter_lla_is_a_marathi_marker():
    assert detect_language("कचरा उचलला नाही") == "Marathi"


# --- Shared words must not decide the language --------------------------------------------------------------------
def test_shared_word_dukan_does_not_make_marathi_hindi():
    assert detect_language("दुकानदार पैसे मागतो") != "Hindi"


def test_shared_word_dukan_marathi_with_marker():
    assert detect_language("रेशन दुकानात धान्य मिळत नाही") == "Marathi"


# --- Romanised hint -----------------------------------------------------------------------------------------------
@pytest.mark.parametrize("text", [
    "hamare mohalle mein paani nahi aata hai",
    "sadak pe gaddha hai kya koi sunega",
    "kachra nahi uthaya gaya",
    "Our colony mein bijli nahi hai since morning",
])
def test_romanised_hindi_hint(text):
    info = detect_script_info(text)
    assert info["romanised"] is True and info["roman_language"] == "Hindi"
    assert detect_language(text) == "English"       # contract: detect_language never reports romanised text as Hindi


@pytest.mark.parametrize("text", [
    "amchya bhagat pani yet nahi, aahe tas",
    "rastyavar khadda zhala aahe",
    "lights band aahet",
    "amhi khup tras sahan karto, aahe",
])
def test_romanised_marathi_hint(text):
    info = detect_script_info(text)
    assert info["romanised"] is True and info["roman_language"] == "Marathi"


def test_repeated_letters_are_collapsed_for_civic_words():
    assert detect_script_info("paaani nahi paaani nahi")["romanised"] is True


def test_romanised_ambiguous_language_is_none():
    info = detect_script_info("paani nahi")
    assert info["romanised"] is True and info["roman_language"] is None


@pytest.mark.parametrize("text", [
    "I pan the camera at night",
    "The rat ate the bat",
    "He is yet to arrive",
    "nail on the road",
    "sat near me",
    "to me",
])
def test_english_lookalikes_are_not_romanised(text):
    assert detect_script_info(text)["romanised"] is False


def test_single_shared_word_alone_is_not_romanised():
    assert detect_script_info("nahi")["romanised"] is False


# --- Script field -------------------------------------------------------------------------------------------------
@pytest.mark.parametrize("text,script", [
    ("पाणी नाही", "devanagari"),
    ("water not coming", "latin"),
    ("पाणी nahi", "mixed"),
    ("😡", "none"),
    ("", "none"),
])
def test_script_field(text, script):
    assert detect_script_info(text)["script"] == script


# --- Detection must not change what the safety guard sees ---------------------------------------------------------
def test_detection_does_not_alter_text_or_skip_safety():
    from app.services.safety_guard import SemanticSafetyGuard
    guard = SemanticSafetyGuard()
    text = "मुलींना रोज छेडतात, पोलिसांना सांगा"
    before = guard.inspect(text)
    detect_script_info(text)
    detect_language(text)
    assert guard.inspect(text) == before


@pytest.mark.parametrize("text,lang", [
    ("pension teen mahine se nahi aayi", "Hindi"),
    ("ration dukan par gehun nahi milta", "Hindi"),
    ("scholarship cha paisa ajun aala nahi", "Marathi"),
])
def test_short_romanised_complaints(text, lang):
    info = detect_script_info(text)
    assert info["romanised"] is True and info["roman_language"] == lang
