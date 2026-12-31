"""Writes cases.jsonl and the two query sets. Expected results are judged by MEANING: every case a reasonable
officer would want for the query. Written before app/services/case_search.py; do not edit to make the matcher pass."""
import json, pathlib
HERE = pathlib.Path(__file__).parent

# key: (category_id, text, locality)
CASES = {
 "leak_en1": ("C003", "Water pipe is leaking near the temple since two days", "Shivaji Nagar"),
 "leak_en2": ("C003", "Pipeline burst on main road, drinking water is gushing out", "Vazirabad"),
 "leak_mr1": ("C003", "आमच्या गल्लीत पाण्याच्या पाईपमधून गळती सुरू आहे", "Cidco"),
 "leak_mr2": ("C003", "पाणी गळती होत आहे, रस्त्यावर पाणी वाहत आहे", "Taroda"),
 "leak_hi1": ("C003", "घर के सामने पानी का रिसाव हो रहा है", "Itwara"),
 "leak_hi2": ("C003", "पाइप फट गई है और पानी बह रहा है", "Sangvi"),
 "leak_rom1": ("C003", "pani ki pipe leak ho rahi hai kal se", "Purna Road"),
 "leak_rom2": ("C003", "amchya ithe paani galti hot aahe", "Kautha"),
 "nowater_en": ("C004", "No water supply in our area for four days, taps are dry", "Cidco"),
 "nowater_mr": ("C004", "चार दिवसांपासून पाणी येत नाही, नळ कोरडे आहेत", "Hadco"),
 "nowater_hi": ("C004", "तीन दिन से पानी नहीं आ रहा है", "Itwara"),
 "nowater_rom": ("C004", "paani nahi aa raha 3 din se", "Sangvi"),
 "dirty_en": ("C005", "Tap water is dirty and yellow with bad smell", "Vazirabad"),
 "dirty_mr": ("C005", "नळाला गढूळ पाणी येत आहे", "Taroda"),
 "dirty_hi": ("C005", "नल से गंदा पानी आ रहा है", "Shrinagar"),
 "pot_en": ("C001", "Big potholes on the road near bus stand, bikes are slipping", "Bus Stand"),
 "pot_mr": ("C001", "रस्त्यावर मोठे खड्डे पडले आहेत", "Degloor Naka"),
 "pot_hi": ("C001", "सड़क पर बड़े गड्ढे हो गए हैं", "Itwara"),
 "pot_rom": ("C001", "road pe bahut bade gaddhe hai", "Kautha"),
 "garb_en": ("C006", "Garbage truck has not come to collect waste this week", "Hadco"),
 "garb_mr": ("C006", "कचरा गाडी आठ दिवस आली नाही", "Cidco"),
 "garb_hi": ("C006", "कूड़ा गाड़ी नहीं आ रही है", "Sangvi"),
 "dump_en": ("C007", "Heap of garbage dumped beside the market", "Old Mondha"),
 "dump_mr": ("C007", "मार्केटजवळ कचऱ्याचा ढीग साचला आहे", "Old Mondha"),
 "drain_en": ("C008", "Drain is blocked and sewage is overflowing", "Shrinagar"),
 "drain_mr": ("C008", "गटार तुंबले आहे, सांडपाणी रस्त्यावर येत आहे", "Kautha"),
 "drain_hi": ("C008", "नाली जाम है, गंदगी बाहर आ रही है", "Itwara"),
 "light_en": ("C009", "Street light is not working, the lane is completely dark", "Taroda"),
 "light_mr": ("C009", "पथदिवे बंद आहेत, रात्री अंधार असतो", "Hadco"),
 "light_hi": ("C009", "स्ट्रीट लाइट खराब है, बहुत अंधेरा रहता है", "Sangvi"),
 "light_rom": ("C009", "street light band hai ek mahine se", "Cidco"),
 "toilet_en": ("C012", "Public toilet is filthy and the door is broken", "Bus Stand"),
 "toilet_mr": ("C012", "सार्वजनिक शौचालय अतिशय घाण आहे", "Old Mondha"),
 "dog_en": ("C024", "Stray dogs are chasing people at night", "Shivaji Nagar"),
 "dog_mr": ("C024", "मोकाट कुत्र्यांचा खूप त्रास आहे", "Taroda"),
 "ration_en": ("C025", "Ration shop is not giving wheat and rice", "Itwara"),
 "ration_hi": ("C025", "राशन दुकान से अनाज नहीं मिल रहा", "Vazirabad"),
 "cert_en": ("C013", "Income certificate is delayed for two months", "Tehsil Office"),
 "cert_mr": ("C013", "उत्पन्नाचा दाखला अजून मिळाला नाही", "Tehsil Office"),
 "noise_road": ("C016", "The park bench is broken and the gate is damaged", "Cidco"),
 "noise_school": ("C020", "School classroom roof is damaged", "Hadco"),
 "noise_bill": ("C015", "Gram panchayat office is closed during working hours", "Sangvi"),
}

# Confidential: reachable by exact reference or token only, so never expected from any text query.
CONFIDENTIAL = {
 "secret_water": ("C030", "My HIV report leaked, also water is leaking in the ward", "Cidco"),
 "secret_girls": ("C017", "Men harass girls near the water tank every evening", "Taroda"),
}

W = "leak_en1 leak_en2 leak_mr1 leak_mr2 leak_hi1 leak_hi2 leak_rom1 leak_rom2"
NW = "nowater_en nowater_mr nowater_hi nowater_rom"
DIRTY = "dirty_en dirty_mr dirty_hi"
POT = "pot_en pot_mr pot_hi pot_rom"
MISS = "garb_en garb_mr garb_hi"
GARB = MISS + " dump_en dump_mr"
DRAIN = "drain_en drain_mr drain_hi"
LIGHT = "light_en light_mr light_hi light_rom"

DEV = [
 ("water leak", W), ("पाणी गळती", W), ("पानी का रिसाव", W), ("pani leak", W), ("watr leek", W),
 ("potholes", POT), ("खड्डे", POT), ("गड्ढे", POT), ("gadde", POT),
 ("no water", NW), ("पाणी येत नाही", NW), ("पानी नहीं आ रहा", NW),
 ("street light not working", LIGHT), ("पथदिवे बंद", LIGHT), ("streat light", LIGHT),
 ("garbage", GARB), ("कचरा", GARB), ("blocked drain", DRAIN), ("गटार तुंबले", DRAIN),
 ("dirty water", DIRTY), ("गंदा पानी", DIRTY),
 ("Vazirabad", "leak_en2 dirty_en ration_hi"), ("helicopter", ""), ("harass girls", ""), ("HIV report", ""),
]
HELD = [
 ("pipeline leakage", W), ("नळ गळती", W), ("पाइप से पानी लीक", W), ("paani ka risav", W), ("water leekage", W),
 ("damaged road", POT), ("रस्त्यावर खड्डा", POT), ("sadak me gadda", POT), ("potole", POT),
 ("water not coming", NW), ("nal me pani nahi", NW),
 ("light band", LIGHT), ("अंधेरा", LIGHT),
 ("kachra gadi nahi aayi", MISS), ("कूड़े का ढेर", "dump_en dump_mr"),
 ("sewage overflow", DRAIN), ("नाली जाम", DRAIN),
 ("ganda pani", DIRTY), ("गढूळ पाणी", DIRTY),
 ("stray dog", "dog_en dog_mr"), ("कुत्ते", "dog_en dog_mr"),
 ("ration", "ration_en ration_hi"), ("certificate delay", "cert_en cert_mr"), ("toilet", "toilet_en toilet_mr"),
 ("वजिराबाद", "leak_en2 dirty_en ration_hi"), ("earthquake", ""), ("men harass", ""),
]

with open(HERE / "cases.jsonl", "w", encoding="utf-8") as f:
    for group, secret in ((CASES, False), (CONFIDENTIAL, True)):
        for k, (cat, text, loc) in group.items():
            f.write(json.dumps({"key": k, "category_id": cat, "text": text, "locality": loc,
                                "confidential": secret}, ensure_ascii=False) + "\n")
for name, qs in (("queries_dev.jsonl", DEV), ("queries_heldout.jsonl", HELD)):
    with open(HERE / name, "w", encoding="utf-8") as f:
        for q, e in qs:
            f.write(json.dumps({"query": q, "expected": sorted(e.split())}, ensure_ascii=False) + "\n")
