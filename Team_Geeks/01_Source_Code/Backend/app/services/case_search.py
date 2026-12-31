"""Officer case search. No AI service, no index, no stored search text.

The caller passes a Grievance query (joined to Category) that ALREADY carries the permissions, filters and order.
Complaint text is decrypted in memory, one batch at a time, and every case in that query is looked at.

Confidential cases are read by none of this: their text is never selected. One is returned only when the query
is exactly its reference number or token.
"""
from __future__ import annotations

import re
import unicodedata
from dataclasses import dataclass
from functools import lru_cache

from sqlalchemy import func, or_

from app.core.crypto import UNREADABLE
from app.db.models import Category, Grievance, GrievanceTask
from app.services import tasks as task_service
from app.services.place_extractor import _LOCALITIES, _TALUKAS
from app.services.normalizer import DEV_CASE_ENDINGS, _DEV_DIGIT_TO_ASCII, fold_devanagari

WINDOW = 10          # words of one meaning must be this close together in a complaint
BATCH = 500

# concept -> (Latin words: English and romanised Hindi/Marathi, Devanagari stems)
CONCEPTS = {
    "water": ("water pani paani", "पाणी पाण्य पानी जल"),
    "tap": ("tap nal nall", "नळ नल"),
    "pipe": ("pipe pipeline paip", "पाईप पाइप पाईपलाईन पाइपलाइन"),
    "leak": ("leak leaking leakage leaked lekej leakej burst risav galti galati",
             "गळत रिसाव लीक लिक लीकेज लिकेज फुटल फुटली फट"),
    "stopped": ("no not dry nahi nahin nhi nahit band bandh shortage fused",
                "नाही नाहीत नहीं नही बंद कोरडे सूखे सूखा टंचाई किल्लत"),
    "dirty": ("dirty filthy muddy yellow contaminated ganda gande gandi gadul gadhul",
              "गढूळ गंदा गंदे घाण दूषित पिवळ मटमैल"),
    "broken": ("broken damaged damage kharab kharaab tuta tuti", "खराब तुटल टूट"),
    "road": ("road sadak rasta raste", "रस्ता रस्त रस्त्य सडक रोड"),
    "pothole": ("pothole crater khadda khadde gadda gadde gaddha gaddhe", "खड्ड गड्ढ गढ्ढ"),
    "garbage": ("garbage trash waste rubbish litter kachra kachara kooda kuda", "कचरा कचर कचऱ्य कूडा कूडे"),
    "heap": ("heap dump dumped dumping dher dhig", "ढीग ढेर"),
    "vehicle": ("truck van vehicle gadi gaadi", "गाडी घंटागाडी"),
    "drain": ("drain drainage gutter sewer nali naali gatar", "गटार गटर नाली नाल्य ड्रेनेज"),
    "sewage": ("sewage sewerage", "सांडपाणी सीवेज सीवर गंदगी"),
    "blocked": ("blocked block choked clogged overflow overflowing jam tumbla", "तुंब जाम चोक ओव्हरफ्लो"),
    "light": ("light streetlight batti lait", "लाइट लाईट पथदिव पथदीप स्ट्रीटलाइट स्ट्रीटलाईट बत्ती"),
    "dark": ("dark darkness andhera andhar", "अंधार अंधेरा"),
    "toilet": ("toilet latrine sandas shauchalay mutari", "शौचालय संडास मुतारी टॉयलेट स्वच्छतागृह"),
    "dog": ("dog kutta kutte kutra kutre", "कुत्र कुत्त"),
    "ration": ("ration rashan reshan", "रेशन राशन"),
    "certificate": ("certificate dakhla dakhale", "दाखल प्रमाणपत्र सर्टिफिकेट"),
    "delay": ("delay delayed late pending", "विलंब देरी उशीर अजून"),
}
# A case that has the left side also has the right side ("pothole" is a damaged road).
IMPLIES = [({"tap"}, {"water"}), ({"pipe"}, {"water"}), ({"pothole"}, {"road", "broken"}),
           ({"sewage"}, {"drain"}), ({"light", "broken"}, {"stopped"}), ({"light", "dark"}, {"stopped"}),
           ({"light", "stopped"}, {"dark"})]
# If the query means this, cases filed under the category are "possibly related" whatever their words.
CATEGORY_OF = [({"pothole"}, "C001"), ({"road", "broken"}, "C001"), ({"water", "leak"}, "C003"),
               ({"water", "stopped"}, "C004"), ({"water", "dirty"}, "C005"), ({"garbage", "vehicle"}, "C006"),
               ({"garbage", "heap"}, "C007"), ({"drain"}, "C008"), ({"light"}, "C009"), ({"toilet"}, "C012"),
               ({"certificate"}, "C013"), ({"dog"}, "C024"), ({"ration"}, "C025")]

STOP = frozenset(("a an the is are of in on at to and or for with from there has have been be since my our "
                  "street stray working work coming come supply problem complaint "
                  "ka ki ke ko se me mein pe par hai hain ho raha rahi rahe gaya gayi aa aaya aayi cha chi che la "
                  "aahe ahe hot yet yete "
                  "का की के को से में पर है हैं हो रहा रही रहे गया गई आ चा ची चे च्या ला आहे आहेत होत येत आली आला").split())
# Real words one letter away from a search word: never "corrected".
NOT_TYPOS = frozenset("night right lead load lane late later week weak gali date gate dark dirt bank back door".split())

_WORD = re.compile(r"[a-z0-9]+|[\u0900-\u0963\u0971-\u097F]+")


def normalise(text: str) -> str:
    t = unicodedata.normalize("NFC", text or "").replace("\u200c", "").replace("\u200d", "")
    return fold_devanagari(unicodedata.normalize("NFD", t)).translate(_DEV_DIGIT_TO_ASCII).lower()


def words(text: str) -> list:
    return _WORD.findall(normalise(text))


def _squash(w: str) -> str:
    return re.sub(r"([a-z])\1+", r"\1", w)          # paaani -> pani, khadda -> khada


_LATIN, _DEV = {}, []
for _c, (_lat, _dev) in CONCEPTS.items():
    for _w in _lat.split():
        _LATIN[_w] = _c
    _DEV += [(normalise(s), _c) for s in _dev.split()]
_DEV.sort(key=lambda x: -len(x[0]))                  # longest stem wins (सांडपाणी before shorter ones)
_SQUASHED = {_squash(w): c for w, c in _LATIN.items()}
_ENDINGS = {normalise(e) for e in DEV_CASE_ENDINGS} | {"ा", "े", "ी", "ो", "ें", "ों", "ां"}
_STOP = frozenset(normalise(w) for w in STOP)


def _is_latin(w: str) -> bool:
    return w.isascii()


# Every one-word spelling of a known place, in any script -> "@Name". Two-word names are not covered.
_PLACES = {normalise(a): "@" + name
           for name, spellings in ([(n, lat + dev) for n, (lat, dev) in _TALUKAS.items()]
                                   + [(n, aliases) for n, (_, aliases) in _LOCALITIES.items()])
           for a in spellings if " " not in a}


def _is_place(concept) -> bool:
    return bool(concept) and concept.startswith("@")


def _starts(word: str, stem: str) -> bool:
    """word is `stem`, or `stem` plus an ending."""
    if word == stem:
        return True
    if not word.startswith(stem):
        return False
    if _is_latin(stem):
        return word[len(stem):] in ("s", "es", "ed", "ing", "age")
    return len(stem) >= 4 or word[len(stem):] in _ENDINGS


def one_edit(a: str, b: str) -> bool:
    """One letter added, dropped, changed or two neighbours swapped."""
    if a == b or abs(len(a) - len(b)) > 1:
        return a == b
    i = 0
    while i < min(len(a), len(b)) and a[i] == b[i]:
        i += 1
    if len(a) == len(b):
        return a[i + 1:] == b[i + 1:] or (a[i:i + 2] == b[i:i + 2][::-1] and a[i + 2:] == b[i + 2:])
    long, short = (a, b) if len(a) > len(b) else (b, a)
    return long[i + 1:] == short[i:]


def _typo_of(word: str, target: str) -> bool:
    return (len(word) >= 4 and len(target) >= 4 and word[0] == target[0] and word not in NOT_TYPOS
            and one_edit(word, target))


@lru_cache(maxsize=50_000)
def concept_of(word: str):
    """(concept or None, the list word it is a misspelling of or None)."""
    if word in _PLACES:
        return _PLACES[word], None
    if not _is_latin(word):
        for alias, place in _PLACES.items():
            if not _is_latin(alias) and _starts(word, alias):      # वजिराबादमध्ये
                return place, None
    if _is_latin(word):
        for w in (word, word[:-1] if word.endswith("s") else word):
            if w in _LATIN:
                return _LATIN[w], None
        if len(word) >= 4 and _squash(word) in _SQUASHED:
            return _SQUASHED[_squash(word)], None
        for target, c in _LATIN.items():
            if _typo_of(word, target):
                return c, target
    else:
        for stem, c in _DEV:
            if _starts(word, stem):
                return c, None
        for stem, c in _DEV:
            if _typo_of(word, stem):
                return c, stem
    return None, None


def _is_stop(word: str) -> bool:
    if word in _STOP:
        return True
    return concept_of(word)[0] is None and any(_typo_of(word, s) for s in ("street", "working", "coming"))


@dataclass(frozen=True)
class Term:
    word: str
    concept: str = None
    corrected: str = None


@dataclass(frozen=True)
class Query:
    raw: str
    terms: tuple
    phrase: str
    code: str          # reference / token form: letters and digits only, "" if the query has no digit

    @property
    def concepts(self) -> set:
        return {t.concept for t in self.terms if t.concept}


def parse(text: str) -> Query:
    all_words = words(text)
    kept = [w for w in all_words if not _is_stop(w)] or all_words
    code = "".join(c for c in normalise(text) if c.isascii() and c.isalnum())
    return Query(text.strip(), tuple(Term(w, *concept_of(w)) for w in dict.fromkeys(kept)), " ".join(all_words),
                 code.upper() if any(c.isdigit() for c in code) and len(code) >= 3 else "")


def _code(value) -> str:
    return "".join(c for c in (value or "").upper() if c.isalnum())


def _close_together(positions: list) -> bool:
    first, rest = positions[0], positions[1:]
    return any(all(any(abs(p - q) <= WINDOW for q in other) for other in rest) for p in first)


def _match(q: Query, serial: int, ref: str, token: str, text_words: list, category_id, category_name):
    """(rank, reason) or None. Ranks 0-2 are exact matches, 3-5 possibly related."""
    if q.code:
        if q.code == _code(ref):
            return 0, "Reference number"
        if token and q.code == _code(token):
            return 0, "Token"
        if q.code.isdigit() and int(q.code) == serial:
            return 0, "Serial number"
        if q.code in _code(ref):
            return 0, "Part of the reference number"
        if token and q.code in _code(token):
            return 0, "Part of the token"
    if not q.terms:
        return None
    if q.phrase and f" {q.phrase} " in f" {' '.join(text_words)} ":
        return 1, f"Contains “{q.raw}”"

    found = {}                                    # concept -> [(position, word in the case)]
    for i, w in enumerate(text_words):
        c = concept_of(w)[0]
        if c:
            found.setdefault(c, []).append((i, w))
    for have, gives in IMPLIES:
        if have <= found.keys():
            hits = [h for c in have for h in found[c]]
            for c in gives:
                found.setdefault(c, []).extend(hits)

    literal, meaning, spelled, missing = [], [], [], []
    for t in q.terms:
        if any(_starts(w, t.word) for w in text_words):
            literal.append(t)
        elif t.concept and t.concept in found:
            meaning.append(t)
        elif (not t.concept or _is_place(t.concept)) and any(_typo_of(t.word, w) for w in text_words):
            spelled.append((t.word, next(w for w in text_words if _typo_of(t.word, w))))
        else:
            missing.append(t)
    if not missing:
        if not meaning and not spelled:
            return 2, "Contains your words: " + ", ".join(t.word for t in literal)
        together = [[i for i, _ in found[c]] for c in q.concepts if c in found and not _is_place(c)]   # a place sits apart
        if len(together) < 2 or _close_together(together):
            typos = [(t.word, t.corrected) for t in q.terms if t.corrected] + spelled
            why = [f"{t.word} = {found[t.concept][0][1]}" for t in meaning]
            why += [f"{a} read as {b}" for a, b in typos]
            return (4 if typos else 3), ("Close spelling: " if typos else "Same meaning: ") + ", ".join(why)
    if all(t.concept and not _is_place(t.concept) for t in missing) and any(need <= q.concepts and category_id == cat for need, cat in CATEGORY_OF):
        return 5, f"Filed under “{category_name}”"
    return None


@dataclass(frozen=True)
class Hit:
    id: int
    rank: int
    reason: str
    level: int
    status: str
    department_id: str
    secondary_department_id: str
    due_date: object
    sensitive: bool

    @property
    def match(self) -> str:
        return "exact" if self.rank <= 2 else "related"


@dataclass
class Result:
    hits: list
    unreadable: int = 0       # cases whose text could not be decrypted, so only their number and place were searched


def run(db, base, text: str, sensitive, level, sensitive_allowed=None) -> Result:
    """`base`: Grievance query with Category joined, permissions, filters and order already applied.
    `sensitive`, `level`: SQL expressions for "is confidential" and the urgency rank.
    `sensitive_allowed`: extra limit on who may get a confidential case by its number."""
    q = parse(text)
    cols = (Grievance.id, Grievance.status, Grievance.department_id, Grievance.secondary_department_id,
            Grievance.due_date, level.label("lvl"))
    hits, unreadable = [], 0

    # 1. confidential: exact reference or token only, decided in SQL, text never selected
    typed = text.strip().translate(_DEV_DIGIT_TO_ASCII).upper()
    exact = base.filter(sensitive, or_(func.upper(Grievance.reference_no) == typed,
                                       func.upper(Grievance.incident_token) == typed))
    if sensitive_allowed is not None:
        exact = exact.filter(sensitive_allowed)
    position = {}
    for order, (i,) in enumerate(base.with_entities(Grievance.id)):
        position[i] = order
    for r in exact.with_entities(*cols):
        hits.append(Hit(r.id, 0, "Exact reference number or token", r.lvl, r.status, r.department_id,
                        r.secondary_department_id, r.due_date, True))

    # 2. everything else
    names = {c.category_id: c.subcategory for c in db.query(Category)}
    rows = base.filter(~sensitive).with_entities(
        *cols, Grievance.reference_no, Grievance.incident_token, Grievance.locality, Grievance.taluka,
        Grievance.category_id, Grievance.raw_text).yield_per(BATCH)
    for r in rows:
        body = r.raw_text or ""
        if body == UNREADABLE:
            unreadable, body = unreadable + 1, ""
        # the gap keeps a phrase or a pair of meanings from joining the complaint to its place name
        searchable = words(body) + ["|"] * (WINDOW + 1) + words(f"{r.locality or ''} {r.taluka or ''}")
        found = _match(q, r.id, r.reference_no, r.incident_token, searchable, r.category_id, names.get(r.category_id))
        if found:
            hits.append(Hit(r.id, found[0], found[1], r.lvl, r.status, r.department_id,
                            r.secondary_department_id, r.due_date, False))
    hits.sort(key=lambda h: (h.rank, position.get(h.id, len(position))))
    if task_service.enabled() and hits:
        ids = [h.id for h in hits]
        ref_by_id = dict(db.query(Grievance.id, Grievance.reference_no).filter(Grievance.id.in_(ids)).all())
        refs = list(ref_by_id.values())
        tasks_by_ref = {}
        for t in db.query(GrievanceTask).filter(GrievanceTask.reference_no.in_(refs)).order_by(GrievanceTask.id):
            tasks_by_ref.setdefault(t.reference_no, []).append(t)
        enriched = []
        for h in hits:
            tlist = tasks_by_ref.get(ref_by_id.get(h.id, ""), [])
            if tlist:
                dept = tlist[0].department_id or h.department_id
                due = task_service.effective_due_date(tlist, h.due_date)
                enriched.append(Hit(h.id, h.rank, h.reason, h.level, h.status, dept,
                                    h.secondary_department_id, due, h.sensitive))
            else:
                enriched.append(h)
        hits = enriched
    return Result(hits, unreadable)
