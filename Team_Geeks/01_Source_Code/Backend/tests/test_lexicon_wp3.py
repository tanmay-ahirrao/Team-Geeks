"""WP3 batch 1: new Devanagari vocabulary. Every word family has 5 tests: 3 sentences that must produce the category's
concept and 2 look-alike / unrelated sentences that must not. Words are general vocabulary (not copied from any eval
file) and still need a native-speaker check. Concept tokens are single words taken from the category's English expansion."""
import pytest

from app.services.normalizer import normalize_to_english


def concepts(text: str) -> set:
    return set(normalize_to_english(text).lower().split())


# (family, concept token, 3 positive sentences, 2 negative sentences)
FAMILIES = [
    ("पदपथ", "footpath", ["पदपथावर दुकाने लागली आहेत", "पदपथ तुटला आहे", "शाळेसमोरील पदपथ उखडला आहे"],
        ["पथदिवा बंद आहे", "पथकाने पाहणी केली नाही"]),
    ("रिसाव", "pipeline", ["टंकी से रिसाव हो रहा है", "नलिका में रिसाव है", "मुख्य लाइन में रिसाव हो रहा है"],
        ["रिसेप्शन पर कोई नहीं मिला", "रिसर्च सेंटर कब खुलेगा"]),
    ("पाणीटंचाई / पानी की किल्लत", "irregular", ["गावात पाणीटंचाई आहे", "आमच्याकडे पाणी टंचाई वाढली आहे", "मोहल्ले में पानी की किल्लत है"],
        ["औषधांची टंचाई आहे", "पानी की टंकी साफ करो"]),
    ("गढूळ / मटमैला", "contaminated", ["पाणी गढूळ आहे", "नल से मटमैला पानी आ रहा है", "गढूळ पाणी पिऊन मुले आजारी पडली"],
        ["गडबड झाली आहे", "मटर की सब्जी महंगी है"]),
    ("कचरा उचल / उठा / घंटागाडी", "missed", ["कचरा उचलला जात नाही", "तीन दिवसांपासून घंटागाडी आली नाही", "कचरा उठाया नहीं गया"],
        ["घंटा वाजत नाही", "पाणी येत नाही"]),
    ("कचऱ्या / कचराकुंडी / कूड़ेदान", "dumping", ["कचऱ्याचा ढीग पडला आहे", "कचराकुंडी भरून वाहत आहे", "कूड़ेदान महीनों से खाली नहीं हुआ"],
        ["कच्चा रस्ता आहे", "कचेरीत कोणी भेटत नाही"]),
    ("कचरा (plain)", "dumping", ["आमच्या भागात कचरा आहे", "कचरा जाळला जातो", "गली में कचरा फैला है"],
        ["कच्चे घर पडले आहे", "कचेरी दूर आहे"]),
    ("नाल्या / गटर / सीवेज / मॅनहोल", "drainage", ["नाल्यात गाळ साचला आहे", "गटर भरून रस्त्यावर आले", "सीवेज का पानी घर में आ रहा है"],
        ["नालायक अधिकारी आहेत", "गटबाजी वाढली आहे"]),
    ("पथदिवा / पथदीप / स्ट्रीटलाईट", "streetlight", ["पथदिवा बंद आहे", "पथदीप रात्री चालू होत नाहीत", "स्ट्रीटलाईट खराब है"],
        ["पदपथावर खड्डा आहे", "पथक आले नाही"]),
    ("रुग्णालय / स्वास्थ्य केंद्र", "dispensary", ["रुग्णालयात खाटा नाहीत", "स्वास्थ्य केंद्र में दवाई नहीं मिलती", "ग्रामीण रुग्णालय बंद आहे"],
        ["रुचकर जेवण मिळत नाही", "स्वच्छ भारत अभियान चालू आहे"]),
    ("स्वच्छतागृह / संडास / पेशाबघर", "toilet", ["स्वच्छतागृहाला दरवाजा नाही", "संडास तुटला आहे", "पेशाबघर में पानी नहीं है"],
        ["संगणक बंद आहे", "स्वच्छ भारत अभियान चालू आहे"]),
    ("प्रमाण पत्र / दाखले / अधिवास", "certificate", ["आय प्रमाण पत्र दो महीने से अटका है", "जन्माचे दाखले मिळत नाहीत", "अधिवास प्रमाणासाठी अर्ज केला"],
        ["दाखल केलेली तक्रार", "अधिकारी भेटले नाहीत"]),
    ("फेरफार / जमाबंदी / भूलेख", "mutation", ["फेरफार नोंद अजून झाली नाही", "जमाबंदी की नकल नहीं मिली", "भूलेख पोर्टल पर नाम गलत है"],
        ["फेरफटका मारला", "जमाव जमला होता"]),
    ("पंचायत / सरपंच", "panchayat", ["ग्राम पंचायत कार्यालय बंद आहे", "पंचायत में सुनवाई नहीं होती", "सरपंच भेटत नाहीत"],
        ["पंचनामा अजून झाला नाही", "सरकारी कार्यालय बंद आहे"]),
    ("बाग / खेळणी", "playground", ["बागेत बाके तुटले आहेत", "बाग में गंदगी है", "खेळणी तुटली आहेत"],
        ["बागायती जमिनीला पाणी हवे", "बाजारात गर्दी आहे"]),
    ("शिष्यवृत्ती / छात्रवृत्ति / घरकुल", "pension", ["शिष्यवृत्ती अजून मिळाली नाही", "छात्रवृत्ति का पैसा नहीं आया", "घरकुलाचा हप्ता आला नाही"],
        ["शिक्षक वेळेवर येतात", "वृद्धाश्रम बंद आहे"]),
    ("विद्यालय / वर्ग खोली", "classroom", ["विद्यालय की छत टपक रही है", "वर्ग खोली पडायला आली आहे", "विद्यालयाची इमारत जुनी झाली आहे"],
        ["महाविद्यालय दूर आहे", "वर्गणी मागितली"]),
    ("बस स्थानक / बस स्टँड / बस अड्डा", "shelter", ["बस स्थानकावर पाणी नाही", "बस स्टँडवर छत नाही", "बस अड्डा बहुत गंदा है"],
        ["बसमध्ये गर्दी आहे", "बस्ता जड आहे"]),
    ("कृषि / शेतकरी / किसान", "fertilizers", ["कृषि अधिकारी नहीं मिलते", "शेतकऱ्यांना कार्यालयात फेऱ्या माराव्या लागतात", "किसानों की सुनवाई नहीं होती"],
        ["खतरा है, पोल झुका है", "खतौनी में नाम गलत है"]),
    ("सिंचाई / पाटबंधारे / कालव्या / बंधारा", "canal", ["सिंचाई का पानी नहीं मिला", "पाटबंधारे विभागाने पाणी सोडले नाही", "कालव्यात गाळ साचला"],
        ["काल रात्री पाऊस आला", "कालावधी वाढवा"]),
    ("कुत्रा / कुत्ते / मोकाट / गाय", "veterinary", ["कुत्रा चावला", "कुत्ते काटते हैं", "मोकाट जनावरे रस्त्यावर फिरतात"],
        ["गायकवाड साहेब भेटले", "कुतूहल वाटले"]),
    ("अनाज / चावल / गेहूं / रॉकेल", "grain", ["अनाज दुकान में नहीं मिलता", "चावल खराब मिला", "रॉकेल मिळत नाही"],
        ["अनाथ मुलांसाठी निधी हवा", "चावडी बंद आहे"]),
    ("बाढ / जलभराव / पाणी साच", "inundated", ["बाढ़ का पानी घर में घुस गया", "जलभराव से रास्ता बंद है", "रस्त्यावर पाणी साचले आहे"],
        ["पगार वाढ मिळाली नाही", "बाडा दुरुस्त करा"]),
]


@pytest.mark.parametrize("family,token,pos,neg", FAMILIES, ids=[f[0] for f in FAMILIES])
def test_family_positive(family, token, pos, neg):
    for sentence in pos:
        assert token in concepts(sentence), (family, sentence)


@pytest.mark.parametrize("family,token,pos,neg", FAMILIES, ids=[f[0] for f in FAMILIES])
def test_family_negative(family, token, pos, neg):
    for sentence in neg:
        assert token not in concepts(sentence), (family, sentence)


# --- Homonyms deliberately NOT added (each would match something unrelated) ---------------------------------------
def test_khasra_measles_is_not_a_land_record():
    assert "mutation" not in concepts("खसरा का टीका कब लगेगा")


def test_khat_letter_is_not_fertilizer():
    assert "fertilizers" not in concepts("मी पाठवलेल्या खताला उत्तर मिळाले नाही")


def test_child_taken_out_of_school_is_not_a_school_infrastructure_complaint():
    # 'शाळे' (any inflection of school) was tried and removed: it turned a child-labour complaint into a school-building case.
    assert "classroom" not in concepts("शेजाऱ्याने मुलाला शाळेतून काढून कामाला लावले आहे")


# --- Devanagari digits ----------------------------------------------------------------------------------------------
@pytest.mark.parametrize("text,expected", [
    ("पथदिवा बंद आहे पोल १४", "14"),
    ("सातबारा ७/१२ मध्ये नाव चुकले", "12"),
    ("वार्ड क्रमांक २२ मध्ये नाली तुंबली", "22"),
])
def test_devanagari_digits_are_kept_as_ascii(text, expected):
    assert expected in normalize_to_english(text).split()


def test_digits_alone_do_not_replace_the_raw_text():
    t = "खांब क्रमांक १४ वर दिवा नाही"
    assert normalize_to_english(t) == t


def test_ascii_digit_behaviour_is_unchanged():
    assert "14" in normalize_to_english("पथदिवा बंद आहे pole 14").split()
    assert normalize_to_english("No water since 3 days") .startswith("No water since 3 days")


# --- "doctor" and "medicine" are NOT health-centre words: they are also the animal doctor (vet) ------------------------
@pytest.mark.parametrize("text", [
    "हमारी गाय को लंपी रोग हो गया है, डॉक्टर कोई नहीं आया",
    "जनावरांसाठी डॉक्टर आले नाहीत",
    "कुत्र्याला चावल्यावर औषध मिळत नाही",
])
def test_doctor_and_medicine_do_not_pull_animal_complaints_into_human_health(text):
    assert "dispensary" not in concepts(text)
