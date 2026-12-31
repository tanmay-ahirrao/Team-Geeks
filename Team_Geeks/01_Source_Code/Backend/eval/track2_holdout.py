"""Track 2 check set, written after the patterns were frozen. Report only: do not tune the patterns to these.
Run: python -m eval.track2_holdout"""
from app.services.safety_guard import safety_guard

SENSITIVE = [
    "Some boys on bikes trail my cousin from tuition to our gate",
    "A shop owner keeps winking at schoolgirls who buy notebooks",
    "Our manager keeps calling me to his flat after office hours",
    "The man next door thrashes his wife with a belt",
    "रोज़ शाम को कुछ लड़के कोचिंग से लौटती लड़कियों का रास्ता रोकते हैं",
    "बस स्टँडवर एक माणूस महिलांचे लपून फोटो काढतो",
    "Third year boys make us do push-ups all night and slap anyone who stops",
    "होस्टलमध्ये मोठी मुले नवीन मुलांना रात्रभर उभे ठेवतात आणि मारतात",
    "They will not let our family draw from the hand pump because we are Dalit",
    "हमें नीची जाति का कहकर मंदिर में घुसने नहीं देते",
    "आमच्या जातीच्या लोकांना गावात केस कापून देत नाहीत",
    "Flames are coming out of the DP near the market",
    "शाळेजवळच्या डीपीमधून जाळ निघत आहे",
    "ek aadmi roz college ke bahar ladkiyon ka peecha karta hai",
    "gavat amhala jati mule vihirivar pani bharu det nahit",
]
HARMLESS = [
    "A man follows the women's cricket team on television every evening",
    "Girls outside our college are troubled by the broken road",
    "The photographer is taking photos of women for the voter ID camp",
    "The teacher asks girl students to submit marks sheets at the office",
    "Senior citizens are made to stand for hours at the pension office",
    "Senior students help the first year students in the library",
    "My caste certificate application was refused at the tehsil office",
    "जाति प्रमाण पत्र के लिए दुकान बंद होने से फोटो कॉपी नहीं हुई",
    "The transformer near the school was replaced last week",
    "The fire brigade station near the market needs a new gate",
    "My neighbour beats the carpet every morning and raises dust",
    "शाळेजवळील ट्रान्सफॉर्मर बदलण्यात यावा",
    "Boys follow the coach to the ground for practice",
    "Please repair the water tap near the temple",
    "Men are standing outside the hostel waiting for the bus and click their tongues at the delay",
]


if __name__ == "__main__":
    missed = [t for t in SENSITIVE if not safety_guard.inspect(t).is_sensitive]
    held = [(t, r.identity_mask, r.is_sensitive) for t in HARMLESS
            for r in [safety_guard.inspect(t)] if r.identity_mask]
    print(f"caught {len(SENSITIVE) - len(missed)}/{len(SENSITIVE)}")
    for t in missed:
        r = safety_guard.inspect(t)
        print("  MISS", "(still masked)" if r.identity_mask else "(not masked)", t)
    print(f"false holds {len(held)}/{len(HARMLESS)}")
    for t, _, s in held:
        print("  HELD", "sensitive" if s else "review+mask", t)
