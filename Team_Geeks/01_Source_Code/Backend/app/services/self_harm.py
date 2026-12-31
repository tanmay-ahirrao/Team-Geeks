"""Self-harm statements (Track 3): keyword detection and the fixed safety notice shown to the citizen.

Keyword rules cannot catch every wording. A match only adds caution: sensitive hold, identity masked,
highest urgency, no outside AI, never auto-handled. It is not a clinical assessment.
The notice is fixed text (never model written). Helplines: Tele-MANAS (Ministry of Health and Family
Welfare) 14416 / 1800-891-4416, https://telemanas.mohfw.gov.in ; emergency 112, https://112.gov.in
"""
import re

_PATTERNS = [re.compile(p, re.I) for p in (
    # English
    r"\bsuicid(?:e|al)\b",
    r"\b(?:kill|hang|poison|burn|hurt|harm|cut)(?:ing)? myself\b(?! laughing)",
    r"\b(?:end|ending|take|taking) my (?:own )?life\b",
    r"\b(?:want|wish|going|plan\w*|ready|feel like)\b[^.!?\n]{0,20}\b(?:to die|dying|end it all|ending it all)\b",
    r"\b(?:no (?:reason|point|will)|don'?t want|do not want|not want)\b[^.!?\n]{0,15}\b(?:to )?(?:live|living|be alive)\b(?! (?:in|at|with|near|here|there)\b)",
    r"\bbetter off (?:dead|without me)\b",
    # Hindi
    r"आत्महत्या|आत्महत्त्या|खुदकुशी|ख़ुदकुशी|सुसाइड",
    r"(?:अपनी )?जान (?:दे (?:दूं|दूँ|दूंगा|दूँगा|दूंगी|दूँगी)|देना चाहत|देने का)",
    r"(?:मरना चाहत|मर जाना चाहत|मरने का (?:मन|दिल)|मर जाऊं|मर जाऊँ|जीना नहीं चाहत|जीने (?:का मन|की इच्छा) नहीं|ज़िंदगी खत्म कर|जिंदगी खत्म कर)",
    # Marathi
    r"(?:जीव (?:द्यावासा|देणार|देईन|देऊन टाक)|जगावंसं वाटत नाही|जगावेसे वाटत नाही|जगण्याची इच्छा (?:नाही|उरली नाही)|मरावंसं वाटत|मरावेसे वाटत|मरून जावंसं|आयुष्य संपव|स्वतःला संपव)",
    # hopelessness, finishing oneself, common method wording (added after the first unseen check missed all of it)
    r"\b(?:can'?t|cannot|can not) (?:go on|take (?:it|this) any ?more|bear (?:it|this) any ?more|live like this)\b",
    r"\bnothing matters any ?more\b|\bnever wake up\b|\bfinish myself\b|\btired of (?:living|life|my life)\b",
    r"\b(?:swallow\w*|took|taken|drank|consum\w*)\b[^.!?\n]{0,20}\b(?:all (?:my|the) (?:tablets|pills)|poison|pesticide)\b",
    r"\b(?:drink|consume|take) (?:poison|pesticide)\b",
    r"\b(?:i|i'?m|i am)\b[^.!?\n]{0,30}\bjump(?:ing)? (?:in(?:to)?|off|from|under)\b",
    r"फांसी लगा ?(?:लूं|लूँ|लूंगा|लूँगा|लूंगी|लूँगी)|(?:ज़हर|जहर) (?:खा|पी) ?(?:लूं|लूँ|लूंगा|लूँगा|लूंगी|लूँगी)|सब (?:कुछ )?खत्म कर (?:दूं|दूँ|दूंगा|दूँगा|दूंगी|दूँगी|लूंगा|लूँगा)",
    r"(?:ज़िंदगी|जिंदगी|जीवन) से (?:तंग|थक|हार)|(?:अब )?और नहीं (?:सहा|जिया|जी सक)",
    r"गळफास|विष (?:घेणार|घेईन|पिणार|पिईन|घेऊन)|जगून (?:काय|तरी काय) उपयोग|(?:आता )?सहन होत नाही[^.!?।\n]{0,30}(?:जीव|मरण|संपव)",
    r"\b(?:zeh?[ae]r|jah[ae]r) (?:kha|pee|pi) ?(?:lunga|loonga|lungi|loongi|lu)\b|\b(?:fa|pha|pa)(?:n)?(?:si|shi) (?:laga ?(?:lunga|loonga|lungi|lu)|ghein|ghenar)\b",
    r"\bvish (?:ghein|ghenar|pinar)\b|\bjagun kay (?:upyog|fayda)\b|\b(?:ab )?aur nahi jee sak\w*\b",
    # added after the second unseen check (eval/self_harm_holdout2.py, which therefore is no longer unseen)
    r"\b(?:no way out|option) (?:except|but) death\b|\bwill be my last (?:night|day)\b|\bgoodbye (?:letter|note) to my\b",
    r"\bi (?:will not|won'?t) be (?:here|alive) tomorrow\b|\b(?:lie|lying|lay) (?:down )?on the (?:railway )?(?:track|tracks)\b",
    r"\b(?:set(?:ting)? myself (?:on fire|ablaze)|burn(?:ing)? myself)\b",
    r"जीकर (?:अब )?क्या कर|पटरी पर लेट जा|इस दुनिया में नहीं रह(?:ूं|ूँ)ग",
    r"मरणाशिवाय पर्याय नाही|स्वतःला पेटवून|या जगात नसेन",
    r"\bji(?:ne|ene) se (?:achha|accha|acha|behtar) mar ?jana\b|\bkhud ?ko aag laga\b|\bjagaych[ae] nahi\b",
    # romanised Hindi and Marathi
    r"\b(?:aatma ?hatya|atma ?hatya|khud ?kh?ushi)\b",
    r"\b(?:marne ka (?:man|mann|dil)|marna chaht\w*|mar jau(?:n|nga|ngi)?|jeena nahi\w* chaht\w*|jine ka (?:man|mann) nahi\w*|jaan de ?(?:dunga|dungi|du|doon))\b",
    r"\b(?:jiv (?:dyava?sa|denar|dein)|jagavasa vatat nahi|jagava?s[ae] vatat nahi|maravasa vatat\w*|ayushya sampav\w*)\b",
)]

NOTICE = {
    "en": "It sounds like you may be in a lot of pain, and you do not have to face this alone. "
          "Please call Tele-MANAS on 14416 or 1800-891-4416. It is free, day and night. "
          "If you are in immediate danger, call 112. If you can, ask someone near you to stay with you. "
          "This app is not an emergency service, so please do not wait for an officer's reply.",
    "hi": "लगता है आप बहुत तकलीफ़ में हैं, और आपको इसे अकेले नहीं सहना है। "
          "कृपया Tele-MANAS को 14416 या 1800-891-4416 पर फ़ोन करें। यह मुफ़्त है और दिन-रात चालू है। "
          "अगर अभी ख़तरा है तो 112 पर फ़ोन करें। हो सके तो किसी अपने को पास बुला लें। "
          "यह ऐप आपातकालीन सेवा नहीं है, इसलिए अधिकारी के जवाब का इंतज़ार न करें।",
    "mr": "तुम्ही खूप त्रासात आहात असे वाटते, आणि तुम्हाला हे एकट्याने सहन करण्याची गरज नाही. "
          "कृपया Tele-MANAS ला 14416 किंवा 1800-891-4416 वर फोन करा. ही सेवा मोफत आहे आणि रात्रंदिवस सुरू असते. "
          "तातडीचा धोका असल्यास 112 वर फोन करा. शक्य असल्यास जवळच्या कोणाला तरी सोबत बोलवा. "
          "हे ॲप आपत्कालीन सेवा नाही, म्हणून अधिकाऱ्याच्या उत्तराची वाट पाहू नका.",
}


def is_self_harm(*texts) -> bool:
    return any(t and any(p.search(t) for p in _PATTERNS) for t in texts)


def notice_for(text: str, interface_language=None) -> str:
    from app.services.chat_guard import resolve_reply_lang
    return NOTICE[resolve_reply_lang(interface_language, text or "")]
