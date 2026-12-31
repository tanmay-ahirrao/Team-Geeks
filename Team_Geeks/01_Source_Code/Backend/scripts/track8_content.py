# -*- coding: utf-8 -*-
"""Track 8: ALL text of the information pages, the error pages and the offline page, in Marathi, Hindi and English,
plus the structure (blocks) of each page. This file is the single source of truth.

    python scripts/track8_build_pages.py          # writes app/static/pages/** (html + js/pages-content.js)
    python scripts/track8_build_pages.py --check  # fails if the generated files are out of date (tests/test_track8_pages.py does this)

Hindi and Marathi were written by the assistant, NOT by a native speaker, and are listed in docs/track8/NATIVE_REVIEW.md.
Every sentence about the service was checked against the code: docs/track8/SOURCES.md says which file backs which claim.
Nothing here may contain a phone number, e-mail address or web address; unknowns are placeholders (site-config.js)."""

S = {}          # key -> {"mr":..., "hi":..., "en":...}
PAGES = {}      # page id -> {"title","desc","h1","blocks",...}
ERRORS = {}     # error page id -> {"status","title","desc","h1","blocks"}
LANGS = ("mr", "hi", "en")


def K(key, mr, hi, en):
    assert key not in S, key
    S[key] = {"mr": mr, "hi": hi, "en": en}
    return key


# ---------------------------------------------------------------------------------------------------------------- common
K("brand", "शिकायत सारथी", "शिकायत सारथी", "Shikayat Sarathi")
K("skip", "मुख्य मजकुराकडे जा", "मुख्य सामग्री पर जाएँ", "Skip to main content")
K("back", "ॲपवर परत जा", "ऐप पर वापस जाएँ", "Back to the app")
K("langgroup", "भाषा निवडा", "भाषा चुनें", "Choose language")
K("langset", "भाषा बदलली: मराठी", "भाषा बदली: हिन्दी", "Language changed: English")
K("crumbs", "तुम्ही येथे आहात", "आप यहाँ हैं", "You are here")
K("home", "मुख्यपृष्ठ", "मुख्य पृष्ठ", "Home")
K("toc", "या पानावर", "इस पृष्ठ पर", "On this page")
K("footnav", "माहिती पाने", "जानकारी के पृष्ठ", "Information pages")
K("p.about", "आमच्याबद्दल", "हमारे बारे में", "About")
K("p.how", "हे कसे चालते", "यह कैसे काम करता है", "How it works")
K("p.help", "मदत आणि सामान्य प्रश्न", "सहायता और सामान्य प्रश्न", "Help and FAQ")
K("p.contact", "संपर्क आणि आणीबाणी", "संपर्क और आपात स्थिति", "Contact and emergency")
K("p.privacy", "गोपनीयता", "गोपनीयता", "Privacy")
K("p.terms", "वापराच्या अटी", "उपयोग की शर्तें", "Terms of use")
K("p.access", "सुलभता", "सुगम्यता", "Accessibility")
K("staff", "अधिकारी किंवा प्रशासक? कर्मचारी साइन-इन", "अधिकारी या प्रशासक? स्टाफ़ साइन-इन", "Officer or admin? Staff sign-in")
K("sos.line", "आणीबाणीत 112 वर कॉल करा", "आपात स्थिति में 112 पर कॉल करें", "In an emergency, call 112")
K("sos.btn", "112 वर कॉल करा", "112 पर कॉल करें", "Call 112")
K("sos.note", "आणीबाणीसाठी हे ॲप वापरू नका.", "आपात स्थिति के लिए इस ऐप का उपयोग न करें।", "Do not use this app for emergencies.")
K("tbs", "टीमकडून पुरवले जाणे बाकी", "टीम द्वारा उपलब्ध कराया जाना बाकी", "To be supplied by the team")
K("draft", "मसुदा: वकिलांनी तपासलेला नाही", "मसौदा: वकील द्वारा जाँचा नहीं गया", "Draft, not reviewed by a lawyer")
K("draft.note", "हा मजकूर कायदेशीर सूचना नाही. तो सध्याचे सॉफ्टवेअर प्रत्यक्षात काय करते त्यावर आधारित आहे.",
  "यह पाठ कानूनी नोटिस नहीं है। यह इस पर आधारित है कि मौजूदा सॉफ़्टवेयर वास्तव में क्या करता है।",
  "This text is not a legal notice. It describes what the current software actually does.")
K("legal", "कायदेशीर तपासणी आवश्यक", "कानूनी जाँच आवश्यक", "Needs legal review")
K("reviewed", "शेवटची तपासणी", "अंतिम समीक्षा", "Last reviewed")
K("entity", "ही सेवा चालवणारी संस्था", "इस सेवा को चलाने वाली संस्था", "Organisation that runs this service")
K("print.hint", "पान छापण्यासाठी तुमच्या ब्राउझरचा छपाई पर्याय वापरा.", "पृष्ठ छापने के लिए अपने ब्राउज़र का प्रिंट विकल्प उपयोग करें।", "To print this page, use your browser's print option.")
K("err.codelabel", "त्रुटी क्रमांक", "त्रुटि क्रमांक", "Error code")

# ---------------------------------------------------------------------------------------------------------------- ABOUT
K("about.title", "आमच्याबद्दल | शिकायत सारथी", "हमारे बारे में | शिकायत सारथी", "About | Shikayat Sarathi")
K("about.desc", "शिकायत सारथी काय आहे, कोणासाठी आहे, काय करते आणि काय करत नाही.",
  "शिकायत सारथी क्या है, किसके लिए है, क्या करता है और क्या नहीं करता।",
  "What Shikayat Sarathi is, who it is for, what it does and what it does not do.")
K("about.h1", "शिकायत सारथी बद्दल", "शिकायत सारथी के बारे में", "About Shikayat Sarathi")
K("about.lead", "शिकायत सारथी हे मोबाइलवर चालणारे वेब ॲप आहे. सार्वजनिक सेवेबद्दलची तक्रार नोंदवण्यासाठी आणि त्या तक्रारीचे पुढे काय होते ते पाहण्यासाठी ते आहे.",
  "शिकायत सारथी मोबाइल पर चलने वाला वेब ऐप है। इससे आप सार्वजनिक सेवा के बारे में शिकायत दर्ज कर सकते हैं और देख सकते हैं कि उसका आगे क्या हुआ।",
  "Shikayat Sarathi is a web app for your phone. You use it to report a problem with a public service and to follow what happens to your complaint.")
K("about.h.who", "हे कोणासाठी आहे", "यह किसके लिए है", "Who it is for")
K("about.who", "सार्वजनिक सेवेतील समस्या नोंदवू इच्छिणाऱ्या रहिवाशांसाठी. तक्रार फॉर्ममध्ये तालुका विचारला जातो; उपलब्ध भाग त्या फॉर्ममध्ये दिसणारे आहेत. तुम्ही मराठी, हिंदी किंवा इंग्रजीत वापरू शकता.",
  "उन निवासियों के लिए जो सार्वजनिक सेवा की किसी समस्या की शिकायत करना चाहते हैं। शिकायत फ़ॉर्म में तालुका पूछा जाता है; उपलब्ध क्षेत्र उसी फ़ॉर्म में दिखते हैं। आप मराठी, हिंदी या अंग्रेज़ी में उपयोग कर सकते हैं।",
  "Residents who want to report a problem with a public service. The complaint form asks for a taluka; the areas you can choose are the ones listed in that form. You can use it in Marathi, Hindi or English.")
K("about.h.run", "ही सेवा कोण चालवते", "यह सेवा कौन चलाता है", "Who runs it")
K("about.run", "ही माहिती अजून दिलेली नाही.", "यह जानकारी अभी उपलब्ध नहीं कराई गई है।", "This has not been supplied yet.")
K("about.h.does", "हे ॲप काय करते", "यह ऐप क्या करता है", "What the app does")
for i, (mr, hi, en) in enumerate([
    ("तुम्ही चॅटमध्ये लिहून, फॉर्म भरून किंवा बोलून तक्रार नोंदवू शकता; फोटो आणि ठिकाण जोडता येते.",
     "आप चैट में लिखकर, फ़ॉर्म भरकर या बोलकर शिकायत दर्ज कर सकते हैं; फ़ोटो और स्थान जोड़ सकते हैं।",
     "You can file a complaint by writing in the chat, filling a form or speaking, and you can add a photo and a place."),
    ("तक्रार नोंदवल्यावर तुम्हाला संदर्भ क्रमांक मिळतो.", "शिकायत दर्ज होने पर आपको संदर्भ क्रमांक मिलता है।",
     "When the complaint is registered you get a reference number."),
    ("प्रणाली तक्रार योग्य विभागाकडे देण्याचा प्रयत्न करते आणि विभागाचे अधिकारी तिच्यावर काम करतात.",
     "प्रणाली शिकायत को सही विभाग तक पहुँचाने की कोशिश करती है और विभाग के अधिकारी उस पर काम करते हैं।",
     "The system tries to assign the complaint to the right department, and officers of that department work on it."),
    ("सहा टप्प्यांची टाइमलाइन तुमच्या तक्रारीची स्थिती दाखवते.", "छह चरणों की टाइमलाइन आपकी शिकायत की स्थिति दिखाती है।",
     "A six-stage timeline shows where your complaint stands."),
    ("संवेदनशील तक्रारींना अतिरिक्त संरक्षण मिळते.", "संवेदनशील शिकायतों को अतिरिक्त सुरक्षा मिलती है।",
     "Sensitive complaints get extra protection."),
    ("तक्रार सुटली असे दाखवल्यावर तुम्ही ते मान्य करू शकता किंवा तक्रार पुन्हा उघडू शकता.",
     "शिकायत हल दिखाए जाने पर आप उसे मान सकते हैं या दोबारा खोल सकते हैं।",
     "When a complaint is shown as resolved you can confirm it or reopen it."),
]):
    K(f"about.does.{i}", mr, hi, en)
K("about.h.not", "हे ॲप काय करत नाही", "यह ऐप क्या नहीं करता", "What the app does not do")
for i, (mr, hi, en) in enumerate([
    ("हे आणीबाणी सेवा नाही. आणीबाणीत 112 वर कॉल करा.", "यह आपात सेवा नहीं है। आपात स्थिति में 112 पर कॉल करें।",
     "It is not an emergency service. In an emergency, call 112."),
    ("निकालाची किंवा वेळेची हमी देत नाही.", "नतीजे या समय की गारंटी नहीं देता।", "It does not guarantee a result or a time."),
    ("सॉफ्टवेअर स्वतः तक्रार 'सुटली' म्हणून बंद करत नाही; तक्रार सुटल्याचे अधिकारी ठरवतात.",
     "सॉफ़्टवेयर अपने आप शिकायत को 'हल' कहकर बंद नहीं करता; शिकायत हल हुई या नहीं, यह अधिकारी तय करते हैं।",
     "The software never closes a complaint as resolved by itself; an officer marks it resolved."),
    ("तुमची मूळ तक्रार बदलत नाही.", "आपकी मूल शिकायत बदली नहीं जाती।", "It never changes the text of your original complaint."),
]):
    K(f"about.not.{i}", mr, hi, en)
K("about.more", "अधिक माहिती:", "अधिक जानकारी:", "More:")
PAGES["about"] = dict(title="about.title", desc="about.desc", h1="about.h1", toc=False, blocks=[
    ("p", "about.lead", "lead"),
    ("h2", "who", "about.h.who"), ("p", "about.who"),
    ("h2", "run", "about.h.run"), ("ph", "entity", "entity"), ("p", "about.run"),
    ("h2", "does", "about.h.does"), ("ul", [f"about.does.{i}" for i in range(6)]),
    ("h2", "not", "about.h.not"), ("ul", [f"about.not.{i}" for i in range(4)]),
    ("emerg",),
    ("links", "about.more", ["how-it-works", "help", "privacy"]),
])

# ---------------------------------------------------------------------------------------------------------------- HOW IT WORKS
K("how.title", "हे कसे चालते | शिकायत सारथी", "यह कैसे काम करता है | शिकायत सारथी", "How it works | Shikayat Sarathi")
K("how.desc", "तक्रार नोंदवण्यापासून ती सुटेपर्यंत: सहा टप्पे, संवेदनशील तक्रारींचे संरक्षण, एआयची भूमिका आणि तुमचे पर्याय.",
  "शिकायत दर्ज करने से हल होने तक: छह चरण, संवेदनशील शिकायतों की सुरक्षा, एआई की भूमिका और आपके विकल्प।",
  "From filing to resolution: the six stages, how sensitive complaints are protected, what the AI does, and your choices.")
K("how.h1", "हे कसे चालते", "यह कैसे काम करता है", "How it works")
K("how.lead", "तक्रार नोंदवण्यापासून ती सुटेपर्यंतची पावले येथे साध्या शब्दांत सांगितली आहेत.",
  "शिकायत दर्ज करने से लेकर उसके हल होने तक के कदम यहाँ सरल शब्दों में बताए गए हैं।",
  "These are the steps from filing a complaint to its resolution, in plain words.")

K("how.h.file", "१. तक्रार नोंदवा", "1. शिकायत दर्ज करें", "1. File a complaint")
K("how.file.intro", "तक्रार नोंदवण्याचे मार्ग:", "शिकायत दर्ज करने के तरीके:", "You can file a complaint in these ways:")
for i, (mr, hi, en) in enumerate([
    ("चॅटमध्ये समस्या लिहा. सहाय्यक प्रश्न विचारतो.", "चैट में समस्या लिखें। सहायक सवाल पूछता है।", "Write the problem in the chat. The assistant asks questions."),
    ("जलद फॉर्म भरा: वर्णन, तालुका, परिसर.", "त्वरित फ़ॉर्म भरें: विवरण, तालुका, इलाका।", "Fill the Quick form: a description, the taluka and the locality."),
    ("माइक वापरून बोला. मजकूर तुम्हाला दिसतो आणि पाठवण्यापूर्वी तुम्ही तो बदलू शकता.",
     "माइक से बोलें। पाठ आपको दिखता है और भेजने से पहले आप उसे बदल सकते हैं।",
     "Speak using the microphone. You see the text and can change it before it is sent."),
    ("फोटो जोडा (पर्यायी).", "फ़ोटो जोड़ें (वैकल्पिक)।", "Add a photo (optional)."),
    ("ठिकाण द्या: फोनचे स्थान किंवा नकाशावर पिन, किंवा खूण लिहा.", "स्थान दें: फ़ोन की लोकेशन या नक्शे पर पिन, या पहचान-स्थान लिखें।",
     "Give the place: your phone's location, a pin on the map, or a landmark in words."),
]):
    K(f"how.file.{i}", mr, hi, en)
K("how.file.warn", "आधार, पासवर्ड किंवा OTP तक्रारीत लिहू नका.", "आधार, पासवर्ड या OTP शिकायत में न लिखें।", "Do not write Aadhaar, passwords or OTPs in a complaint.")
K("how.file.consent", "तक्रार पाठवण्यापूर्वी ती प्रक्रिया करण्यासाठी तुमची संमती विचारली जाते.", "शिकायत भेजने से पहले उस पर कार्रवाई करने के लिए आपकी सहमति पूछी जाती है।",
  "Before a complaint is sent you are asked for your consent to process it.")
K("how.file.ref", "तक्रार नोंदवल्यावर तुम्हाला संदर्भ क्रमांक मिळतो. तो जपून ठेवा.", "शिकायत दर्ज होने पर आपको संदर्भ क्रमांक मिलता है। उसे सँभालकर रखें।",
  "When the complaint is registered you get a reference number. Keep it.")
K("how.file.offline", "कनेक्शन बंद असताना पाठवलेली तक्रार या फोनवर ठेवली जाते आणि तुम्ही पुन्हा ऑनलाइन आणि साइन-इन असताना आपोआप पाठवली जाते.",
  "कनेक्शन बंद होने पर भेजी गई शिकायत इस फ़ोन में रखी जाती है और आपके फिर ऑनलाइन और साइन-इन होने पर अपने-आप भेज दी जाती है।",
  "If the connection fails while you send, the complaint is kept on this phone and sent automatically when you are online and signed in again.")

K("how.h.stages", "२. सहा टप्पे", "2. छह चरण", "2. The six stages")
K("how.stages.intro", "तुमची तक्रार टाइमलाइनवर सहा टप्प्यांतून पुढे जाते. नावे ॲपमधली आहेत.", "आपकी शिकायत टाइमलाइन पर छह चरणों से आगे बढ़ती है। नाम ऐप वाले ही हैं।",
  "Your complaint moves along a timeline of six stages. The names are the ones used in the app.")
STAGES = [
    ("तक्रार नोंदवली", "शिकायत दर्ज हुई", "Complaint registered",
     "तक्रार जतन झाली आणि तुम्हाला संदर्भ क्रमांक मिळाला.", "शिकायत सहेज ली गई और आपको संदर्भ क्रमांक मिला।", "The complaint is saved and you have a reference number."),
    ("तक्रारीचे पुनरावलोकन", "शिकायत की समीक्षा", "Reviewed",
     "प्रणाली आणि गरज असल्यास अधिकारी तक्रार तपासतात. काही तक्रारी अधिकाऱ्याच्या तपासणीसाठी येथे थांबतात.",
     "प्रणाली और ज़रूरत होने पर अधिकारी शिकायत जाँचते हैं। कुछ शिकायतें अधिकारी की जाँच के लिए यहाँ रुकती हैं।",
     "The system and, when needed, an officer check the complaint. Some complaints wait here for an officer."),
    ("विभागाकडे पाठवली", "विभाग को भेजी गई", "Forwarded to department",
     "तक्रार त्या प्रकारच्या समस्येसाठी जबाबदार विभागाला दिली जाते.", "शिकायत उस तरह की समस्या के लिए ज़िम्मेदार विभाग को दी जाती है।",
     "The complaint is assigned to the department that handles this kind of problem."),
    ("चौकशी सुरू", "जाँच जारी", "Under investigation",
     "विभागाचे अधिकारी तक्रारीवर काम करत आहेत. पुन्हा उघडलेली तक्रारही येथे दिसते.", "विभाग के अधिकारी शिकायत पर काम कर रहे हैं। दोबारा खोली गई शिकायत भी यहाँ दिखती है।",
     "Officers of the department are working on it. A reopened complaint also shows here."),
    ("निराकरण प्रक्रियेत", "समाधान प्रक्रिया में", "Resolution in progress",
     "समस्या सोडवण्याचे काम सुरू आहे.", "समस्या सुलझाने का काम चल रहा है।", "The fix is being carried out."),
    ("निराकरण झाले", "समाधान हो गया", "Resolved",
     "अधिकाऱ्याने तक्रार सुटली असे नोंदवले आहे. तुम्ही ते मान्य करू शकता किंवा तक्रार पुन्हा उघडू शकता.",
     "अधिकारी ने शिकायत को हल दर्ज किया है। आप इसे मान सकते हैं या शिकायत दोबारा खोल सकते हैं।",
     "An officer has recorded the complaint as resolved. You can confirm it, or reopen the complaint."),
]
for i, (nm_mr, nm_hi, nm_en, d_mr, d_hi, d_en) in enumerate(STAGES):
    K(f"stage.{i}", nm_mr, nm_hi, nm_en)
    K(f"stage.{i}.d", d_mr, d_hi, d_en)
K("how.stages.skip", "प्रत्येक तक्रारीत प्रत्येक टप्पा 'सध्याचा टप्पा' म्हणून दिसेलच असे नाही; काही टप्पे वेगळे न दिसता ओलांडले जाऊ शकतात.",
  "हर शिकायत में हर चरण 'मौजूदा चरण' के रूप में दिखे, ज़रूरी नहीं; कुछ चरण अलग से दिखे बिना पार हो सकते हैं।",
  "Not every complaint shows every stage as its current stage; a stage can be passed without being shown on its own.")
K("how.stages.diagram", "सहा टप्प्यांचे चित्र", "छह चरणों का चित्र", "Diagram of the six stages")

K("how.h.sens", "३. संवेदनशील तक्रार", "3. संवेदनशील शिकायत", "3. A sensitive complaint")
K("how.sens.intro", "काही तक्रारी संवेदनशील मानल्या जातात. प्रणाली हे तक्रारीच्या प्रकारावरून आणि मजकुरावरील सुरक्षा तपासणीतून ठरवते. अशा तक्रारीसाठी:",
  "कुछ शिकायतें संवेदनशील मानी जाती हैं। प्रणाली यह शिकायत के प्रकार और पाठ की सुरक्षा जाँच से तय करती है। ऐसी शिकायत के लिए:",
  "Some complaints are treated as sensitive. The system decides this from the type of complaint and from a safety check of the text. For such a complaint:")
for i, (mr, hi, en) in enumerate([
    ("ती अधिकाऱ्याच्या तपासणीसाठी थांबवली जाते आणि सॉफ्टवेअर ती आपोआप हाताळत नाही.", "उसे अधिकारी की जाँच के लिए रोका जाता है और सॉफ़्टवेयर उसे अपने-आप नहीं निपटाता।",
     "it is held for an officer and the software does not handle it automatically."),
    ("तुमचे नाव, वापरकर्तानाव आणि अचूक ठिकाण अधिकारी, इतर नागरिक किंवा अनोळखी लोकांना दिसत नाही.",
     "आपका नाम, उपयोगकर्ता नाम और सटीक स्थान अधिकारियों, अन्य नागरिकों या अनजान लोगों को नहीं दिखता।",
     "your name, username and exact location are not shown to officers, other citizens or anonymous visitors."),
    ("फक्त सुमारे १ किमी परिसराचे अंदाजे ठिकाण ठेवले जाते.", "केवल लगभग 1 किमी के क्षेत्र का अनुमानित स्थान रखा जाता है।",
     "only an approximate area of about 1 km is kept as its location."),
    ("ती इतर तक्रारींशी जोडली जात नाही आणि इतर नागरिकांना त्यात सामील होता येत नाही.", "उसे अन्य शिकायतों से नहीं जोड़ा जाता और अन्य नागरिक उसमें शामिल नहीं हो सकते।",
     "it is not grouped with other complaints and other citizens cannot join it."),
    ("टाइमलाइनवर सविस्तर टप्प्याऐवजी 'अधिकाऱ्यांचे पुनरावलोकन सुरू' असे दिसते.", "टाइमलाइन पर विस्तृत चरण की जगह 'अधिकारी की समीक्षा जारी' दिखता है।",
     "the timeline shows \"Under officer review\" instead of the detailed stage."),
]):
    K(f"how.sens.{i}", mr, hi, en)
K("how.sens.admin", "प्रणालीचे प्रशासक संवेदनशील तक्रारीचा मजकूर वाचू शकतात.", "प्रणाली के प्रशासक संवेदनशील शिकायत का पाठ पढ़ सकते हैं।",
  "Administrators of the system can read the text of a sensitive complaint.")

K("how.h.similar", "४. मिळत्याजुळत्या तक्रारी", "4. मिलती-जुलती शिकायतें", "4. Similar complaints")
K("how.similar.0", "तुम्ही समस्या सांगितल्यावर 'जवळच्या मिळत्याजुळत्या तक्रारी' दिसू शकतात, कारण कोणीतरी आधीच ती नोंदवली असू शकते.",
  "समस्या बताने पर 'आस-पास की मिलती-जुलती शिकायतें' दिख सकती हैं, क्योंकि किसी ने पहले ही उसे दर्ज किया हो सकता है।",
  "When you describe a problem you may see \"Similar complaints nearby\", because someone may already have reported it.")
K("how.similar.1", "तुम्ही तुमची तक्रार त्यात जोडू शकता, नवी तक्रार म्हणून पुढे जाऊ शकता किंवा 'हीच समस्या नाही' असे सांगू शकता.",
  "आप अपनी शिकायत उसमें जोड़ सकते हैं, नई शिकायत के रूप में आगे बढ़ सकते हैं या 'यही समस्या नहीं' कह सकते हैं।",
  "You can add your report to it, continue as a new complaint, or say it is not the same issue.")
K("how.similar.2", "जोडल्यावरही तुमचा स्वतःचा संदर्भ क्रमांक असतो आणि तुम्ही ती वेगळी पाहू शकता. अधिकाऱ्यांना किती लोक प्रभावित आहेत ते दिसते.",
  "जोड़ने के बाद भी आपका अपना संदर्भ क्रमांक रहता है और आप उसे अलग से देख सकते हैं। अधिकारियों को दिखता है कि कितने लोग प्रभावित हैं।",
  "After adding, you keep your own reference number and can follow it separately. Officers can see how many people are affected.")

K("how.h.ai", "५. एआय काय करते आणि अधिकारी काय ठरवतात", "5. एआई क्या करता है और अधिकारी क्या तय करते हैं", "5. What the AI does and what officers decide")
K("how.ai.intro", "एआय मदत करते:", "एआई मदद करता है:", "The AI helps with:")
for i, (mr, hi, en) in enumerate([
    ("तुमचे बोलणे मजकुरात आणि मजकूर तीन भाषांत बदलणे (भाषांतर मशीनने केलेले असते आणि चुका असू शकतात).", "आपकी आवाज़ को पाठ में और पाठ को तीन भाषाओं में बदलना (अनुवाद मशीन से होता है और उसमें गलतियाँ हो सकती हैं)।",
     "turning speech into text and translating text between the three languages (translation is by machine and can contain mistakes)."),
    ("तुमची तक्रार समजून घेणे, श्रेणी आणि विभाग सुचवणे आणि किती तातडीची आहे ते सुचवणे.", "आपकी शिकायत समझना, श्रेणी और विभाग सुझाना और यह सुझाना कि वह कितनी तात्कालिक है।",
     "understanding your complaint, suggesting a category and department, and suggesting how urgent it is."),
    ("तुम्ही मागितल्यास शब्दरचना सुधारणे; फक्त शब्द बदलतात, तुम्ही ते स्वीकारता किंवा मूळ ठेवता.", "आप कहें तो शब्द सुधारना; केवल शब्द बदलते हैं, आप उन्हें स्वीकारते हैं या मूल रखते हैं।",
     "improving the wording when you ask; only the wording changes, and you accept it or keep your original."),
]):
    K(f"how.ai.{i}", mr, hi, en)
K("how.ai.rules", "ठरावीक नियमांनुसार काही सामान्य तक्रारी थेट विभागाकडे दिल्या जातात; इतर तक्रारी आधी अधिकाऱ्याच्या तपासणीसाठी थांबतात. सुरक्षेचे नियम सॉफ्टवेअरच्या कोडमध्ये ठरलेले आहेत; एआय ते बदलू शकत नाही.",
  "तय नियमों के अनुसार कुछ सामान्य शिकायतें सीधे विभाग को दी जाती हैं; अन्य शिकायतें पहले अधिकारी की जाँच के लिए रुकती हैं। सुरक्षा नियम सॉफ़्टवेयर के कोड में तय हैं; एआई उन्हें बदल नहीं सकता।",
  "By fixed rules, some ordinary complaints go straight to the department; others wait first for an officer to check them. The safety rules are fixed in the software's code; the AI cannot change them.")
K("how.ai.never", "एआय शिकायत स्वतः बंद करू शकत नाही. अधिकारी विभाग आणि तातडी बदलू शकतात आणि तक्रार सुटली असे नोंदवण्याचा निर्णय अधिकारी घेतात.",
  "एआई शिकायत अपने-आप बंद नहीं कर सकता। अधिकारी विभाग और तात्कालिकता बदल सकते हैं और शिकायत हल दर्ज करने का निर्णय अधिकारी लेते हैं।",
  "The AI cannot close a complaint by itself. Officers can change the department and the urgency, and an officer decides when a complaint is recorded as resolved.")

K("how.h.follow", "६. तक्रारीचा मागोवा घ्या", "6. शिकायत की स्थिति देखें", "6. Follow your complaint")
K("how.follow.0", "साइन-इन केल्यावर 'माझ्या तक्रारी' मध्ये प्रत्येक तक्रार, तिचा टप्पा आणि तारखा दिसतात.", "साइन-इन करने पर 'मेरी शिकायतें' में हर शिकायत, उसका चरण और तारीखें दिखती हैं।",
  "After you sign in, \"My complaints\" lists each complaint with its stage and dates.")
K("how.follow.1", "घंटेच्या चिन्हावर टप्पा बदलल्याच्या सूचना दिसतात.", "घंटी के चिह्न पर चरण बदलने की सूचनाएँ दिखती हैं।", "The bell shows a notice when a stage changes.")
K("how.follow.2", "ऑफलाइन असताना शेवटची लोड झालेली यादी दिसते.", "ऑफ़लाइन होने पर आख़िरी लोड हुई सूची दिखती है।", "When you are offline, the last list that loaded is shown.")

K("how.h.resolve", "७. निराकरण मान्य करा किंवा पुन्हा उघडा", "7. समाधान मानें या दोबारा खोलें", "7. Confirm or reopen")
K("how.resolve.0", "तक्रार 'निराकरण झाले' झाल्यावर ॲप विचारते: 'तुमची समस्या सुटली का?'", "शिकायत 'समाधान हो गया' होने पर ऐप पूछता है: 'क्या आपकी समस्या हल हो गई?'",
  "When a complaint reaches \"Resolved\" the app asks: \"Was your problem fixed?\"")
K("how.resolve.1", "'होय' म्हटल्यास तक्रारीचे निराकरण तुम्ही मान्य केले असे नोंदवले जाते.", "'हाँ' कहने पर दर्ज होता है कि आपने समाधान मान लिया।", "If you say yes, your confirmation is recorded.")
K("how.resolve.2", "'नाही' म्हटल्यास कारण सांगून तक्रार पुन्हा उघडता येते. पुन्हा उघडलेल्या तक्रारीची तातडी वाढते आणि दुसऱ्यांदा पुन्हा उघडल्यास ती वरिष्ठ तपासणीसाठी जाते.",
  "'नहीं' कहने पर कारण बताकर शिकायत दोबारा खोली जा सकती है। दोबारा खोली गई शिकायत की तात्कालिकता बढ़ती है और दूसरी बार खोलने पर वह वरिष्ठ जाँच के लिए जाती है।",
  "If you say no, you can reopen it with a reason. A reopened complaint is raised in urgency, and a second reopening sends it to senior review.")
K("how.sources", "ही माहिती सध्याच्या कोडवर आधारित आहे.", "यह जानकारी मौजूदा कोड पर आधारित है।", "This description is based on the current code of the service.")

PAGES["how-it-works"] = dict(title="how.title", desc="how.desc", h1="how.h1", toc=True, blocks=[
    ("p", "how.lead", "lead"),
    ("h2", "file", "how.h.file"), ("p", "how.file.intro"), ("ul", [f"how.file.{i}" for i in range(5)]),
    ("p", "how.file.warn"), ("p", "how.file.consent"), ("p", "how.file.ref"), ("p", "how.file.offline"),
    ("h2", "stages", "how.h.stages"), ("p", "how.stages.intro"), ("stages",), ("p", "how.stages.skip"),
    ("h2", "sensitive", "how.h.sens"), ("p", "how.sens.intro"), ("ul", [f"how.sens.{i}" for i in range(5)]), ("p", "how.sens.admin"),
    ("h2", "similar", "how.h.similar"), ("p", "how.similar.0"), ("p", "how.similar.1"), ("p", "how.similar.2"),
    ("h2", "ai", "how.h.ai"), ("p", "how.ai.intro"), ("ul", [f"how.ai.{i}" for i in range(3)]), ("p", "how.ai.rules"), ("p", "how.ai.never"),
    ("h2", "follow", "how.h.follow"), ("ul", [f"how.follow.{i}" for i in range(3)]),
    ("h2", "resolve", "how.h.resolve"), ("ul", [f"how.resolve.{i}" for i in range(3)]),
    ("p", "how.sources", "small"),
    ("emerg",),
])

# ---------------------------------------------------------------------------------------------------------------- HELP / FAQ
K("help.title", "मदत आणि सामान्य प्रश्न | शिकायत सारथी", "सहायता और सामान्य प्रश्न | शिकायत सारथी", "Help and FAQ | Shikayat Sarathi")
K("help.desc", "पासवर्ड, ठिकाण, फोटो, संदर्भ क्रमांक, टप्पे, लॉग आउट आणि सेटिंग्जबद्दल सामान्य प्रश्नांची उत्तरे.",
  "पासवर्ड, स्थान, फ़ोटो, संदर्भ क्रमांक, चरण, लॉग आउट और सेटिंग्स के बारे में सामान्य प्रश्नों के उत्तर।",
  "Answers about passwords, location, photos, reference numbers, stages, logging out and settings.")
K("help.h1", "मदत आणि सामान्य प्रश्न", "सहायता और सामान्य प्रश्न", "Help and FAQ")
K("help.lead", "प्रश्नावर दाबून उत्तर उघडा.", "उत्तर खोलने के लिए प्रश्न पर दबाएँ।", "Select a question to open the answer.")

FAQ = []   # (id, [question key, [answer block specs]])


def faq(n, q, *answers):
    """q = (mr, hi, en); answers = list of (mr, hi, en) paragraphs or ('ph', cfgkey, labelkey) or ('link', page, textkey)"""
    K(f"faq.{n}.q", *q)
    blocks = []
    for j, a in enumerate(answers):
        if a[0] == "ph" or a[0] == "link":
            blocks.append(a)
        else:
            K(f"faq.{n}.a{j}", *a)
            blocks.append(("p", f"faq.{n}.a{j}"))
    FAQ.append((n, blocks))


K("lbl.contact", "संपर्क (तपशील येथे दिला जाईल):", "संपर्क (विवरण यहाँ दिया जाएगा):", "Contact (details to be given here):")
K("lbl.hours", "अपेक्षित प्रतिसाद वेळ:", "अपेक्षित जवाब का समय:", "Expected response times:")
K("link.stagesdesc", "टप्प्यांचा अर्थ पाहा", "चरणों का अर्थ देखें", "See what the stages mean")
K("link.contactpage", "संपर्क आणि आणीबाणी पान", "संपर्क और आपात स्थिति पृष्ठ", "Contact and emergency page")
K("link.sensitivedesc", "संवेदनशील तक्रारींबद्दल वाचा", "संवेदनशील शिकायतों के बारे में पढ़ें", "Read about sensitive complaints")
K("link.privacypage", "गोपनीयता पान", "गोपनीयता पृष्ठ", "Privacy page")

faq("pw", ("मी पासवर्ड विसरलो/विसरले. काय करू?", "मैं पासवर्ड भूल गया/गई। क्या करूँ?", "I forgot my password. What can I do?"),
    ("या आवृत्तीत पासवर्ड स्वतः रीसेट करण्याची सोय नाही. तुम्ही तो स्वतः बदलू शकत नाही.", "इस संस्करण में पासवर्ड खुद रीसेट करने की सुविधा नहीं है। आप उसे खुद नहीं बदल सकते।",
     "This version has no way to reset a password yourself."),
    ("साइन-इन असताना पासवर्ड बदलता येतो (सेटिंग्ज > सुरक्षा). विसरलेला पासवर्ड बदलण्यासाठी टीमशी संपर्क साधा.", "साइन-इन होने पर पासवर्ड बदला जा सकता है (सेटिंग्स > सुरक्षा)। भूला हुआ पासवर्ड बदलवाने के लिए टीम से संपर्क करें।",
     "While you are signed in you can change it (Settings > Security). For a forgotten password, ask the team."),
    ("ph", "phone", "lbl.contact"), ("ph", "email", "lbl.contact"))
faq("loc", ("माझे ठिकाण का विचारले जाते?", "मेरी लोकेशन क्यों पूछी जाती है?", "Why is my location asked?"),
    ("अधिकाऱ्यांना समस्या नेमकी कुठे आहे ते कळावे म्हणून. ठिकाण देणे तुमच्या हातात आहे: फोनचे स्थान, नकाशावर पिन किंवा खूण लिहिणे.",
     "ताकि अधिकारी जान सकें कि समस्या ठीक कहाँ है। स्थान देना आपके हाथ में है: फ़ोन की लोकेशन, नक्शे पर पिन या पहचान-स्थान लिखना।",
     "So officers know exactly where the problem is. You choose how: your phone's location, a pin on the map, or a landmark in words."),
    ("संवेदनशील तक्रारीसाठी फक्त सुमारे १ किमी परिसराचे अंदाजे ठिकाण ठेवले जाते.", "संवेदनशील शिकायत के लिए केवल लगभग 1 किमी के क्षेत्र का अनुमानित स्थान रखा जाता है।",
     "For a sensitive complaint only an approximate area of about 1 km is kept."),
    ("link", "how-it-works#sensitive", "link.sensitivedesc"))
faq("gps", ("GPS कमकुवत असेल तर?", "GPS कमज़ोर हो तो?", "What if the GPS is weak?"),
    ("सिग्नल कमकुवत असल्यास ॲप सांगते: पिन अचूक जागी हलवा किंवा खूण लिहा. सुमारे ३० मीटरपेक्षा कमी अचूक रीडिंग (डीफॉल्ट सेटिंग) अनिश्चित म्हणून नोंदवले जाते.",
     "सिग्नल कमज़ोर होने पर ऐप कहता है: पिन को सही जगह ले जाएँ या पहचान-स्थान लिखें। लगभग 30 मीटर से कम सटीक रीडिंग (डिफ़ॉल्ट सेटिंग) अनिश्चित दर्ज होती है।",
     "When the signal is weak the app asks you to move the pin to the exact spot or add a landmark. A reading less accurate than about 30 metres (the default setting) is marked uncertain."),
    ("नकाशा लोड होण्यासाठी इंटरनेट लागते. अधिकारी ठिकाण तपासून दुरुस्त करू शकतात.", "नक्शा लोड होने के लिए इंटरनेट चाहिए। अधिकारी स्थान जाँचकर सुधार सकते हैं।",
     "The map needs the internet to load. Officers can check and correct the position."))
faq("photo", ("फोटोशिवाय तक्रार नोंदवता येते का?", "क्या बिना फ़ोटो के शिकायत दर्ज हो सकती है?", "Can I file without a photo?"),
    ("होय. फोटो पर्यायी आहे.", "हाँ। फ़ोटो वैकल्पिक है।", "Yes. A photo is optional."))
faq("addphoto", ("फोटो कसा जोडू?", "फ़ोटो कैसे जोड़ूँ?", "How do I add a photo?"),
    ("चॅटमधील कॅमेरा बटण किंवा जलद फॉर्ममधील 'फोटो जोडा' वापरा. एका तक्रारीला जास्तीत जास्त ३ फोटो आणि प्रत्येक फोटो ३ MB पर्यंत.",
     "चैट में कैमरा बटन या त्वरित फ़ॉर्म में 'फ़ोटो जोड़ें' का उपयोग करें। एक शिकायत में अधिकतम 3 फ़ोटो और हर फ़ोटो 3 MB तक।",
     "Use the camera button in the chat or \"Add photo\" in the Quick form. A complaint can have up to 3 photos, each up to 3 MB."),
    ("साठवलेल्या फोटोतून स्थानाची माहिती काढून टाकली जाते. तुम्ही ठिकाण दिले नसेल आणि फोटोत स्थान असेल तर ती माहिती ठिकाण ठरवायला वापरली जाऊ शकते.",
     "सहेजे गए फ़ोटो से स्थान की जानकारी हटा दी जाती है। आपने स्थान नहीं दिया हो और फ़ोटो में स्थान हो, तो वह जानकारी स्थान तय करने में उपयोग हो सकती है।",
     "Location data is removed from the saved copy of the photo. If you shared no place and the photo has one, that data may be used to place the complaint."))
faq("ref", ("संदर्भ क्रमांक म्हणजे काय?", "संदर्भ क्रमांक क्या है?", "What is a reference number?"),
    ("तक्रार नोंदवल्यावर मिळणारा क्रमांक. तो GRV- ने सुरू होतो. तक्रार शोधण्यासाठी आणि टीमशी बोलताना तो वापरा.",
     "शिकायत दर्ज होने पर मिलने वाला क्रमांक। वह GRV- से शुरू होता है। शिकायत ढूँढने और टीम से बात करते समय उसका उपयोग करें।",
     "The number you get when a complaint is registered. It starts with GRV-. Use it to find the complaint and when you talk to the team."))
faq("stages", ("टप्प्यांचा अर्थ काय?", "चरणों का क्या अर्थ है?", "What do the stages mean?"),
    ("तक्रार सहा टप्प्यांतून जाते: तक्रार नोंदवली, तक्रारीचे पुनरावलोकन, विभागाकडे पाठवली, चौकशी सुरू, निराकरण प्रक्रियेत, निराकरण झाले.",
     "शिकायत छह चरणों से गुज़रती है: शिकायत दर्ज हुई, शिकायत की समीक्षा, विभाग को भेजी गई, जाँच जारी, समाधान प्रक्रिया में, समाधान हो गया।",
     "A complaint goes through six stages: Complaint registered, Reviewed, Forwarded to department, Under investigation, Resolution in progress, Resolved."),
    ("link", "how-it-works#stages", "link.stagesdesc"))
faq("time", ("यायला किती वेळ लागेल?", "इसमें कितना समय लगेगा?", "How long will it take?"),
    ("ॲप कोणत्याही वेळेची हमी देत नाही. काही उत्तरांत सहाय्यक त्या प्रकारच्या तक्रारीचे 'नेहमीचे लक्ष्य: सुमारे काही दिवस' सांगतो आणि ते 'लक्ष्य आहे, हमी नाही' असे म्हणतो.",
     "ऐप किसी समय की गारंटी नहीं देता। कुछ उत्तरों में सहायक उस तरह की शिकायत का 'सामान्य लक्ष्य: लगभग कुछ दिन' बताता है और कहता है कि 'यह लक्ष्य है, गारंटी नहीं'।",
     "The app does not promise a time. In some answers the assistant gives a \"usual target\" in days for that type of complaint and says it is a target, not a guarantee."),
    ("ph", "responseTimes", "lbl.hours"))
faq("dept", ("चुकीच्या विभागाकडे गेली तर?", "गलत विभाग को चली गई तो?", "What if it went to the wrong department?"),
    ("विभाग तुम्ही स्वतः बदलू शकत नाही. विभागाचे अधिकारी विभाग आणि श्रेणी दुरुस्त करू शकतात. समस्या आणि ठिकाण स्पष्ट लिहा.",
     "विभाग आप खुद नहीं बदल सकते। विभाग के अधिकारी विभाग और श्रेणी सुधार सकते हैं। समस्या और स्थान साफ़ लिखें।",
     "You cannot change the department yourself. Officers can correct the department and category. Describe the problem and the place clearly."),
    ("तुमची मूळ तक्रार कधीही बदलली जात नाही.", "आपकी मूल शिकायत कभी बदली नहीं जाती।", "Your original complaint text is never changed."),
    ("ph", "phone", "lbl.contact"))
faq("logout", ("सर्व ठिकाणांहून लॉग आउट कसे करू?", "सभी जगह से लॉग आउट कैसे करूँ?", "How do I log out everywhere?"),
    ("ॲपमध्ये सेटिंग्ज > सुरक्षा येथे 'सर्व डिव्हाइसवरून लॉग आउट' दाबा. पासवर्ड बदलल्यावरही इतर सर्व डिव्हाइसवरून लॉग आउट होते.",
     "ऐप में सेटिंग्स > सुरक्षा में 'सभी डिवाइस से लॉग आउट' दबाएँ। पासवर्ड बदलने पर भी बाकी सभी डिवाइस से लॉग आउट हो जाता है।",
     "In the app, open Settings > Security and press \"Log out on all devices\". Changing your password also logs out every other device."))
faq("display", ("थीम, मोठा मजकूर आणि भाषा कशी बदलू?", "थीम, बड़े अक्षर और भाषा कैसे बदलूँ?", "How do I change the theme, large text or language?"),
    ("ॲपमध्ये सेटिंग्ज उघडा. 'भाषा' येथे मराठी, हिन्दी किंवा English निवडा; 'थीम' येथे आपोआप, फिकट किंवा गडद; तसेच 'मोठा मजकूर' आणि 'उच्च कॉन्ट्रास्ट' चालू/बंद करा.",
     "ऐप में सेटिंग्स खोलें। 'भाषा' में मराठी, हिन्दी या English चुनें; 'थीम' में अपने-आप, हल्की या गहरी; और 'बड़े अक्षर' तथा 'उच्च कंट्रास्ट' चालू/बंद करें।",
     "In the app, open Settings. Under \"Language\" choose Marathi, Hindi or English; under \"Theme\" choose Auto, Light or Dark; and switch \"Large text\" and \"High contrast\" on or off."),
    ("तुमची निवड या माहिती पानांवरही लागू होते.", "आपकी पसंद इन जानकारी पृष्ठों पर भी लागू होती है।", "Your choices also apply on these information pages."))
faq("offline", ("इंटरनेट नसताना ॲप चालते का?", "क्या इंटरनेट के बिना ऐप चलता है?", "Does the app work without internet?"),
    ("एकदा ऑनलाइन उघडल्यावर ॲप या फोनवरील प्रतीतून उघडते. साइन-इन, सहाय्यक आणि आवाज यांना इंटरनेट लागते. पाठवताना कनेक्शन गेले तर तक्रार फोनवर ठेवली जाऊन नंतर आपोआप पाठवली जाते.",
     "एक बार ऑनलाइन खोलने के बाद ऐप इस फ़ोन की प्रति से खुलता है। साइन-इन, सहायक और आवाज़ के लिए इंटरनेट चाहिए। भेजते समय कनेक्शन जाए तो शिकायत फ़ोन में रखकर बाद में अपने-आप भेजी जाती है।",
     "Once opened online, the app opens from a copy saved on this phone. Signing in, the assistant and voice need the internet. If the connection fails while you send, the complaint is kept on the phone and sent automatically later."))
faq("see", ("माझी तक्रार कोण पाहू शकते?", "मेरी शिकायत कौन देख सकता है?", "Who can see my complaint?"),
    ("तुम्ही, संबंधित विभागाचे अधिकारी आणि प्रशासक. तपशील गोपनीयता पानावर आहे.", "आप, संबंधित विभाग के अधिकारी और प्रशासक। विवरण गोपनीयता पृष्ठ पर है।",
     "You, the officers of the department, and administrators. Details are on the Privacy page."),
    ("link", "privacy", "link.privacypage"))

PAGES["help"] = dict(title="help.title", desc="help.desc", h1="help.h1", toc=False, blocks=[
    ("p", "help.lead", "lead"), ("faq", FAQ), ("emerg",), ("links", "about.more", ["contact", "how-it-works", "accessibility"]),
])

# ---------------------------------------------------------------------------------------------------------------- CONTACT
K("contact.title", "संपर्क आणि आणीबाणी | शिकायत सारथी", "संपर्क और आपात स्थिति | शिकायत सारथी", "Contact and emergency | Shikayat Sarathi")
K("contact.desc", "आणीबाणीत 112 वर कॉल करा. शिकायत सारथी टीमशी संपर्काचे तपशील.", "आपात स्थिति में 112 पर कॉल करें। शिकायत सारथी टीम से संपर्क का विवरण।",
  "In an emergency call 112. How to contact the Shikayat Sarathi team.")
K("contact.h1", "संपर्क आणि आणीबाणी", "संपर्क और आपात स्थिति", "Contact and emergency")
K("contact.h.emerg", "आणीबाणी", "आपात स्थिति", "Emergency")
K("contact.emerg.0", "जीवाला धोका असेल किंवा तात्काळ मदत हवी असेल तर 112 वर कॉल करा.", "जान को ख़तरा हो या तुरंत मदद चाहिए तो 112 पर कॉल करें।",
  "If life is in danger or you need help at once, call 112.")
K("contact.emerg.1", "हे ॲप आणीबाणी सेवा नाही. येथे नोंदवलेली तक्रार लगेच कोणाला कळेल याची हमी नाही.", "यह ऐप आपात सेवा नहीं है। यहाँ दर्ज शिकायत किसी तक तुरंत पहुँचेगी, इसकी गारंटी नहीं।",
  "This app is not an emergency service. A complaint filed here is not guaranteed to reach anyone at once.")
K("contact.h.team", "शिकायत सारथी टीमशी संपर्क", "शिकायत सारथी टीम से संपर्क", "Contact the Shikayat Sarathi team")
K("contact.team.note", "खालील तपशील अजून दिलेले नाहीत. ते टीम पुरवेल.", "नीचे दिया गया विवरण अभी उपलब्ध नहीं कराया गया है। टीम इसे उपलब्ध कराएगी।",
  "The details below have not been supplied yet. The team will supply them.")
K("lbl.phone", "फोन", "फ़ोन", "Phone")
K("lbl.email", "ई-मेल", "ई-मेल", "Email")
K("lbl.address", "पत्ता", "पता", "Postal address")
K("lbl.officehours", "कार्यालयीन वेळ", "कार्यालय का समय", "Office hours")
K("lbl.officer", "तक्रार निवारण अधिकारी (नाव)", "शिकायत निवारण अधिकारी (नाम)", "Grievance officer (name)")
K("lbl.officerrole", "तक्रार निवारण अधिकारी (पद)", "शिकायत निवारण अधिकारी (पद)", "Grievance officer (role)")
K("lbl.helplines", "इतर हेल्पलाइन क्रमांक (पोलीस, अग्निशमन, रुग्णवाहिका, बाल, महिला)", "अन्य हेल्पलाइन नंबर (पुलिस, दमकल, एम्बुलेंस, बाल, महिला)",
  "Other helpline numbers (police, fire, ambulance, child, women)")
K("contact.h.tip", "टीमशी बोलताना", "टीम से बात करते समय", "When you contact the team")
K("contact.tip", "तुमचा संदर्भ क्रमांक सांगा. पासवर्ड, OTP किंवा आधार क्रमांक कधीही सांगू नका.", "अपना संदर्भ क्रमांक बताएँ। पासवर्ड, OTP या आधार नंबर कभी न बताएँ।",
  "Give your reference number. Never give your password, an OTP or an Aadhaar number.")
PAGES["contact"] = dict(title="contact.title", desc="contact.desc", h1="contact.h1", toc=False, blocks=[
    ("h2", "emergency", "contact.h.emerg"), ("emerg", "big"), ("p", "contact.emerg.0"), ("p", "contact.emerg.1"),
    ("h2", "team", "contact.h.team"), ("p", "contact.team.note"),
    ("ph", "phone", "lbl.phone"), ("ph", "email", "lbl.email"), ("ph", "address", "lbl.address"), ("ph", "hours", "lbl.officehours"),
    ("ph", "officerName", "lbl.officer"), ("ph", "officerRole", "lbl.officerrole"), ("ph", "helplines", "lbl.helplines"),
    ("h2", "tip", "contact.h.tip"), ("p", "contact.tip"),
])

# ---------------------------------------------------------------------------------------------------------------- PRIVACY (DRAFT)
K("priv.title", "गोपनीयता (मसुदा) | शिकायत सारथी", "गोपनीयता (मसौदा) | शिकायत सारथी", "Privacy (draft) | Shikayat Sarathi")
K("priv.desc", "शिकायत सारथी कोणती माहिती गोळा करते, कशासाठी, कोण पाहू शकते आणि ब्राउझरमध्ये काय साठते. मसुदा.",
  "शिकायत सारथी कौन-सी जानकारी लेता है, किसलिए, कौन देख सकता है और ब्राउज़र में क्या रखा जाता है। मसौदा।",
  "What Shikayat Sarathi collects, why, who can see it and what is stored in your browser. Draft.")
K("priv.h1", "गोपनीयता", "गोपनीयता", "Privacy")
K("priv.lead", "या पानावर सध्याचे सॉफ्टवेअर प्रत्यक्षात कोणती माहिती वापरते ते सांगितले आहे. जे अजून ठरलेले नाही ते तसे स्पष्ट दाखवले आहे.",
  "इस पृष्ठ पर बताया गया है कि मौजूदा सॉफ़्टवेयर वास्तव में कौन-सी जानकारी उपयोग करता है। जो अभी तय नहीं है, वह साफ़ दिखाया गया है।",
  "This page says what the current software actually does with information. What is not decided yet is shown as such.")
K("priv.h.draft", "या मसुद्याबद्दल", "इस मसौदे के बारे में", "About this draft")
K("priv.draft.0", "हा मसुदा आहे. यात कायद्याचे कलम किंवा कायद्याचे पालन केल्याचे दावे नाहीत.", "यह मसौदा है। इसमें कानून की धाराएँ या कानून-पालन के दावे नहीं हैं।",
  "This is a draft. It contains no legal citations and no claims of legal compliance.")
K("priv.h.collect", "कोणती माहिती गोळा होते", "कौन-सी जानकारी ली जाती है", "What is collected")
for i, (mr, hi, en) in enumerate([
    ("खाते: वापरकर्तानाव, पूर्ण नाव (तुम्ही दिले तर), पासवर्ड (वाचता न येणाऱ्या स्वरूपात, हॅश), भूमिका. तुम्ही ई-मेल जोडला तर तोही; तो एकदा वापरायच्या कोडने तपासला जातो.",
     "खाता: उपयोगकर्ता नाम, पूरा नाम (यदि आप दें), पासवर्ड (न पढ़े जा सकने वाले रूप में, हैश), भूमिका। यदि आप ई-मेल जोड़ें तो वह भी; उसे एक-बार-वाले कोड से जाँचा जाता है।",
     "Account: username, full name (if you give one), password (stored as a hash, not readable), role. An email address if you add one; it is checked with a one-time code."),
    ("तक्रार: तुम्ही लिहिलेला किंवा बोललेला मजकूर (डेटाबेसमध्ये कूटबद्ध स्वरूपात), भाषा, तालुका, परिसर, खूण, प्रणालीने ठरवलेली श्रेणी, विभाग आणि तातडी, स्थिती आणि स्थिती बदलांचा इतिहास, अधिकाऱ्यांच्या नोंदी.",
     "शिकायत: आपका लिखा या बोला गया पाठ (डेटाबेस में कूटबद्ध रूप में), भाषा, तालुका, इलाका, पहचान-स्थान, प्रणाली द्वारा तय श्रेणी, विभाग और तात्कालिकता, स्थिति और स्थिति-बदलाव का इतिहास, अधिकारियों की टिप्पणियाँ।",
     "Complaint: the text you write or speak (stored encrypted in the database), language, taluka, locality, landmark, the category, department and urgency set by the system, status and the history of status changes, officers' notes."),
    ("ठिकाण: फोनचे स्थान किंवा तुम्ही ठेवलेली पिन, अचूकता, स्रोत आणि अधिकाऱ्यांनी केलेले बदल. संवेदनशील तक्रारीसाठी फक्त अंदाजे (सुमारे १ किमी) ठिकाण.",
     "स्थान: फ़ोन की लोकेशन या आपकी रखी पिन, सटीकता, स्रोत और अधिकारियों द्वारा किए बदलाव। संवेदनशील शिकायत के लिए केवल अनुमानित (लगभग 1 किमी) स्थान।",
     "Location: your phone's location or the pin you place, its accuracy and source, and changes made by officers. For a sensitive complaint only an approximate (about 1 km) position."),
    ("फोटो: स्थान आणि कॅमेरा माहिती काढून टाकल्यावर डेटाबेसमध्ये साठवले जातात; तसेच त्यांची एक ओळख-खूण आणि विश्लेषणाचा निकाल.",
     "फ़ोटो: स्थान और कैमरा जानकारी हटाने के बाद डेटाबेस में रखे जाते हैं; साथ में उनकी एक पहचान-छाप और विश्लेषण का नतीजा।",
     "Photos: stored in the database after location and camera data are removed, with a fingerprint of the image and the result of an automatic check."),
    ("आवाज: रेकॉर्डिंग मजकुरात बदलण्यासाठी पाठवली जाते. कोड रेकॉर्डिंग साठवत नाही.", "आवाज़: रिकॉर्डिंग को पाठ में बदलने के लिए भेजी जाती है। कोड रिकॉर्डिंग को सहेजता नहीं।",
     "Voice: the recording is sent to be turned into text. The code does not save the recording."),
    ("संमतीची नोंद: तक्रार पाठवताना (कारण, सूचनेची आवृत्ती, भाषा, वेळ).", "सहमति का रिकॉर्ड: शिकायत भेजते समय (उद्देश्य, नोटिस का संस्करण, भाषा, समय)।",
     "Consent record: when you send a complaint (purpose, notice version, language, time)."),
    ("अभिप्राय: निराकरणानंतर तुम्ही दिलेले तारे आणि टिप्पणी (असल्यास).", "प्रतिक्रिया: समाधान के बाद आपके दिए सितारे और टिप्पणी (यदि हो)।", "Feedback: stars and a comment you give after resolution, if any."),
    ("नोंदवही: प्रणालीतील कृतींची नोंद (कोणी, काय, केव्हा). अधिकाऱ्याने संवेदनशील तक्रार उघडली तर त्याची वेगळी नोंद होते.",
     "लॉग: प्रणाली में हुई कार्रवाइयों का रिकॉर्ड (किसने, क्या, कब)। अधिकारी संवेदनशील शिकायत खोले तो उसका अलग रिकॉर्ड बनता है।",
     "Logs: a record of actions in the system (who, what, when). When staff open a sensitive complaint, that is logged separately."),
    ("नेटवर्क पत्ता (IP): एका पत्त्यावरून किती विनंत्या येऊ शकतात ते मर्यादित करण्यासाठी वापरला जातो.", "नेटवर्क पता (IP): एक पते से कितने अनुरोध आ सकते हैं, यह सीमित करने के लिए उपयोग होता है।",
     "Network address (IP): used to limit how many requests one address can make."),
]):
    K(f"priv.collect.{i}", mr, hi, en)
K("priv.h.why", "कशासाठी वापरली जाते", "किसलिए उपयोग होती है", "What it is used for")
for i, (mr, hi, en) in enumerate([
    ("तक्रार नोंदवणे, योग्य विभागाकडे देणे, तिचा मागोवा घेणे आणि तुम्हाला स्थिती दाखवणे.", "शिकायत दर्ज करना, सही विभाग को देना, उसका पीछा करना और आपको स्थिति दिखाना।",
     "To register a complaint, assign it to a department, follow it and show you its status."),
    ("संवेदनशील तक्रारींचे संरक्षण करणे आणि मिळत्याजुळत्या तक्रारी ओळखणे (संवेदनशील तक्रारी वगळून).", "संवेदनशील शिकायतों की सुरक्षा करना और मिलती-जुलती शिकायतें पहचानना (संवेदनशील को छोड़कर)।",
     "To protect sensitive complaints and to find similar complaints (sensitive ones are left out)."),
    ("अधिकाऱ्यांनी केलेल्या दुरुस्त्यांमधून पुढील तक्रारींचे मार्गदर्शन सुधारणे; संवेदनशील किंवा ओळख लपवलेल्या तक्रारींचा मजकूर यासाठी ठेवला जात नाही.",
     "अधिकारियों के सुधारों से आगे की शिकायतों का मार्ग-निर्धारण बेहतर करना; संवेदनशील या पहचान छिपी शिकायतों का पाठ इसके लिए नहीं रखा जाता।",
     "To improve how later complaints are routed, from corrections made by officers; the text of sensitive or identity-hidden complaints is not kept for this."),
    ("सुरक्षा: साइन-इन प्रयत्नांवर मर्यादा, सत्र संपवणे आणि गैरवापर तपासणे.", "सुरक्षा: साइन-इन कोशिशों पर सीमा, सत्र समाप्त करना और दुरुपयोग की जाँच।",
     "Security: limiting sign-in attempts, ending sessions and checking for abuse."),
]):
    K(f"priv.why.{i}", mr, hi, en)
K("priv.h.who", "कोण काय पाहू शकते", "कौन क्या देख सकता है", "Who can see what")
K("priv.who.0", "तुम्ही: फक्त तुमच्या स्वतःच्या तक्रारी. दुसऱ्याचा संदर्भ क्रमांक वापरल्यास 'सापडले नाही' असे येते.", "आप: केवल अपनी शिकायतें। किसी और का संदर्भ क्रमांक डालने पर 'नहीं मिला' आता है।",
  "You: only your own complaints. Another person's reference number returns \"not found\".")
K('priv.who.1', 'विभागाचे अधिकारी: त्यांच्या स्वतःच्या विभागाच्या तक्रारी. संवेदनशील तक्रारीत तुमचे नाव, वापरकर्तानाव आणि अचूक ठिकाण त्यांना दिसत नाही. तुम्ही तक्रारीत किंवा चॅटमध्ये स्वतः लिहिलेले (नाव किंवा पत्ताही) त्यांना जसेच्या तसे दिसते.', 'विभाग के अधिकारी: अपने विभाग की शिकायतें। संवेदनशील शिकायत में आपका नाम, उपयोगकर्ता नाम और सटीक स्थान उन्हें नहीं दिखता। आपने शिकायत या चैट में स्वयं जो लिखा है (नाम या पता भी), वह उन्हें जैसा का तैसा दिखता है।', 'Officers of a department: complaints of their own department. For a sensitive complaint they do not see your name, username or exact location. Anything you wrote yourself in the complaint or chat, including a name or address, is shown to them as written.')
K("priv.who.2", "प्रशासक: सर्व तक्रारी, संवेदनशील तक्रारींचा मजकूरही.", "प्रशासक: सभी शिकायतें, संवेदनशील शिकायतों का पाठ भी।", "Administrators: all complaints, including the text of sensitive complaints.")
K("priv.who.3", "इतर नागरिक: मिळत्याजुळत्या तक्रारींमध्ये श्रेणी, विभाग आणि अहवालांची संख्या; तुमची ओळख नाही.", "अन्य नागरिक: मिलती-जुलती शिकायतों में श्रेणी, विभाग और रिपोर्टों की संख्या; आपकी पहचान नहीं।",
  "Other citizens: in similar complaints, the category, department and number of reports; not your identity.")
K("priv.public",
  "सार्वजनिक नकाशा आणि खुली माहिती (ऐच्छिक, मूळ स्थितीत बंद): ऑपरेटरने हे सुरू केल्यास कोणीही साइन-इन न करता तक्रारींची संख्या पाहू आणि डाउनलोड करू शकतो: श्रेणी आणि तालुक्यानुसार, तसेच सुमारे १ किमी रुंदीच्या चौकोनांच्या नकाशावर. प्रणालीने संवेदनशील म्हणून नोंदवलेल्या किंवा ओळख लपवलेल्या तक्रारी यात धरल्या जात नाहीत. यात संदर्भ क्रमांक, तक्रारीचा मजकूर, नावे, फोटो, परिसराचे नाव, अचूक ठिकाण किंवा वेळेची नोंद नसते, आकडे भारतीय वेळेनुसार पूर्ण झालेल्या कॅलेंडर महिन्यांचे असतात (ऑपरेटर चालू महिना जोडू शकतो), आणि मूळ स्थितीत एखाद्या महिन्यात ५ पेक्षा कमी तक्रारी असलेला गट त्या महिन्यासाठी मोजला जात नाही. तरीही ही माहिती पूर्णपणे निनावी असल्याची हमी नाही.",
  "सार्वजनिक नक्शा और खुला डेटा (वैकल्पिक, मूल रूप से बंद): ऑपरेटर इसे चालू करे तो कोई भी बिना साइन-इन किए शिकायतों की संख्या देख और डाउनलोड कर सकता है: श्रेणी और तालुका के अनुसार, और लगभग 1 किमी चौड़े खानों वाले नक्शे पर। प्रणाली द्वारा संवेदनशील मानी गई या पहचान छिपी शिकायतें इसमें नहीं गिनी जातीं। इसमें संदर्भ क्रमांक, शिकायत का पाठ, नाम, फ़ोटो, इलाके का नाम, सटीक स्थान या समय की जानकारी नहीं होती, आँकड़े भारतीय समय के अनुसार पूरे हो चुके कैलेंडर महीनों के होते हैं (ऑपरेटर चालू महीना जोड़ सकता है), और मूल रूप से किसी महीने में 5 से कम शिकायतों वाला समूह उस महीने के लिए नहीं गिना जाता। फिर भी यह डेटा पूरी तरह गुमनाम होने की गारंटी नहीं है।",
  "Public map and open data (optional, off by default): if the operator switches this on, anyone can view and download numbers of complaints without signing in, by category and taluka and on a map of squares about 1 km wide. Complaints that the system has marked sensitive or identity-hidden are left out. There are no reference numbers, complaint text, names, photos, locality names, exact locations or timestamps, The figures cover completed calendar months in India time (the operator can add the current month), and by default a group with fewer than 5 complaints in a month is not counted for that month. Even so, the data is not guaranteed to be fully anonymous.")
K("priv.h.sens", "संवेदनशील तक्रारी", "संवेदनशील शिकायतें", "Sensitive complaints")
K('priv.sens.0', 'संवेदनशील तक्रारीत नाव, वापरकर्तानाव आणि अचूक ठिकाण अधिकारी, इतर नागरिक आणि अनोळखी लोकांपासून दूर ठेवले जाते आणि ती मिळत्याजुळत्या तक्रारींशी जोडली जात नाही. पण तक्रारीत किंवा चॅटमध्ये तुम्ही स्वतः लिहिलेले नाव किंवा पत्ता अधिकाऱ्यांना दिसतो.', 'संवेदनशील शिकायत में नाम, उपयोगकर्ता नाम और सटीक स्थान अधिकारियों, अन्य नागरिकों और अनजान लोगों से दूर रखा जाता है और उसे मिलती-जुलती शिकायतों से नहीं जोड़ा जाता। पर शिकायत या चैट में आपका खुद लिखा नाम या पता अधिकारियों को दिखता है।', 'In a sensitive complaint the name, username and exact location are kept from officers, other citizens and anonymous visitors, and it is not matched with similar complaints. A name or address that you wrote yourself in the complaint or chat is still visible to officers.')
K("priv.sens.1", "संवेदनशील तक्रारींचा मजकूर बाहेरच्या एआय सेवांना जातो का, हे अजून तपासलेले नाही.", "संवेदनशील शिकायतों का पाठ बाहरी एआई सेवाओं को जाता है या नहीं, यह अभी जाँचा नहीं गया है।",
  "Whether the text of sensitive complaints is sent to outside AI services has not been checked yet.")
K("lbl.sensproc", "टीमकडून पुष्टी:", "टीम द्वारा पुष्टि:", "To be confirmed by the team:")
K("priv.h.out", "सॉफ्टवेअर कोणत्या बाहेरच्या सेवांना कॉल करू शकते", "सॉफ़्टवेयर किन बाहरी सेवाओं को कॉल कर सकता है", "Outside services the software can call")
K("priv.out.intro", "ऑपरेटरने सुरू केल्यास किंवा कळ दिल्यास सॉफ्टवेअर खालील सेवांना कॉल करू शकते. या सेवेत कोणत्या प्रत्यक्ष सुरू आहेत ते अजून ठरलेले नाही.",
  "ऑपरेटर द्वारा चालू करने या कुंजी देने पर सॉफ़्टवेयर नीचे दी सेवाओं को कॉल कर सकता है। इस सेवा में कौन-सी वास्तव में चालू हैं, यह अभी तय नहीं है।",
  "When the operator switches them on or supplies a key, the software can call the services below. Which of them are actually in use in this service is not decided yet.")
for i, (mr, hi, en) in enumerate([
    ("Sarvam AI: चॅट आणि तक्रार समजून घेणे, भाषांतर, बोलणे मजकुरात आणि मजकूर आवाजात बदलणे.", "Sarvam AI: चैट और शिकायत समझना, अनुवाद, बोली से पाठ और पाठ से आवाज़।",
     "Sarvam AI: the chat and understanding a complaint, translation, speech to text and text to speech."),
    ("OpenStreetMap (Nominatim): ठिकाणाच्या सूचना आणि खूण शोध; यासाठी निर्देशांक किंवा शोध शब्द सर्व्हरवरून पाठवले जातात.", "OpenStreetMap (Nominatim): स्थान सुझाव और पहचान-स्थान खोज; इसके लिए निर्देशांक या खोज शब्द सर्वर से भेजे जाते हैं।",
     "OpenStreetMap (Nominatim): place suggestions and landmark search; coordinates or search words are sent from the server."),
    ("OpenStreetMap नकाशा तुकडे: नकाशा दिसताना तुमचा ब्राउझर थेट ते मागवतो, त्यामुळे त्यांना तुमचा IP आणि पाहिलेला भाग कळतो. ऑपरेटरने सॅटेलाइट नकाशा सेवा दिली असेल तर तिलाही.",
     "OpenStreetMap नक्शे के टुकड़े: नक्शा दिखते समय आपका ब्राउज़र उन्हें सीधे माँगता है, इसलिए उन्हें आपका IP और देखा गया क्षेत्र पता चलता है। ऑपरेटर ने सैटेलाइट नक्शा सेवा दी हो तो उसे भी।",
     "OpenStreetMap map tiles: while a map is shown your browser requests them directly, so they learn your IP and the area viewed. The same holds for a satellite map service if the operator sets one."),
    ("Langfuse (निरीक्षण): फोन, ई-मेल, आधार क्रमांक, तक्रारीचा मजकूर आणि नावे काढून टाकून ट्रेस पाठवले जातात.", "Langfuse (निगरानी): फ़ोन, ई-मेल, आधार नंबर, शिकायत का पाठ और नाम हटाकर ट्रेस भेजे जाते हैं।",
     "Langfuse (monitoring): traces are sent after phone numbers, emails, Aadhaar numbers, complaint text and names are removed."),
    ("एम्बेडिंग सेवा (ऑपरेटरने दिल्यास): मिळत्याजुळत्या तक्रारी शोधण्यासाठी मजकूर पाठवला जाऊ शकतो.", "एम्बेडिंग सेवा (ऑपरेटर दे तो): मिलती-जुलती शिकायतें खोजने के लिए पाठ भेजा जा सकता है।",
     "An embeddings service (if the operator sets one): text can be sent to find similar complaints."),
    ("ई-मेल सेवा (SMTP, ऑपरेटरने दिल्यास): एकदा वापरायचे कोड पाठवण्यासाठी.", "ई-मेल सेवा (SMTP, ऑपरेटर दे तो): एक-बार-वाले कोड भेजने के लिए।", "An email service (SMTP, if the operator sets one): to send one-time codes."),
]):
    K(f"priv.out.{i}", mr, hi, en)
K("lbl.procs", "या सेवेत प्रत्यक्ष सुरू असलेल्या बाहेरच्या सेवा:", "इस सेवा में वास्तव में चालू बाहरी सेवाएँ:", "Outside services actually in use in this service:")
K("priv.out.fonts", "Google Fonts आता वापरले जात नाही; अक्षरे आपल्या सर्व्हरवरून येतात. विश्लेषण किंवा ट्रॅकिंग नाही.", "Google Fonts अब उपयोग में नहीं है; अक्षर हमारे सर्वर से आते हैं। कोई विश्लेषण या ट्रैकिंग नहीं।",
  "Google Fonts is no longer used; the fonts come from our own server. There is no analytics or tracking.")
K("priv.h.browser", "तुमच्या ब्राउझरमध्ये काय साठते", "आपके ब्राउज़र में क्या रखा जाता है", "What is stored in your browser")
K("priv.browser.intro", "ॲप कुकीज वापरत नाही. ते या गोष्टी तुमच्या ब्राउझरच्या स्थानिक साठवणीत ठेवते:", "ऐप कुकीज़ का उपयोग नहीं करता। वह ये चीज़ें आपके ब्राउज़र के स्थानीय भंडार में रखता है:",
  "The app does not use cookies. It keeps these items in your browser's local storage:")
K("th.key", "नाव", "नाम", "Name")
K("th.what", "काय ठेवते", "क्या रखता है", "What it holds")
K("th.when", "केव्हा काढले जाते", "कब हटाया जाता है", "When it is removed")
STORE = [
    ("ss_tok", ("साइन-इन ओळख (सत्र टोकन)", "साइन-इन पहचान (सत्र टोकन)", "Your sign-in token"), ("लॉग आउट केल्यावर", "लॉग आउट करने पर", "When you log out")),
    ("ss_user", ("साइन-इन फॉर्म आधीच भरण्यासाठी वापरकर्तानाव", "साइन-इन फ़ॉर्म पहले से भरने के लिए उपयोगकर्ता नाम", "Username, to pre-fill the sign-in form"), ("लॉग आउट केल्यावर", "लॉग आउट करने पर", "When you log out")),
    ("ss_exp", ("सत्र संपल्याची नोंद: वापरकर्तानाव आणि तुम्ही त्या वेळी लिहीत असलेला संदेश", "सत्र समाप्त होने का नोट: उपयोगकर्ता नाम और उस समय लिखा जा रहा संदेश", "A note that your session ended: username and the message you were writing"), ("पुन्हा साइन-इन किंवा लॉग आउट केल्यावर", "फिर साइन-इन या लॉग आउट करने पर", "When you sign in again or log out")),
    ("ss_lang", ("भाषा", "भाषा", "Language"), ("तुम्ही बदलेपर्यंत राहते", "आपके बदलने तक रहता है", "Stays until you change it")),
    ("ss_theme", ("थीम (फिकट किंवा गडद; नसेल तर आपोआप)", "थीम (हल्की या गहरी; न हो तो अपने-आप)", "Theme (light or dark; absent means automatic)"), ("तुम्ही बदलेपर्यंत राहते", "आपके बदलने तक रहता है", "Stays until you change it")),
    ("ss_a11y", ("मोठा मजकूर आणि उच्च कॉन्ट्रास्ट चालू/बंद", "बड़े अक्षर और उच्च कंट्रास्ट चालू/बंद", "Large text and high contrast on/off"), ("तुम्ही बदलेपर्यंत राहते", "आपके बदलने तक रहता है", "Stays until you change it")),
    ("ss_seen", ("सूचना शेवटच्या वेळी केव्हा पाहिल्या त्याची वेळ", "सूचनाएँ आख़िरी बार कब देखीं उसका समय", "When you last opened the notices"), ("तुम्ही बदलेपर्यंत राहते", "आपके बदलने तक रहता है", "Stays until you change it")),
    ("ss_chat:<id>", ("तुमचा चॅट मसुदा आणि अलीकडील संदेश (<id> म्हणजे तुमच्या खात्याचा क्रमांक)", "आपका चैट मसौदा और हाल के संदेश (<id> यानी आपके खाते की संख्या)", "Your chat draft and recent messages (<id> is your account number)"), ("तक्रार पाठवल्यावर किंवा लॉग आउट केल्यावर", "शिकायत भेजने या लॉग आउट करने पर", "When the complaint is sent or you log out")),
    ("ss_qf:<id>", ("जलद फॉर्मचा मसुदा", "त्वरित फ़ॉर्म का मसौदा", "Your Quick form draft"), ("मसुदा परत भरल्यावर किंवा लॉग आउट केल्यावर", "मसौदा वापस भरने या लॉग आउट करने पर", "When it is restored or you log out")),
    ("ss_pend:<id>", ("कनेक्शन नसताना पाठवलेल्या तक्रारी, पाठवल्या जाईपर्यंत", "कनेक्शन न होने पर भेजी शिकायतें, भेजे जाने तक", "Complaints queued while offline, until they are sent"), ("पाठवल्यावर", "भेजे जाने पर", "When they are sent")),
]
for key, w, rem in STORE:
    K(f"store.{key}.w", *w)
    K(f"store.{key}.r", *rem)
K("priv.browser.cache", "तसेच ॲपच्या फाइल आणि तुम्ही पाहिलेली माहिती पाने ब्राउझरच्या कॅशेमध्ये (ऑफलाइन चालण्यासाठी) ठेवली जातात. तक्रारींबद्दलची माहिती (API) कधीही कॅशे केली जात नाही.",
  "ऐप की फ़ाइलें और आपके देखे जानकारी पृष्ठ ब्राउज़र के कैश में (ऑफ़लाइन चलने के लिए) रखे जाते हैं। शिकायतों की जानकारी (API) कभी कैश नहीं की जाती।",
  "The app's files and the information pages you visited are also kept in the browser cache (so they work offline). Data about complaints (the API) is never cached.")
K("priv.browser.staff", "अधिकारी/प्रशासकाचे साइन-इन पान टॅब बंद होईपर्यंत sessionStorage मध्ये gr_staff_token_* ठेवते.", "अधिकारी/प्रशासक का साइन-इन पृष्ठ टैब बंद होने तक sessionStorage में gr_staff_token_* रखता है।",
  "The staff sign-in page keeps gr_staff_token_* in sessionStorage until the tab is closed.")
K("priv.h.sec", "प्रत्यक्षात असलेले सुरक्षा उपाय", "वास्तव में मौजूद सुरक्षा उपाय", "Security measures that exist")
for i, (mr, hi, en) in enumerate([
    ("पासवर्ड हॅश करून साठवले जातात; तक्रारीचा मजकूर डेटाबेसमध्ये कूटबद्ध असतो.", "पासवर्ड हैश करके रखे जाते हैं; शिकायत का पाठ डेटाबेस में कूटबद्ध रहता है।", "Passwords are stored as hashes; complaint text is encrypted in the database."),
    ("चुकीच्या पासवर्डच्या अनेक प्रयत्नांनंतर त्या वापरकर्तानावासाठी तात्पुरता विलंब आणि विनंत्यांवर मर्यादा.", "गलत पासवर्ड की कई कोशिशों के बाद उस उपयोगकर्ता नाम के लिए अस्थायी देरी और अनुरोधों पर सीमा।", "A temporary delay after repeated wrong passwords, and limits on the number of requests."),
    ("तुम्ही एका डिव्हाइसवरून किंवा सर्व डिव्हाइसवरून लॉग आउट करू शकता; पासवर्ड बदलल्यावर जुने सत्र संपतात.", "आप एक डिवाइस या सभी डिवाइस से लॉग आउट कर सकते हैं; पासवर्ड बदलने पर पुराने सत्र समाप्त हो जाते हैं।", "You can log out on one device or on all devices; changing the password ends old sessions."),
    ("अपलोड केलेले फोटो आशय, आकार आणि पिक्सेल संख्येवरून तपासले जातात, पुन्हा तयार केले जातात (स्थान माहितीशिवाय) आणि फक्त अधिकृत विनंतीतूनच दिले जातात.", "अपलोड किए फ़ोटो सामग्री, आकार और पिक्सेल संख्या से जाँचे जाते हैं, दोबारा बनाए जाते हैं (स्थान जानकारी के बिना) और केवल अधिकृत अनुरोध पर ही दिए जाते हैं।", "Uploaded photos are checked by content, size and pixel count, re-encoded without location data, and served only through an authorised request."),
    ("भूमिका आणि विभागानुसार प्रवेश मर्यादा.", "भूमिका और विभाग के अनुसार पहुँच की सीमा।", "Access is limited by role and department."),
    ("संवेदनशील तक्रारी उघडल्याची नोंद ठेवली जाते.", "संवेदनशील शिकायतें खोलने का रिकॉर्ड रखा जाता है।", "Opening a sensitive complaint is logged."),
]):
    K(f"priv.sec.{i}", mr, hi, en)
K("priv.sec.note", "या सूचीचा अर्थ कोणतेही प्रमाणपत्र किंवा संपूर्ण सुरक्षेची हमी असा नाही.", "इस सूची का अर्थ कोई प्रमाणपत्र या पूरी सुरक्षा की गारंटी नहीं है।", "This list is not a certification and not a guarantee of complete security.")
K("priv.h.rights", "तुमचे हक्क आणि विनंती कशी करावी", "आपके अधिकार और अनुरोध कैसे करें", "Your rights and how to ask")
K('priv.rights.0', 'तुमची सर्व माहिती पाहण्यासाठी किंवा दुरुस्त करण्यासाठी ॲपमध्ये बटण नाही. खाते हटवण्याचे बटण चालकाने सुरू केले असेल तरच प्रोफाइलमध्ये दिसते. नाव प्रोफाइलमध्ये बदलता येते आणि पासवर्ड बदलता येतो.', 'अपनी पूरी जानकारी देखने या सुधारने के लिए ऐप में बटन नहीं है। खाता हटाने का बटन संचालक के चालू करने पर ही प्रोफ़ाइल में दिखता है। नाम प्रोफ़ाइल में बदला जा सकता है और पासवर्ड भी।', 'The app has no button to see or correct all your data. A button to delete your account appears in Profile only if the operator has switched it on. You can change your name in Profile and change your password.')
K("lbl.rights", "हक्कांसाठी विनंती कशी करावी:", "अधिकारों के लिए अनुरोध कैसे करें:", "How to make a request about your data:")
K("priv.h.retention", "माहिती किती काळ ठेवली जाते आणि कशी हटवली जाते", "जानकारी कितने समय रखी जाती है और कैसे हटाई जाती है", "Retention and deletion")
K("priv.retention.0", "हे अजून ठरलेले नाही. टीमने ते द्यायचे आहे.", "यह अभी तय नहीं है। टीम को यह देना है।", "This is not decided yet. The team must supply it.")
K("lbl.retention", "माहिती ठेवण्याचा कालावधी:", "जानकारी रखने की अवधि:", "How long data is kept:")
K("priv.h.contact", "गोपनीयता संपर्क", "गोपनीयता संपर्क", "Privacy contact")
K("lbl.privcontact", "गोपनीयता संपर्क:", "गोपनीयता संपर्क:", "Privacy contact:")
K("priv.h.entity", "जबाबदार संस्था", "ज़िम्मेदार संस्था", "Who is responsible")

K('priv.collect.9', 'चॅटमधील तुमचे स्वतःचे शब्द: चॅटमधून तक्रार नोंदवल्यास, त्या चॅटमध्ये तुम्ही टाइप केलेले किंवा बोललेले संदेश तक्रारीसोबत साठवले जातात (जास्तीत जास्त 6,000 अक्षरे, डेटाबेसमध्ये कूटबद्ध). हे तुम्ही निश्चित केलेल्या सारांशापेक्षा वेगळे आहे. सॉफ्टवेअरला ओळखू आलेले ई-मेल पत्ते, फोन क्रमांक आणि 12 अंकी क्रमांक आधी काढले जातात; नावे आणि पत्ते काढले जात नाहीत.', 'चैट में आपके अपने शब्द: चैट से शिकायत दर्ज करने पर उस चैट में आपके टाइप किए या बोले गए संदेश शिकायत के साथ रखे जाते हैं (अधिकतम 6,000 अक्षर, डेटाबेस में एन्क्रिप्टेड)। यह आपके पुष्टि किए सारांश से अलग है। सॉफ़्टवेयर द्वारा पहचाने गए ई-मेल पते, फ़ोन नंबर और 12 अंकों वाले नंबर पहले हटा दिए जाते हैं; नाम और पते नहीं हटाए जाते।', 'Your own chat words: when you file a complaint through the chat, the messages you typed or dictated in that chat are saved with it (up to 6,000 characters, encrypted in the database). This is separate from the summary you confirm. Email addresses, phone numbers and 12-digit numbers that the software recognises are removed first; names and addresses are not removed.')
K('priv.who.4', 'साठवलेले चॅट शब्द: तक्रारीच्या विभागाचे (दुसरा विभाग जोडला असल्यास त्याचेही) अधिकारी आणि प्रशासक ते वाचू शकतात, संवेदनशील तक्रारीतही. क्षेत्र कर्मचाऱ्यांना ते दाखवले जात नाहीत. ही साठवलेली प्रत AI मॉडेलकडे पाठवली जात नाही; मात्र तुम्ही टाइप करत असताना संदेशांवर चॅट मॉडेल प्रक्रिया करू शकते.', 'रखे गए चैट शब्द: शिकायत के विभाग (दूसरा विभाग जुड़ा हो तो उसके भी) के अधिकारी और प्रशासक इन्हें पढ़ सकते हैं, संवेदनशील शिकायत में भी। फ़ील्ड कर्मचारियों को ये नहीं दिखाए जाते। यह रखी गई प्रति किसी AI मॉडल को नहीं भेजी जाती; पर आपके टाइप करते समय चैट मॉडल इन संदेशों को प्रोसेस कर सकता है।', "Saved chat words: officers of the complaint's department (and of a second department, if one is added) and administrators can read them, also for sensitive complaints. Field workers are not shown them. The saved copy is not sent to an AI model, although the chat model may process the messages while you type.")
K('priv.erase.0', 'साठवलेले चॅट शब्द तक्रारीच्या मजकुरासोबत दोन प्रकारे पुसले जातात: तुम्ही खाते हटवता तेव्हा (हे बटण चालकाने सुरू केले असेल तरच प्रोफाइलमध्ये दिसते आणि एकही तक्रार उघडी नसेल तेव्हाच चालते), किंवा ठेवण्याचा कालावधी ठरवून चालक स्क्रिप्ट चालवतो तेव्हा, त्या कालावधीपेक्षा जुन्या बंद तक्रारींसाठी. ही स्क्रिप्ट आपोआप चालत नाही.', 'रखे गए चैट शब्द शिकायत के पाठ के साथ दो तरह से मिटाए जाते हैं: जब आप खाता हटाते हैं (यह बटन संचालक के चालू करने पर ही प्रोफ़ाइल में दिखता है और कोई शिकायत खुली न होने पर ही चलता है), या जब संचालक रखने की अवधि तय करके स्क्रिप्ट चलाता है, उस अवधि से पुरानी बंद शिकायतों के लिए। यह स्क्रिप्ट अपने-आप नहीं चलती।', 'Saved chat words are erased together with the complaint text in two ways: when you delete your account (the button appears in Profile only if the operator has switched it on, and works only when you have no open complaint), or when the operator runs the retention script with a retention period set, for closed complaints older than that period. Nothing runs the script automatically.')
K('priv.erase.1', 'पुसणे डेटाबेसचे बॅकअप, सर्व्हर लॉग किंवा बाहेरच्या सेवांकडे आधीच पाठवलेल्या माहितीपर्यंत पोहोचत नाही.', 'मिटाना डेटाबेस के बैकअप, सर्वर लॉग या बाहरी सेवाओं को पहले भेजी गई जानकारी तक नहीं पहुँचता।', 'Erasing does not reach database backups, server logs or data already sent to outside services.')

PAGES["privacy"] = dict(title="priv.title", desc="priv.desc", h1="priv.h1", toc=True, draft=True, blocks=[
    ("p", "priv.lead", "lead"),
    ("h2", "draft", "priv.h.draft"), ("p", "priv.draft.0"), ("ph", "lastReviewed", "reviewed"),
    ("h2", "responsible", "priv.h.entity"), ("ph", "entity", "entity"),
    ("h2", "collect", "priv.h.collect"), ("ul", [f"priv.collect.{i}" for i in range(10)]),
    ("h2", "use", "priv.h.why"), ("ul", [f"priv.why.{i}" for i in range(4)]),
    ("h2", "access", "priv.h.who"), ("ul", [f"priv.who.{i}" for i in range(5)]), ("p", "priv.public"),
    ("h2", "sensitive", "priv.h.sens"), ("p", "priv.sens.0"), ("p", "priv.sens.1"), ("ph", "sensitiveProcessors", "lbl.sensproc"),
    ("h2", "services", "priv.h.out"), ("p", "priv.out.intro"), ("ul", [f"priv.out.{i}" for i in range(6)]),
    ("ph", "processors", "lbl.procs"), ("p", "priv.out.fonts"),
    ("h2", "browser", "priv.h.browser"), ("p", "priv.browser.intro"), ("storetable",), ("p", "priv.browser.cache"), ("p", "priv.browser.staff"),
    ("h2", "security", "priv.h.sec"), ("ul", [f"priv.sec.{i}" for i in range(6)]), ("p", "priv.sec.note"),
    ("h2", "rights", "priv.h.rights"), ("p", "priv.rights.0"), ("ph", "rightsContact", "lbl.rights"),
    ("h2", "retention", "priv.h.retention"), ("p", "priv.retention.0"), ("ph", "retention", "lbl.retention"), ("p", "priv.erase.0"), ("p", "priv.erase.1"),
    ("h2", "contact", "priv.h.contact"), ("ph", "privacyContact", "lbl.privcontact"),
])

# ---------------------------------------------------------------------------------------------------------------- TERMS (DRAFT)
K("terms.title", "वापराच्या अटी (मसुदा) | शिकायत सारथी", "उपयोग की शर्तें (मसौदा) | शिकायत सारथी", "Terms of use (draft) | Shikayat Sarathi")
K("terms.desc", "शिकायत सारथी वापरण्याच्या अटींचा मसुदा: कोण वापरू शकतो, योग्य वापर, हमी नसलेल्या गोष्टी आणि खात्याची जबाबदारी.",
  "शिकायत सारथी के उपयोग की शर्तों का मसौदा: कौन उपयोग कर सकता है, उचित उपयोग, जिनकी गारंटी नहीं और खाते की ज़िम्मेदारी।",
  "A draft of the terms for using Shikayat Sarathi: who may use it, acceptable use, what is not guaranteed and account responsibility.")
K("terms.h1", "वापराच्या अटी", "उपयोग की शर्तें", "Terms of use")
K("terms.lead", "हा मसुदा लहान आणि साध्या शब्दांत आहे. प्रत्येक परिच्छेदावर 'कायदेशीर तपासणी आवश्यक' अशी खूण आहे जेथे वकिलाने पाहणे गरजेचे आहे.",
  "यह मसौदा छोटा और सरल है। जहाँ वकील को देखना ज़रूरी है, वहाँ हर अनुच्छेद पर 'कानूनी जाँच आवश्यक' का निशान है।",
  "This draft is short and plain. Each paragraph that needs a lawyer is marked \"Needs legal review\".")
K("terms.h.who", "कोण वापरू शकतो", "कौन उपयोग कर सकता है", "Who may use the service")
K("terms.who.0", "सार्वजनिक सेवेबद्दल तक्रार करू इच्छिणारी कोणीही व्यक्ती, खाते तयार करून.", "सार्वजनिक सेवा के बारे में शिकायत करना चाहने वाला कोई भी व्यक्ति, खाता बनाकर।", "Anyone who wants to report a problem with a public service, by creating an account.")
K("lbl.minage", "किमान वय:", "न्यूनतम आयु:", "Minimum age:")
K("terms.h.account", "तुमचे खाते", "आपका खाता", "Your account")
K("terms.account.0", "तुमचा पासवर्ड गुप्त ठेवण्याची जबाबदारी तुमची आहे. तुमच्या खात्यातून केलेल्या कृतींना तुम्ही जबाबदार आहात.", "अपना पासवर्ड गुप्त रखना आपकी ज़िम्मेदारी है। आपके खाते से की गई कार्रवाइयों के लिए आप ज़िम्मेदार हैं।",
  "You are responsible for keeping your password secret and for what is done from your account.")
K("terms.h.use", "योग्य वापर", "उचित उपयोग", "Acceptable use")
K("terms.use.intro", "कृपया हे करू नका:", "कृपया ये न करें:", "Please do not:")
for i, (mr, hi, en) in enumerate([
    ("खोट्या किंवा दिशाभूल करणाऱ्या तक्रारी नोंदवणे.", "झूठी या भ्रामक शिकायतें दर्ज करना।", "file false or misleading complaints."),
    ("अपमानास्पद, धमकीचा किंवा द्वेषाचा मजकूर लिहिणे.", "अपमानजनक, धमकी भरा या नफ़रत वाला पाठ लिखना।", "write abusive, threatening or hateful text."),
    ("इतरांची वैयक्तिक माहिती त्यांच्या संमतीशिवाय टाकणे; तक्रारीत आधार, पासवर्ड किंवा OTP लिहिणे.", "दूसरों की निजी जानकारी उनकी सहमति के बिना डालना; शिकायत में आधार, पासवर्ड या OTP लिखना।", "include other people's personal information without their consent, or write Aadhaar, passwords or OTPs in a complaint."),
    ("सेवा बंद पाडण्याचा, तिची सुरक्षा भेदण्याचा किंवा इतरांच्या खात्यात शिरण्याचा प्रयत्न करणे.", "सेवा बाधित करने, उसकी सुरक्षा भेदने या दूसरों के खाते में घुसने की कोशिश करना।", "try to disrupt the service, break its security or enter other people's accounts."),
]):
    K(f"terms.use.{i}", mr, hi, en)
K("terms.h.guar", "कशाची हमी नाही", "किसकी गारंटी नहीं", "What is not guaranteed")
for i, (mr, hi, en) in enumerate([
    ("तक्रारीचा निकाल किंवा ती सुटण्याची वेळ याची हमी नाही.", "शिकायत के नतीजे या उसके हल होने के समय की गारंटी नहीं।", "No guarantee of any result or of the time in which a complaint is resolved."),
    ("हे आणीबाणी सेवा नाही; आणीबाणीत 112 वर कॉल करा.", "यह आपात सेवा नहीं है; आपात स्थिति में 112 पर कॉल करें।", "This is not an emergency service; in an emergency, call 112."),
    ("एआयच्या सूचना आणि मशीन भाषांतरात चुका असू शकतात.", "एआई के सुझावों और मशीन अनुवाद में गलतियाँ हो सकती हैं।", "AI suggestions and machine translations can contain mistakes."),
    ("सेवा नेहमी चालू राहील याची हमी नाही.", "सेवा हमेशा चालू रहेगी, इसकी गारंटी नहीं।", "No guarantee that the service is always available."),
]):
    K(f"terms.guar.{i}", mr, hi, en)
K("terms.h.content", "तुम्ही पाठवलेला मजकूर", "आपका भेजा हुआ पाठ", "Content you submit")
K("terms.content.0", "तुम्ही लिहिलेली तक्रार आणि फोटो यांची जबाबदारी तुमची आहे. ते अधिकारी वाचू शकतात. तुमची मूळ तक्रार बदलली जात नाही.", "आपकी लिखी शिकायत और फ़ोटो की ज़िम्मेदारी आपकी है। उन्हें अधिकारी पढ़ सकते हैं। आपकी मूल शिकायत बदली नहीं जाती।",
  "You are responsible for the complaint and photos you submit. Officers can read them. Your original complaint is not changed.")
K("terms.h.susp", "खाते बंद करणे", "खाता बंद करना", "Suspension")
K("terms.susp.0", "या अटींचा भंग झाल्यास टीम खाते बंद करू शकते.", "इन शर्तों के उल्लंघन पर टीम खाता बंद कर सकती है।", "The team can disable an account that breaks these terms.")
K("terms.h.change", "बदल", "बदलाव", "Changes")
K("terms.change.0", "या अटी बदलू शकतात. नवीनतम आवृत्ती या पानावर असेल.", "ये शर्तें बदल सकती हैं। नवीनतम संस्करण इसी पृष्ठ पर होगा।", "These terms may change. The latest version will be on this page.")
K("terms.h.law", "लागू कायदा", "लागू कानून", "Governing law")
K("lbl.law", "लागू कायदा आणि न्यायक्षेत्र:", "लागू कानून और अधिकार क्षेत्र:", "Governing law and jurisdiction:")
K("terms.h.contact", "संपर्क", "संपर्क", "Contact")
K("lbl.termscontact", "अटींबद्दल संपर्क:", "शर्तों के बारे में संपर्क:", "Contact about these terms:")

PAGES["terms"] = dict(title="terms.title", desc="terms.desc", h1="terms.h1", toc=True, draft=True, blocks=[
    ("p", "terms.lead", "lead"), ("ph", "lastReviewed", "reviewed"),
    ("h2", "who", "terms.h.who"), ("legal", "terms.who.0"), ("ph", "minAge", "lbl.minage"),
    ("h2", "account", "terms.h.account"), ("legal", "terms.account.0"),
    ("h2", "use", "terms.h.use"), ("p", "terms.use.intro"), ("ul", [f"terms.use.{i}" for i in range(4)]), ("legal", None),
    ("h2", "guarantee", "terms.h.guar"), ("ul", [f"terms.guar.{i}" for i in range(4)]), ("legal", None),
    ("h2", "content", "terms.h.content"), ("legal", "terms.content.0"),
    ("h2", "suspension", "terms.h.susp"), ("legal", "terms.susp.0"),
    ("h2", "changes", "terms.h.change"), ("legal", "terms.change.0"),
    ("h2", "law", "terms.h.law"), ("ph", "governingLaw", "lbl.law"),
    ("h2", "contact", "terms.h.contact"), ("ph", "termsContact", "lbl.termscontact"),
])

# ---------------------------------------------------------------------------------------------------------------- ACCESSIBILITY
K("acc.title", "सुलभता | शिकायत सारथी", "सुगम्यता | शिकायत सारथी", "Accessibility | Shikayat Sarathi")
K("acc.desc", "ॲप आज कोणत्या सुलभता सोयी देते, चाचणीत सापडलेल्या उणिवा आणि मदत कशी मागावी.", "ऐप आज कौन-सी सुगम्यता सुविधाएँ देता है, जाँच में मिली कमियाँ और मदद कैसे माँगें।",
  "Which accessibility features the app has today, the gaps found in testing, and how to ask for help.")
K("acc.h1", "सुलभता", "सुगम्यता", "Accessibility")
K("acc.lead", "येथे आज ॲप काय देते आणि चाचणीत कोणत्या उणिवा सापडल्या ते सांगितले आहे. हे पान कोणत्याही सुलभता मानकाचे किंवा पातळीचे पालन असल्याचा दावा करत नाही.",
  "यहाँ बताया गया है कि ऐप आज क्या देता है और जाँच में कौन-सी कमियाँ मिलीं। यह पृष्ठ किसी सुगम्यता मानक या स्तर के अनुपालन का दावा नहीं करता।",
  "This page says what the app offers today and which gaps testing found. It does not claim conformance with any accessibility standard or level.")
K("acc.h.today", "आज काय उपलब्ध आहे", "आज क्या उपलब्ध है", "What is available today")
for i, (mr, hi, en) in enumerate([
    ("मोठा मजकूर: सेटिंग्जमध्ये चालू करता येतो.", "बड़े अक्षर: सेटिंग्स में चालू किए जा सकते हैं।", "Large text: can be switched on in Settings."),
    ("उच्च कॉन्ट्रास्ट: सेटिंग्जमध्ये चालू करता येतो.", "उच्च कंट्रास्ट: सेटिंग्स में चालू किया जा सकता है।", "High contrast: can be switched on in Settings."),
    ("थीम: आपोआप, फिकट किंवा गडद.", "थीम: अपने-आप, हल्की या गहरी।", "Theme: Auto, Light or Dark."),
    ("भाषा: मराठी, हिन्दी आणि English; ही माहिती पाने तीनही भाषांत आहेत.", "भाषा: मराठी, हिन्दी और English; ये जानकारी पृष्ठ तीनों भाषाओं में हैं।", "Language: Marathi, Hindi and English; these information pages are in all three."),
    ("हालचाल कमी करा: तुमच्या फोनमध्ये 'हालचाल कमी' सेटिंग असेल तर ॲप ॲनिमेशन बंद करते.", "कम गति: आपके फ़ोन में 'कम गति' सेटिंग हो तो ऐप एनिमेशन बंद कर देता है।", "Reduced motion: when your phone asks for less motion, the app turns animations off."),
    ("कीबोर्ड: 'मुख्य मजकुराकडे जा' दुवा, दिसणारी फोकस रेषा आणि सर्व नियंत्रणे कीबोर्डने वापरता येतात (माहिती पानांवर तपासले).", "कीबोर्ड: 'मुख्य सामग्री पर जाएँ' लिंक, दिखने वाली फ़ोकस रेखा और सभी नियंत्रण कीबोर्ड से चलते हैं (जानकारी पृष्ठों पर जाँचा गया)।", "Keyboard: a \"Skip to main content\" link, a visible focus outline, and controls that work with a keyboard (tested on these information pages)."),
    ("स्पर्श लक्ष्ये किमान ४४ पिक्सेल (माहिती पानांवर तपासले).", "स्पर्श लक्ष्य कम से कम 44 पिक्सेल (जानकारी पृष्ठों पर जाँचा गया)।", "Touch targets of at least 44 pixels (tested on these information pages)."),
    ("ऐका आणि भाषांतर: उत्तरे मोठ्याने ऐकता येतात आणि भाषांतर करता येते; आवाजाने तक्रार लिहिता येते.", "सुनें और अनुवाद: उत्तर ज़ोर से सुने जा सकते हैं और उनका अनुवाद हो सकता है; आवाज़ से शिकायत लिखी जा सकती है।", "Listen and translate: replies can be read aloud and translated; a complaint can be dictated by voice."),
]):
    K(f"acc.today.{i}", mr, hi, en)
K("acc.h.gaps", "चाचणीत सापडलेल्या उणिवा", "जाँच में मिली कमियाँ", "Gaps found in testing")
K("acc.gaps.intro", "या उणिवा आमच्या स्वतःच्या चाचणीत सापडल्या. यादी पूर्ण असल्याचा दावा नाही.", "ये कमियाँ हमारी अपनी जाँच में मिलीं। सूची पूरी होने का दावा नहीं है।", "These gaps were found in our own testing. The list is not claimed to be complete.")
K("acc.h.help", "मदत कशी मागावी", "मदद कैसे माँगें", "How to ask for help")
K("lbl.acccontact", "सुलभतेसाठी संपर्क:", "सुगम्यता के लिए संपर्क:", "Accessibility contact:")
K("acc.gap.0", "अ\u200dॅपमधील काही दुवे (उदा. 'मुख्य मजकुराकडे जा', स्टाफ साइन-इन, 112) ब्राउझरची साधी पातळ फोकस रेषा वापरतात; ॲप फक्त बटणे आणि फील्डसाठी स्वतःची रेषा दाखवते.", "ऐप के कुछ लिंक (जैसे 'मुख्य सामग्री पर जाएँ', स्टाफ़ साइन-इन, 112) ब्राउज़र की सामान्य पतली फ़ोकस रेखा उपयोग करते हैं; ऐप अपनी रेखा केवल बटन और फ़ील्ड के लिए दिखाता है।", 'Some links in the app (for example "Skip to main content", the staff sign-in link and Call 112) use the browser\'s thin default focus outline; the app draws its own outline only for buttons and fields.')
K("acc.gap.1", 'ॲपमधील बंद पॅनेल (जलद फॉर्म, सूचना, चॅट) स्क्रीनबाहेर ठेवलेले असतात पण कीबोर्डच्या Tab ने पोहोचता येतात; आमच्या चाचणीत पहिल्या ६० Tab थांब्यांपैकी ३३ त्यात होते.', 'ऐप के बंद पैनल (त्वरित फ़ॉर्म, सूचनाएँ, चैट) स्क्रीन के बाहर रखे होते हैं पर कीबोर्ड के Tab से पहुँचे जा सकते हैं; हमारी जाँच में पहले 60 Tab पड़ावों में से 33 उनमें थे।', "The app's closed panels (Quick form, notices, chat) are parked off-screen but can still be reached with the Tab key; in our test 33 of the first 60 tab stops were inside them.")
K("acc.gap.2", 'स्वयंचलित तपासणीत (axe) ॲपमध्ये आढळले: सूचना आणि जलद फॉर्म पॅनेलना नाव नाही, मुख्यपृष्ठावर काही मजकुराचा रंग-फरक कमी, काही मजकूर खुणेच्या विभागांबाहेर, काही स्क्रीनवर मुख्य शीर्षक नाही आणि टाइमलाइनचे वाचन-नाव दिसणाऱ्या मजकुराशी जुळत नाही.', 'स्वचालित जाँच (axe) में ऐप में मिला: सूचना और त्वरित फ़ॉर्म पैनलों का नाम नहीं, मुख्य पृष्ठ पर कुछ पाठ का रंग-अंतर कम, कुछ सामग्री चिह्नित क्षेत्रों के बाहर, कुछ स्क्रीन पर मुख्य शीर्षक नहीं और टाइमलाइन का पढ़ने वाला नाम दिखते पाठ से नहीं मिलता।', "Automatic testing (axe) found in the app: the notices and Quick form panels have no accessible name, some text on Home has low colour contrast, some content is outside landmarks, some screens have no main heading, and the timeline's spoken name does not match its visible text.")
K("acc.gap.3", 'जलद फॉर्ममधील मजकूर-फील्ड सुमारे ३८ पिक्सेल उंच आहेत आणि तिथले चेकबॉक्स १३ पिक्सेलचे आहेत; ४४ पिक्सेलपेक्षा लहान.', 'त्वरित फ़ॉर्म के पाठ-फ़ील्ड लगभग 38 पिक्सेल ऊँचे हैं और चेकबॉक्स 13 पिक्सेल के हैं; 44 पिक्सेल से छोटे।', 'The text fields in the Quick form are about 38 pixels high and its checkboxes are 13 pixels wide; both are smaller than 44 pixels.')
K("acc.gap.4", 'या माहिती पानांवर JavaScript बंद असल्यास पान मराठीत दिसते; दुसऱ्या भाषेसाठी वरचा भाषा दुवा वापरा.', 'इन जानकारी पृष्ठों पर JavaScript बंद हो तो पृष्ठ मराठी में दिखता है; दूसरी भाषा के लिए ऊपर का भाषा लिंक उपयोग करें।', 'With JavaScript off, these information pages show in Marathi; use the language link at the top for another language.')
K("acc.gap.5", "स्क्रीन रीडर, खऱ्या फोनवर किंवा खऱ्या वापरकर्त्यांसोबत चाचणी झालेली नाही. मोठा मजकूर CSS 'zoom' वापरतो आणि फक्त Chrome मध्ये तपासला.", "स्क्रीन रीडर, असली फ़ोन या असली उपयोगकर्ताओं के साथ जाँच नहीं हुई है। बड़े अक्षर CSS 'zoom' उपयोग करते हैं और केवल Chrome में जाँचे गए।", 'We have not tested with screen readers, on real phones or with real users. Large text uses CSS "zoom" and was tested only in Chrome.')
ACC_GAPS = [f"acc.gap.{i}" for i in range(6)]

# ---------------------------------------------------------------------------------------------------------------- ERROR PAGES
def err(pid, status, title, desc, h1, text, hint=None):
    K(f"{pid}.title", *title); K(f"{pid}.desc", *desc); K(f"{pid}.h1", *h1); K(f"{pid}.text", *text)
    blocks = [("p", f"{pid}.text", "lead")]
    if hint:
        K(f"{pid}.hint", *hint); blocks.append(("p", f"{pid}.hint"))
    blocks += [("errlinks",), ("emerg",)]
    ERRORS[pid] = dict(status=status, title=f"{pid}.title", desc=f"{pid}.desc", h1=f"{pid}.h1", blocks=blocks, code=(str(status) if status in (403, 404, 500) else None))


K("err.go.app", "ॲप उघडा", "ऐप खोलें", "Go to the app")
K("err.go.help", "मदत आणि सामान्य प्रश्न", "सहायता और सामान्य प्रश्न", "Help and FAQ")
K("err.go.contact", "संपर्क आणि आणीबाणी", "संपर्क और आपात स्थिति", "Contact and emergency")
err("e404", 404, ("पान सापडले नाही | शिकायत सारथी", "पृष्ठ नहीं मिला | शिकायत सारथी", "Page not found | Shikayat Sarathi"),
    ("हे पान सापडले नाही.", "यह पृष्ठ नहीं मिला।", "This page was not found."),
    ("हे पान सापडले नाही", "यह पृष्ठ नहीं मिला", "We could not find this page"),
    ("पत्ता चुकीचा असू शकतो किंवा पान हलवले गेले असू शकते.", "पता गलत हो सकता है या पृष्ठ हटाया गया हो सकता है।", "The address may be wrong, or the page may have moved."))
err("e403", 403, ("प्रवेश नाही | शिकायत सारथी", "पहुँच नहीं | शिकायत सारथी", "No access | Shikayat Sarathi"),
    ("या पानावर तुम्हाला प्रवेश नाही.", "इस पृष्ठ तक आपकी पहुँच नहीं है।", "You do not have access to this page."),
    ("या पानावर तुम्हाला प्रवेश नाही", "इस पृष्ठ तक आपकी पहुँच नहीं है", "You do not have access to this page"),
    ("तुम्हाला वेगळ्या खात्याने साइन-इन करावे लागू शकते.", "आपको किसी दूसरे खाते से साइन-इन करना पड़ सकता है।", "You may need to sign in with a different account."))
err("e500", 500, ("काहीतरी चुकले | शिकायत सारथी", "कुछ गड़बड़ हुई | शिकायत सारथी", "Something went wrong | Shikayat Sarathi"),
    ("आमच्या बाजूने काहीतरी चुकले.", "हमारी ओर से कुछ गड़बड़ हुई।", "Something went wrong on our side."),
    ("आमच्या बाजूने काहीतरी चुकले", "हमारी ओर से कुछ गड़बड़ हुई", "Something went wrong on our side"),
    ("कृपया काही मिनिटांनी पुन्हा प्रयत्न करा.", "कृपया कुछ मिनट बाद फिर कोशिश करें।", "Please try again in a few minutes."),
    ("तुम्ही धोक्यात असाल तर 112 वर कॉल करा.", "आप ख़तरे में हों तो 112 पर कॉल करें।", "If you are in danger, call 112."))
err("eerr", 500, ("हे पान दाखवता आले नाही | शिकायत सारथी", "यह पृष्ठ दिखाया नहीं जा सका | शिकायत सारथी", "This page could not be shown | Shikayat Sarathi"),
    ("हे पान दाखवता आले नाही.", "यह पृष्ठ दिखाया नहीं जा सका।", "This page could not be shown."),
    ("हे पान दाखवता आले नाही", "यह पृष्ठ दिखाया नहीं जा सका", "This page could not be shown"),
    ("कृपया पुन्हा प्रयत्न करा किंवा ॲपवर परत जा.", "कृपया फिर कोशिश करें या ऐप पर लौटें।", "Please try again or go back to the app."))
ERRORS["eerr"]["status"] = None   # generic: the real status code is chosen at run time

# ---------------------------------------------------------------------------------------------------------------- OFFLINE
K("off.title", "तुम्ही ऑफलाइन आहात | शिकायत सारथी", "आप ऑफ़लाइन हैं | शिकायत सारथी", "You are offline | Shikayat Sarathi")
K("off.desc", "इंटरनेट उपलब्ध नाही.", "इंटरनेट उपलब्ध नहीं है।", "The internet is not available.")
K("off.h1", "तुम्ही ऑफलाइन आहात", "आप ऑफ़लाइन हैं", "You are offline")
K("off.lead", "आत्ता इंटरनेटशी जोडता येत नाही.", "अभी इंटरनेट से नहीं जुड़ पा रहे।", "We cannot reach the internet right now.")
K("off.h.works", "आत्ताही चालते", "अभी भी चलता है", "What still works")
for i, (mr, hi, en) in enumerate([
    ("तुम्ही आधी ऑनलाइन असताना ॲप उघडले असेल तर ते या फोनवरील प्रतीतून उघडते.", "आपने पहले ऑनलाइन रहते ऐप खोला हो तो वह इस फ़ोन की प्रति से खुलता है।", "If you opened the app before while online, it opens from a copy saved on this phone."),
    ("तुम्ही आधी पाहिलेली माहिती पाने.", "आपके पहले देखे हुए जानकारी पृष्ठ।", "Information pages you have visited before."),
    ("पाठवताना कनेक्शन गेले तर तक्रार या फोनवर ठेवली जाते आणि तुम्ही पुन्हा ऑनलाइन आणि साइन-इन असताना आपोआप पाठवली जाते.", "भेजते समय कनेक्शन जाए तो शिकायत इस फ़ोन में रखी जाती है और आपके फिर ऑनलाइन और साइन-इन होने पर अपने-आप भेजी जाती है।", "If the connection fails while you send, the complaint is kept on this phone and sent automatically when you are online and signed in again."),
]):
    K(f"off.works.{i}", mr, hi, en)
K("off.h.needs", "इंटरनेट लागते", "इंटरनेट चाहिए", "What needs the internet")
K("off.needs.0", "साइन-इन, सहाय्यक, आवाज आणि तक्रारींची ताजी स्थिती.", "साइन-इन, सहायक, आवाज़ और शिकायतों की ताज़ा स्थिति।", "Signing in, the assistant, voice and the latest status of your complaints.")
K("off.retry", "पुन्हा प्रयत्न करा", "फिर कोशिश करें", "Try again")
K("off.openapp", "ॲप उघडा", "ऐप खोलें", "Open the app")
ERRORS["offline"] = dict(status=None, title="off.title", desc="off.desc", h1="off.h1", offline=True, blocks=[
    ("p", "off.lead", "lead"), ("h2", None, "off.h.works"), ("ul", [f"off.works.{i}" for i in range(3)]),
    ("h2", None, "off.h.needs"), ("p", "off.needs.0"), ("offlinebtns",), ("emerg",)])

# ---------------------------------------------------------------------------------------------------------------- APP ROWS (js/i18n-info.js)
APP = {}
def app(key, mr, hi, en): APP[key] = {"mr": mr, "hi": hi, "en": en}
app("title", "माहिती आणि मदत", "जानकारी और सहायता", "Help and information")
app("text", "ॲप कसे चालते, मदत, गोपनीयता आणि संपर्क.", "ऐप कैसे काम करता है, सहायता, गोपनीयता और संपर्क।", "How the app works, help, privacy and contact.")
app("help", "मदत आणि सामान्य प्रश्न", "सहायता और सामान्य प्रश्न", "Help and FAQ")
app("aria", "माहिती पाने", "जानकारी के पृष्ठ", "Information pages")
app("l.about", "आमच्याबद्दल", "हमारे बारे में", "About")
app("l.how", "हे कसे चालते", "यह कैसे काम करता है", "How it works")
app("l.contact", "संपर्क आणि आणीबाणी", "संपर्क और आपात स्थिति", "Contact and emergency")
app("l.privacy", "गोपनीयता", "गोपनीयता", "Privacy")
app("l.terms", "वापराच्या अटी", "उपयोग की शर्तें", "Terms of use")
app("l.access", "सुलभता", "सुगम्यता", "Accessibility")
app("wl.help", "मदत", "सहायता", "Help")
app("wl.privacy", "गोपनीयता", "गोपनीयता", "Privacy")
app("wl.terms", "अटी", "शर्तें", "Terms")


# ---------------------------------------------------------------------------------------------------------------- ACCESSIBILITY page structure (after ACC_GAPS is filled)
PAGES["accessibility"] = dict(title="acc.title", desc="acc.desc", h1="acc.h1", toc=False, blocks=[
    ("p", "acc.lead", "lead"),
    ("h2", "today", "acc.h.today"), ("ul", [f"acc.today.{i}" for i in range(8)]),
    ("h2", "gaps", "acc.h.gaps"), ("p", "acc.gaps.intro"), ("ul", ACC_GAPS),
    ("h2", "help", "acc.h.help"), ("ph", "accessibilityContact", "lbl.acccontact"),
])
