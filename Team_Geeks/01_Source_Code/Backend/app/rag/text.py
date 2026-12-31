"""Turning messy complaint text into something searchable: typos, mixed scripts, Hinglish, several problems at once."""
from __future__ import annotations

import re
import unicodedata

from app.services.normalizer import normalize_to_english

# Everyday civic words in Hindi, Marathi and romanised forms. Keys match as word prefixes, so case endings still hit.
GLOSSARY = {
    "water supply": "पानी पाणी पाण्या नळ paani pani nal",
    "drain sewage gutter blocked": "नाली नाला गटार सीवर naali nali gatar gutter",
    "garbage waste": "कचरा कूड़ा कचऱ्या kachra kachara",
    "road pothole": "सड़क रस्ता रस्त्या गड्ढ खड्ड sadak rasta khadda gaddha",
    "streetlight lamp dark": "बत्ती दिवा दिवे अंधेरा अंधार batti andhera",
    "electric wire": "तार बिजली वीज विजे bijli",
    "school classroom": "स्कूल विद्यालय शाळा शाळे shala",
    "ration shop": "राशन रेशन",
    "pension scheme application": "पेंशन पेन्शन योजना yojana",
    "certificate record": "प्रमाणपत्र दाखला dakhla",
    "land record": "जमीन सातबारा satbara",
    "toilet sanitation": "शौचालय स्वच्छतागृह sauchalay",
    "bus stop transport": "बस एसटी",
    "canal irrigation": "नहर कालवा कालव्या सिंचाई सिंचन",
    "health centre doctor medicine": "अस्पताल दवाखाना रुग्णालय डॉक्टर aspatal dawakhana",
    "veterinary animal": "पशु जनावर मवेशी",
    "park garden": "पार्क उद्यान बगीचा बाग",
}
_PREFIXES = [(unicodedata.normalize("NFC", w), concept) for concept, words in GLOSSARY.items() for w in words.split()]
STOP = set("the a an is are was were be been has have had of in on at to for from with and or our my we i it this that "
           "not no near very since there their them please sir madam help me you your can".split())
_SPLIT = re.compile(r"(?:[.!?।;\n]+|\b(?:and also|also|plus)\b|\bआणि\b|\bऔर\b)", re.IGNORECASE)


def clean(text: str) -> str:
    text = unicodedata.normalize("NFC", str(text or ""))
    text = re.sub(r"[\u200b-\u200f\u2060\ufeff]", "", text)
    text = re.sub(r"(.)\1{3,}", r"\1\1", text)               # "waterrrrr" -> "waterr"
    return " ".join(text.split())[:2000]


def words(text: str) -> list:
    """Whole words in any script (a regex word class would split Devanagari at vowel signs)."""
    out, cur = [], []
    for ch in unicodedata.normalize("NFC", str(text or "").lower()):
        if unicodedata.category(ch)[0] in "LMN":
            cur.append(ch)
        elif cur:
            out.append("".join(cur))
            cur = []
    if cur:
        out.append("".join(cur))
    return out


def content_words(text: str) -> list:
    out = []
    for w in words(text):
        if len(w) > 1 and w not in STOP:
            out.append(w[:-1] if len(w) > 3 and w.endswith("s") and not w.endswith("ss") else w)
    return out


def expand(text: str) -> str:
    """The text plus English concepts for any known Hindi, Marathi or romanised word in it."""
    found = []
    for w in words(text):
        for prefix, concept in _PREFIXES:
            short_latin = prefix.isascii() and len(prefix) < 5
            if (w == prefix if short_latin or len(prefix) < 3 else w.startswith(prefix)) and concept not in found:
                found.append(concept)
    return " ".join([normalize_to_english(text), *found]).strip()


def parts(text: str, limit: int = 3) -> list:
    """The whole complaint, then each separate problem in it, so the second one is not drowned out."""
    pieces = [p.strip(" ,") for p in _SPLIT.split(text) if p and len(words(p)) >= 3]
    return [text] + (pieces[:limit] if len(pieces) > 1 else [])
