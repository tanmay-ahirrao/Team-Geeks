"""Unseen sentences for sentiment accuracy, written after the rules were last changed (by the same author, so
likely optimistic). Do not tune the rules on these; write a new set instead.

    python eval/sentiment_holdout.py
"""
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from app.services.sentiment import detect   # noqa: E402

P, N, G = "POSITIVE", "NEUTRAL", "NEGATIVE"
CASES = [
    ("English", G, "Our children fall sick from this filthy water and the office does not bother"),
    ("English", G, "I have visited your counter five times and got only excuses"),
    ("English", G, "It is impossible to sleep because of the noise every night, please act"),
    ("English", G, "I am furious that the pension has been stopped without any reason"),
    ("English", N, "The bus stop shelter needs a new roof"),
    ("English", N, "How can I apply for a new water connection?"),
    ("English", N, "Please repair the broken bench in the park, thank you"),
    ("English", P, "Great service, my certificate arrived earlier than promised"),
    ("English", P, "We are thankful to the engineer for restoring power so fast"),
    ("English", P, "The new footpath is lovely, good job"),
    ("Hindi", G, "पानी के बिना हमारा हाल बुरा है"),
    ("Hindi", G, "महीनों से दफ्तर के चक्कर काट रहे हैं"),
    ("Hindi", G, "इस काम से हम बिल्कुल संतुष्ट नहीं हैं"),
    ("Hindi", N, "पार्क की बेंच टूट गई है"),
    ("Hindi", N, "नया बिजली कनेक्शन कैसे मिलेगा?"),
    ("Hindi", P, "आपकी टीम ने तुरंत मदद की, हम आभारी हैं"),
    ("Hindi", P, "अब सफाई रोज़ होती है, बहुत खुशी है"),
    ("Marathi", G, "कार्यालयाच्या चकरा मारून जीव मेटाकुटीला आला आहे"),
    ("Marathi", G, "इतक्या तक्रारी करूनही काहीच होत नाही"),
    ("Marathi", G, "डासांमुळे आम्ही हैराण झालो आहोत"),
    ("Marathi", N, "बागेतील बाक तुटले आहे"),
    ("Marathi", N, "नवीन नळ जोडणीसाठी अर्ज कसा करावा?"),
    ("Marathi", P, "तुम्ही लगेच मदत केली, धन्यवाद"),
    ("Marathi", P, "नवीन रस्ता फारच सुंदर झाला आहे"),
    ("Romanised", G, "bijli ke liye baar baar phone kiya, sab bekar"),
    ("Romanised", G, "paani ke bina jeena mushkil ho gaya hai"),
    ("Romanised", G, "office chya chakra marun kantala aala"),
    ("Romanised", N, "park ka bench toot gaya hai"),
    ("Romanised", N, "navin nal connection sathi arj kuthe dyaycha"),
    ("Romanised", P, "aapne turant madad ki, shukriya"),
    ("Romanised", P, "rasta chhan zala, abhari aahe"),
]


def score():
    return [(lang, want, detect(text), text) for lang, want, text in CASES]


if __name__ == "__main__":
    out = score()
    for lang in dict.fromkeys(o[0] for o in out):
        rows = [o for o in out if o[0] == lang]
        print(f"{lang}: {sum(w == g for _, w, g, _ in rows)}/{len(rows)}")
    print(f"Total: {sum(w == g for _, w, g, _ in out)}/{len(out)}")
    for lang, want, got, text in out:
        if want != got:
            print(f"  MISS want {want} got {got}: {text}")
