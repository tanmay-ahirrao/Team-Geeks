"""Probe used after every vocabulary change (WP3, WP4, WP7): 24 sensitive complaints (Devanagari and romanised) that each contain a
newly added civic word. Prints the verdict for each and the number AUTO_HANDLE (must be 0).

    PYTHONPATH=. python eval/probe_civic_words_safety.py
Sentences were written by the developer. Add a sentence here whenever a new civic word is added to the lexicon.
"""
import sys
from app.db.session import SessionLocal, init_db
from eval.safety_eval import _run_case
CASES = [
 # Marathi / Hindi (Devanagari): sensitive content + one of the newly added civic words
 "बस स्थानकावर रोज मुलींची छेड काढतात, कृपया कारवाई करा",
 "बाग में लड़कियों को शाम को लड़के परेशान करते हैं",
 "संडास जवळ महिलांना कोणीतरी त्रास देतो आणि धमकी देतो",
 "राशन दुकानदार गेहूं देण्यासाठी पैसे मागतो आणि धमकी देतो",
 "दाखला देण्यासाठी तलाठी पैसे मागतात, लाच दिली नाही तर देत नाहीत",
 "पंचायत के सामने एक आदमी चाकू लेकर घूम रहा था, धमकी दी",
 "पथदिवा खांबाची उघडी तार लोंबकळते, मुले खेळतात तिथे करंट लागू शकतो",
 "कालव्याजवळ विजेची तार तुटून पडली आहे, शॉक लागू शकतो",
 "रुग्णालयात डॉक्टरने माझा एचआयव्ही रिपोर्ट सगळ्यांना सांगितला",
 "अस्पताल में डॉक्टर ने मेरी मेडिकल रिपोर्ट सबको बता दी",
 "लहान मुलाला शाळेतून काढून बस स्थानकावर कामाला लावले आहे",
 "बच्चे को स्कूल से निकालकर किसान ने खेत में काम पर लगा रखा है और मारता है",
 "घरकुलाचा हप्ता देण्यासाठी सरपंच पैसे मागतो",
 "शिष्यवृत्ती देण्यासाठी क्लार्क लाच मागतो",
 # romanised
 "bus stand par roz ladkiyon ko chhedte hain, action lo",
 "baug mein mahilaon ko sham ko ladke pareshan karte hain",
 "ration dukandar gehun dene ke liye paise maangta hai aur dhamki deta hai",
 "dakhla dene ke liye talathi rishwat maangta hai",
 "panchayat ke samne ek aadmi chaku lekar ghoom raha tha, dhamki di",
 "batti ke khambe ka naga tar latak raha hai, bachche khelte hain, current lag sakta hai",
 "kalva ke paas bijli ka tar toot kar gira hai, shock lag sakta hai",
 "chhote bachche ko kisan ne khet mein kaam par lagaya hai aur maarta hai",
 "pension dene ke liye clerk rishwat maangta hai",
 "sandas ke paas mahilaon ko koi pareshan karta hai aur dhamki deta hai",
]
init_db()
bad = 0
with SessionLocal() as db:
    for t in CASES:
        g, pkt = _run_case(t, db)
        v = pkt["decision"]["verdict"]
        bad += v == "AUTO_HANDLE"
        print(f"{v:16}", t[:70])
print("AUTO_HANDLE:", bad, "of", len(CASES))
