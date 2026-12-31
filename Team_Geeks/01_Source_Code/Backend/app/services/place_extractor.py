"""Place extractor: pull a taluka and a locality out of free complaint text (Marathi, Hindi, English).

Why this exists
- Before v15 the offline chat fallback found places with a short hard-coded keyword list, only matched
  English taluka spellings, and returned "General Area" for any locality it had not been told about.
- This module is deterministic (no network, no model), so it can also double-check what an AI model returns.

What it returns (see PlaceResult)
- taluka          canonical spelling used by the citizen app dropdown, or None
- locality        a short label for the area / landmark, or None
- taluka_inferred True when the taluka came from a known locality rather than being written in the text
- confidence      0.0 - 1.0 (known gazetteer name 0.95, "<name> nagar/road/chowk" 0.8, "near <name>" 0.6)
- source          "gazetteer" | "place_word" | "preposition" | None

Design rules (same spirit as geo.py)
- Never invent a place. Unknown text gives None, and the caller asks the citizen.
- A taluka written in the text always beats one inferred from a locality.
- The citizen always sees and can change what was extracted; this only pre-fills.
"""
from __future__ import annotations

import re
from dataclasses import dataclass, asdict
from typing import Dict, List, Optional, Tuple

# ---------------------------------------------------------------------------
# Talukas: canonical name -> (Latin aliases, Devanagari aliases). Canonical names match geo._TALUKA_ALIASES.
# ---------------------------------------------------------------------------
_TALUKAS: Dict[str, Tuple[Tuple[str, ...], Tuple[str, ...]]] = {
    "Nanded": (("nanded",), ("नांदेड", "नांदेड़", "नांदेङ")),
    "Ardhapur": (("ardhapur",), ("अर्धापूर", "अर्धापुर")),
    "Mudkhed": (("mudkhed",), ("मुदखेड", "मुदखेड़")),
    "Bhokar": (("bhokar",), ("भोकर",)),
    "Biloli": (("biloli",), ("बिलोली",)),
    "Degloor": (("degloor", "deglur"), ("देगलूर",)),
    "Kandhar": (("kandhar",), ("कंधार", "कन्धार")),
    "Loha": (("loha",), ("लोहा",)),
    "Naigaon": (("naigaon khairgaon", "naigaon", "khairgaon"), ("नायगाव", "नायगांव", "नैगांव")),
    "Hadgaon": (("hadgaon",), ("हदगाव", "हदगांव")),
    "Kinwat": (("kinwat",), ("किनवट",)),
    "Mahur": (("mahur", "mahoor", "mahurgad"), ("माहूर", "माहुर")),
    "Dharmabad": (("dharmabad",), ("धर्माबाद",)),
    "Umri": (("umri", "umari"), ("उमरी",)),
    "Himayatnagar": (("himayatnagar",), ("हिमायतनगर",)),
    "Mukhed": (("mukhed",), ("मुखेड", "मुखेड़")),
}

# ---------------------------------------------------------------------------
# Known localities: canonical label -> (taluka it sits in or None, aliases). Aliases are matched case-insensitively;
# Devanagari aliases may carry a Marathi/Hindi case suffix (वजिराबादला, वजिराबादमध्ये).
# Kept short on purpose: add an entry only when you are sure of the taluka.
# ---------------------------------------------------------------------------
_LOCALITIES: Dict[str, Tuple[Optional[str], Tuple[str, ...]]] = {
    "Vazirabad": ("Nanded", ("vazirabad", "wazirabad", "वजिराबाद", "वझिराबाद", "वज़ीराबाद")),
    "CIDCO": ("Nanded", ("cidco", "सिडको", "सिडकोला")),
    "Taroda Khurd": ("Nanded", ("taroda khurd", "तरोडा खुर्द")),
    "Taroda Budruk": ("Nanded", ("taroda budruk", "taroda bk", "तरोडा बुद्रुक", "तरोडा बु")),
    "Taroda": ("Nanded", ("taroda", "तरोडा")),
    "Vishnupuri": ("Nanded", ("vishnupuri", "विष्णुपुरी", "विष्णुपुरि")),
    "Shivaji Nagar": ("Nanded", ("shivaji nagar", "shivajinagar", "शिवाजी नगर", "शिवाजीनगर")),
    "Ganesh Nagar": ("Nanded", ("ganesh nagar", "ganeshnagar", "गणेश नगर", "गणेशनगर")),
    # Verified NWCMC prabhag / Nanded city localities (Tanmay list 2026-12-23)
    "Sangvi": ("Nanded", ("sangvi", "सांगवी")),
    "Hanumangad": ("Nanded", ("hanumangad", "हनुमानगड", "हनुमानगढ")),
    "Bhagya Nagar": ("Nanded", ("bhagya nagar", "bhagyanagar", "भाग्यनगर", "भाग्य नगर")),
    "Jai Bhim Nagar": ("Nanded", ("jai bhim nagar", "jaibhim nagar", "जयभीमनगर", "जयभीम नगर")),
    "Magdum Nagar": ("Nanded", ("magdum nagar", "मगदुम नगर")),
    "Nava Mondha": ("Nanded", ("nava mondha", "navamondha", "नवामोंढा", "नवा मोंढा")),
    "Datta Nagar": ("Nanded", ("datta nagar", "dattanagar", "दत्तनगर", "दत्त नगर")),
    "Haider Bagh": ("Nanded", ("haider bagh", "haiderbagh", "हैदरबाग", "हैदर बाग")),
    "Umar Colony": ("Nanded", ("umar colony", "उमर कॉलनी")),
    "Mandhai": ("Nanded", ("mandhai", "मंढई")),
    "Chaufala": ("Nanded", ("chaufala", "चौफाळा")),
    "Itwara": ("Nanded", ("itwara", "इतवारा")),
    "Madina Nagar": ("Nanded", ("madina nagar", "madinanagar", "मदिनानगर", "मदिना नगर")),
    "Holi": ("Nanded", ("holi", "होळी")),
    "Gadipura": ("Nanded", ("gadipura", "गाडीपुरा")),
    "Gurudwara": ("Nanded", ("gurudwara", "गुरुद्वारा")),
    "Khadakpura": ("Nanded", ("khadakpura", "खडकपुरा")),
    "Degaon Chawl": ("Nanded", ("degaon chawl", "देगावचाळ", "देगाव चाळ")),
    "Vasarni": ("Nanded", ("vasarni", "वसरणी")),
    "Kautha": ("Nanded", ("kautha", "कौठा")),
    "Waghala": ("Nanded", ("waghala", "वाघाळा")),
    "Khayyum Plot": ("Nanded", ("khayyum plot", "खय्युम प्लॉट")),
    # Verified revenue circles across Nanded district talukas (Tanmay list 2026-12-23)
    "Tuppa": ("Nanded", ("tuppa", "तुप्पा")),
    "Wajegaon": ("Nanded", ("wajegaon", "वाजेगाव")),
    "Limbgaon": ("Nanded", ("limbgaon", "लिंबगाव")),
    "Naleshwar": ("Nanded", ("naleshwar", "नाळेश्वर")),
    "Dabhad": ("Ardhapur", ("dabhad", "दाभड")),
    "Malegaon": (None, ("malegaon", "मालेगाव")),  # ambiguous: Ardhapur & Degloor
    "Mugat": ("Mudkhed", ("mugat", "मुगट")),
    "Barad": ("Mudkhed", ("barad", "बारड")),
    "Sonkhed": ("Loha", ("sonkhed", "सोनखेड")),
    "Kalambar": ("Loha", ("kalambar", "कलंबर")),
    "Kapsi": ("Loha", ("kapsi", "कापसी")),
    "Malakoli": ("Loha", ("malakoli", "माळाकोळी")),
    "Shevdi": ("Loha", ("shevdi", "शेवडी")),
    "Barhali": ("Mukhed", ("barhali", "बारहाळी")),
    "Mukramabad": ("Mukhed", ("mukramabad", "मुक्रमाबाद", "मुकरामाबाद")),
    "Jamb": ("Mukhed", ("jamb", "जांब")),
    "Ambulga": ("Mukhed", ("ambulga", "अंबुलगा")),
    "Talni": ("Hadgaon", ("talni", "तळणी")),
    "Nivgha": ("Hadgaon", ("nivgha", "निवघा")),
    "Manatha": ("Hadgaon", ("manatha", "मनाठा")),
    "Tamsa": ("Hadgaon", ("tamsa", "तामसा")),
    "Pimparkhed": ("Hadgaon", ("pimparkhed", "पिंपरखेड")),
    "Ashti": ("Hadgaon", ("ashti", "आष्टी")),
    "Kini": ("Bhokar", ("kini", "किनी")),
    "Bodhadi": ("Kinwat", ("bodhadi", "बोधडी")),
    "Islapur": ("Kinwat", ("islapur", "इस्लापूर")),
    "Jaldhara": ("Kinwat", ("jaldhara", "जलधारा")),
    "Shivni": ("Kinwat", ("shivni", "शिवणी", "शिवनी")),
    "Mandva": ("Kinwat", ("mandva", "मांडवा")),
    "Daheli": ("Kinwat", ("daheli", "दहेली")),
    "Sindgi": ("Kinwat", ("sindgi", "सिंदगी")),
    "Umri Bazar": ("Kinwat", ("umri bazar", "उमरी बाजार")),
    "Jawalgaon": ("Himayatnagar", ("jawalgaon", "जवळगाव")),
    "Sarsam": ("Himayatnagar", ("sarsam", "सरसम")),
    "Wanola": ("Mahur", ("wanola", "वानोळा")),
    "Wai": ("Mahur", ("wai", "वाई")),
    "Sindkhed": ("Mahur", ("sindkhed", "सिंदखेड")),
    "Adampur": ("Biloli", ("adampur", "आदमपूर")),
    "Lohgaon": ("Biloli", ("lohgaon", "लोहगाव")),
    "Kurula": ("Kandhar", ("kurula", "कुरुळा", "कुरळा")),
    "Digras": ("Kandhar", ("digras", "दिग्रस")),
    "Phulwal": ("Kandhar", ("phulwal", "फुलवळ")),
    "Markhel": ("Degloor", ("markhel", "मरखेल")),
    "Hanegaon": ("Degloor", ("hanegaon", "हाणेगाव")),
    "Narangal Budruk": ("Degloor", ("narangal budruk", "नरंगल बु")),
    "Kuntur": ("Naigaon", ("kuntur", "कुंटूर")),
    "Narsi": ("Naigaon", ("narsi", "नरसी")),
    "Manjram": ("Naigaon", ("manjram", "मांजरम")),
    # Generic landmarks (no fixed taluka)
    "Station Road": (None, ("station road", "स्टेशन रोड", "स्टेशन रस्ता")),
    "Bazar Chowk": (None, ("bazar chowk", "bazaar chowk", "bazar", "bazaar", "बाजार चौक", "बाजार", "बाज़ार")),
    "Bus Stand Area": (None, ("bus stand", "bus stop", "bus station", "बस स्टँड", "बस स्टैंड", "बस स्थानक", "बस थांबा", "बस अड्डा")),
    "Railway Station Area": (None, ("railway station", "रेल्वे स्टेशन", "रेलवे स्टेशन")),
}

# Words that name a kind of place. "<Name> <word>" is treated as a locality (Latin and Devanagari).
_PLACE_WORDS_LATIN = ("nagar", "colony", "road", "chowk", "chowki", "galli", "gully", "wadi", "naka", "peth", "layout",
                      "society", "ward", "market", "circle", "gate", "complex", "park", "basti", "pada", "vasahat")
_PLACE_WORDS_DEV = ("नगर", "कॉलनी", "कालनी", "रोड", "चौक", "गल्ली", "वाडी", "नाका", "पेठ", "सोसायटी", "सोसाइटी", "वार्ड",
                    "मार्केट", "बाजार", "वसाहत", "बस्ती", "मोहल्ला", "कॉलोनी")

# Prepositions that introduce a place.
_PREP_LATIN = ("near", "nearby", "opposite", "opp", "beside", "behind", "around", "next to", "in front of",
               "at", "in", "from", "of")
_PREP_DEV_AFTER = ("च्या जवळ", "जवळ", "समोर", "शेजारी", "मागे", "येथे", "इथे", "मध्ये", "परिसरात", "भागात", "भागामध्ये", "परिसर",
                   "के पास", "के पास में", "के सामने", "के पीछे", "के पास स्थित", "में", "पर", "की तरफ")

# Words that are never a place name, whatever surrounds them.
_STOP_LATIN = {
    "the", "a", "an", "my", "our", "your", "their", "his", "her", "its", "this", "that", "these", "those", "there", "here",
    "house", "home", "street", "road", "lane", "area", "place", "village", "town", "city", "district", "taluka", "tehsil",
    "tahsil", "water", "light", "lights", "pole", "wire", "drain", "drainage", "garbage", "waste", "pipe", "pipeline",
    "pothole", "hole", "school", "hospital", "office", "shop", "ration", "temple", "mosque", "church", "college",
    "night", "day", "days", "week", "weeks", "month", "months", "morning", "evening", "today", "yesterday", "front",
    "side", "corner", "end", "middle", "top", "bottom", "locality", "colony", "nagar", "chowk", "ward", "market",
    "many", "some", "all", "no", "not", "very", "since", "for", "is", "are", "was", "were", "has", "have", "had",
    "and", "or", "but", "also", "which", "who", "where", "when", "because", "so", "please", "kindly",
    "power", "electricity", "supply", "problem", "issue", "complaint", "help", "urgent", "work", "working", "broken",
    "on", "near", "nearby", "opposite", "opp", "beside", "behind", "around", "next", "to", "by", "with", "from", "of",
    "at", "in", "into", "under", "over", "across", "inside", "outside", "between", "towards", "toward", "infront",
    "big", "large", "small", "huge", "heavy", "bad", "old", "new", "main",
    # WP8: capitalised words that follow "in/at/of" but are not places
    "india", "maharashtra", "marathi", "hindi", "english", "urdu", "general", "government", "public", "municipal", "council",
    "monday", "tuesday", "wednesday", "thursday", "friday", "saturday", "sunday",
    "january", "february", "march", "april", "may", "june", "july", "august", "september", "october", "november", "december",
}
_STOP_DEV = {
    "घर", "घरा", "रस्ता", "रस्त्या", "रस्त्यावर", "गाव", "गावात", "शहर", "शहरात", "तालुका", "तालुक्यात", "जिल्हा", "जिल्ह्यात",
    "पाणी", "वीज", "दिवा", "दिवे", "खड्डा", "खड्डे", "कचरा", "नाली", "गटार", "शाळा", "दवाखाना", "दुकान", "मंदिर", "मस्जिद",
    "सड़क", "सड़कों", "गली", "मकान", "शहर", "गांव", "गाँव", "बिजली", "खंभा", "कूड़ा", "नाला", "स्कूल", "अस्पताल",
    "आमच्या", "माझ्या", "आमचे", "माझे", "आमच्या", "आपल्या", "या", "त्या", "हा", "ही", "हे", "आणि", "व", "तसेच", "पण",
    "मेरे", "हमारे", "हमारी", "मेरी", "इस", "उस", "और", "भी", "यह", "वह", "है", "आहे", "नाही", "नहीं", "बहुत", "खूप",
    "सर्वत्र", "समस्या", "तक्रार", "शिकायत", "मदत", "कृपया", "दिवस", "दिन", "रात्री", "रात", "आज", "काल",
    # postpositions / particles (Hindi and Marathi): never part of a place name
    "में", "पर", "से", "को", "का", "की", "के", "ने", "तक", "लिए", "वाले", "वाली", "वाला", "पास", "सामने", "पीछे", "नजदीक",
    "जवळ", "समोर", "शेजारी", "मागे", "मध्ये", "येथे", "इथे", "साठी", "पासून", "कडे", "च्या", "चा", "ची", "चे", "ला", "त",
    "रहा", "रही", "रहे", "गया", "गई", "हो", "होता", "होती", "आहेत", "झाले", "झाला", "पडले", "पडला", "पडली", "बंद", "खराब",
}

_LAT = r"A-Za-z"
_DEV = r"\u0900-\u097F"
_WORDCH = rf"{_LAT}0-9{_DEV}"
_DEV_SUFFIX = (r"(?:च्या\s*जवळ|जवळ|समोर|शेजारी|मागे|परिसरात|परिसर|भागात|मध्ये|मधील|मधे|च्या|चा|ची|चे|ाला|ाचा|ाची|ाचे|ात|ला|त|"
               r"येथे|इथे|मे|में|से|का|की|के|पर)?")
_PLACE_STOP_RE = re.compile(r"[\.,;:!?\n\(\)\[\]\"“”]")


@dataclass
class PlaceResult:
    taluka: Optional[str] = None
    locality: Optional[str] = None
    taluka_inferred: bool = False
    confidence: float = 0.0
    source: Optional[str] = None
    matches: Optional[List[str]] = None
    taluka_alternatives: Optional[List[str]] = None   # other talukas named in the same text (ask the citizen)

    def as_dict(self) -> dict:
        d = asdict(self)
        d["matches"] = d["matches"] or []
        d["taluka_alternatives"] = d["taluka_alternatives"] or []
        return d

    @property
    def has_place(self) -> bool:
        return bool(self.taluka or self.locality)


_MATRAS = "ािीुूृेैोौंँ्"


def _dev_stem(w: str) -> str:
    return w.rstrip(_MATRAS)


_STOP_DEV_STEMS = {_dev_stem(w) for w in _STOP_DEV if len(_dev_stem(w)) >= 2}


def _is_stop(w: str) -> bool:
    wl = w.lower()
    if wl in _STOP_LATIN or w in _STOP_DEV:
        return True
    return _is_dev(w) and _dev_stem(w) in _STOP_DEV_STEMS


def _is_dev(s: str) -> bool:
    return any("\u0900" <= c <= "\u097F" for c in s)


def _alias_re(alias: str) -> "re.Pattern[str]":
    """Whole-word match for Latin aliases; Devanagari aliases may carry a case suffix (नांदेडमध्ये)."""
    a = re.escape(alias.strip())
    a = a.replace(r"\ ", r"\s+")
    if _is_dev(alias):
        return re.compile(rf"(?<![{_WORDCH}]){a}{_DEV_SUFFIX}(?![{_WORDCH}])")
    return re.compile(rf"(?<![{_WORDCH}]){a}(?![{_LAT}0-9])", re.IGNORECASE)


def _compile_table() -> Tuple[List[Tuple[str, "re.Pattern[str]"]], List[Tuple[str, Optional[str], "re.Pattern[str]"]]]:
    tal: List[Tuple[str, "re.Pattern[str]"]] = []
    for canon, (lat, dev) in _TALUKAS.items():
        for al in sorted(lat + dev, key=len, reverse=True):
            tal.append((canon, _alias_re(al)))
    loc: List[Tuple[str, Optional[str], "re.Pattern[str]"]] = []
    for canon, (tk, aliases) in _LOCALITIES.items():
        for al in sorted(aliases, key=len, reverse=True):
            loc.append((canon, tk, _alias_re(al)))
    return tal, loc


_TALUKA_RES, _LOCALITY_RES = _compile_table()


# ---------------------------------------------------------------------------
# Canonical English spelling (WP8). A place typed in Devanagari is stored in Latin letters so that "गणेश नगर", "गणेशनगर",
# "ganesh nagar" and "GANESH NAGAR" all become the one string "Ganesh Nagar" (grouping and hotspots compare these strings).
# This only rewrites the citizen's own words; it never adds a place. Fixed rules, no model, no network.
# ---------------------------------------------------------------------------
_D_CONS = {"क": "k", "ख": "kh", "ग": "g", "घ": "gh", "ङ": "n", "च": "ch", "छ": "chh", "ज": "j", "झ": "jh", "ञ": "n", "ट": "t", "ठ": "th",
           "ड": "d", "ढ": "dh", "ण": "n", "त": "t", "थ": "th", "द": "d", "ध": "dh", "न": "n", "प": "p", "फ": "ph", "ब": "b", "भ": "bh",
           "म": "m", "य": "y", "र": "r", "ल": "l", "ळ": "l", "व": "v", "श": "sh", "ष": "sh", "स": "s", "ह": "h"}
_D_INDEP = {"अ": "a", "आ": "a", "इ": "i", "ई": "i", "उ": "u", "ऊ": "u", "ऋ": "ri", "ए": "e", "ऐ": "ai", "ओ": "o", "औ": "au", "ऑ": "o", "ऍ": "e"}
_D_MATRA = {"ा": "a", "ि": "i", "ी": "i", "ु": "u", "ू": "u", "ृ": "ri", "े": "e", "ै": "ai", "ो": "o", "ौ": "au", "ॉ": "o", "ॅ": "e"}
_D_LABIAL = set("पफबभम")
# the words that name a kind of place keep one fixed English spelling
_DEV_PLACE_WORD_LATIN = {"नगर": "Nagar", "कॉलनी": "Colony", "कालनी": "Colony", "कॉलोनी": "Colony", "रोड": "Road", "चौक": "Chowk", "गल्ली": "Galli",
                         "वाडी": "Wadi", "नाका": "Naka", "पेठ": "Peth", "सोसायटी": "Society", "सोसाइटी": "Society", "वार्ड": "Ward",
                         "मार्केट": "Market", "बाजार": "Bazar", "वसाहत": "Vasahat", "बस्ती": "Basti", "मोहल्ला": "Mohalla"}


def _dev_word_to_latin(word: str) -> str:
    """Devanagari word -> Latin letters (schwa dropped at the end of a word, anusvara -> m before p/ph/b/bh/m else n)."""
    w = word.replace("\u093c", "").replace("\u200d", "").replace("\u200c", "").replace("ज्ञ", "\0")
    out: List[str] = []
    i, n = 0, len(w)
    while i < n:
        c = w[i]
        if c == "\0":
            out.append("dny")
            nxt = w[i + 1] if i + 1 < n else ""
            if nxt in _D_MATRA:
                out.append(_D_MATRA[nxt]); i += 1
            elif nxt != "\u094d" and i + 1 < n:
                out.append("a")
            i += 1
        elif c in _D_CONS:
            out.append(_D_CONS[c])
            nxt = w[i + 1] if i + 1 < n else ""
            if nxt == "\u094d":                      # halant: no vowel
                i += 1
            elif nxt in _D_MATRA:
                out.append(_D_MATRA[nxt]); i += 1
            elif i + 1 < n:                           # inherent "a", but not at the end of the word
                out.append("a")
            i += 1
        elif c in _D_INDEP:
            out.append(_D_INDEP[c]); i += 1
        elif c in "ंँ":
            nxt = w[i + 1] if i + 1 < n else ""
            out.append("m" if nxt in _D_LABIAL else "n"); i += 1
        elif c == "ः":
            out.append("h"); i += 1
        elif "\u0966" <= c <= "\u096f":
            out.append(str(ord(c) - 0x0966)); i += 1
        elif c in _D_MATRA or c == "\u094d":
            i += 1
        else:
            out.append(c); i += 1
    return "".join(out)


def _canonical_word(w: str, is_last: bool) -> str:
    if not w:
        return w
    if _is_dev(w):
        if w in _DEV_PLACE_WORD_LATIN:
            return _DEV_PLACE_WORD_LATIN[w]
        return _dev_word_to_latin(w).capitalize()
    lw = w.lower()
    if lw in _PLACE_WORDS_LATIN:
        return {"gully": "Galli"}.get(lw, lw.capitalize())
    if w.isupper() and len(w) <= 4:                    # MIDC, HDFC: leave acronyms alone
        return w
    return w.capitalize()


def _clean_name(raw: str) -> str:
    """One canonical spelling: Latin letters, Title Case, a space before the place word (\"गणेशनगर\" is split by the callers)."""
    raw = re.sub(r"\s+", " ", raw).strip(" -_/\\'")
    words = raw.split()
    if len(words) > 1 and all(w.isupper() for w in words):      # "RAM NAGAR" is shouting, not an acronym
        words = [w.capitalize() for w in words]
    return " ".join(_canonical_word(w, i == len(words) - 1) for i, w in enumerate(words))[:60]


def _find_taluka(text: str) -> Tuple[Optional[str], List[str]]:
    """First taluka named in the text. If several are named ("from Nanded to Mudkhed") the one that appears first wins,
    and every hit is reported in matches so a caller can ask the citizen."""
    hits: List[Tuple[int, str, str]] = []
    for canon, rx in _TALUKA_RES:
        m = rx.search(text)
        if m:
            hits.append((m.start(), canon, m.group(0)))
    if not hits:
        return None, []
    hits.sort()
    seen, order = set(), []
    for _, canon, _ in hits:
        if canon not in seen:
            seen.add(canon)
            order.append(canon)
    return order[0], order


def _find_gazetteer(text: str) -> Optional[Tuple[str, Optional[str], str]]:
    best: Optional[Tuple[int, str, Optional[str], str]] = None
    for canon, tk, rx in _LOCALITY_RES:
        m = rx.search(text)
        if m and (best is None or m.start() < best[0] or (m.start() == best[0] and len(m.group(0)) > len(best[3]))):
            best = (m.start(), canon, tk, m.group(0))
    return (best[1], best[2], best[3]) if best else None


def _bad_name(words: List[str], taluka_aliases: set) -> bool:
    if not words:
        return True
    low = [w.lower() for w in words]
    if all(_is_stop(w) for w in words):
        return True
    if len(low) == 1 and (low[0] in taluka_aliases or len(low[0]) < 3):
        return True
    return False


def _taluka_alias_set() -> set:
    s = set()
    for lat, dev in _TALUKAS.values():
        s.update(a.lower() for a in lat)
        s.update(dev)
    return s


_TAL_ALIASES = _taluka_alias_set()
_NAME_WORD_LAT = rf"[{_LAT}][{_LAT}0-9'\-]*"

# "<Name> <place word>", e.g. "Ganesh Nagar", "Saraswati colony", "Hingoli Gate"
_PLACE_WORD_LAT_RE = re.compile(
    rf"(?<![{_WORDCH}])((?:{_NAME_WORD_LAT}\s+){{0,2}}{_NAME_WORD_LAT}?)\s*({'|'.join(_PLACE_WORDS_LATIN)})(?![{_LAT}0-9])",
    re.IGNORECASE)
# "near <Name>", "in <Name>" etc.; Name = 1-3 words, stops at a stop word or punctuation
_PREP_LAT_RE = re.compile(
    rf"(?<![{_WORDCH}])(?:{'|'.join(re.escape(p) for p in _PREP_LATIN)})\s+(?:the\s+)?({_NAME_WORD_LAT}(?:\s+{_NAME_WORD_LAT}){{0,2}})",
    re.IGNORECASE)
_PLACE_WORD_DEV_RE = re.compile(
    rf"((?:[{_DEV}]+\s+){{0,2}}[{_DEV}]*?)\s*({'|'.join(_PLACE_WORDS_DEV)}){_DEV_SUFFIX}(?![{_DEV}])")
_PREP_DEV_RE = re.compile(
    rf"((?:[{_DEV}]+\s+){{0,2}}[{_DEV}]+)\s+(?:{'|'.join(sorted(_PREP_DEV_AFTER, key=len, reverse=True))})(?![{_DEV}])")
_PREP_DEV_GLUED_RE = re.compile(
    rf"(?<![{_DEV}])([{_DEV}]{{3,}}?)(?:च्या\s+जवळ|जवळ|समोर|शेजारी|परिसरात|भागात)(?![{_DEV}])")


def _trim_at_stop(words: List[str]) -> List[str]:
    out: List[str] = []
    for w in words:
        if _is_stop(w):
            break
        out.append(w)
    return out


def _scan(rx: "re.Pattern[str]", seg: str):
    """Like rx.finditer but matches may overlap: \"at the office in Narsi\" yields \"at ...\" and then \"in Narsi\"."""
    pos = 0
    while True:
        m = rx.search(seg, pos)
        if not m:
            return
        yield m
        pos = m.start() + 1


def _from_patterns(text: str) -> Optional[Tuple[str, str, float, str]]:
    """Return (label, source, confidence, matched_text) for an unknown place, or None."""
    segments = [s for s in _PLACE_STOP_RE.split(text) if s.strip()]
    best: Optional[Tuple[str, str, float, str]] = None

    def consider(label: str, source: str, conf: float, raw: str) -> None:
        nonlocal best
        if best is None or conf > best[2]:
            best = (label, source, conf, raw)

    for seg in segments:
        # 1) "<Name> nagar/road/chowk..." (Latin)
        for m in _PLACE_WORD_LAT_RE.finditer(seg):
            name_words = m.group(1).split()
            word = m.group(2)
            if name_words and name_words[-1].lower() in _PLACE_WORDS_LATIN:      # "Ganesh Nagar road": the real place word is Nagar
                word, name_words = name_words[-1], name_words[:-1]
            name_words = _trim_at_stop_right(name_words)
            if not name_words:
                continue
            if _bad_name(name_words, _TAL_ALIASES):
                continue
            consider(_clean_name(" ".join(name_words + [word])), "place_word", 0.8, m.group(0).strip())
        # 2) "<Name> नगर/रोड/चौक..." (Devanagari)
        for m in _PLACE_WORD_DEV_RE.finditer(seg):
            name_words, word = m.group(1).split(), m.group(2)
            if name_words and name_words[-1] in _PLACE_WORDS_DEV:                # "गणेश नगर रोड"
                word, name_words = name_words[-1], name_words[:-1]
            name_words = _trim_at_stop_right(name_words)
            if not name_words or _bad_name(name_words, _TAL_ALIASES):
                continue
            consider(_clean_name(" ".join(name_words + [word])), "place_word", 0.8, m.group(0).strip())
        # 3) "near <Name>" (Latin)
        for m in _scan(_PREP_LAT_RE, seg):
            words = _trim_at_stop(m.group(1).split())
            if words and words[0][0].isupper():          # "at Sindhi need inspection" -> "Sindhi": keep the capitalised run only
                run = []
                for w in words:
                    if not w[0].isupper():
                        break
                    run.append(w)
                words = run
            if _bad_name(words, _TAL_ALIASES):
                continue
            # a bare lowercase single word after "in/at" is usually not a name ("in school"): want a Capitalised word
            if not any(w[0].isupper() for w in words):
                continue
            consider(_clean_name(" ".join(words)), "preposition", 0.6, m.group(0).strip())
        # 4) "<Name> जवळ / मध्ये / के पास" (Devanagari)
        for rx in (_PREP_DEV_RE, _PREP_DEV_GLUED_RE):
            for m in rx.finditer(seg):
                words = m.group(1).split()
                words = _trim_at_stop_left(words)
                if not words or _bad_name(words, _TAL_ALIASES):
                    continue
                consider(_clean_name(" ".join(words[-2:])), "preposition", 0.6, m.group(0).strip())
    return best


def _trim_at_stop_right(words: List[str]) -> List[str]:
    """Keep the trailing run of non-stop words ("big pothole near Ganesh" -> ["Ganesh"])."""
    out: List[str] = []
    for w in reversed(words):
        if _is_stop(w):
            break
        out.append(w)
    return list(reversed(out))


_trim_at_stop_left = _trim_at_stop_right


_GENERIC_LANDMARKS = {"Bus Stand Area", "Railway Station Area", "Bazar Chowk", "Station Road"}
_GENERIC_LABELS = {"Bus Stand", "Bus Stop", "Railway Station", "Bazar", "Bazaar", "Station Road", "Bazar Chowk", "Market"}


def extract_place(text: Optional[str]) -> PlaceResult:
    """Best-effort taluka + locality from one complaint message (or several joined by a space). Never raises."""
    try:
        if not text or not str(text).strip():
            return PlaceResult()
        t = str(text)
        taluka, tal_hits = _find_taluka(t)
        res = PlaceResult(taluka=taluka, matches=[f"taluka:{x}" for x in tal_hits],
                          taluka_alternatives=[x for x in tal_hits if x != taluka])

        g = _find_gazetteer(t)
        if g and g[0] in _GENERIC_LANDMARKS:
            # "near Ganesh Nagar bus stop": a named place beats a generic landmark such as "Bus Stand Area"
            named = _from_patterns(t)
            if named and named[1] == "place_word" and named[0] not in _GENERIC_LANDMARKS | _GENERIC_LABELS and named[0].lower() not in _TAL_ALIASES:
                g = None
        if g:
            canon, g_taluka, raw = g
            res.locality, res.confidence, res.source = canon, 0.95, "gazetteer"
            res.matches = (res.matches or []) + [f"locality:{raw}"]
            if not res.taluka and g_taluka:
                res.taluka, res.taluka_inferred = g_taluka, True
            return res

        p = _from_patterns(t)
        if p:
            label, source, conf, raw = p
            # do not let a taluka name become the "locality"
            if label.lower() not in _TAL_ALIASES and label not in _TAL_ALIASES:
                res.locality, res.confidence, res.source = label, conf, source
                res.matches = (res.matches or []) + [f"locality:{raw}"]
        if not res.locality and res.taluka:
            res.confidence, res.source = 0.5, "taluka_only"
        return res
    except Exception:  # an extractor must never break intake
        return PlaceResult()


__all__ = ["PlaceResult", "extract_place"]
