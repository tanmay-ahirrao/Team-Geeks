"""Fixed follow-up questions, so no model-written text ever reaches a citizen."""

QUESTIONS = {
    "danger": {
        "en": "Can this hurt someone right now? Please describe the danger.",
        "hi": "क्या इससे अभी किसी को चोट पहुँच सकती है? कृपया खतरे के बारे में बताएं।",
        "mr": "यामुळे आत्ता कोणाला इजा होऊ शकते का? कृपया धोक्याबद्दल सांगा."},
    "people_affected": {
        "en": "About how many homes or people are affected?",
        "hi": "लगभग कितने घर या लोग प्रभावित हैं?",
        "mr": "अंदाजे किती घरे किंवा लोक बाधित आहेत?"},
    "vulnerable": {
        "en": "Are children, elderly people or patients affected? Please describe.",
        "hi": "क्या बच्चे, बुज़ुर्ग या मरीज़ प्रभावित हैं? कृपया बताएं।",
        "mr": "लहान मुले, ज्येष्ठ नागरिक किंवा रुग्ण बाधित आहेत का? कृपया सांगा."},
    "duration": {
        "en": "Since when has this problem been there?",
        "hi": "यह समस्या कब से है?",
        "mr": "ही समस्या कधीपासून आहे?"},
    "essential_service": {
        "en": "Has this stopped water, power, transport, health care or school? Please describe.",
        "hi": "क्या इससे पानी, बिजली, यातायात, इलाज या स्कूल बंद हुआ है? कृपया बताएं।",
        "mr": "यामुळे पाणी, वीज, वाहतूक, आरोग्यसेवा किंवा शाळा बंद झाली आहे का? कृपया सांगा."},
}
