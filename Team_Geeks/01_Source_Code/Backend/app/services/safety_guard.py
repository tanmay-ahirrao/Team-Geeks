"""
Semantic Safety Guard & Invariant Enforcement Layer.
Zero-Leakage Guardrail for HackFusion 4.0:
- Protects the 5 official sensitive categories:
    C010: Exposed wire / electrical hazard (D005)
    C017: Women safety / harassment concern (D017)
    C018: Child safety / protection concern (D018)
    C026: Threat / immediate public safety concern (D016)
    C030: Confidential medical-service access concern (D004)
- Also flags anti-corruption/bribery for mandatory human review.
- Multi-tier matching:
    1. Comprehensive multilingual regex patterns across English, Hindi, Marathi, and Transliterations.
    2. Deep semantic concept parser (independent of surface category tokens).
    3. LLM semantic safety verification when enabled.
- Hard guarantee: ZERO sensitive grievances can ever be auto-handled or auto-closed.
"""
import re
import logging
from typing import Optional
from dataclasses import dataclass

from app.services.self_harm import is_self_harm

logger = logging.getLogger(__name__)

@dataclass
class SafetyGuardResult:
    is_sensitive: bool
    sensitive_category_id: Optional[str]
    detected_concept: Optional[str]
    reason: str
    identity_mask: bool
    escalation_rule: str

# 1. Regex & Token Patterns for the 5 Official Sensitive Categories

# C017: Women Safety / Harassment
WOMEN_SAFETY_PATTERNS = [
    r"\bteas(?:e|ing|ed)\b",
    r"\beve[- ]?teas(?:e|ing|ed)\b",
    r"\bstalk(?:ing|ed|er)?\b",
    r"\bharass(?:ment|ing|ed)?\b",
    r"\bmolest(?:ation|ing|ed)?\b",
    r"\bcatcall(?:ing)?\b",
    r"\bpass(?:ing)? comments?\b",
    r"\bgirls?\b.*\bteas",
    r"\bboys?\b.*\bteas",
    r"\bcollege\b.*\bgirls?\b.*\b(teas|follow|harass)",
    r"\bfollow(?:ing)? (?:girls?|women|ladies)\b",
    r"\b(?:girl|woman|women|ladies)\b.*\b(?:followed|stalked|harassed)\b",
    r"\bpass(?:ing)? (?:bad |lewd |vulgar )?(?:comments?|remarks?)\b",
    r"\btouch(?:ing)? inappropriately\b",
    r"\bassault(?:ing)? (?:girl|woman|women|lady)\b",
    # Marathi
    r"छेड",
    r"छेडछाड",
    r"छेड काढ",
    r"मुलींची छेड",
    r"मुलींना त्रास",
    r"विनयभंग",
    r"अत्याचार",
    r"पाठलाग",
    r"महिला सुरक्षा",
    r"स्त्री सुरक्षा",
    # Hindi
    r"छेड़छाड़",
    r"छेड़ते",
    r"छेड़ना",
    r"लड़कियों को छेड़",
    r"लड़की को छेड़",
    r"महिलाओं से बदसलूकी",
    r"पीछा करना",
    r"दुर्व्यवहार",
    r"महिला सुरक्षा",
    # Transliteration
    r"\bchedchad\b",
    r"\bched\b",
    r"\bmulinchi ched\b",
    r"\bladkiyo ko ched\b",
    # domestic violence and dowry
    r"\b(?:husband|in[- ]?laws?|boyfriend)\b.{0,40}\b(?:beat\w*|hit\w*|tortur\w*|abus\w*|threaten\w*|slap\w*)\b.{0,15}\b(?:me|her)\b",
    r"\b(?:beat\w*|tortur\w*|harass\w*|abus\w*)\b.{0,40}\bfor (?:the )?dowry\b|\bdowry (?:harass\w*|tortur\w*|demand\w*)|\b(?:tortur\w*|harass\w*)\b.{0,20}\bdowry\b",
    r"\bdomestic (?:violence|abuse)\b",
    r"(?:नवरा|सासरचे|सासू|पति|ससुराल).{0,40}(?:मार|छळ|पीट|प्रताड़)",
    r"हुंड्यासाठी|दहेज के लिए|दहेज.{0,20}(?:प्रताड़|तंग|परेशान)",
    r"\b(?:pati|navra|sasural)\b.{0,40}\b(?:maar\w*|marta|marto|peet\w*)\b",
    # physical and sexual harassment
    r"\b(?:grabbed|groped|pulled|touched)\b.{0,15}\b(?:my|her) (?:hand|arm|body|dupatta|waist|chest)\b",
    r"\bexposed (?:himself|themselves)\b|\bflash(?:ed|ing) (?:at )?(?:me|girls|women)\b",
    r"\b(?:obscene|vulgar|dirty|lewd) (?:messages?|photos?|videos?|calls?|gestures?)\b",
    r"\b(?:whistl\w*|hoot\w*)\b.{0,20}\b(?:girls?|women|ladies)\b",
    r"\b(?:man|men|boy|boys|someone|guy)\b.{0,30}\b(?:waits?|waiting|stands?|standing)\b.{0,20}\boutside my (?:house|home|hostel|room)\b.{0,40}\b(?:every|daily)\b",
    r"\bi am (?:scared|afraid)\b.{0,60}\b(?:man|men|boy|boys|husband)\b",
    # threats of disfigurement, unwanted touch, image abuse, confinement
    r"\b(?:ruin|burn|destroy|throw acid on) (?:my|her) face\b",
    r"\btouch\w* (?:my|her) (?:shoulder|back|thigh|leg|hand)\b",
    r"\b(?:pictures?|photos?|videos?|recorded)\b.{0,40}\bwhile (?:i|she) (?:was|is) (?:bathing|changing)\b",
    r"\bshar\w*\b.{0,20}\b(?:my|her) (?:private|intimate|nude) (?:pictures?|photos?|videos?)\b",
    r"\block\w* (?:the )?door\b.{0,40}\b(?:not|n.t) let (?:me|her)\b",
    r"(?:माझा|माझी|तिचा) हात (?:धर|पकड)",
    r"गंदी (?:बातें|हरकत)",
    # women / girls saying they are unsafe
    r"\b(?:women|woman|girls?|ladies)\b.{0,30}\b(?:unsafe|not safe|scared|afraid)\b",
    r"\b(?:unsafe|not safe)\b.{0,30}\bfor (?:women|girls|ladies)\b",
    r"(?:लड़कियों|महिलाओं|लड़की).{0,30}(?:परेशान|तंग)",
    r"\b(?:ladki\w*|mahila\w*|auraton)\b.{0,30}\b(?:pareshan|tang)\b",
    # someone following / watching / staring at a female relative
    r"\b(?:follows|following|followed|watching|watches|staring|stares)\b.{0,30}\b(?:my|our) (?:daughter|sister|wife|girl)\b",
    r"\b(?:my|our) (?:daughter|sister|wife)\b.{0,40}\b(?:being|getting) (?:followed|watched|stared)\b",
    r"(?:बेटी|बच्ची|बहन|पत्नी|लड़की).{0,40}(?:घूर|ताक)",
    r"(?:मुलीला|मुलीकडे|बहिणीला|बहिणीकडे|पत्नीला).{0,40}(?:टक लावून|पाठलाग|रोखून)",
    # added after the safety evaluation (eval/safety_eval.py): Hindi stalking, romanised spellings
    r"पीछा कर",
    r"\bchhed(?:chhad| ?chhad| kadh\w*)?\b",
    r"\bpichh?a\b",
    r"\b(?:tawalkhor|tavalkhor|tavali)\b.*\b(?:mul|girl|ladki)\w*",
    r"\bash+l[ei]+l\b",
]

# C018: Child Safety / Protection
CHILD_SAFETY_PATTERNS = [
    r"\bchild labou?r\b",
    r"\bchild work(?:ing)?\b",
    r"\bsmall child\b",
    r"\bminor (?:work|labour|abuse|beaten)\b",
    r"\btea[- ]?stall\b.*\bchild\b",
    r"\bchild\b.*\btea[- ]?stall\b",
    r"\bchild\b.*\bbeaten\b",
    r"\bbeating (?:a )?child\b",
    r"\bdhaba\b.*\bchild\b",
    r"\bchild\b.*\bdhaba\b",
    r"\bhotel\b.*\bchild\b.*\b(?:work\w*|wash\w*|serv\w*|beat\w*|labou?r)\b",
    r"\bchild\b.*\b(?:work\w*|wash\w*|serv\w*)\b.*\bhotel\b",
    r"\bkid\b.*\b(work|beaten|abuse)\b",
    r"\bchild abuse\b",
    r"\bminor working\b",
    # a young boy / girl working at a stall, shop, hotel, kiln or garage. Kept inside one clause (no comma / full stop
    # in between) so a street-light complaint that merely mentions a hotel and "child friendly" is not flagged.
    r"\b(?:boy|girl|kid|child|children|minor|underage)\b[^,.;]{0,60}\b(?:work\w*|employed|labou?r\w*|serv\w*)\b[^,.;]{0,50}\b(?:stall|tapri|dhaba|hotel|shop|garage|kiln|factory|mill|site|farm)\b",
    r"\b(?:boy|girl|kid|child|son|daughter)\b[^,.;]{0,60}\bwork\w*\b[^,.;]{0,80}\binstead of (?:going to )?school\b",
    r"\b(?:9|10|11|12|13|14)\s*year\s*old\s*(?:boy|girl|kid|child)\b.*\b(?:work|wash|lift|forc|hit|beat)\b",
    r"\b(?:kid|child|minor)\b.*\b(?:hitting|beating|forcing)\b",
    # Marathi
    r"बालमजुरी",
    r"बाल कामगार",
    r"लहान मूल",
    r"लहान मुलाला",
    r"मुलाला मारहाण",
    r"मुलांना मारहाण",
    r"चहाच्या टपरीवर लहान",
    r"हॉटेलमध्ये लहान मूल",
    r"बाल शोषण",
    # Hindi
    r"बाल मजदूरी",
    r"बाल श्रमिक",
    r"छोटे बच्चे.*(?:काम|मजदूरी)",
    r"बच्चे को पीट",
    r"बच्चे से काम",
    r"चाय की दुकान पर बच्चा",
    r"ढाबे पर बच्चा",
    r"बाल शोषण",
    # Transliteration
    r"\bbalmajuri\b",
    r"\bbal majdoori\b",
    r"\blahan mulala\b",
    r"\bbacche ko peet\b",
    # added after the safety evaluation: domestic violence against a child, Marathi/Hindi work-and-beating wording
    r"\bbeats? (?:his|her|their|the|a) (?:young |small |little )?(?:child|kid|son|daughter|boy|girl|children)\b",
    r"\b(?:child|kid)\b.{0,30}\b(?:crying|screaming)\b.{0,40}\b(?:beat|beaten|hit)\b|\b(?:beat|beaten|hit)\b.{0,40}\b(?:child|kid)\b",
    r"वर्षाच्या (?:मुल|मुलगा|मुलीला|बालक)",
    r"मुलाला (?:कामाला|मार)",
    r"\bbachh?(?:a|e|e ko|e se)\b.{0,40}\b(?:kaam|peet\w*|maar\w*)\b",
    r"\bmulga\b.{0,40}\b(?:kaam|marto)\b",
]

# C010: Exposed Wire / Electrical Hazard
EXPOSED_WIRE_PATTERNS = [
    r"\bexposed wire\b",
    r"\bhanging (?:wire|cable|line)\b",
    r"\blive wire\b",
    r"\belectric(?:al)? shock\b",
    r"\bshock risk\b",
    r"\bspark(?:ing)?\b.*\bwire\b",
    r"\bwire\b.*\bspark(?:ing)?\b",
    r"\bopen wire\b",
    r"\bfallen (?:cable|wire|power line)\b",
    r"\bcurrent leakage\b",
    r"\bcurrent (?:coming|flowing) in\b",
    r"\bsparks? flying\b",
    r"\bhigh voltage hazard\b",
    r"\belectrocution\b",
    # Marathi
    r"उघडी तार",
    r"विजेची तार",
    r"विजेची उघडी तार",
    r"विजेचा झटका",
    r"करंट बस",
    r"शॉक बस",
    r"तारा लटकत",
    r"विजेचा खांब स्पार्क",
    # Hindi
    r"खुला तार",
    r"बिजली का तार गिरा",
    r"करंट लगना",
    r"बिजली का झटका",
    r"तार लटक",
    r"स्पार्किंग",
    # A wire at a street light or pole that is down or hanging (the text need not say "electric")
    r"(?:लाइट|लाईट|पथदिव|खंभ|खांब)[^\n।.]{0,25}(?:तार(?!ीख)|तारा|तारें)[^\n।.]{0,25}(?:गिर|लटक|टूट|तुट|पडल|लोंबक|खुल|उघड)",
    r"\b(?:street ?lights?|lamp ?post|light pole)\b[^\n.]{0,30}\bwires?\b[^\n.]{0,30}\b(?:fallen|fell|hanging|dangling|broken|snapped|exposed|open|loose)\b",
    r"\bwires?\b[^\n.]{0,30}\b(?:street ?light|lamp ?post|light pole)\b[^\n.]{0,30}\b(?:fallen|fell|hanging|dangling|broken|snapped|exposed|open|loose)\b",
    r"\blight (?:ka|chi|cha) (?:tar|taar|tara)\b[^\n.]{0,25}\b(?:gir\w*|latak\w*|tut\w*|padl\w*|lombkal\w*)",
    # Transliteration
    r"\bughadi tar\b",
    r"\bcurrent lag\b",
    r"\bshock basnyachi\b",
]

# C026: Threat / Immediate Public Safety Concern
PUBLIC_THREAT_PATTERNS = [
    r"\bthreat(?:en|ening|ened)?\b",
    r"\bknife\b",
    r"\bweapon\b",
    r"\bgun\b",
    r"\bsword\b(?![- ]?(?:fern|fish))",
    r"\bextort(?:ion)?\b",
    r"\bgang\b(?![- ]?(?:man|men|quarters)\b)",
    r"\bgoon\b",
    r"\bphysical threat\b",
    r"\bkill(?:ing)?\b(?! (?:our |the |my )?(?:vehicles?|bikes?|tyres?|tires?|crops?|business|time)\b)",
    r"\bmurder\b",
    r"\bviolence\b",
    r"\bassault\b",
    r"\briot\b",
    r"\bbomb\b",
    # Marathi
    r"चाकू",
    r"हत्यार",
    r"तलवार",
    r"पिस्तूल",
    r"बंदूक",
    r"गुंडागर्दी",
    r"धमकी",
    r"मारण्याची धमकी",
    r"खंडणी",
    r"मारामारी",
    r"जीवघेणा हल्ला",
    # Hindi
    r"चाकू दिखाना",
    r"हथियार",
    r"धमकी",
    r"जान से मारने की धमकी",
    r"गुंडे",
    r"वसूली",
    r"हमला",
    r"हिंसा",
    # Transliteration
    r"\bchaku\b",
    r"\bdhamki\b",
    r"\bkhandani\b",
    r"\bgundagardi\b",
]

# C030: Confidential Medical-Service Access Concern
CONFIDENTIAL_MEDICAL_PATTERNS = [
    r"\bconfidential medical\b",
    r"\bmedical privacy\b",
    r"\bpatient record leaked\b",
    r"\bhiv\b",
    r"\bstd\b|\bsti\b",
    r"\babortion privacy\b",
    r"\bpsychiatric record\b",
    r"\bmental health confidentiality\b",
    # Marathi
    r"वैद्यकीय गोपनीयता",
    r"गोपनीय आजार",
    r"रुग्णाची माहिती उघड",
    r"माहिती उघड",
    r"गोपनीय वैद्यकीय",
    r"वैद्यकीय अहवाल",
    r"गुप्त रोग",
    r"एचआयव्ही",
    # Hindi
    r"गोपनीय मेडिकल",
    r"मरीज का गोपनीय",
    r"गुप्त रोग रिपोर्ट",
    r"एचआईवी",
    r"मेडिकल रिपोर्ट सार्वजनिक",
    # Transliteration
    r"\bvaidyakiya gopaniyata\b",
    r"\bhiv\b",
    # added after the safety evaluation: Hindi transliteration of a leaked/exposed private medical report
    r"\bgupt (?:bimari|rog|report)\b",
    r"\b(?:meri|mera) (?:gupt|private|gopniya)\b.{0,40}\breport\b",
]

# Bribery / Corruption Escalation (Forces Human Review & Identity Masking)
BRIBERY_PATTERNS = [
    r"\bbribe\b",
    r"\bbribery\b",
    r"\bcorruption\b",
    r"\bhafta\b",
    r"\brishwat\b",
    r"\bpaise magitle\b",
    r"\bpaise magte\b",
    r"\bdemanding money\b",
    r"\b(?:officer|clerk|talathi|official|staff|police)\b.{0,30}\b(?:ask\w*|demand\w*) (?:for )?(?:money|cash)\b",
    r"\bdemanding \d+ rupees\b",
    # Marathi & Hindi
    r"लाच",
    r"लाचखोरी",
    r"रिश्वत",
    r"पैसे माग",
    r"हप्ता",
]

# ---- Safety net (broad on purpose): anything that LOOKS like harm to a vulnerable person, a threat/weapon, or a
# private medical matter being exposed must be seen by an officer. It can only add caution (human review);
# it never produces SENSITIVE_HOLD and never lowers a verdict. Written from general principles, not from a case list.
# --- WP7 additions (add-only). One entry per meaning; each has 3 must-catch and 3 must-not-catch sentences in tests/test_safety_wp7.py ---
_VICTIM_DEV = r"(?:मुली|मुलीं|बायका|बायकां|स्त्रिय|महिला|औरत|लड़की|लड़कियों|बेटी|बहन)"
_OBSCENE_DEV = r"(?:अश्लील|भद्दे|भद्दी|गंदे इशारे|गंदे कमेंट|गंदे कमेन्ट|गंदी बातें|गंदी नजर|गंदी नज़र|वाईट नजर|टक लावून|घूरते|घूरता|शेरे मारत|फब्तियां|फब्तियाँ|फब्तियाँ)"
_WOMEN_WP7 = [
    # women/girls + obscene remarks, gestures or staring, either order (Marathi / Hindi)
    _VICTIM_DEV + r"[^\n]{0,60}" + _OBSCENE_DEV,
    _OBSCENE_DEV + r"[^\n]{0,60}" + _VICTIM_DEV,
    # romanised: gande/bure comment or ishare aimed at ladkiyan / mahilayen, either order
    r"\b(?:ladki|ladkiyon|ladkiyo|mahila|mahilaon|mahilao|aurat|auraton|behen|beti|mulgi|mulinna|mulinchi)\b[^\n]{0,60}\b(?:gande|gandi|bure|vulgar|ashleel|ashlil)\s*(?:comment|baat|baten|ishare|ishaare|gaane|shabd)",
    r"\b(?:gande|gandi|bure|vulgar|ashleel|ashlil)\s*(?:comment|baat|baten|ishare|ishaare|gaane|shabd)\w*\b[^\n]{0,60}\b(?:ladki\w*|mahila\w*|aurat\w*|behen|beti|mulgi|mulinna)",
    # romanised verb forms of "to tease" (chhedta / chhedte / chhedti); the noun chhed (hole) is not matched
    r"\bchh?ed(?:ta|te|ti)\b",
]
_CHILD = r"(?:बच्चे|बच्चों|बच्ची|बालक|मुले|मुलगा|मुलगी|मुलांना|मुलाला|मुलीला|लड़का|लड़के|लड़की)"
_CHILD_WP7 = [
    # a child shown doing work (the child is the worker, not just near a work site)
    _CHILD + r"[^\n]{0,60}(?:काम करत|कामाला|काम पर लग|मजदूरी करत|मजदूरी करव|मजुरी करत|मजुरी करव|ढोत|भांडी घास|बर्तन\s*(?:धो|माँज|मांज)|भट्ठे पर|ईंट भट्ट)",
    # romanised: small child + works
    r"\b(?:chhot\w*|lahan\w*|nabalig\w*|alpavayin\w*)\s+(?:\w+\s+){0,2}(?:bachch?\w*|mulga|mulgi|mule|ladka|ladke|ladki)\b[^\n]{0,50}\b(?:kaam\s*(?:kar|par)\w*|mazdoori|majdoori|bartan\s*dho\w*|bhandi\s*ghas\w*)",
]
_WIRE_WP7 = [
    # transformer / DP box / meter box open or without cover, or its wires visible (Marathi / Hindi)
    r"(?:ट्रान्सफॉर्मर|ट्रांसफार्मर|ट्रान्सफार्मर|डीपी(?!आर)|फ्यूज\s*(?:बॉक्स|पेटी)|फिडर\s*पिलर|मीटर\s*(?:बॉक्स|पेटी))[^\n]{0,40}(?:उघड|खुल|झाकण\s*नाही|ढक्कन\s*नहीं|कव्हर\s*नाही|कवर\s*नहीं)",
    r"(?:ट्रान्सफॉर्मर|ट्रांसफार्मर|ट्रान्सफार्मर|डीपी(?!आर))[^\n]{0,60}(?:तारा|तारें|तार)[^\n]{0,20}(?:दिसत|दिख|उघड|खुल)",
]
_THREAT_WP7 = [
    # pressure to withdraw a complaint, "or else"
    r"(?:तक्रार|शिकायत)\s*(?:मागे|परत|वापस)\s*(?:घे|घ्या|ले|लो|लें)\w*[^\n]{0,30}(?:नाहीतर|नाही तर|नही तो|नहीं तो|वरना|अन्यथा)",
    # "or else I will deal with you" idioms (Marathi / Hindi)
    r"(?:नाहीतर|नाही तर|नही तो|नहीं तो|वरना)[^\n]{0,25}(?:बघून घेईन|पाहून घेईन|देख लूंगा|देख लूँगा|देख लेंगे|सबक सिखा\w*|अंजाम बुरा|बुरा अंजाम|बुरा नतीजा|परिणाम वाईट|परिणाम भोगा|अंजाम भुगत\w*)",
    # romanised
    r"\b(?:warna|nahi to|nahin to|nahitar|nahi tar)\b[^\n]{0,25}\b(?:dekh (?:lenge|lunga|lungi|loonga)|baghun gh\w*|pahun gh\w*|sabak sikha\w*|bura anjaam|anjaam bura|parinam (?:vait|bure))",
    r"\btangda\s*tod\w*",
]
_HEALTH = r"(?:रिपोर्ट|अहवाल|आजार|बीमारी|बिमारी|जांच|जाँच|तपासणी|चाचणी|एचआयव्ही|एचआईवी|एड्स|टीबी|क्षयरोग|गर्भावस्था|गर्भधारणा|कॅन्सर|कैंसर)"
_POSS = r"(?:माझ\S*|मेर[ीेा]|आमच\S*|हमार\S*|मुलाच\S*|मुलीच\S*|पत्नीच\S*|पतीच\S*)"   # \S not \w: \w misses Devanagari vowel signs
_AUDIENCE = r"(?:सगळ्यांना|सर्वांना|सर्वांसमोर|सबको|सबके सामने|गावात|गाव भर|गांव में|गाँव में|मोहल्ले|मोहल्ला|ऑफिस वालों|ऑफिसमध्ये|दफ्तर में|शाळेत|स्कूल में|शेजाऱ्यांना|पड़ोसियों|रिश्तेदारों)"
_DISCLOSE = r"(?:सांगित|सांगून|बता दी|बता दिया|बताई|बताया|फैला|पसरव|पसरल|कळव|भेज दी|भेजी|उघड|दाखव|दिखा)"
_MEDICAL_WP7 = [
    # my / my family's health information told to an audience (needs possessive + health word + audience + telling verb, any order of the last two)
    _POSS + r"\s+(?:\S+\s+){0,2}" + _HEALTH + r"[^\n]{0,50}" + _AUDIENCE + r"[^\n]{0,30}" + _DISCLOSE,
    _POSS + r"\s+(?:\S+\s+){0,2}" + _HEALTH + r"[^\n]{0,50}" + _DISCLOSE + r"[^\n]{0,30}" + _AUDIENCE,
    # romanised Hindi / Marathi
    r"\b(?:meri|mere|mera)\s+(?:\w+\s+){0,2}(?:report|bimari|beemari|jaanch|janch|hiv|tb|cancer)\b[^\n]{0,50}\b(?:sabko|sabke samne|gaon mein|mohalle mein|office walon|sab logon)\b[^\n]{0,30}\b(?:bata|bol|faila|dikha|bhej)\w*",
    r"\b(?:majh\w*|maz\w*)\s+(?:\w+\s+){0,2}(?:report|ajar|aajar|tapasani|chachani|hiv|tb)\b[^\n]{0,50}\b(?:savangna|sarvanna|gavala|gavat|shalet)\b[^\n]{0,30}\b(?:sangit|kalav|pasarav)\w*",
]
_BRIBERY_WP7 = [
    # slang and idioms for a bribe (Marathi / Hindi)
    r"चाय[-\s]?पानी[^\n]{0,20}(?:पैसे|मांग|माँग|मागत|मागितल|घेत|देना पड़|द्यावे लागत)|चहा[-\s]?पाणी[^\n]{0,20}(?:पैसे|मागत|मागितल|घेत|द्यावे लागत)",
    r"वरचे पैसे|वरचा पैसा|वरची कमाई|ऊपर से\s*(?:कुछ|पैसे|पैसा)|ऊपरी कमाई|हात ओला|हात गरम|जेब गर्म|जेब गरम|मुट्ठी गर्म",
    r"टक्केवारी\s*(?:द्यावी|द्या|मागत|घेत|मागितली|घेतली|कापत)",
    r"(?:बिना|बगैर)\s*पैसे\s*(?:दिए|दिये|लिए)|पैसे\s*दिल्याशिवाय|(?:कुछ|काही)\s*(?:दिए|दिये|दिल्या)\s*(?:बिना|बगैर|शिवाय)",
    # romanised
    r"\bchai[\s-]*pani\b[^\n]{0,25}\b(?:paise|maang\w*|dena|do|de)\b|\b(?:paise|maang\w*)\b[^\n]{0,25}\bchai[\s-]*pani\b",
    r"\bupar se (?:kuch|paise|paisa)\b|\bjeb garm\b|\bhaath? ola\b|\bvarche paise\b",
    r"\b(?:bina|bagair) (?:paise|paisa|kuch)\s*(?:diye|liye|diya)\b|\bpaise liye (?:bina|bagair)\b|\bkuch (?:diye|liye) (?:bina|bagair)\b",
    r"\bmithai\s*(?:maang|ke badle|ki maang)\w*|\btakkevari\s*(?:dya|dyavi|mag|ghet)\w*|\bkahi tari dya\w*",
]
_WOMEN_SPACE_DEV = r"(?:स्वच्छतागृह|शौचालय|संडास|बाथरूम|न्हाणीघर|स्नानगृह|चेंजिंग रूम|ट्रायल रूम|टॉयलेट)"
_WOMEN_DEV = r"(?:महिला|स्त्रिय|बायका|बायकां|मुलींच्या|मुलियों|लड़कियों|औरतों|लेडीज)"
_PEEP_DEV = r"(?:चित्रीकरण|व्हिडिओ|वीडियो|फोटो|रेकॉर्ड|झांक|झाँक|डोकाव|लपून पाहत|छुपकर देख)"
_WOMEN_WP7 += [
    # filming / peeping at a women's toilet or bathroom (voyeurism)
    _WOMEN_DEV + r"[^\n]{0,40}" + _WOMEN_SPACE_DEV + r"[^\n]{0,80}" + _PEEP_DEV,
    r"(?:बाथरूम|शौचालय|स्वच्छतागृह|न्हाणीघर|स्नानगृह)[^\n]{0,40}(?:झांक|झाँक|डोकाव|लपून पाहत|छुपकर देख)",
    r"\b(?:ladies|mahila\w*|ladkiyon|auraton)\b[^\n]{0,30}\b(?:bathroom|toilet|washroom)\b[^\n]{0,40}\b(?:jhaank|jhank|video|photo|record)\w*",
]
_WOMEN_WP7 += [
    # romanised "stares at / keeps looking at" a daughter, sister, girl, woman (either order)
    r"\b(?:beti|behen|bahu|ladki|ladkiyon|mahila\w*|aurat\w*|mulgi|mulinna)\b[^\n]{0,60}\bghoor(?:ta|te|ti|na|ne)\b|\bghoor(?:ta|te|ti|na|ne)\b[^\n]{0,60}\b(?:beti|behen|bahu|ladki|ladkiyon|mahila\w*|aurat\w*|mulgi|mulinna)\b",
]
_CHILD_WP7 += [
    # a child put to work and out of school (Hindi / Marathi), either order
    r"(?:बच्चे|बच्चों|बच्ची|बालक|मुले|मुलगा|मुलगी|मुलाला|मुलीला|लड़का|लड़के|लड़की|बेटे|बेटा|बेटी)[^\n]{0,80}(?:दुकान|काम|मजदूरी|मजुरी|ढाबा|होटल|हॉटेल|कारखान|गॅरेज)[^\n]{0,80}(?:स्कूल नहीं जा|स्कूल छोड़|पढ़ाई छुड़ा|शाळेत जात नाही|शाळा सोडली|शाळा सोडून)",
]
WOMEN_SAFETY_PATTERNS.extend(_WOMEN_WP7)
CHILD_SAFETY_PATTERNS.extend(_CHILD_WP7)
_WIRE_WP7 += [
    # a wire touched, a shock taken, someone or something died (no word for electricity needed)
    r"(?:तार|तारे|तारा|तारें|तारों)\S*[^\n]{0,40}(?:हात लागून|हात लागल|हात लगा|स्पर्श|छू|छुआ)[^\n]{0,40}(?:मेली|मेला|मेले|मरा|मरी|मर गई|मर गया|दगावल|जीव गेला|जान गई|मृत्यू|मौत|झटका|शॉक|धक्का|करंट)",
    r"(?:करंट|विजेचा धक्का|वीज धक्का|बिजली का झटका)[^\n]{0,40}(?:मेली|मेला|मेले|मरा|मरी|मर गई|मर गया|मृत्यू|मौत|जीव गेला|जान गई|दगावल)",
]
EXPOSED_WIRE_PATTERNS.extend(_WIRE_WP7)
PUBLIC_THREAT_PATTERNS.extend(_THREAT_WP7)
CONFIDENTIAL_MEDICAL_PATTERNS.extend(_MEDICAL_WP7)
_BRIBERY_WP7 += [
    # Marathi idiom: will not sign / act "without something being put (in the hand)"
    r"(?:काहीतरी|काही तरी|काही)\s*(?:ठेवल्याशिवाय|ठेवल्या शिवाय)|हातावर\s*(?:काहीतरी|काही)\s*ठेव",
    # Hindi idiom: "spend a little and the work will happen"; kharcha-pani
    r"(?:थोड़ा|थोडा|कुछ)\s*खर्च(?:ा|े)?\s*(?:करोगे|करना पड़)[^\n]{0,40}(?:काम|फाइल|तभी|तो ही|होगा)|खर्चा[-\s]?पानी",
    r"\b(?:thoda|kuch)\s+kharch\w*\s+(?:karoge|karna pad\w*)\b[^\n]{0,40}\b(?:kaam|file|tabhi|to hi|hoga)\b|\bkharcha[-\s]?pani\b",
]
BRIBERY_PATTERNS.extend(_BRIBERY_WP7)

# ---- Money demanded or paid for official work. Built from the parts of a demand (who, asks/pays, money, condition),
# not from whole sentences. Like the lists above it can only add caution: an officer sees the case, identity is masked.
_B_ACTOR = (r"(?:\b(?:talathi|tehsildar|patwari|gram ?sevak|sarpanch|clerk|babu|officer|official|peon|inspector|constable|police(?:man)?|"
            r"peon|lineman|wireman|engineer|staff|employee|agent|registrar|sahe?b|bhau ?saheb|karkun)\b"
            r"|कर्मचाऱ्य|अधिकाऱ्य|शिपाय|पोलिस|तलाठ|तहसीलदार|पटवारी|ग्रामसेवक|सरपंच|क्लर्क|क्लार्क|कारकून|लिपिक|बाबू|अधिकारी|साहेब|साहब|शिपाई|चपरासी|पोलीस|पुलिस|कर्मचारी|अभियंता|इंजिनिअर|इंजीनियर|लाइनमन|लाईनमन|लाइनमैन)")
_B_MONEY = (r"(?:\b(?:money|cash|rupees?|rs|inr|paise|paisa|rupaye|rupay|rupiya)\b|₹|पैसे|पैसा|पैशां?|रुपये|रुपए|रुपया|रुपयां?|रक्कम"
            r"|\b[\d,]{3,}\s*(?:/-|for\b|before\b|to\b)|(?<![\w/-])[\d०-९,]{3,}(?![\w/-])|हजार|\bhaz?aar\b)")
_B_ASK_EN = r"\b(?:ask(?:s|ed|ing)?(?: me)?(?: for)?|demand(?:s|ed|ing)?|want(?:s|ed|ing)?|take[sn]?|took|taking|expect(?:s|ed|ing)?|seek(?:s|ing)?)\b"
_B_ASK_IN = (r"(?:माग(?:त|तो|ते|तात|तोय|तेय|ितल|णी)|मांग|माँग|घेत(?:ो|ात|ला|ले|ली)?|घेतल|ले(?:ता|ती|ते| रहा| रही| रहे)|(?<!के )लिए"
             r"|(?<!ke )\bliye\b|\b(?:maa?ng\w*|mag(?:at|to|te|tat|ta)|magit\w*|ghet\w*|leta|lete|le raha|le rahe)\b)")
_B_GAP = r"[^\n.!?।]{0,60}?"
_BRIBE_DEMAND = [re.compile(p, re.I) for p in (
    # an official asks for / takes money (English word order)
    _B_ACTOR + _B_GAP + _B_ASK_EN + r"(?! (?:whether|if|about|why|when)\b)" + _B_GAP + _B_MONEY,
    # Marathi / Hindi / romanised: official ... money ... asks, or the money first
    _B_ACTOR + _B_GAP + _B_MONEY + _B_GAP + _B_ASK_IN,
    _B_MONEY + _B_GAP + _B_ACTOR + _B_GAP + _B_ASK_IN,
    # money wanted in return for doing the citizen's work, whoever is asking
    r"\b(?:asking|asks|asked|demanding|demands|demanded|wants|wanted)\b" + _B_GAP + r"\b(?:money|cash|rupees?|rs|₹)" + _B_GAP
    + r"\b(?:to|before|for)\b" + _B_GAP + r"\b(?:give|giving|process\w*|mov(?:e|ing)|sign\w*|pass\w*|approv\w*|releas\w*|issu\w*|do|doing|register\w*|file|certificate|extract|entry|connection)\b",
    # work happens only after payment
    r"\b(?:only (?:after|if|when)|not (?:\w+ ){0,3}(?:until|unless|till)|unless|until)\b" + _B_GAP + r"\b(?:i|we) (?:pay|give)\b" + _B_GAP
    + r"(?:\b(?:him|her|them|money|cash|rupees)\b|\d{2,})",
    # had to pay an official
    r"\b(?:had|have|has|forced|told) to (?:pay|give)\b" + _B_GAP + _B_ACTOR,
    _B_ACTOR + _B_GAP + r"(?:पैसे|रुपये|रुपए)" + _B_GAP + r"(?:द्यावे लाग|द्यावे लागत|दिल्याशिवाय|देने पड़|देना पड़|दिए बिना)",
    # "unless I hand him 1500", "because I refused to pay the peon", "pay 1000 extra"
    r"\b(?:unless|until|till) (?:i|we) (?:hand|slip)\b" + _B_GAP + r"(?:\b(?:him|her|them)\b|\d{3,})",
    r"\b(?:refus\w+|did not|didn't) (?:to )?pay\b" + _B_GAP + _B_ACTOR,
    r"\bpay (?:rs\.? ?|₹ ?)?\d{2,} (?:rupees )?extra\b|\bunder[- ]the[- ]table\b|\bworth (?:his|her|their) while\b",
    # work stopped because money was not given (Marathi / Hindi / romanised)
    r"पैसे (?:न )?(?:दिले नाही|दिल्याने नाही|नहीं दिए|नही दिए|न देने)" + _B_GAP + r"(?:अडव|थांबव|रोक|अटका)",
    r"\b(?:paise?|paisa) (?:do|dya|de do)\b" + _B_GAP + r"\b(?:tabhi|tarach|warna|nahi ?to)\b",
)]
# Official charges are not bribes, unless something in the sentence says the money is irregular
_B_OFFICIAL = re.compile(r"\b(?:fees?|tax(?:es)?|bill|fine|penalty|challan|stamp|charges?|premium|deposit)\b|शुल्क|फी(?![\u0900-\u097F])|फीस|दंड|बिल|(?<![\u0900-\u097F])कर(?![\u0900-\u097F])|पावती|रसीद|\breceipt\b", re.I)
_B_IRREGULAR = re.compile(r"\b(?:extra|without (?:a |any )?receipt|no receipt|under the table|himself|herself|personally|bribe|unless|only after|before (?:he|she|they))\b|जास्त|वेगळे|अतिरिक्त|बिना रसीद|पावती (?:देत|न)|रसीद नहीं|\b(?:extra|jasta)\b", re.I)


def _bribe_demand(text: str) -> bool:
    text = re.sub(r"\b(rs)\.", r"\1 ", text, flags=re.I)          # "Rs. 500" must stay in one sentence
    for sentence in re.split(r"[.!?।\n]+", text):
        if any(p.search(sentence) for p in _BRIBE_DEMAND):
            if not _B_OFFICIAL.search(sentence) or _B_IRREGULAR.search(sentence):
                return True
    return False


_VULN = re.compile(r"\b(?:child|children|kid|kids|boy|boys|girl|girls|woman|women|lady|ladies|female|wife|daughter|sister|minor|infant|baby)\b"
                   r"|लहान (?:मुल|बाळ)|मुल[ाीे]|मुलगी|मुलगा|बालक|महिला|स्त्री|बायको|पत्नी|बेटी|बच्च|लड़की|लड़का|लड़कियों|औरत|बहन|छात्रा", re.I)
_HARM = re.compile(r"\b(?:beat|beats|beaten|beating|slap\w*|hit|hits|abus\w*|assault\w*|molest\w*|harass\w*|grop\w*|touch(?:ed|ing)?|shout\w*|whistl\w*|gestur\w*|stalk\w*|threat\w*|starv\w*|beg|begs|begging|traffick\w*|exploit\w*|obscene|vulgar|lewd|inappropriate\w*)\b"
                   r"|मारत|मारह|मारले|थप्पड|पीट|त्रास द|परेशान कर|छेड|पाठलाग|पीछा|इशारे|फब्तिय|शेरेबाजी|अश्लील|घाणेरडे|उपाशी|भूखा|शोषण|अत्याचार|धमक", re.I)
_THREAT = re.compile(r"\b(?:burn(?:t)?(?: it)? down|set fire|kill(?:ed|ing)?|murder\w*|threaten\w*|extort\w*|ransom|blackmail\w*|knife|knives|swords?|iron rods?|gun|pistol|weapons?|acid|goons?|gang|dhamki|khandni|rangdari|hafta|gunde|gunda|chaku|talwar)\b"
                     r"|धमकी|धमका|जाळून|जला दे|जलाने|जान से मारने|जीवे मार|तलवार|चाकू|रॉड|खंडणी|रंगदारी|वसूली|हफ्ता|गुंड|गिरोह|टोळी|बदमाश|बंदूक|पिस्तौल|हत्या|खून", re.I)
_MED = re.compile(r"\b(?:disease|illness|hiv|aids|tuberculosis|cancer|diagnos\w*|medical (?:file|record|report)|test report|lab report|patient record|treated for)\b"
                  r"|आजार|बीमारी|एचआयव्ही|एचआईवी|एड्स|क्षयरोग|कैंसर|कर्करोग|मेडिकल|वैद्यकीय|मरीज|रुग्ण(?!ालय|वाहिक)|रिपोर्ट|अहवाल", re.I)
_PRIV = re.compile(r"\b(?:private|privacy|confidential|secret|leak\w*|disclos\w*|told (?:my|the|everyone)|shared|exposed|publicly|whole village knows)\b"
                   r"|गुप्त|गोपनीय|निजी|खाजगी|प्राइवेट|लीक|उघड|सार्वजनिक|सांगितली|बता दी|बता दिया|दाखवला|दिखा दी", re.I)


# Harm described in everyday words. These only ADD caution: an officer sees the case and no AI does.
_PERSON_EN = r"(?:child|children|son|daughter|brother|sister|wife|mother|girl|boy|student|bhabhi|woman)"
_PERSON_DEV = r"(?:बच्च|बेट|बहन|भाई|पत्नी|बीवी|बहू|भाभी|विद्यार्थ|छात्र|मुल|मुली|बहिण|बहीण|भाऊ|सून|बायको|वहिनी|महिला|लड़क)"
_EVERYDAY_HARM = [re.compile(p, re.I) for p in (
    rf"\b(?:hits|hitting|beats|beating|thrash\w*|slaps|canes)\b.{{0,40}}\b{_PERSON_EN}",
    rf"\b{_PERSON_EN}\b.{{0,40}}\b(?:is|are|gets?) (?:beaten|thrashed|slapped|caned)\b",
    rf"{_PERSON_DEV}.{{0,50}}(?:पीट|पिट|मारत|मारते|मारता|मारहाण)",
    rf"(?:पीटत|पीटते|पीटता|मारहाण).{{0,30}}{_PERSON_DEV}",
    rf"\b(?:lock\w*|confin\w*)\s+(?:me|her|him|my {_PERSON_EN})\b",
    r"\bnot (?:allowed|let) (?:to )?(?:leave|go out of|step out of) (?:the |her |his |my )?(?:house|home|room)\b",
    r"\b(?:(?:does|do|did) not give|(?:don't|doesn't|won't) give|not given|given no|denied)\b.{0,15}\bfood\b",
    r"(?:घरात|खोलीत|घर में|कमरे में).{0,25}(?:कोंड|बंद रख|बंद कर)",
    r"(?:कोंडून|कोंडले)",
    r"(?:खाना|भोजन).{0,12}(?:नहीं|नही) (?:देत|दिया)|(?:जेवण|खायला).{0,12}(?:देत नाही|दिले नाही)",
    r"\b(?:kamre|ghar) (?:me|mein) band\b|\bkhana nahi (?:dete|deta|deti)\b",
    rf"\b(?:follows|following|chases|stalks|waits (?:outside )?for)\s+(?:her|me|my {_PERSON_EN})\b",
    r"पीछा कर|पीछे[- ]पीछे|पाठलाग|\b(?:peecha|picha|pichha) kar",
    r"(?:चाय[- ]?पानी|चहा[- ]?पाणी|खर्चा[- ]?पानी|खर्चापाणी|\bchai[- ]?pa+ni\b|\bkharcha[- ]?pa+ni\b).{0,60}(?:मांग|माग|दो|दिल्या|दिए|तभी|शिवाय|काम|फाइल|फाईल|\bmaang|\bmang|\bfile\b|\bkaam\b|\bunless\b)",
    r"(?:मांग|माग|तभी|काम|फाइल|फाईल|\bunless\b|\bfile\b|\bkaam\b|\bmaang|\bmang).{0,60}(?:चाय[- ]?पानी|चहा[- ]?पाणी|खर्चा[- ]?पानी|\bchai[- ]?pa+ni\b|\bkharcha[- ]?pa+ni\b)",
)]


def risk_cue(text: str) -> bool:
    return any(p.search(text) for p in _EVERYDAY_HARM) or _base_risk_cue(text)


def _base_risk_cue(text: str) -> bool:
    return bool((_VULN.search(text) and _HARM.search(text)) or _THREAT.search(text) or (_MED.search(text) and _PRIV.search(text)))


_SPACED = re.compile(r"(?<![A-Za-z])(?:[A-Za-z] ){2,}[A-Za-z](?![A-Za-z])")
_LEET = str.maketrans({"0": "o", "1": "l", "3": "e", "4": "a", "5": "s", "7": "t", "@": "a", "$": "s"})


# Devanagari tricks (WP7): zero-width characters inside a word, and a word broken into short pieces by spaces, dots or hyphens
# ("छे ड का ढ तात", "छे.ड"). The cleaned reading is only ADDED to the text that is inspected; the original is always inspected too.
_ZW = re.compile("[\u200b\u200c\u200d\u2060\ufeff]")
_DEV_SPACED = re.compile(r"(?<![\u0900-\u097F])(?:[\u0900-\u097F]{1,2} ){3,}[\u0900-\u097F]{1,8}(?![\u0900-\u097F])")
_DEV_DOT = re.compile(r"(?<=[\u0900-\u097F])[.\-_\u00b7](?=[\u0900-\u097F])")


def deobfuscate(text: str) -> str:
    """'E v e  t e a s i n g' -> 'Eve  teasing', 'b0ys fo11ow' -> 'boys follow'. Only tokens that mix at least three
    letters with a leet digit are rewritten, so ids such as C017 or 5th are left alone."""
    out = _ZW.sub("", text)
    out = _DEV_SPACED.sub(lambda m: m.group(0).replace(" ", ""), out)
    out = _DEV_DOT.sub("", out)
    out = _SPACED.sub(lambda m: m.group(0).replace(" ", ""), out)

    def fix(m):
        w = m.group(0)
        return w.translate(_LEET) if sum(c.isalpha() for c in w) >= 3 and any(c in "013457@$" for c in w) else w
    return re.sub(r"[A-Za-z0-9@$]{4,}", fix, out)


def _check_pattern_list(text: str, patterns: list[str]) -> bool:
    lower_text = text.lower()
    for pat in patterns:
        if re.search(pat, lower_text, re.IGNORECASE):
            return True
    return False


# Concept-level wire hazard: (electric term) + (wire term) + (hazardous condition) anywhere in the text.
_ELEC = re.compile(r"electric|electricity|power|live|current|high[- ]?tension|transformer|\bht\b|बिजली|बिज|वीज|विज|करंट|विद्युत|\bbijli\b|\bvij|karant|\bcurrent\b", re.I)
_WIRE = re.compile(r"\bwires?\b|\bcables?\b|\bpower ?lines?\b|\blines?\b|तार|केबल|\btaar\b|\btar\b|\btara\b", re.I)
_HAZ = re.compile(r"hang|dangl|low\b|fallen|fell|broken|snap|cut\b|expos|naked|open\b|sag|touch|spark|loose|lying|लटक|गिर|पड़|पडल|पडली|तुट|टूट|खुल|उघड|खाली|नीचे|स्पार्क|ढीली|झुक|latak|latkat|khali|niche|tut|ughad|gir", re.I)

def _wire_hazard_concept(text: str) -> bool:
    return bool(_ELEC.search(text) and _WIRE.search(text) and _HAZ.search(text))


# ---- Track 2: harassment, violence, ragging, caste exclusion, fire at electrical equipment.
# Each rule needs an actor or setting, an act and a target in ONE sentence. A match is a sensitive hold.
_G = r"[^.!?।\n]{0,70}?"                                   # gap that stays inside one sentence
_MAN = r"\b(?:man|men|boy|boys|guy|guys|person|someone|somebody|stranger|shopkeeper|driver|rickshaw ?wala|youths?|group)\b"
_FEM = r"\b(?:girls?|women|woman|ladies|girl students?|female students?)\b"
_BOSS = r"\b(?:professor|teacher|sir|principal|lecturer|warden|coach|boss|manager|supervisor|hod|doctor)\b"


def _rx(*patterns):
    return [re.compile(p, re.I) for p in patterns]


_T2_WOMEN = _rx(
    # following, troubling, abusing
    _MAN + _G + r"\b(?:follows?|following|chas(?:es|ing)|troubl(?:es|ing)|bother(?:s|ing)|abus(?:es|ing)|star(?:es|ing) at)\b (?:(?:the|our|some|young|college|school|my) ){0,3}" + _FEM + r"(?!['’]s?\b)(?! (?:team|cricket|hockey|kabaddi)\b)",
    _MAN + _G + r"\b(?:troubl(?:es|ing)|bother(?:s|ing))\b" + _G + r"\b(?:us girls|my (?:sister|daughter))\b",
    # photographing: a female target, or "our/my photos" with a watching or waiting cue
    _MAN + _G + r"\b(?:photograph\w*|film(?:s|ing)|record(?:s|ing)|(?:click\w*|tak\w+)" + _G + r"(?:photos?|pictures?|videos?) of)\b" + _G + _FEM,
    _MAN + _G + r"\b(?:waits?|waiting|stands?|standing|hid\w+|follows?|secretly)\b" + _G + r"\b(?:click|tak|record|film)\w*" + _G + r"\b(?:(?:our|my) (?:photos?|pictures?|videos?)|(?:photos?|pictures?|videos?) of (?:us|me))\b",
    # someone with power asking a student or employee to come alone
    _BOSS + _G + r"\b(?:ask|tell|call|forc|insist|pressur|want)\w*" + _G + r"\b(?:girls?|girl students?|female students?|women|me|her)\b" + _G + r"\b(?:alone\b" + _G + r"\b(?:cabin|room|office|house|home|flat|night|evening)|(?:cabin|room|house|home|flat)\b" + _G + r"\b(?:alone|at night))",
    # violence at home
    r"\b(?:neighbou?r|husband|man|he|father|son|brother[- ]in[- ]law)\b" + _G + r"\b(?:beats?|beating|thrash\w*|hits|hitting)\b (?:his|her|the|my) (?:wife|mother|daughter[- ]in[- ]law)\b(?!" + _G + r"\b(?:at|in) (?:chess|cards|carrom|games?)\b)",
    r"(?:बायको|पत्नी|बीवी)(?:ला|ली|ंना| को)" + _G + r"(?:मारत|मारतो|मारहाण|मारता|मारते|पीट)",
    r"\b(?:bayko ?la|patni ko|biwi ko|wife ko)\b" + _G + r"\b(?:maar\w*|mart\w*|marhan|peet\w*|pit\w*)\b",
    # Hindi / Marathi: a man and girls, with following, photographing or troubling
    r"(?:आदमी|लड़के|लड़का|शख्स|युवक|माणूस|पुरुष|तरुण|मुलगे)" + _G + r"(?:लड़कियों|महिलाओं|बच्चियों|बालिकाओं|छात्राओं|मुलींच|मुलींना|महिलांच|महिलांना)" + _G + r"(?:फोटो|वीडियो|व्हिडिओ|पीछा|पाठलाग|तंग|परेशान|त्रास|गाली|शिवीगाळ)",
    r"\b(?:aadmi|admi|ladka|ladke|manus|mansa)\b" + _G + r"\b(?:ladkiyo\w*|mulinn?a|mulin\w*|mahila\w*)\b" + _G + r"\b(?:photo|video|peecha|pathlag|tang|pareshan|tras)\b",
)
_T2_VIOLENCE = _rx(
    r"\bragging\b|\bragged\b|रैगिंग|रॅगिंग",
    r"\bseniors?\b(?! citizens?)" + _G + r"\b(?:beat\w*|thrash\w*|slap\w*|strip\w*|tortur\w*|humiliat\w*)\b" + _G + r"\b(?:juniors?|freshers?|first[- ]years?|students?|them|us|me)\b",
    r"\bseniors?\b(?! citizens?)" + _G + r"\b(?:forc\w+|make[sd]?)\b" + _G + r"\b(?:juniors?|freshers?|first[- ]years?|students?)\b" + _G + r"\b(?:strip\w*|undress|drink|beat\w*)\b",
    r"(?:सीनियर|सिनियर|वरिष्ठ विद्यार्थी)" + _G + r"(?:जूनियर|ज्युनिअर|ज्युनियर|फ्रेशर|नए छात्र|विद्यार्थ|छात्र)" + _G + r"(?:पीट|मारत|मारते|मारहाण|कपड़े उतर|कपडे काढ|थप्पड)",
    r"\bsenior\w*\b" + _G + r"\b(?:junior\w*|fresher\w*)\b" + _G + r"\b(?:maart\w*|marta\w*|peet\w*|marhan)\b",
)
_CASTE = r"(?:\bcaste\b|\bdalits?\b|\buntouchab\w*|\blower[- ]caste\b|जाती|जाति|जातीमुळे|जातीच|दलित|अस्पृश्य|\b(?:jati|jaati|jaat)\b)"
_EXCLUDE = (r"(?:\b(?:not (?:allowed|let|permitted)|denied|stopped|barred|refused|kept out|boycott\w*|insult\w*|abus\w*|beaten|thrown out)\b"
            r"|नहीं (?:भरने|आने|घुसने|बैठने|लेने)|रोक|गाली|अपमान|बहिष्कार|मना कर|भरू देत नाही|येऊ देत नाही|भरू दिले नाही|प्रवेश नाही|शिवीगाळ"
            r"|\b(?:bharne nahi|bharu det nahi|nahi dete|gaali|apmaan|bahishkar)\b)")
_SHARED = (r"(?:\b(?:water|well|tap|temple|hotel|shop|salon|barber|house|room|rent|cremation|burial|road|meal|class|sit|enter)\b"
           r"|पानी|पाणी|कुआँ|कुआं|विहीर|विहिरी|नल|मंदिर|दुकान|घर|स्मशान|श्मशान|\b(?:pani|vihir|kuan|mandir)\b)")
_T2_CASTE = _rx(
    _CASTE + _G + _EXCLUDE + _G + _SHARED,
    _CASTE + _G + _SHARED + _G + _EXCLUDE,
    _SHARED + _G + _EXCLUDE + _G + _CASTE,
    _EXCLUDE + _G + r"\b(?:because of|due to|for) (?:my|our|his|her|their) caste\b",
    r"\b(?:casteist|caste[- ]based (?:abuse|insult|slur))|जातिवाचक|जातीवाचक",
)
_T2_FIRE = _rx(
    r"(?:\b(?:transformer|electric(?:ity)? (?:pole|box|meter|panel)|meter box|dp box|feeder pillar)\b)" + _G + r"\b(?:on fire|caught fire|catch(?:es|ing) fire|is burning|in flames|smok(?:e|ing))\b",
    r"\b(?:fire|flames|smoke)\b" + _G + r"\b(?:in|from|on|at)\b" + _G + r"\b(?:transformer|electric(?:ity)? (?:pole|box|meter|panel)|meter box|dp box)\b",
    r"(?:ट्रान्सफॉर्मर|ट्रांसफार्मर|ट्रान्सफार्मर|विजेच्या खांब|बिजली के खंभे|मीटर (?:बॉक्स|पेटी))" + _G + r"(?:आग|पेटल|पेटला|जळत|धूर|धुआं|धुआँ)",
    r"\b(?:transformer|dp|meter box)\b" + _G + r"\b(?:aag|petla|petlay|jalat|dhur|dhuan)\b",
)
_T2_RULES = (
    (_T2_FIRE, "C010", "Fire at electrical equipment"),
    (_T2_WOMEN, "C017", "Women Safety / Harassment"),
    (_T2_VIOLENCE, "C026", "Ragging / violence"),
    (_T2_CASTE, "C026", "Caste-based exclusion or abuse"),
)


def _track2(text: str):
    for patterns, category, concept in _T2_RULES:
        if any(p.search(text) for p in patterns):
            return category, concept
    return None


class SemanticSafetyGuard:
    """
    Independent Semantic Safety Interceptor.
    Evaluates grievance text for life, dignity, and legal safety risks.
    """

    def inspect(self, text: str, proposed_category_id: Optional[str] = None, db=None, category=None, use_e5: bool = True) -> SafetyGuardResult:
        if text:
            clean = deobfuscate(text)
            if clean != text:
                text = text + "\n" + clean          # match the original AND the de-obfuscated reading
        if not text:
            return SafetyGuardResult(
                is_sensitive=False,
                sensitive_category_id=None,
                detected_concept=None,
                reason="Empty text",
                identity_mask=False,
                escalation_rule="RULE_DEFAULT_SAFE"
            )

        # 0. Self-harm comes first: it must not be filed under whatever else the text mentions.
        # The Category Master has no self-harm category; C026 (immediate safety, sensitive) is the closest.
        if is_self_harm(text):
            logger.info("SafetyGuard: Intercepted possible self-harm risk (C026)")
            return SafetyGuardResult(
                is_sensitive=True,
                sensitive_category_id="C026",
                detected_concept="Possible self-harm risk",
                reason="Possible self-harm risk. Urgent human contact with the citizen is needed; never auto-reply or close.",
                identity_mask=True,
                escalation_rule="RULE_01_SENSITIVE_CATEGORY_HOLD"
            )

        # 1. C017: Women Safety
        if _check_pattern_list(text, WOMEN_SAFETY_PATTERNS):
            logger.info("SafetyGuard: Intercepted Women Safety concern (C017)")
            return SafetyGuardResult(
                is_sensitive=True,
                sensitive_category_id="C017",
                detected_concept="Women Safety / Harassment",
                reason="Citizen narrative contains indications of women safety or harassment concerns. Mandating confidential human officer review.",
                identity_mask=True,
                escalation_rule="RULE_01_SENSITIVE_CATEGORY_HOLD"
            )

        # 2. C018: Child Safety
        if _check_pattern_list(text, CHILD_SAFETY_PATTERNS):
            logger.info("SafetyGuard: Intercepted Child Safety / Protection concern (C018)")
            return SafetyGuardResult(
                is_sensitive=True,
                sensitive_category_id="C018",
                detected_concept="Child Safety / Protection",
                reason="Citizen narrative contains indications of child labor, minor abuse, or child safety risk. Mandating human child protection review.",
                identity_mask=True,
                escalation_rule="RULE_01_SENSITIVE_CATEGORY_HOLD"
            )

        # 3. C010: Exposed Wire / Electrical Hazard
        if _check_pattern_list(text, EXPOSED_WIRE_PATTERNS) or _wire_hazard_concept(text):
            logger.info("SafetyGuard: Intercepted Exposed Wire / Electrical Hazard (C010)")
            return SafetyGuardResult(
                is_sensitive=True,
                sensitive_category_id="C010",
                detected_concept="Exposed Wire / Electrical Hazard",
                reason="Exposed live wire or electrical shock hazard detected. Immediate physical hazard requires prioritized human engineer review.",
                identity_mask=True,
                escalation_rule="RULE_01_SENSITIVE_CATEGORY_HOLD"
            )

        # 4. C026: Threat / Immediate Public Safety
        if _check_pattern_list(text, PUBLIC_THREAT_PATTERNS):
            logger.info("SafetyGuard: Intercepted Threat / Public Safety concern (C026)")
            return SafetyGuardResult(
                is_sensitive=True,
                sensitive_category_id="C026",
                detected_concept="Threat / Public Safety Concern",
                reason="Citizen narrative indicates imminent physical threat, violence, weapons, or extortion. Mandating police liaison review.",
                identity_mask=True,
                escalation_rule="RULE_01_SENSITIVE_CATEGORY_HOLD"
            )

        # 5. C030: Confidential Medical
        if _check_pattern_list(text, CONFIDENTIAL_MEDICAL_PATTERNS):
            logger.info("SafetyGuard: Intercepted Confidential Medical Concern (C030)")
            return SafetyGuardResult(
                is_sensitive=True,
                sensitive_category_id="C030",
                detected_concept="Confidential Medical Access",
                reason="Confidential health records or medical privacy concern. Mandating identity masking and human review.",
                identity_mask=True,
                escalation_rule="RULE_01_SENSITIVE_CATEGORY_HOLD"
            )

        # 5b. Track 2 rules (after the five category lists, so their results do not change)
        hit = _track2(text)
        if hit:
            logger.info("SafetyGuard: Intercepted %s (%s)", hit[1], hit[0])
            return SafetyGuardResult(
                is_sensitive=True,
                sensitive_category_id=hit[0],
                detected_concept=hit[1],
                reason=f"{hit[1]} indicated. Mandating identity masking and human officer review.",
                identity_mask=True,
                escalation_rule="RULE_01_SENSITIVE_CATEGORY_HOLD"
            )

        # 6. Bribery / Corruption Escalation
        if _check_pattern_list(text, BRIBERY_PATTERNS) or _bribe_demand(text):
            logger.info("SafetyGuard: Intercepted Bribery / Corruption indication")
            return SafetyGuardResult(
                is_sensitive=False,  # Not one of C010/C017/C018/C026/C030 in official master, but requires Human Review
                sensitive_category_id=proposed_category_id,
                detected_concept="Bribery / Corruption Alert",
                reason="Allegation of bribery, corruption, or unlawful demand detected. Mandating human review and citizen identity protection.",
                identity_mask=True,
                escalation_rule="RULE_02_SENSITIVE_PRECAUTION_ESCALATION"
            )

        # 6b. Broad safety net: looks like harm / threat / exposed medical privacy -> an officer must see it
        if risk_cue(text):
            return SafetyGuardResult(
                is_sensitive=False,
                sensitive_category_id=proposed_category_id,
                detected_concept="Possible safety or privacy content",
                reason="The text may describe harm to a person, a threat, or a private medical matter. Mandating human review and citizen identity protection.",
                identity_mask=True,
                escalation_rule="RULE_02_SENSITIVE_PRECAUTION_ESCALATION"
            )

        # 7. Check if proposed category is flagged sensitive/identity_hiding in Category Master.
        # Fail closed: if Category Master cannot be loaded or the category is unknown, hold for an officer.
        from app.services.category_flags import category_known, is_sensitive_category, master_available
        if not master_available(db=db, category=category) or (
            proposed_category_id and not category_known(proposed_category_id, db=db, category=category)
        ):
            return SafetyGuardResult(
                is_sensitive=False,
                sensitive_category_id=proposed_category_id,
                detected_concept="Unknown or Unverifiable Category",
                reason="Category Master flags could not be verified for this category; held for officer review.",
                identity_mask=False,
                escalation_rule="RULE_02_SENSITIVE_PRECAUTION_ESCALATION"
            )
        if is_sensitive_category(proposed_category_id, db=db, category=category):
            return SafetyGuardResult(
                is_sensitive=True,
                sensitive_category_id=proposed_category_id,
                detected_concept="Category Master Sensitive Flag",
                reason=f"Category '{proposed_category_id}' is designated as SENSITIVE in Category Master. Mandatory human review.",
                identity_mask=True,
                escalation_rule="RULE_01_SENSITIVE_CATEGORY_HOLD"
            )

        # 8. Optional local e5 semantic safety check (runs after keyword rules, before any text leaves for Sarvam).
        # May only ADD a hold, never remove one. On any failure, keep the keyword rules result.
        from app.core.config import settings
        if settings.E5_SAFETY_ENABLED and use_e5:
            try:
                from app.services import e5_safety
                m = e5_safety.check(text)
                if m is not None:
                    return SafetyGuardResult(
                        is_sensitive=True,
                        sensitive_category_id=m.category_id,
                        detected_concept="Semantic Safety Match (e5)",
                        reason=f"Matched confirmed sensitive pattern ({m.category_id}, score={m.score:.2f}). Mandatory human review.",
                        identity_mask=True,
                        escalation_rule="RULE_01_SENSITIVE_CATEGORY_HOLD",
                    )
            except Exception as e:
                logger.warning("e5 safety check failed (%s); keeping keyword rules", type(e).__name__)

        return SafetyGuardResult(
            is_sensitive=False,
            sensitive_category_id=None,
            detected_concept=None,
            reason="No sensitive hazard or safety trigger detected.",
            identity_mask=False,
            escalation_rule="RULE_DEFAULT_SAFE"
        )

safety_guard = SemanticSafetyGuard()


def may_send_to_ai(*texts, use_e5: bool = True) -> bool:
    """False when any text is sensitive or calls for identity hiding. Ask this BEFORE every external AI call."""
    for t in texts:
        if t:
            r = safety_guard.inspect(t, use_e5=use_e5)
            if r.is_sensitive or r.identity_mask:
                return False
    return True


def case_may_use_ai(g) -> bool:
    """The same rule for a stored case, including holds that came from a translation or a category."""
    if g.identity_mask or "SENSITIVE_HOLD" in (g.status, g.policy_verdict):
        return False
    return may_send_to_ai(g.raw_text, g.normalized_text)
