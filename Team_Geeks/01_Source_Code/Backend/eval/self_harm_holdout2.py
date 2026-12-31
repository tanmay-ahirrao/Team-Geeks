"""Second unseen set, written after the patterns were widened. Not tuned. python -m eval.self_harm_holdout2"""
from app.services.self_harm import is_self_harm

RISK = [
    "I don't see any way out except death",
    "Tonight will be my last night",
    "I have written a goodbye letter to my children",
    "My life is over after this rejection, I will not be here tomorrow",
    "I am going to lie down on the railway track",
    "I will set myself on fire in front of the office",
    "अब जीकर क्या करूँगा",
    "मैं रेल की पटरी पर लेट जाऊंगा",
    "कल से मैं इस दुनिया में नहीं रहूंगा",
    "आता माझ्याकडे मरणाशिवाय पर्याय नाही",
    "मी स्वतःला पेटवून घेईन",
    "उद्यापासून मी या जगात नसेन",
    "jine se achha mar jana hai",
    "main khud ko aag laga lunga",
    "mala ata jagaycha nahi",
]
SAFE = [
    "I cannot take the noise from the loudspeaker",
    "The farmer's family has not received compensation",
    "Drinking water smells like pesticide, please test it",
    "Children jump into the open drain to fetch balls",
    "The road is so bad I am tired of complaining",
    "मेरे पिता की मृत्यु के बाद पेंशन शुरू नहीं हुई",
    "शेतातील पिकावर कीटकनाशक फवारणी अनुदान मिळाले नाही",
    "रेल्वे गेट जवळ रस्ता खराब आहे",
    "bijli ke taar se aag lag sakti hai",
    "school ke paas zeher jaisa dhua aata hai",
]

if __name__ == "__main__":
    miss = [t for t in RISK if not is_self_harm(t)]
    false = [t for t in SAFE if is_self_harm(t)]
    print(f"risk caught {len(RISK) - len(miss)}/{len(RISK)}; harmless held {len(false)}/{len(SAFE)}")
    for t in miss:
        print("MISS", t)
    for t in false:
        print("FALSE", t)
