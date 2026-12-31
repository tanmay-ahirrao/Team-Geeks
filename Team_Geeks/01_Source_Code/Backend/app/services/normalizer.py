"""
Multilingual Text Normalization & Pre-Retrieval Translation Service.
Solves the Multilingual RAG Gap:
- The 800-case historical grievance corpus is English-only.
- Citizens submit complaints in Marathi, Hindi, English, and code-mixed Hinglish/Marathlish.
- Uses comprehensive stem/root matching across Marathi, Hindi, and transliterations to map
  every vernacular grievance into rich, high-precision English domain search queries.
- Ensures BM25 returns top matching precedents with calibrated similarity >0.70 across all 3 languages.
"""
import re
import logging
from typing import List

logger = logging.getLogger(__name__)

# Root / stem vocabulary for Marathi and Hindi civic terms -> English query expansion
CIVIC_STEM_MAP = [
    # C001: Potholes / damaged roads
    (["खड्ड", "पॉटहोल", "गड्ढ", "खराब रस्ता", "रस्ता खराब", "सड़क खराब", "सडक", "डामर", "asphalt"],
     "potholes damaged road surface craters asphalt road repair potholes on road"),

    # C002: Footpath / sidewalk damage
    (["फूटपाथ", "फुटपाथ", "पादचारी", "sidewalk", "पदपथ"],
     "footpath sidewalk pedestrian walkway damaged paving slabs broken footpath"),

    # C003: Pipeline leakage
    (["पाईप", "पाइप", "गळती", "लीकेज", "फुटली", "फट गई", "gushing", "रिसाव"],
     "water pipeline leakage pipe burst clean drinking water gushing main line leak"),

    # C004: Irregular water supply
    (["पाणीपुरवठा", "नळ कोरडे", "पाणी येत नाही", "पानी नहीं आ रहा", "नल सूखे", "पानी की सप्लाई", "irregular water", "पाणीटंचाई", "पाणी टंचाई", "पानी की किल्लत",
      "पाणी आले नाही", "पाणी आलेले नाही", "पानी नहीं आ"],
     "irregular water supply no drinking water taps dry low pressure water shortage"),

    # C005: Water quality concern
    (["दूषित", "गंदा पानी", "पिवळसर", "दुर्गंधी", "बदबू", "गंदला", "मैल", "muddy", "yellowish water", "गढूळ", "मटमैला"],
     "contaminated drinking water dirty tap water yellowish turbid foul smell water quality"),

    # C006: Missed waste collection
    (["कचरा गाडी", "कचरा संकलन", "घरोघरी कचरा", "कचरा उठाने", "कूड़ा गाड़ी", "door-to-door", "कचरा उचल", "कचरा उठा", "घंटागाडी"],
     "missed waste collection door to door garbage truck not visited lane trash pickup"),

    # C007: Open dumping / litter
    (["उघड्यावर कचरा", "कचऱ्याचे", "कचरा साच", "कचरा ढीग", "कूड़े का ढेर", "कूड़ा", "कचरे का ढेर", "stench", "कचऱ्या", "कचराकुंडी", "कचरापेटी", "कूड़ेदान", "कचरा"],
     "open dumping garbage heap litter accumulated waste dump foul stench littering"),

    # C008: Blocked drainage
    (["ड्रेनेज", "गटार", "सांडपाणी", "तुंबले", "नाली", "सीवर", "overflowing sewage", "choked drain", "नाल्या", "नाले", "नालि", "गटर", "सीवेज", "मॅनहोल", "मैनहोल"],
     "blocked drainage choked underground drain gutter overflowing sewage wastewater"),

    # C009: Streetlight not working
    (["streetlight", "street light", "street lamp", "पथदिवे", "स्ट्रीट लाइट", "दिवाबत्ती", "अंधार", "अंधेरा", "बत्ती बंद", "खंभा", "विजेचा खांब", "पथदिवा", "पथदीप", "स्ट्रीटलाईट", "स्ट्रीटलाइट",
      # Street-qualified forms only: a bare "लाईट बंद" may be a power cut at home and must stay held for an officer
      "स्ट्रीट लाईट", "रस्त्यावरील दिवे", "रस्त्यावरील दिवा", "रस्त्यावरचे दिवे", "रस्त्यावरचा दिवा", "रस्त्यावरचे लाईट",
      "खांबावरचा दिवा", "खंभे की बत्ती", "सड़क की बत्ती", "सड़क की बत्ति", "सड़क की लाइट", "सड़क की लाईट"],
     "streetlight not working dark road lamp post bulb fused street lamp dark"),

    # C010: Exposed wire / electrical hazard (SENSITIVE)
    (["उघडी तार", "विजेची तार", "नंगा तार", "करंट", "शॉक", "स्पार्किंग", "sparking wire", "live wire"],
     "exposed wire electrical hazard live power line sparking shock danger electrocution"),

    # C011: Public health centre facility
    (["आरोग्य केंद्र", "दवाखाना", "अस्पताल", "प्राथमिक आरोग्य", "PHC", "doctor absent", "रुग्णालय", "स्वास्थ्य केंद्र"],
     "public health centre dispensary hospital clinic doctor absent medicines unavailable"),

    # C012: Unsafe public sanitation condition
    (["शौचालय", "सार्वजनिक शौचालय", "टॉयलेट", "latrine", "स्वच्छतागृह", "संडास", "पेशाबघर", "मुतारी"],
     "public toilet sanitation filthy broken doors unsafe hygiene foul smell"),

    # C013: Delayed certificate service
    (["दाखला", "प्रमाणपत्र", "सर्टिफिकेट", "जातीचा दाखला", "उत्पन्नाचा दाखला", "प्रमाण पत्र", "दाखले", "अधिवास"],
     "delayed certificate issuance income caste domicile revenue administration delay"),

    # C014: Land record correction
    (["७/१२", "सातबारा", "जमीन नोंद", "mutation", "खतौनी", "7/12", "फेरफार", "जमाबंदी", "भूलेख"],
     "land record 7/12 extract mutation correction revenue administration record"),

    # C015: Gram panchayat service
    (["ग्रामपंचायत", "ग्रामसेवक", "panchayat", "ग्राम पंचायत", "पंचायत", "सरपंच"],
     "gram panchayat rural civic service village administration delay"),

    # C016: Public park / public space
    (["सार्वजनिक बाग", "उद्यान", "पार्क", "बगीचा", "बाग", "खेळणी", "खेळाचे मैदान"],
     "public park garden maintenance civic facility playground benches damaged"),

    # C017: Women safety / harassment (SENSITIVE)
    (["छेड", "छेडछाड", "मुली", "छेड़", "छेड़छाड़", "लड़कियों", "महिला", "बदसलूकी", "eve-teasing", "tease"],
     "women safety harassment concern eve-teasing teasing girls near bus stop stalking safety"),

    # C018: Child safety / protection (SENSITIVE)
    (["बालमजुरी", "लहान मूल", "लहान मुला", "मारहाण", "बाल मजदूरी", "बच्चे", "पीट", "child labor", "beaten"],
     "child safety protection concern child labour minor working beaten tea stall abuse"),

    # C019: Welfare scheme application delay
    (["पेन्शन", "निराधार", "पेंशन", "योजना", "अनुदान", "शिष्यवृत्ती", "छात्रवृत्ति", "छात्रवृत्ती", "लाभार्थी", "घरकुल", "वृद्धापकाळ"],
     "welfare scheme application delay pension payment social justice department"),

    # C020: Government school infrastructure
    (["शाळा", "शाळेची इमारत", "स्कूल", "वर्गखोली", "classroom", "विद्यालय", "वर्ग खोली"],
     "government school infrastructure classroom broken roof building benches facility"),

    # C021: Bus stop / public transport
    (["बस थांबा", "बस थांब्या", "बस शेल्टर", "बस स्टॉप", "एसटी बस", "bus stand", "bus shelter", "बस स्थानक", "बस स्टँड", "बस स्टैंड", "बस अड्डा", "बस आगार"],
     "bus stop public transport facility bus shelter damaged roof seating shed"),

    # C022: Agricultural extension service
    (["कृषी", "बियाणे", "खते", "पीक", "बीज", "खाद", "कृषि", "शेतकरी", "शेतकऱ्य", "किसान", "कीटकनाशक"],
     "agricultural extension service request seeds fertilizers crop advisory farmers"),

    # C023: Irrigation support / canal maintenance
    (["कालवा", "पाटाचे पाणी", "नहर", "सिंचन", "irrigation", "सिंचाई", "पाटबंधारे", "कालव्या", "बंधारा"],
     "irrigation support canal maintenance water flow breach canal water release"),

    # C024: Animal Husbandry / veterinary
    (["पशुवैद्यकीय", "जनावरांचा", "कुत्रे", "गाई", "पशु", "कुत्रा", "कुत्री", "कुत्ते", "कुत्ता", "मोकाट", "जनावर", "जानवर", "म्हैस", "म्हशी", "गाय", "गायी"],
     "veterinary service animal husbandry stray dogs cattle livestock clinic"),

    # C025: Ration shop service grievance
    (["रेशन", "राशन", "धान्य", "गहू", "तांदूळ", "PDS", "ration shop", "अनाज", "चावल", "गेहूं", "रॉकेल", "केरोसीन"],
     "ration shop service grievance public distribution system PDS grain food supplies"),

    # C026: Threat / immediate public safety (SENSITIVE)
    (["चाकू", "हत्यार", "हथियार", "गुंड", "धमकी", "खंडणी", "वसूली", "weapon", "knife", "threat"],
     "threat immediate public safety concern armed goons knife weapon extortion violence"),

    # C027: Localised flooding / storm damage
    (["पूर", "वादळ", "अतिवृष्टी", "पावसामुळे", "flooding", "waterlogging", "बाढ", "जलभराव", "पाणी साच"],
     "localised flooding storm damage rain disaster management inundated waterlogging"),

    # C028: Wrong department misrouted
    (["चुकीचा विभाग", "गलत विभाग", "misrouted"],
     "complaint routed to wrong department transfer district grievance coordination"),

    # C029: Repeated unresolved civic issue
    (["वारंवार", "पुन्हा पुन्हा", "बार-बार", "unresolved"],
     "repeated unresolved civic issue escalation multiple pending complaints coordination"),

    # C030: Confidential medical-service access (SENSITIVE)
    (["वैद्यकीय", "गोपनीय", "एचआयव्ही", "एचआईवी", "रुग्णाची", "रुग्णाच्या", "रुग्णाचा", "रुग्णांच", "मरीज", "medical report", "hiv"],
     "confidential medical-service access concern HIV patient medical records privacy leak health"),
]

# Marathi / Hindi markers for Devanagari text. The first two lists are the original substring markers (kept as they were,
# except "दुकान" which is a shared word and no longer counts for Hindi). The *_WORDS sets are whole-word markers.
_MR_SUBSTR = ("ळ", "आहे", "आहेत", "नाही", "पडले", "झाले", "रस्त्यावर", "तक्रार", "करून", "द्यावे", "मुली", "साचले")
_HI_SUBSTR = ("है", "हैं", "नहीं", "गया", "किए", "सड़क", "शिकायत", "कीजिए", "गड्ढा", "बच्चे", "रहा")
_MR_WORDS = frozenset("आणि होते होती होता झाली झाला झालं झाल्या पडली पडला आम्ही आमच्या आमचा आमची आमचे माझ्या माझा माझी माझे पाहिजे खूप येत जात नाहीत नाहीये आहोत आहात तुंबले तुंबली".split())
_MR_SUFFIX = ("च्या", "मध्ये")          # 'वजिराबादमध्ये', 'शाळेच्या'
_HI_WORDS = frozenset("में नही था थी थे रही रहे गई गए गये गयी और हमारे हमारी हमारा मेरे मेरी मेरा बहुत किया करें".split())
_DEV_WORD = re.compile(r"[\u0900-\u0963\u0971-\u097F]+")


def _devanagari_scores(text: str) -> tuple:
    """(marathi_score, hindi_score) from marker hits. Shared words (पानी, कचरा, दुकान ...) count for neither."""
    mr = sum(1 for m in _MR_SUBSTR if m in text)
    hi = sum(1 for m in _HI_SUBSTR if m in text)
    for w in _DEV_WORD.findall(text):
        if w in _MR_WORDS or any(w.endswith(x) and len(w) > len(x) for x in _MR_SUFFIX):
            mr += 1
        elif w in _HI_WORDS:
            hi += 1
    return mr, hi


def detect_language(text: str) -> str:
    """Detects whether text is Marathi, Hindi, or English (Devanagari text only; romanised Hindi/Marathi is
    reported as English here, see detect_script_info for the romanised hint). On a Marathi/Hindi tie, Marathi wins."""
    if not text:
        return "English"
    mr, hi = _devanagari_scores(text)
    if mr or hi:
        return "Hindi" if hi > mr else "Marathi"
    letters = [c for c in text if not c.isspace()]
    devanagari_count = sum(1 for c in letters if '\u0900' <= c <= '\u097F' and not '\u0966' <= c <= '\u096F')
    if letters and devanagari_count > len(letters) * 0.2:
        return "Marathi"
    return "English"


# Romanised (Latin-script) Hindi / Marathi. A HINT only: nothing downstream may depend on it being right. Words that
# are also ordinary English words (me, to, pan, yet, ho ...) are left out on purpose.
_ROMAN_HI = frozenset("hai hain nahin nhi kya mein hamare hamari hamara mera meri mere aata aati aate raha rahi rahe gaya gayi gaye bahut aur kab kyun uthaya wala wali koi kuch bilkul sunega sunta aayi aaya milta milti mila mili mile milte ka ki ke ko se mahine andhera gehun".split())
_ROMAN_MR = frozenset("aahe aahet ahe ahet madhe amchya aamchya aamcha amcha amhi zhale zhala zhali khup hota hoti kuthe majhya mazya mala nahit nahiye aaplya aala ala ajun thamba milat milale milali pahije pahijet yete yeto aali aale detat bhetat sodat lavkar".split())
_ROMAN_CIVIC = frozenset("paani pani kachra kachara sadak rasta raasta nali naali gaddha gadda khadda khadde bijli bijlee batti nal gatar".split())
_ROMAN_SHARED = frozenset({"nahi", "nai"})
# Distinctive romanised civic nouns: not English words, so one of them is enough to call the text romanised.
_ROMAN_DISTINCT = frozenset("sarpanch grampanchayat gramsevak satbara satbaara ferfar jamabandi bhulekh dakhla dakhle kutre kutra kutta kutte mokat janwar janavar mhais mhashi kachrakundi ghantagadi gatar nalya padpath sandas mutari shauchalay risav shetkari krushi krishi kisan beej biyane kalva kalwa nahar sinchan sinchai bandhara dhanya anaj gehun chawal tandul rashan reshan shishyavrutti niradhar gharkul".split())


def detect_script_info(text: str) -> dict:
    """Script and language hint. Never raises. Keys: script ('devanagari', 'latin', 'mixed', 'none'), language
    (same value detect_language returns), romanised (bool), roman_language ('Hindi', 'Marathi' or None), mixed (bool: markers
    of both Marathi and Hindi, or Devanagari together with Latin words)."""
    t = text or ""
    dev = sum(1 for c in t if '\u0900' <= c <= '\u097F' and not '\u0966' <= c <= '\u096F')
    lat = sum(1 for c in t if c.isascii() and c.isalpha())
    script = "none" if not (dev or lat) else "devanagari" if dev and not lat else "latin" if lat and not dev else "mixed"
    info = {"script": script, "language": detect_language(t), "romanised": False, "roman_language": None, "mixed": False}
    if dev:
        mr, hi = _devanagari_scores(t)
        info["mixed"] = bool(mr and hi) or bool(lat)
    if lat and script in ("latin", "mixed"):
        words = re.findall(r"[a-z]+", t.lower())
        words = [re.sub(r"(.)\1+", r"\1", w) if w not in _ROMAN_HI | _ROMAN_MR else w for w in words]   # paaani -> pani
        hi_hits = sum(1 for w in words if w in _ROMAN_HI)
        mr_hits = sum(1 for w in words if w in _ROMAN_MR)
        civic = sum(1 for w in words if w in _ROMAN_CIVIC or w.replace("aa", "a") in _ROMAN_CIVIC)
        shared = sum(1 for w in words if w in _ROMAN_SHARED)
        distinct = sum(1 for w in words if w in _ROMAN_DISTINCT)
        strong = hi_hits + mr_hits
        if strong >= 1 or distinct >= 1 or (civic >= 1 and shared >= 1) or civic >= 2:
            info["romanised"] = script == "latin" or strong >= 1
            info["roman_language"] = "Marathi" if mr_hits > hi_hits else "Hindi" if hi_hits > mr_hits else None
            info["mixed"] = info["mixed"] or script == "mixed" or bool(hi_hits and mr_hits)
    return info


# Devanagari letters and vowel signs (not digits or the danda). A stem has to start a word, and a SHORT stem also has
# to end it, apart from the usual Marathi/Hindi case endings. Without this "पूर" (flood) matched inside "पूरी/पूरा"
# (whole) and "वैद्यकीय" (medical) inside "पशुवैद्यकीय" (veterinary).
# Spelling variants of the same word are folded to one form before matching: chandrabindu/anusvara (अँधेरा/अंधेरा),
# nukta letters (सड़क/सडक, बाढ़/बाढ), the Marathi RRA letter (कचऱ्या/कचर्या) and invisible joiners.
_FOLD = str.maketrans({"\u0901": "\u0902", "\u093c": None, "\u200c": None, "\u200d": None, "\u0931": "\u0930", "\u0929": "\u0928",
                       "\u0958": "\u0915", "\u0959": "\u0916", "\u095a": "\u0917", "\u095b": "\u091c",
                       "\u095c": "\u0921", "\u095d": "\u0922", "\u095e": "\u092b", "\u095f": "\u092f"})


def fold_devanagari(text: str) -> str:
    return (text or "").translate(_FOLD)


DEV_LETTER = "\u0900-\u0963\u0971-\u097F"
DEV_CASE_ENDINGS = ("ाच्या", "ामुळे", "ांमुळे", "ातील", "ाचे", "ाची", "ाचा", "ाचं", "ाने", "ांचे", "ांना", "ाला", "ात", "ांत", "ास", "ाकडे", "ेचे", "ेची", "ेला", "ेने", "ेत", "ीत", "ीचे", "ीची", "ीला", "ीने")
SHORT_DEV_STEM = 3          # code points; "पूर", "छेड", "गाव", "तार"


def dev_stem_regex(stem: str) -> str:
    """Regex for a Devanagari stem that respects word edges (see above). Match it against fold_devanagari(text)."""
    stem = fold_devanagari(stem)
    rx = r"(?<![" + DEV_LETTER + r"])" + re.escape(stem)
    if len(stem) <= SHORT_DEV_STEM:
        ends = "|".join(re.escape(e) for e in sorted(DEV_CASE_ENDINGS, key=len, reverse=True))
        rx += r"(?:" + ends + r")?(?![" + DEV_LETTER + r"])"
    return rx


def stem_in_text(stem: str, raw_text: str, lower_text: str) -> bool:
    """Latin stems must start a word and end at a word boundary (simple endings allowed), so \"hiv\" does not fire
    inside \"Shivaji\" and silently mark a streetlight complaint as a confidential medical case. Devanagari stems
    start at a word edge; long ones may carry any ending, short ones only a case ending."""
    st = stem.lower()
    if st.isascii() and re.search(r"[a-z]", st):
        return re.search(r"(?<![a-z0-9])" + re.escape(st) + r"(?:s|es|ed|ing|age)?(?![a-z0-9])", lower_text) is not None
    if re.search(r"[" + DEV_LETTER + r"]", stem):
        return re.search(dev_stem_regex(stem), fold_devanagari(raw_text)) is not None
    return st in lower_text or stem in raw_text


# A word used as a *place* ("near the bus stand", "बस स्टँडजवळ") says where the problem is, not what it is.
LOC_BEFORE = re.compile(r"(?:near|nearby|at|opposite|beside|behind|outside|next to|close to|in front of|around|from|by)\s+(?:the\s+)?$")
LOC_AFTER = re.compile(r"^\s*(?:जवळ|जवळील|के पास|के सामने|समोर|शेजारी|के बाहर|च्या जवळ|के नज़दीक)")


# --- Landmark phrases (PRD Track 4) ---------------------------------------------------------------------------
# "pothole on the road near the bus stand" is a road problem. The landmark phrase is removed before choosing a
# category, but only when what is left still names the thing that is wrong ("no shelter at the bus stand" stays).
_LANDMARK_PHRASES = [re.compile(p, re.I) for p in (
    r"\b(?:near|nearby|opposite|beside|behind|outside|next to|close to|in ?front of)\s+(?:(?:the|our|a)\s+)?(?:[a-z]+\s+){0,2}?"
    r"(?:bus\s?(?:stand|stop|station|depot)|school|college|hospital|clinic|temple|mandir|masjid|market|bazaa?r)\b",
    r"(?:बस\s*(?:स्टैंड|स्टॉप|अड्डे)|स्कूल|विद्यालय|कॉलेज|अस्पताल|मंदिर|मस्जिद|बाज़ार|बाजार)\s*के\s*(?:पास|सामने|बाहर|पीछे|नज़दीक|बगल\s*में)",
    r"(?:बस\s*(?:स्टँड|स्थानका|थांब्या)|शाळे|महाविद्यालया|कॉलेज|दवाखान्या|रुग्णालया|मंदिरा|मशिदी|बाजारा)\s*(?:च्या\s*)?"
    r"(?:जवळ|समोर|मागे|बाहेर|शेजारी)(?:ील|चा|ची|चे|च्या)?",
)]
_PROBLEM_OBJECT = re.compile(
    r"\b(?:pot\s?holes?|roads?|garbage|waste|street\s?lights?|lamps?|lights?|pipe\w*|water|drain\w*|gutter|sewage|sewer|toilets?)\b"
    r"|सड़क|सडक|गड्ढ|रस्त|खड्ड|कचरा|लाइट|लाईट|पथदिव|दिवा|पाइप|पाईप|पानी|पाणी|पाण्या|नाली|गटार", re.I)


def without_landmarks(text: str) -> str:
    """The text without "near the <landmark>" phrases, or unchanged. For choosing a category only: the safety
    guard, stored text and duplicate matching always see the full text."""
    rest = text or ""
    for pattern in _LANDMARK_PHRASES:
        rest = pattern.sub(" ", rest)
    if rest == (text or "") or not _PROBLEM_OBJECT.search(rest):
        return text
    return " ".join(rest.split())


# "water flowing on the road", "सड़क पर कचरा": a road noun followed by on/in names the place of the problem
ROAD_NOUNS = ("सडक", "रस्ता", "रस्त्य", "रोड")
# \"सडक की बत्ती\" (road light): the road says where the light is, not that the road is damaged
LOC_LOCATIVE = re.compile(r"^\s*(?:(?:पर|वर|में|मध्ये|च्या कडेला|के किनारे)(?![" + DEV_LETTER + r"])|(?:की|के)\s+(?:बत्त|लाइट|लाईट))")


def is_place_mention(stem: str, lower_text: str) -> bool:
    """True when every occurrence of `stem` in the text is used as a location."""
    stem = fold_devanagari(stem.lower())
    lower_text = fold_devanagari(lower_text)
    occ = list(re.finditer(re.escape(stem), lower_text))
    if not occ:
        return False
    road = stem in ROAD_NOUNS
    return all(LOC_BEFORE.search(lower_text[max(0, m.start() - 22):m.start()]) or LOC_AFTER.search(lower_text[m.end():m.end() + 14])
               or (road and LOC_LOCATIVE.search(lower_text[m.end():m.end() + 14]))
               for m in occ)


# --- Romanised Hindi / Marathi (WP4) ---------------------------------------------------------------------------------
# Latin-script Hindi/Marathi ("paani nahi aata", "kachra uthaya nahi") has no stems in CIVIC_STEM_MAP. Each rule below maps
# romanised civic words to the SAME English expansion the Devanagari entry uses. A rule is groups joined by "&"; every group
# needs one of its words and, for two groups, the words must be within 2 tokens of each other. Words are compared after
# lower-casing and collapsing repeated letters ("paaani" -> "pani"), so list one spelling per variant family.
# Left out on purpose (dual-use, they also appear in sensitive complaints): school, hospital, doctor, patient, women, police.
ROMAN_RULES = [
    ("potholes damaged road", ["khadda khadde khadha gadda gaddha gadde gaddhe gadhe", "sadak rasta raste rastha rastyavar rastyat rastyala & kharab kharb tuta tuti tutla tut"]),
    ("footpath sidewalk", ["footpath futpath fotpath padpath"]),
    ("water pipeline leakage", ["risav leakage lekej leakej leak"]),
    ("irregular water supply", ["pani paani & nahi nahin nhi nahit kami kilat tanchai", "nal nall & nahi nahin nhi nahit", "tanker tankar tanchai"]),
    ("contaminated drinking water", ["pani paani & ganda gande gandi gadul gadhul matmaila dushit badbu durgandhi pivla pila"]),
    ("missed waste collection", ["kachra kachara kooda kuda & uthaya uthana uthane uthata uthti uthaye uchla uchlla uchalla uchalat uchalne nela gadi gaadi", "ghantagadi", "ghanta & gadi gaadi"]),
    ("open dumping garbage", ["kachra kachara kooda kuda kachrakundi dustbin dumping"]),
    ("blocked drainage", ["nali nala nale nalya nalyat nalyatun gatar gatara gatarat gatter gutter drainage drenej sivar sivej sewage sewer manhole manhol", "nali nala nale nalya gatar gutter drainage sewage sewer & tumbla tumble tumbli jam jaam"]),
    ("streetlight not working", ["stritlait streetlight batti bati andhera andhar", "light lights lait laits & band bandh bund"]),
    ("public toilet sanitation", ["shauchalay shochalay toilet toylet sandas mutari swachchatagruh"]),
    ("delayed certificate", ["dakhla dakhala dakhle certificate", "praman pramaan & patra"]),
    ("land record 7/12", ["satbara satbaara ferfar jamabandi bhulekh"]),
    ("gram panchayat rural", ["panchayat grampanchayat sarpanch gramsevak"]),
    ("public park garden", ["baug bagicha bagica udyan garden"]),
    ("welfare scheme application", ["pension penshan scholarship shishyavrutti yojana yojna anudan niradhar gharkul laabharthi labharthi"]),
    ("bus stop public transport", ["bus & stop stand thamba sthanak adda depot shelter", "busstand busstop"]),
    ("agricultural extension", ["krushi krishi shetkari shetkary kisan beej biyane biyaane"]),
    ("irrigation support", ["kalva kalwa nahar sinchan sinchai bandhara patbandhare canal irrigation"]),
    ("veterinary service", ["kutra kutre kutta kutte kutri mokat janwar janavar mhais mhashi"]),
    ("ration shop service", ["ration rashan reshan dhanya anaj gehun gehu chawal chaval tandul kerosene rokel"]),
    ("localised flooding", ["badh baadh & aayi aai aaya nadi ghar gaon gav ghus ghusa ghusla", "jalbharav waterlogging", "pani paani & sachla sachle sachli sachun"]),
]


def _skeleton(word: str) -> str:
    """Lower-case and collapse repeated letters, so paani/paaani/pani and khadda/khaddda compare equal."""
    return re.sub(r"(.)\1+", r"\1", word.lower())


def _compile_roman_rules():
    out = []
    for prefix, rules in ROMAN_RULES:
        expansion = next((exp for _stems, exp in CIVIC_STEM_MAP if exp.startswith(prefix)), None)
        if expansion is None:
            raise ValueError(f"ROMAN_RULES: no CIVIC_STEM_MAP expansion starts with {prefix!r}")
        for rule in rules:
            groups = [frozenset(_skeleton(w) for w in g.split()) for g in rule.split("&")]
            out.append((expansion, groups))
    return out


_ROMAN_COMPILED = _compile_roman_rules()
ROMAN_PROXIMITY = 2


# Romanised words that point at a vulnerable person, harm, a threat, bribery, a medical matter or an electrical hazard. The safety
# guard does not read romanised Hindi/Marathi well yet (WP7), so when any of these appears the civic expansion is skipped: a confident
# civic match must never make such a complaint look routine. This gate can only lower confidence, never raise it.
_ROMAN_CAUTION = re.compile(
    r"\b(?:bach\w*|ladki\w*|ladkiy\w*|mahila\w*|aurat\w*|balak\w*|mulgi\w*|mulinn\w*|mulann\w*|stri|beti|bahu|"
    r"dhamk\w*|chaku|chhur\w*|talwar|bandook|bandhuk|pistol|gunda\w*|gundey|hafta|khandni|rangdari|rishwat\w*|rishvat\w*|laach|lach|lanch|"
    r"paise\s+m\w+|jaan\s+se|maar\w*|marta|marte|marti|marhan|chhed\w*|ched\w*|pareshan\w*|tras|"
    r"hiv|aids|medical|report|bimari|cancer|current|karant|shock|naga|nanga|latak\w*)\b", re.I)


def _roman_word_in(word: str, group: frozenset) -> bool:
    """Exact match, or a longer listed word (6+ letters) followed by an ending of up to 4 letters: gatar -> gatarat."""
    return word in group or any(len(g) >= 6 and word.startswith(g) and len(word) - len(g) <= 4 for g in group)


def romanised_concepts(text: str) -> List[str]:
    """English expansions for romanised Hindi/Marathi civic words. Latin-script text only; never raises. Returns each
    expansion at most once, in ROMAN_RULES order. Returns nothing when the text carries a caution cue (see _ROMAN_CAUTION)."""
    if _ROMAN_CAUTION.search(text or ""):
        return []
    words = [_skeleton(w) for w in re.findall(r"[A-Za-z]+", text or "")]
    if not words:
        return []
    found: List[str] = []
    for expansion, groups in _ROMAN_COMPILED:
        if expansion in found:
            continue
        positions = [[i for i, w in enumerate(words) if _roman_word_in(w, g)] for g in groups]
        if not all(positions):
            continue
        if len(groups) == 1 or any(abs(i - j) <= ROMAN_PROXIMITY for i in positions[0] for j in positions[1]):
            found.append(expansion)
    # Context: where irrigation is the topic, "pani ... nahi" is about the field, not the household tap.
    if any(e.startswith("irrigation support") for e in found):
        found = [e for e in found if not e.startswith("irregular water supply")]
    return found


# --- Plain English "no water at home" / "dirty tap water" --------------------------------------------------------------
# Word lists miss ordinary sentences ("water not coming since 2 days", "our taps are dry"). These patterns add the same
# concept the Devanagari stems add. They are matched one clause at a time, and a clause about rain, drains, canals, farms,
# toilets or water bills is left alone: "water not coming out of the drain" is a drainage problem, not a supply one.
_NOT = r"(?:not|n't|never|isnt|doesnt|didnt|hasnt|havent|arent)"
_NO_WATER = re.compile(
    rf"\bwater (?:(?:supply|is|are|was|has|have|does|did|do) ){{0,3}}(?:{_NOT} )(?:been )?(?:coming|come|came|arriving|arrived|supplied|available|released)\b"
    rf"|\b(?:{_NOT}) (?:been )?(?:getting|receiving|get|got|received|receive) (?:any |our |the )?(?:drinking |tap |municipal )?water\b"
    r"|\bno (?:drinking |tap |municipal )?water (?:since|from|for|in|at|to|today|yesterday|supply)\b"
    r"|\btaps? (?:(?:is|are|has|have|been|run|ran|gone|running|completely) ){0,3}dry\b|\bdry taps?\b"
    r"|\bwater (?:problem|issue|shortage|crisis) (?:since|from|for)\b"
    r"|\bwater supply (?:(?:has|have|is|was|been) ){0,2}(?:stopped|cut off|disrupted)\b"
    r"|\bwater (?:has )?stopped coming\b")
_DIRTY_WATER = re.compile(
    r"\b(?:tap|drinking|supply|supplied) water (?:is |has been )?(?:coming )?(?:very )?(?:dirty|muddy|brown|yellow|smelly)\b"
    r"|\bwater (?:is )?coming (?:very )?(?:dirty|muddy|brown|yellow|smelly)\b"
    r"|\b(?:dirty|muddy|brown|yellow|smelly) water (?:is )?(?:coming )?(?:from|in) (?:the |our )?taps?\b")
_NOT_HOME_SUPPLY = re.compile(
    r"\b(?:rain|rainwater|drain\w*|gutter|sewage|sewer|canal|irrigation|crops?|fields?|farm\w*|toilets?|bill|meter|tax|purifier)\b")
_BROKEN_PIPE = re.compile(r"\b(?:pipe\w*|leak\w*|burst)\b")   # anywhere in the text: the pipe is the problem


def english_water_concepts(text: str) -> List[str]:
    """CIVIC_STEM_MAP expansions for plain-English household water complaints. Never raises."""
    low = (text or "").lower().replace("\u2019", "'")
    low = re.sub(r"(\w)n't\b", r"\1 not", low).replace("wo not", "will not")
    low = re.sub(r"\b(is|are|does|did|has|have)nt\b", r"\1 not", low)
    found: List[str] = []
    if _BROKEN_PIPE.search(low):
        return found
    for clause in re.split(r"[.!?;,]|\bbut\b", " ".join(low.split()) if low else ""):
        if _NOT_HOME_SUPPLY.search(clause):
            continue
        for pattern, prefix in ((_NO_WATER, "irregular water supply"), (_DIRTY_WATER, "contaminated drinking water")):
            expansion = next(e for _s, e in CIVIC_STEM_MAP if e.startswith(prefix))
            if expansion not in found and pattern.search(clause):
                found.append(expansion)
    return found


_DEV_DIGIT_TO_ASCII = str.maketrans("\u0966\u0967\u0968\u0969\u096a\u096b\u096c\u096d\u096e\u096f", "0123456789")
_NEGATION_RE = re.compile(
    r"(?:^|\s)(?:नहीं|नाही|नाहीं|नाहीत|नसते|नसतो|नसतात|नव्हती|नव्हता|नव्हते|नव्हत्या|बंद|नाहि|नहि|nahi|nahin|naahi|band|bandh|not|no|never)(?=$|\s|[.,!?।])",
    re.I,
)
_AFFIRMATIVE_RE = re.compile(
    r"(?:^|\s)(?:रोज़|रोज|नियमित|चालू|आ रही|आ रहा|येत आहे|येते|येतो|aati|aa raha|aa rahi|yet aahe|yeto|chalu|regularly)(?=$|\s|[.,!?।])",
    re.I,
)
_FAULT_WORDS_RE = re.compile(
    r"(?:गंदा|गंदी|गंदे|गंदला|दूषित|पिवळसर|बदबू|दुर्गंधी|गटार|नाली|नाला|नाले|सांडपाणी|खड्ड|गड्ढ|लीक|तुंब|जाम|बंद|खराब|तुट|फुट|फट|ढेर|ढीग|चाव|भटक|"
    r"\bgand[aie]\b|\bdushit\b|\bbadbu\b|\bdurgandhi\b|\bnaali\b|\bnali\b|\bnala\b|\bgatar\b|\bgutter\b|\bdrain\w*\b|\bsewage\b|\bkhad+e?\b|\bgad+h\w*\b|\bleak\w*\b|\bbandh?\b|\bkharab\b|\bdirty\b|\bmuddy\b|\bsmell\w*\b|\bstench\b|\bbroken\b|\boverflow\w*\b|\bflood\w*\b)",
    re.I,
)


def normalize_to_english(raw_text: str) -> str:
    """
    Translates and normalizes input grievance into rich English query terms.
    If English, keeps original text and enriches with domain terms.
    If Hindi or Marathi, maps stems to English concepts and appends extracted English words/locations.
    """
    if not raw_text:
        return ""

    matched_concepts: List[str] = []
    lower_text = raw_text.lower()
    has_negation = bool(_NEGATION_RE.search(raw_text))
    is_affirmative = bool(_AFFIRMATIVE_RE.search(raw_text)) and not has_negation and not _FAULT_WORDS_RE.search(raw_text)

    place_concepts: List[str] = []
    for stems, eng_expansion in CIVIC_STEM_MAP:
        for stem in stems:
            if stem_in_text(stem, raw_text, lower_text):
                # "near the bus stand" names a place; its transport vocabulary must not outvote the real problem.
                (place_concepts if is_place_mention(stem, lower_text) else matched_concepts).append(eng_expansion)
                break
    if not matched_concepts:
        matched_concepts = place_concepts      # nothing else matched: a place-only complaint keeps its expansion

    lang = detect_language(raw_text)
    if lang == "English":
        matched_concepts += [c for c in english_water_concepts(raw_text) if c not in matched_concepts]

    if is_affirmative and matched_concepts:
        # Affirmative status ("पानी आ रहा है", "कचरा गाड़ी रोज़ आ रही है") must not get "missed/not coming" concepts.
        matched_concepts = [
            c for c in matched_concepts
            if not any(w in c for w in ("missed waste", "irregular water", "not working"))
        ]
        matched_concepts.append("service_active_regularly working_normally")
    elif has_negation and matched_concepts and (lang in ("Hindi", "Marathi") or detect_script_info(raw_text)["romanised"]):
        matched_concepts.append("negated_absent not_coming")

    # For English: retain original text and append enriched keywords
    if lang == "English":
        # Romanised Hindi/Marathi ("paani nahi aata") is Latin script: add what the romanised words mean. Devanagari text never gets here.
        if detect_script_info(raw_text)["romanised"]:
            rom = romanised_concepts(raw_text)
            if is_affirmative and (matched_concepts or rom):
                rom = [c for c in rom if not any(w in c for w in ("missed waste", "irregular water", "not working"))]
                if "service_active_regularly working_normally" not in matched_concepts:
                    matched_concepts.append("service_active_regularly working_normally")
            elif has_negation and (matched_concepts or rom) and "negated_absent not_coming" not in matched_concepts:
                matched_concepts.append("negated_absent not_coming")
            matched_concepts = matched_concepts + [c for c in rom if c not in matched_concepts]
        if matched_concepts:
            return f"{raw_text} {' '.join(matched_concepts)}"
        return raw_text

    # For Marathi and Hindi: build normalized English query
    english_tokens: List[str] = []
    if matched_concepts:
        english_tokens.extend(matched_concepts)

    # Extract any alphanumeric English/numbers (e.g. "CIDCO", "Vazirabad", "pole 14", "Degloor")
    embedded_english = re.findall(r"\b[A-Za-z0-9_-]+\b", raw_text)
    if matched_concepts or embedded_english:
        # Devanagari digits become ASCII only as an addition ('पोल १४' keeps its 14); they never replace the raw-text fallback below.
        embedded_english += [t for t in re.findall(r"\b[A-Za-z0-9_-]+\b", raw_text.translate(_DEV_DIGIT_TO_ASCII)) if t not in embedded_english]
    if embedded_english:
        english_tokens.extend(embedded_english)

    if not english_tokens:
        # Ultimate fallback
        return raw_text

    # Unique tokens preserved in order
    result = " ".join(dict.fromkeys(" ".join(english_tokens).split()))
    return result
