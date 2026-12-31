"""Development sentences. The first version of the rules scored 19/31 on these; the rules were then widened
using the misses, so this set no longer measures accuracy. Use eval/sentiment_holdout.py for that.

    python eval/sentiment_dev.py
"""
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from app.services.sentiment import detect   # noqa: E402

P, N, G = "POSITIVE", "NEUTRAL", "NEGATIVE"
CASES = [
    ("English", G, "We have been without water for a week and it is really stressful for my family"),
    ("English", G, "This is ridiculous, the drain overflows every monsoon and you do nothing"),
    ("English", G, "I am extremely unhappy with how my complaint was handled"),
    ("English", G, "Third time reporting this garbage heap and not a single person has visited"),
    ("English", N, "The hand pump in our lane is leaking"),
    ("English", N, "When will the property tax office open on Monday?"),
    ("English", N, "Kindly trim the tree branches near the transformer. Thanks"),
    ("English", P, "The team cleared the blocked gutter the same day, really nice of them"),
    ("English", P, "Many thanks to the ward staff, our road looks wonderful now"),
    ("English", P, "I appreciate the quick repair of the water pipe"),
    ("Hindi", G, "तीन हफ्ते से कचरा पड़ा है, जीना मुश्किल हो गया है"),
    ("Hindi", G, "अधिकारी हमारी बात टाल रहे हैं, यह बहुत गलत है"),
    ("Hindi", G, "बिजली बार बार जाती है और कोई नहीं सुनता"),
    ("Hindi", N, "हमारी गली में नाली का ढक्कन टूटा हुआ है"),
    ("Hindi", N, "राशन कार्ड के लिए कौन से कागज़ चाहिए?"),
    ("Hindi", P, "सड़क जल्दी ठीक करने के लिए आपका शुक्रिया"),
    ("Hindi", P, "सफाई कर्मचारियों ने बढ़िया काम किया"),
    ("Marathi", G, "पंधरा दिवसांपासून पाणी नाही, आमचे फार हाल होत आहेत"),
    ("Marathi", G, "तक्रार करूनही कोणी फिरकले नाही"),
    ("Marathi", G, "या कामावर मी अजिबात समाधानी नाही"),
    ("Marathi", N, "आमच्या गल्लीतील पथदिवा बंद आहे"),
    ("Marathi", N, "जन्म दाखला कुठे मिळेल?"),
    ("Marathi", P, "रस्ता लवकर दुरुस्त केल्याबद्दल मनापासून आभार"),
    ("Marathi", P, "कचरा गाडी आता वेळेवर येते, खूप छान"),
    ("Romanised", G, "teen din se light gayi hai, bahut dikkat ho rahi hai"),
    ("Romanised", G, "complaint karke thak gaye, koi nahi aaya"),
    ("Romanised", G, "pani yet nahi, lok khup vaitagle aahet"),
    ("Romanised", N, "hamare mohalle me street light band hai"),
    ("Romanised", N, "ration card kaise banate hai"),
    ("Romanised", P, "road thik kar diya, dhanyawad"),
    ("Romanised", P, "kachra uchalla, khup changla kaam"),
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
