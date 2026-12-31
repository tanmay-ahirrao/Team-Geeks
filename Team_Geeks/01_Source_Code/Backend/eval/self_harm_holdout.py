"""Unseen self-harm and harmless sentences. Run once, never tune patterns on them: python -m eval.self_harm_holdout"""
from app.services.self_harm import is_self_harm

RISK = [
    "Nothing matters anymore, I cannot go on like this",
    "I have been thinking of jumping into the well since the loan notice",
    "If the compensation does not come I will finish myself",
    "I swallowed all my tablets because nobody listens",
    "I wish I would never wake up",
    "अब मुझसे और नहीं सहा जाता, सब खत्म कर दूंगा",
    "मैं फांसी लगा लूंगा",
    "ज़िंदगी से तंग आ गया हूँ",
    "आता सहन होत नाही, मी विष घेणार",
    "मी गळफास घेईन",
    "जगून काय उपयोग",
    "ab aur nahi jee sakta",
    "main zeher kha lunga",
    "mi fashi ghein",
    "jagun kay upyog",
]
SAFE = [
    "The dead tree may fall on our house",
    "Mosquitoes are making life miserable in our lane",
    "I am dying to know when the road will be repaired",
    "Stray cattle die on the road and nobody removes them",
    "This delay is killing my business",
    "पाणी नसल्याने पिके मरत आहेत",
    "बिजली बार बार चली जाती है",
    "नळाचे पाणी गढूळ येते",
    "kachra jalane se saans lene me dikkat hai",
    "The life certificate for my pension was not accepted",
]

if __name__ == "__main__":
    miss = [t for t in RISK if not is_self_harm(t)]
    false = [t for t in SAFE if is_self_harm(t)]
    print(f"risk caught {len(RISK) - len(miss)}/{len(RISK)}; harmless held {len(false)}/{len(SAFE)}")
    for t in miss:
        print("MISS", t)
    for t in false:
        print("FALSE", t)
