"""
Full 30-Category Master Classifier (C001-C030 -> D001-D020).
Eliminates the blind C001 (PWD) fallback by combining:
  1. Independent Safety Guard (hard override for C010, C017, C018, C026, C030)
  2. Multilingual keyword/stem rules across all 30 official categories (EN/HI/MR/Hinglish)
  3. TF-IDF cosine similarity against the official Category Master (category + subcategory + policy_note)
  4. Hybrid Case Memory RAG consensus
If no strong signal is found (confidence < 0.45), routes safely to C028 (D020 District Grievance Coordination Cell)
for HUMAN_REVIEW rather than dumping into D001 (Public Works).
"""
import re
from functools import lru_cache
from typing import Dict, Any, List, Optional, Tuple
from sqlalchemy.orm import Session
from sklearn.feature_extraction.text import TfidfVectorizer
from sklearn.preprocessing import normalize

from app.core.config import settings
from app.db.models import Category
from app.services.safety_guard import safety_guard
from app.services.normalizer import normalize_to_english, fold_devanagari, without_landmarks

# Comprehensive multilingual/transliterated stems for all 30 categories
CATEGORY_KEYWORDS: Dict[str, Tuple[str, ...]] = {
    "C001": ("road surface", "damaged road", "road damaged", "pothole", "damaged road", "broken road", "asphalt", "crater", "खड्डे", "गड्ढा", "रस्ता खराब", "सड़क खराब", "khadde", "gaddha", "rasta"),
    "C002": ("footpath", "sidewalk", "pedestrian", "paving slab", "फूटपाथ", "फुटपाथ", "पादचारी"),
    "C003": ("water pipe", "pipe damaged", "pipes burst", "pipeline", "pipe leak", "pipe burst", "water leak", "पाईप", "पाइप", "गळती", "फुटली", "फट गई", "futli", "galti"),
    "C004": ("water supply", "no water", "irregular water", "tap dry", "drinking water", "पाणी", "पानी", "नळ", "नल", "paani", "pani"),
    "C005": ("unusual smell", "smell in the water", "contaminated", "dirty water", "muddy water", "yellowish", "foul smell", "दूषित", "गंदा पानी", "दुर्गंधी", "बदबू"),
    "C006": ("household waste", "waste has not been collected", "waste collection", "garbage truck", "garbage van", "trash pickup", "door to door", "कचरा गाडी", "कचरा संकलन", "कूड़ा गाड़ी", "kachra gadi"),
    "C007": ("open dumping", "garbage heap", "garbage pile", "litter", "garbage", "trash", "कचरा", "कूड़ा", "कचऱ्याचे", "kachra", "kooda"),
    "C008": ("blocked drainage", "drain", "gutter", "sewage", "choked", "ड्रेनेज", "गटार", "नाली", "सांडपाणी", "सीवर", "तुंबले", "naali", "gatar"),
    "C009": ("streetlight", "street light", "street lamp", "lamp", "bulb fused", "dark road", "पथदिवे", "स्ट्रीट लाइट", "दिवाबत्ती", "बत्ती बंद", "अंधार", "अंधेरा", "diva", "batti"),
    "C010": ("exposed wire", "live wire", "electric shock", "sparking", "current", "उघडी तार", "विजेची तार", "नंगा तार", "करंट", "शॉक", "vijechi tar"),
    "C011": ("health centre", "phc", "hospital", "clinic", "dispensary", "doctor absent", "medicines", "आरोग्य केंद्र", "दवाखाना", "अस्पताल", "डॉक्टर"),
    "C012": ("unsafe public sanitation", "public toilet", "open defecation", "epidemic", "mosquito", "swachh", "सार्वजनिक शौचालय", "स्वच्छता", "डास", "मच्छर"),
    "C013": ("certificate", "caste certificate", "income certificate", "domicile", "record service", "प्रमाणपत्र", "दाखला", "तहसील", "tahsil"),
    "C014": ("land record", "7/12", "satbara", "mutation", "ferfar", "survey", "जमीन", "सातबारा", "फेरफार", "भूमि", "खसरा"),
    "C015": ("gram panchayat", "sarpanch", "gramsevak", "village", "ग्रामपंचायत", "ग्राम पंचायत", "सरपंच", "गाव"),
    "C016": ("public park", "garden", "playground", "municipal", "stray", "उद्यान", "बगीचा", "महानगरपालिका", "नगरपालिका", "पार्क"),
    "C017": ("women safety complaint", "harassment", "eve teasing", "stalking", "women safety", "छेडछाड", "छेड़छाड़", "मुलींची छेड", "chedchad"),
    "C018": ("child protection", "child labour", "child labor", "minor working", "child abuse", "बालमजुरी", "बाल मजदूरी", "लहान मूल", "बच्चे"),
    "C019": ("social welfare", "welfare benefit", "welfare scheme", "pension", "scholarship", "disability", "widow", "योजना", "पेन्शन", "पेंशन", "शिष्यवृत्ती", "छात्रवृत्ति"),
    "C020": ("school", "classroom", "teacher", "midday meal", "college", "शाळा", "स्कूल", "शिक्षक", "विद्यालय"),
    "C021": ("bus stop", "bus stand", "bus shelter", "public transport", "msrtc", "बस थांबा", "बस स्टैंड", "एसटी", "thamba"),
    "C022": ("agriculture", "farmer", "crop", "fertilizer", "seed", "krishi", "शेतकरी", "शेती", "किसान", "कृषि", "पीक", "बियाणे"),
    "C023": ("irrigation", "canal", "dam", "water release", "सिंचन", "कालवा", "नहर", "सिंचाई"),
    "C024": ("veterinary", "livestock", "cattle", "cow", "animal", "पशुवैद्यकीय", "पशु", "जनावर", "मवेशी"),
    "C025": ("ration", "pds", "fair price shop", "wheat", "rice", "kerosene", "रेशन", "राशन", "धान्य", "अनाज"),
    "C026": ("safety concern", "confidential human assessment", "threat", "weapon", "knife", "gun", "extortion", "goon", "धमकी", "चाकू", "गुंडे", "खंडणी"),
    "C027": ("flood", "flooding", "storm", "cyclone", "landslide", "heavy rain", "पूर", "बाढ़", "वादळ", "आंधी", "अतिवृष्टी"),
    "C028": ("wrong department", "misrouted", "transfer complaint", "चुकीचा विभाग", "गलत विभाग"),
    "C029": ("reported repeatedly", "same civic issue", "without a lasting fix", "repeated", "unresolved", "escalation", "no action", "पुन्हा पुन्हा", "बार-बार", "कारवाई नाही"),
    "C030": ("medical-service access", "medical service access", "hiv", "confidential medical", "medical privacy", "pregnancy", "गोपनीय वैद्यकीय"),
}

# Everyday civic vocabulary the first keyword lists missed (EN / HI / MR / Latin-script). Added from general knowledge of
# how people name these problems. Generic words that also occur elsewhere ("park" in "parking", "light", "pump") are
# left out on purpose; phrases are used where a single word would be ambiguous (Marathi "tar" also means "then").
_EXTRA_KEYWORDS: Dict[str, Tuple[str, ...]] = {
    "C001": ("pot hole", "road is damaged", "road is badly damaged", "speed breaker", "road repair", "uneven road", "road is broken", "गड्ढे", "गड्ढों", "खड्डा", "सड़क टूट", "रस्ता तुटला", "रस्त्याची दुरवस्था", "gaddhe", "khadda", "sadak kharab", "road kharab", "rasta kharab"),
    "C002": ("pavement", "paver block", "footway", "पदपथ", "पेवर ब्लॉक"),
    "C003": ("supply line", "main line", "water line", "waterline", "water main", "pipe phat", "pipeline phat", "pipe futli", "पाइपलाइन", "पाईपलाईन", "पाइप फट", "नळ फुटला", "पानी बह", "पानी बर्बाद", "पाणी वाया", "pani waya"),
    "C004": ("tanker", "borewell", "bore well", "hand pump", "handpump", "tubewell", "tube well", "water shortage", "water scarcity", "पाणी टंचाई", "पानी की किल्लत", "पानी नहीं आ", "पाणी येत नाही", "पाणी आले नाही", "पाणी आलेले नाही", "टँकर", "टैंकर", "बोअरवेल", "हातपंप", "हैंडपंप", "नलकूप", "nal ala nahi", "pani nahi", "pani nahin", "paani nahi", "pani yet nahi"),
    "C005": ("smelly water", "badbu", "badboo", "गढूळ", "पीला पानी", "पिवळे पाणी", "sewage smell", "smells of sewage"),
    "C006": ("garbage collection", "rubbish collection", "waste not collected", "not collected", "uncollected", "sweeper", "sweeping", "dustbin", "safai karmchari", "घंटागाडी", "घंटा गाडी", "कचरा उचल", "कचरा नेला", "कूड़ा उठ", "कचरा उठ", "कचरा कुंडी", "डस्टबिन", "सफाई कर्मचारी", "सफाई कामगार", "kachra uthane"),
    "C007": ("rubbish", "refuse", "dumped", "dumping", "garbage burning", "burning garbage", "burnt in the open", "burnt in open", "waste burning", "kachra padla", "kachra pada", "कचऱ्याचे ढीग", "कचरा जाळ"),
    "C008": ("clogged", "clog", "nala", "nullah", "nalla", "naala", "drainage", "overflowing", "manhole", "sewer", "sewerage", "ghan pani", "ghaan pani", "घाण पाणी", "गटारी", "मॅनहोल", "नाला", "नाले", "नालों", "सीवरेज", "नाली जाम", "नाली बंद", "नाली का", "gatar tumbale", "naali jam"),
    "C009": ("lamp post", "lamppost", "street lamps", "street lights", "lights are off", "lights off", "पथदिवा", "रस्त्यावरील दिवे", "दिवे बंद", "लाइट बंद", "लाईट बंद", "स्ट्रीट लाईट", "रोशनी", "light band", "batti band", "street light band",
             "रस्त्यावरील दिवा", "रस्त्यावरचे दिवे", "रस्त्यावरचा दिवा", "रस्त्यावरचे लाईट", "खांबावरचा दिवा", "खंभे की बत्ती", "सड़क की बत्ती", "सड़क की बत्ति", "सड़क की लाइट", "सड़क की लाईट"),
    "C010": ("transformer", "hanging wire", "low hanging", "bare wire", "electric pole", "power line", "sparks", "spark", "short circuit", "खांब वाकला", "विजेचा खांब", "बिजली का खंभा", "बिजली का तार", "तार लटक", "तार नीचे", "तारा लोंबकळ", "तार लोंबकळ", "चिंगारी", "ठिणग्या", "ट्रान्सफॉर्मर", "ट्रांसफार्मर", "खंभा झुक", "खंभा झुका", "vijechi tar", "bijli ka tar", "light ka tar", "tar latka", "tar niche latka", "tar lombkal", "khamba tirka", "khamba jhuk", "spark ho"),
    "C011": ("pharmacy", "ambulance", "oxygen", "health center", "sub centre", "no doctor", "doctors absent", "doctor not available", "आरोग्य", "स्वास्थ्य केंद्र", "रुग्णालय", "दवाई", "औषधे", "औषध", "डाक्टर", "रुग्णवाहिका", "एम्बुलेंस", "एम्बुलेंस", "dawakhana", "davakhana", "dawai", "aushadh", "doctor nahi"),
    "C012": ("toilet", "toilets", "latrine", "urinal", "unhygienic", "dengue", "malaria", "stagnant water", "शौचालय", "मुतारी", "मूत्रालय", "डेंग्यू", "मलेरिया", "साचलेले पाणी", "जमा पानी"),
    "C013": ("domicile", "birth certificate", "death certificate", "income certificate", "tahsildar", "patwari", "talathi", "dakhla", "dakhala", "जातीचा दाखला", "उत्पन्नाचा दाखला", "रहिवासी दाखला", "जन्म दाखला", "जन्म प्रमाणपत्र", "जात प्रमाणपत्र", "आय प्रमाणपत्र", "निवास प्रमाणपत्र", "तहसीलदार", "तलाठी", "पटवारी", "praman patra"),
    "C014": ("utara", "8a", "property card", "survey number", "gat number", "khatauni", "land survey", "land dispute", "boundary dispute", "खतौनी", "उतारा", "उताऱ्या", "मालमत्ता पत्रक", "जमिनीचा", "भूमि अभिलेख", "ferfar", "zamin", "jamin", "सर्वे नंबर", "गट नंबर"),
    "C015": ("gram sevak", "village panchayat", "panchayat", "gram sabha", "house tax", "tax receipt", "birth registration", "ग्रामसेवक", "ग्राम सेवक", "ग्रामसभा", "पंचायत", "घरपट्टी", "कर पावती", "gram panchayat"),
    "C016": ("swing", "swings", "municipal corporation", "नगर परिषद", "नगरपरिषद", "महापालिका", "बगिचा", "झूले", "झुले", "खेळाचे मैदान", "bagicha", "udyan"),
    "C019": ("old age pension", "pension not", "stipend", "grant", "निवृत्ती वेतन", "निवृत्तीवेतन", "निराधार", "विधवा", "दिव्यांग", "अपंग", "विकलांग", "ज्येष्ठ नागरिक", "संजय गांधी", "श्रावणबाल", "लाभार्थी", "अनुदान", "लाडकी बहीण", "छात्रवृत्ती", "vidhwa", "vidhva", "divyang", "handicap"),
    "C020": ("zp school", "zilla parishad school", "teachers", "students", "pupils", "school building", "शिक्षिका", "शाळेत", "शाळेच्या", "विद्यार्थी", "विद्यार्थ्यां", "वर्गखोली", "वर्गाची", "कक्षा", "shala", "shaala", "shikshak", "vidyarthi", "guruji"),
    "C021": ("bus", "buses", "st bus", "bus depot", "bus service", "bus shelter", "बस स्थानक", "बस अड्डा", "बस अड्डे", "बस बंद", "बस सेवा", "निवारा", "स्थानकावर", "bus thamba", "thamba", "bus nahi"),
    "C022": ("agri", "fertiliser", "seeds", "pesticide", "kharif", "rabi", "crop insurance", "urea", "cooperative society", "खरीफ", "रब्बी", "फसल", "खाद", "बीज", "पीक विमा", "यूरिया", "कीटकनाशक", "सहकारी", "pik", "khat", "fasal", "beej", "kisan", "shetkari", "sheti", "krishi kendra"),
    "C023": ("water release", "canal water", "सिंचाई", "कालव्याचे", "पाटबंधारे", "पाट", "नहर का पानी", "nahar", "kalva", "sinchan", "sichai", "canal ka pani"),
    "C024": ("vet", "animal doctor", "animal hospital", "buffalo", "buffaloes", "cows", "goat", "goats", "bull", "calf", "poultry", "foot and mouth", "lumpy", "animal dispensary", "गाय", "गाई", "गायी", "म्हैस", "म्हशी", "भैंस", "बैल", "बकरी", "शेळी", "पशुधन", "लम्पी", "पशु चिकित्सक", "पशुचिकित्सक", "पशुवैद्य", "पशु औषधालय", "जनावरे", "जानवर", "gai", "bhains", "janavar", "janwar", "pashu", "pashudhan"),
    "C025": ("ration card", "fair price", "grain", "anaj", "dhanya", "गेहूं", "गेहूँ", "चावल", "तांदूळ", "गहू", "राशन कार्ड", "रेशन कार्ड", "रेशन दुकान", "राशन दुकान", "gehun", "chawal", "tandul", "ration dukan"),
    "C027": ("flooded", "waterlogged", "waterlogging", "inundated", "rain water", "rainwater", "wall collapsed", "wall fell", "roof collapsed", "house collapsed", "lightning", "hailstorm", "पाऊस", "बारिश", "भारी बारिश", "तेज बारिश", "पानी भर", "पानी घुस", "जलभराव", "जलमय", "पाणी साचले", "पाणी शिरले", "पाणी शिरल", "घरात पाणी", "भिंत पडली", "दीवार गिर", "घर गिर", "घर कोसळ", "पुरात", "पुरामुळे", "पुराचे", "पूरग्रस्त", "pur aala", "pur aaya", "baadh", "pani bhar gaya", "pani shirla", "barish", "baarish", "paus", "bhint padli"),
}
for _cid, _kws in _EXTRA_KEYWORDS.items():
    CATEGORY_KEYWORDS[_cid] = tuple(dict.fromkeys(CATEGORY_KEYWORDS.get(_cid, ()) + _kws))


@lru_cache(maxsize=512)
def _kw_pattern(k: str) -> "re.Pattern":
    """Latin keywords match whole words (plus simple plural/verb endings), so "hiv" no longer fires inside
    "Shivaji", "dam" inside "damaged", "rice" inside "price" or "current" inside "currently". Devanagari keywords
    must start a word; long ones keep any ending because Marathi/Hindi attach case endings directly to the stem
    (कचऱ्याचे, पाण्याची), short ones only a case ending (so "पूर" flood no longer matches "पूरी" whole)."""
    k = k.lower()
    if re.search(r"[a-z]", k) and k.isascii():
        return re.compile(r"(?<![a-z0-9])" + re.escape(k) + r"(?:s|es|ed|ing|age)?(?![a-z0-9])")
    if re.search(r"[\u0900-\u0963\u0971-\u097F]", k):
        from app.services.normalizer import dev_stem_regex      # word-edge rules shared with the normalizer
        return re.compile(dev_stem_regex(k))
    return re.compile(re.escape(k))


def keyword_hits(cid: str, combined_lower: str) -> int:
    return sum(1 for k in CATEGORY_KEYWORDS.get(cid, ()) if _kw_pattern(k).search(combined_lower))


from app.services.normalizer import LOC_BEFORE as _LOC_BEFORE, LOC_AFTER as _LOC_AFTER   # shared place-mention patterns


def keyword_hits_ctx(cid: str, combined_lower: str) -> tuple:
    """(problem_hits, location_hits): the same keyword hits, split by whether each only names a place."""
    prob = loc = 0
    for k in CATEGORY_KEYWORDS.get(cid, ()):
        ms = list(_kw_pattern(k).finditer(combined_lower))
        if not ms:
            continue
        if all(_LOC_BEFORE.search(combined_lower[max(0, m.start() - 22):m.start()]) or _LOC_AFTER.search(combined_lower[m.end():m.end() + 14]) for m in ms):
            loc += 1
        else:
            prob += 1
    return prob, loc


_CAT_VEC: Optional[TfidfVectorizer] = None
_CAT_MAT = None
_CAT_IDS: List[str] = []


def _ensure_cat_index(db: Session) -> None:
    global _CAT_VEC, _CAT_MAT, _CAT_IDS
    cats = db.query(Category).order_by(Category.category_id).all()
    if not cats or (_CAT_MAT is not None and len(_CAT_IDS) == len(cats)):
        return
    docs = []
    ids = []
    for c in cats:
        kws = " ".join(CATEGORY_KEYWORDS.get(c.category_id, ()))
        docs.append(f"{c.category} {c.subcategory} {c.responsible_department or ''} {kws}")
        ids.append(c.category_id)
    vec = TfidfVectorizer(analyzer="char_wb", ngram_range=(3, 5), min_df=1, sublinear_tf=True)
    mat = normalize(vec.fit_transform(docs))
    # Publish only after fitting; the matrix goes last because readers check it
    _CAT_VEC, _CAT_IDS, _CAT_MAT = vec, ids, mat


# categories a landmark word can pull a complaint into (school, hospital, bus stop), and "no idea"
_LANDMARK_PULLED = ("C010", "C011", "C012", "C020", "C021", "C028")


def classify_category(
    text: str,
    db: Session,
    normalized_english: Optional[str] = None,
    retrieval_vote: Optional[str] = None,
    retrieval_sim: float = 0.0,
    use_model: bool = False,
    use_learning: bool = False,
) -> Dict[str, Any]:
    """Classify, then make sure a landmark ("near the bus stand") did not choose the category (PRD Track 4)."""
    result = _classify(text, db, normalized_english, retrieval_vote, retrieval_sim, use_model, use_learning)
    focus = without_landmarks(text)
    if focus == text or result.get("routed_by") != "keywords" or result["category_id"] not in _LANDMARK_PULLED:
        return result
    again = _classify(focus, db, None, None, 0.0, use_model, use_learning)
    return result if again["category_id"] == "C028" else again


def _classify(
    text: str,
    db: Session,
    normalized_english: Optional[str] = None,
    retrieval_vote: Optional[str] = None,
    retrieval_sim: float = 0.0,
    use_model: bool = False,
    use_learning: bool = False,
) -> Dict[str, Any]:
    """
    Classifies a complaint across all 30 official categories (C001-C030).
    Falls back to C028 (D020 District Grievance Coordination Cell) when uncertain.
    """
    guard = safety_guard.inspect(text)
    if guard.is_sensitive and guard.sensitive_category_id:
        cat = db.get(Category, guard.sensitive_category_id)
        return {
            "category_id": guard.sensitive_category_id,
            "department_id": cat.responsible_department_id if cat else "D016",
            "confidence": 0.96,
            "alternatives": [{"category_id": guard.sensitive_category_id, "score": 0.96}],
            "reason": f"Safety Guard override ({guard.detected_concept})",
            "routed_by": "safety_guard",
        }

    norm = normalized_english or normalize_to_english(text)
    combined = re.sub(r"(?<=[a-z])-(?=[a-z])", " ", f"{text} {norm}".lower())   # "women-safety" == "women safety"
    combined = fold_devanagari(combined)

    # Score keyword matches per category
    kw_scores: Dict[str, float] = {}
    ctx = {cid: keyword_hits_ctx(cid, combined) for cid in CATEGORY_KEYWORDS}
    any_problem_hit = any(p > 0 for p, _ in ctx.values())
    for cid, (prob, loc) in ctx.items():
        # Location-only mentions count in full when nothing else matched (a real "bus stand" complaint),
        # but only a quarter when another category has a keyword that names the problem itself.
        hits = prob + (0.25 * loc if any_problem_hit else loc)
        if hits > 0:
            kw_scores[cid] = min(0.55 + 0.15 * hits, 0.95)

    # Score TF-IDF against all 30 Category Master descriptions
    _ensure_cat_index(db)
    sem_scores: Dict[str, float] = {}
    if _CAT_VEC is not None and _CAT_MAT is not None:
        q_vec = normalize(_CAT_VEC.transform([combined]))
        sims = (_CAT_MAT @ q_vec.T).toarray().ravel()
        for idx, cid in enumerate(_CAT_IDS):
            sem_scores[cid] = float(sims[idx])

    # Combine keyword, semantic category match, and retrieval vote
    total_scores: Dict[str, float] = {}
    for cid in set(_CAT_IDS) | set(kw_scores.keys()):
        kw = kw_scores.get(cid, 0.0)
        sem = sem_scores.get(cid, 0.0)
        ret = (0.30 * retrieval_sim) if (retrieval_vote and cid == retrieval_vote and retrieval_sim >= 0.45) else 0.0
        total_scores[cid] = round(0.55 * kw + 0.30 * sem + ret, 4)

    ranked = sorted(total_scores.items(), key=lambda x: x[1], reverse=True)
    top_cid, top_score = ranked[0] if ranked else ("C028", 0.0)

    # If no meaningful signal, route safely to D020 (C028) for human triage instead of D001 (PWD)
    if top_score < 0.18 and not kw_scores:
        top_cid = "C028"
        conf = 0.35
        reason = "Low classification signal; routed to District Grievance Coordination Cell (D020) for triage."
    else:
        conf = round(min(max(0.45 + top_score * 0.55, 0.40), 0.95), 3)
        reason = f"Matched {top_cid} via multi-signal 30-category classifier (score={top_score:.2f})."

    routed_by = "keywords"
    proposed_cid = top_cid
    decision = None
    if use_learning:
        from app.services import learned_routes          # officers' earlier corrections for complaints like this one
        decision = learned_routes.apply(db, text, top_cid, conf, english=normalized_english)
        if decision.routed_by == "learned":
            top_cid, conf, routed_by = decision.category_id, decision.confidence, "learned"
            reason = f"Officers corrected similar complaints to {top_cid}; routed there. Officer review applies."
        elif decision.trial:
            conf = decision.confidence
            reason = "Known trouble spot: officers corrected similar complaints before; held for officer review."
    trouble = bool(decision and decision.trial)
    if use_model and routed_by == "keywords" and (conf < settings.ROUTE_MODEL_BELOW or trouble):
        from app.services import route_model            # imported here: the model step is optional
        hints = [decision.match.category_id] if trouble else None
        prop = route_model.propose(text, hints=hints)
        if prop and prop["category_id"] != "C028" and db.get(Category, prop["category_id"]):
            capped = round(min(prop["confidence"], settings.ROUTE_MODEL_MAX_CONFIDENCE), 3)
            if prop["category_id"] == top_cid:
                conf = max(conf, capped) if not trouble else conf
            elif capped > conf:
                top_cid, conf, routed_by = prop["category_id"], capped, "model"
                reason = f"Keywords had no strong signal; language model proposed {top_cid}. Officer review required."
    cat = db.get(Category, top_cid)
    matched = [k for k in CATEGORY_KEYWORDS.get(top_cid, ()) if _kw_pattern(k).search(combined)][:6]
    return {
        "category_id": top_cid,
        "department_id": cat.responsible_department_id if cat else "D020",
        "confidence": conf,
        "matched_terms": matched,
        "routed_by": routed_by,
        "proposed_category_id": proposed_cid,
        "learning": decision.info() if decision else None,
        "alternatives": [{"category_id": c, "score": round(s, 3)} for c, s in ranked[:3]],
        "reason": reason,
    }


def suggest_categories(
    raw_text: str,
    db: Session,
    *,
    normalized_english: Optional[str] = None,
    primary_category_id: Optional[str] = None,
    limit: int = 3,
) -> List[str]:
    """Rule-based multi-category suggestions for Track T3 (e5 may suggest, never assigns).
    Returns ordered distinct category IDs present in Category master, starting with primary_category_id if given.
    """
    text = raw_text or ""
    en = normalized_english or ""
    combined = fold_devanagari(without_landmarks(f"{text} {en}")).lower()

    found: List[Tuple[int, str]] = []
    for cid in CATEGORY_KEYWORDS:
        if cid in ("C028", "C029"):
            continue
        prob_hits, _ = keyword_hits_ctx(cid, combined)
        if prob_hits > 0:
            found.append((prob_hits, cid))
    found.sort(key=lambda x: (-x[0], x[1]))

    out: List[str] = []
    if primary_category_id and db.get(Category, primary_category_id):
        out.append(primary_category_id)
    for _, cid in found:
        if cid not in out and db.get(Category, cid):
            out.append(cid)
        if len(out) >= limit:
            break
    return out
