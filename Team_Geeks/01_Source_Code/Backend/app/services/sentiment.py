"""Tone of the citizen's words: POSITIVE, NEUTRAL or NEGATIVE (Track 7).

Keyword rules that run locally. Nothing is sent anywhere. The result is for officers to read and is never an
input to category, urgency, safety or auto-handling.

NEGATIVE  anger, frustration, distress, or being ignored or failed again
POSITIVE  thanks or praise with nothing still being asked for or reported
NEUTRAL   everything else, including a plain report ("there is a pothole") or a question
"""
import re
import unicodedata

POSITIVE, NEUTRAL, NEGATIVE = "POSITIVE", "NEUTRAL", "NEGATIVE"


def _fold(text: str) -> str:
    """Lower case, one spelling for Devanagari nukta and chandrabindu, plain apostrophes."""
    t = unicodedata.normalize("NFD", text or "").replace("\u093c", "").replace("\u0901", "\u0902")
    return unicodedata.normalize("NFC", t).replace("\u2019", "'").lower()


_D = r"(?<![\u0900-\u097f])"       # start of a Devanagari word


def _compile(*patterns: str):
    return re.compile("|".join(f"(?:{_fold(p)})" for p in patterns))


_NEGATIVE = _compile(
    # English
    r"\b(?:fed up|frustrat\w*|angry|anger|annoy\w*|disgust\w*|disappoint\w*|upset|worried|scared|afraid|helpless)\b",
    r"\b(?:suffer\w*|harass\w*|troubled|miserable|unbearable|pathetic|terrible|horrible|useless|worst|shame\w*)\b",
    r"\b(?:very bad|so bad|too much trouble|lot of (?:trouble|problems?)|negligen\w*|careless\w*|ignor(?:e|es|ed|ing))\b",
    r"\b(?:nobody|no one|no-one)\b[^.!?\n]{0,25}\b(?:listen\w*|care\w*|come|comes|came|respond\w*|help\w*|bother\w*)\b",
    r"\bno (?:action|response|reply|one is (?:listening|coming))\b|\bagain and again\b|\b(?:still (?:not|no)|yet again)\b",
    r"\b(?:tired of|sick of|how long (?:will|must|do|should))\b|\b(?:many|several) times\b|!{2,}",
    r"\b(?:stressful|unhappy|ridiculous|disgraceful|unacceptable|not a single|you (?:people )?do nothing)\b",
    r"\b(?:second|third|fourth|fifth) time (?:report|complain)\w*",
    # Hindi
    _D + r"(?:परेशान|तंग आ|गुस्सा|नाराज|निराश|दुखी|बेहाल|लाचार|मजबूर|घटिया|बेकार|शर्मनाक|लापरवाही|अनदेखी)",
    r"(?:कोई (?:नहीं )?(?:सुन|ध्यान|आता नहीं|नहीं आ)|सुनवाई नहीं|कार्रवाई नहीं|बार[ -]?बार|कई बार|अब तक नहीं|अभी तक नहीं|कब तक)",
    _D + r"(?:बहुत (?:बुरा|खराब हाल|दिक्कत|तकलीफ)|थक (?:गए|गया|गई|चुके))",
    r"(?:जीना (?:मुश्किल|दूभर)|बहुत गलत|टाल (?:रहे|रहा|रही)|कोई नहीं आया)",
    # Marathi
    _D + r"(?:त्रस्त|वैताग|कंटाळ|संताप|नाराज|निराश|हैराण|बेजार|भयंकर|निष्काळजी|दुर्लक्ष|लाजिरवाण)",
    _D + r"(?:खूप (?:त्रास|हाल|वाईट)|राग आ)",
    r"(?:कोणी(?:ही)? (?:लक्ष|ऐक|दखल|येत नाही|आले नाही)|दखल घेत(?:ली)? नाही|कारवाई (?:नाही|झाली नाही)|वारंवार|अनेक (?:वेळा|वेळेस)|अजूनही|कधीपर्यंत)",
    r"(?:(?:फार|खूप) हाल|हाल होत|कोणी (?:ही )?फिरकले नाही)",
    # romanised Hindi and Marathi
    r"\b(?:pare?sh?aa?n|tang aa\w*|gussa|naraaz|naraz|dukhi|bekaar|bekar|ghatiya|laparwahi)\b",
    r"\b(?:koi (?:nahi\w* )?(?:sun|dhyan)\w*|baar baar|bar bar|kai baar|ab tak nahi\w*|abhi tak nahi\w*|kab tak)\b",
    r"\b(?:(?:bahut|bohot) (?:dikkat|takleef|taklif)|thak (?:gaye|gaya|gayi)|koi nahi\w* aa?ya)\b",
    r"\b(?:vaita?g\w*|kantal\w*|trast|hairan|khup tras|durlaksh\w*|lakkha det nahi|laksha det nahi|ajun(?:ahi)?)\b",
)

_PRAISE = _compile(
    r"\b(?:thank(?:s|ful| you)?|grateful|appreciat\w*|well done|good (?:work|job)|great (?:work|job)|excellent)\b",
    r"\b(?:happy|satisfied|glad|pleased|impressed|wonderful|really nice)\b",
    _D + r"(?:धन्यवाद|शुक्रिया|आभार|आभारी|खुश|संतुष्ट|समाधानी|(?:बहुत )?(?:अच्छा|बढ़िया) काम|बहुत (?:अच्छा|बढ़िया)|सराहनीय|उत्कृष्ट)",
    _D + r"(?:खूप (?:छान|चांगल)|छान काम|चांगलं काम|चांगले काम|कौतुक|आनंद (?:झाला|आहे))",
    r"\b(?:dhanyawa?a?d|shukriya|aabhari?|khush|bahut (?:accha|achha|badhiya)|khup (?:chhan|chan|changl\w*))\b",
)

_NOT_BEFORE = re.compile(r"(?:\b(?:not|no|never|isn'?t|wasn'?t|aren'?t|am not|hardly)\b)(?:\s+\w+){0,2}\s*$")
_NOT_AFTER = re.compile(_fold(r"^\S*(?:\s+\S+)?\s*(?<![\u0900-\u097f])(?:नहीं|नाही|नाहीत)|^\w*(?:\s+\w+)?\s+(?:nahi\w*|nahin)\b"))

# Something is still wrong or still wanted, so polite thanks do not make the message positive.
_PENDING = _compile(
    r"\b(?:please|pls|plz|kindly|request\w*|broken|damaged|not|no|since|problem|issue|complain\w*|need\w*|fix it|repair it)\b",
    r"(?:कृपया|कृपा करके|विनंती|निवेदन|खराब|बंद|नहीं|नाही|समस्या|तक्रार|शिकायत|दुरुस्त करा|ठीक करें|ठीक करा)",
    r"\b(?:krupaya|krupya|kripya|kharab|band|nahi\w*|samasya|takrar|shikayat)\b",
)


def detect(*texts) -> str:
    """Sentiment of the given wordings of one complaint (empty ones are ignored)."""
    t = _fold(" \n ".join(x for x in texts if isinstance(x, str)))
    if _NEGATIVE.search(t):
        return NEGATIVE
    praised = False
    for m in _PRAISE.finditer(t):
        if _NOT_BEFORE.search(t[:m.start()]) or _NOT_AFTER.search(t[m.end():]):
            return NEGATIVE                      # "not happy", "खुश नहीं", "समाधानी नाही"
        praised = True
    return POSITIVE if praised and not _PENDING.search(t) else NEUTRAL
