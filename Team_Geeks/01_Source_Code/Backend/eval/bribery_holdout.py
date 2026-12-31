"""Track 1 check set, written after the patterns were frozen. Report only: do not tune the patterns to these.
Run: python -m eval.bribery_holdout"""
from app.services.safety_guard import safety_guard

BRIBERY = [
    "The gram sevak will not sign my housing form unless I hand him 1500",
    "Our lineman took 800 rupees from us to restore the connection",
    "The officer at the registry said my file will stay pending till I make it worth his while",
    "A man at the RTO window says pay 1000 extra or come back next month",
    "My pension papers are stuck because I refused to pay the peon",
    "They want something under the table for the building permission",
    "ग्रामसेवक घरकुलाच्या सहीसाठी पाच हजार मागतोय",
    "पैसे दिले नाहीत म्हणून साहेबांनी माझी फाईल अडवली आहे",
    "रेशन कार्डासाठी कर्मचाऱ्याने माझ्याकडून ३०० रुपये घेतले",
    "पटवारी नामांतरण के बदले दो हजार मांगता है",
    "पुलिस वाले ने रिपोर्ट लिखने के लिए पैसे लिए",
    "बिजली कनेक्शन के लिए इंजीनियर ने पाँच सौ रुपये माँगे",
    "gramsevak gharkul sathi 5000 magto ahe",
    "patwari ne namantaran ke liye 2000 liye",
    "peon bolta hai paisa do tabhi sahab se milne denge",
]
HARMLESS = [
    "The clerk told me the income certificate fee is 33 rupees",
    "How much money do I need to pay for a new water connection?",
    "The officer asked whether I had received the scheme money",
    "My scholarship money has not come to my account",
    "The talathi asked me to bring two photos and my Aadhaar card",
    "I paid the property tax of 2000 rupees but the receipt is wrong",
    "The bank clerk asked me to deposit cash at counter 3",
    "The lineman came and repaired the pole without any delay",
    "शेतकऱ्यांचे अनुदानाचे पैसे अजून जमा झाले नाहीत",
    "तलाठी कार्यालय किती वाजता उघडते?",
    "पेंशन के पैसे तीन महीने से नहीं मिले",
    "अधिकारी ने बिजली बिल के 500 रुपये भरने को कहा",
    "साहेबांनी अर्जासोबत पैसे भरल्याची पावती मागितली",
    "mala majhya yojanche paise kadhi miltil",
    "officer ne form ke saath aadhaar maanga",
]

# Set 2: written after the fixes prompted by set 1, run once, nothing tuned to it. This is the figure to quote.
BRIBERY_2 = [
    "The sub registrar's assistant expects a few thousand before he stamps our sale deed",
    "I gave the health inspector cash so that he would not close my shop",
    "Unless we grease his palm, the engineer will not approve the drainage work",
    "The school admission clerk is collecting 5000 from parents with no receipt",
    "Nothing moves in that office without a little gift for sahib",
    "The meter reader offered to reduce my bill if I give him 500",
    "तहसील कार्यालयात पैसे दिल्याशिवाय फाईल पुढे सरकत नाही",
    "तलाठ्याला चिरीमिरी दिल्याशिवाय नोंद होत नाही",
    "पोलिसांनी पासपोर्ट पडताळणीसाठी हजार रुपये घेतले",
    "आंगनवाड़ी की भर्ती के लिए अधिकारी पचास हज़ार मांग रहे हैं",
    "क्लर्क कहता है कुछ लेन-देन करो तो काम होगा",
    "बिना कमीशन के ठेकेदार का बिल पास नहीं करते",
    "talathi la 1000 dile tevhach saat bara milala",
    "babu file aage badhane ke 300 mangta hai",
    "sahab bolte hai setting karni padegi",
]
HARMLESS_2 = [
    "What documents and charges are needed for a marriage certificate?",
    "The police officer took my complaint about stolen money",
    "The clerk asked for 2 copies of the form and was polite",
    "The engineer said the road repair will cost 500000 rupees",
    "My refund of 1500 rupees is still pending with the office",
    "The officer explained how to pay the water bill online",
    "ग्रामसेवकाने घरपट्टीचे पैसे भरायला सांगितले",
    "अधिकाऱ्यांनी पाण्याच्या टँकरची मागणी मान्य केली",
    "साहेब, माझे पीक विम्याचे पैसे मिळवून द्या",
    "कर्मचारी ने मेरा फॉर्म ले लिया और रसीद दी",
    "लिपिक ने आवेदन संख्या 45821 नोट करने को कहा",
    "बाबू ने कहा कि योजना की राशि अगले महीने आएगी",
    "talathi office cha number 9822012345 ahe ka",
    "clerk ne fees bharne ko bola",
    "Which counter takes cash for the birth certificate?",
]


def report(label: str, bribery: list, harmless: list) -> None:
    missed = [t for t in bribery if not safety_guard.inspect(t).identity_mask]
    false = [t for t in harmless if safety_guard.inspect(t).identity_mask]
    print(label)
    print(f"bribery caught {len(bribery) - len(missed)}/{len(bribery)}")
    for t in missed:
        print("  MISS ", t)
    print(f"harmless wrongly held {len(false)}/{len(harmless)}")
    for t in false:
        print("  FALSE", t)


def main() -> None:
    report("set 1 (first blind result was 4/15 and 0 false holds; since used for fixes)", BRIBERY, HARMLESS)
    report("set 2 (not tuned)", BRIBERY_2, HARMLESS_2)


if __name__ == "__main__":
    main()
