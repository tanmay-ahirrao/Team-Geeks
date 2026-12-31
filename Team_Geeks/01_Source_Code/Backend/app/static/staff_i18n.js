/* English / हिंदी / मराठी for the officer and worker screens.
   The page is written in English; this file swaps known interface text as it appears. Anything inside translate="no"
   (complaints, notes, names) and anything not listed here is left exactly as it is.
   Table format, one string per line:  English|Hindi|Marathi    {n} = a number, {} = any text. */
(function () {
  'use strict';
  var TABLE = `
Junior Officer Sign-In|कनिष्ठ अधिकारी साइन-इन|कनिष्ठ अधिकारी साइन-इन
Senior Officer Sign-In|वरिष्ठ अधिकारी साइन-इन|वरिष्ठ अधिकारी साइन-इन
Administrator Sign-In|प्रशासक साइन-इन|प्रशासक साइन-इन
Junior officer|कनिष्ठ अधिकारी|कनिष्ठ अधिकारी
Senior officer|वरिष्ठ अधिकारी|वरिष्ठ अधिकारी
My desk|मेरा डेस्क|माझे डेस्क
Check for possible duplicates (AI)|संभावित दोहराव जाँचें (AI)|संभाव्य पुनरावृत्ती तपासा (AI)
Same problem: group them|एक ही समस्या: समूह बनाएँ|एकच समस्या: गट करा
Not the same|एक जैसी नहीं|सारखी नाही
No duplicate suggested.|कोई दोहराव नहीं सुझाया गया।|पुनरावृत्ती सुचवलेली नाही.
AI is unavailable. Normal grouping still works.|AI उपलब्ध नहीं है। सामान्य समूह बनाना चालू है।|AI उपलब्ध नाही. नेहमीचे गट करणे सुरू आहे.
Group these two cases? Both citizens are notified.|इन दोनों मामलों का समूह बनाएँ? दोनों नागरिकों को सूचना जाएगी।|या दोन तक्रारींचा गट करायचा? दोन्ही नागरिकांना कळवले जाईल.
Shikayat Sarathi — Nodal Officer & Admin Workspace|शिकायत सारथी — नोडल अधिकारी और एडमिन कार्यक्षेत्र|तक्रार सारथी — नोडल अधिकारी व प्रशासक कार्यक्षेत्र
My tasks - Shikayat Sarathi|मेरे काम - शिकायत सारथी|माझी कामे - तक्रार सारथी
Shikayat Sarathi — Nodal Officer & Admin Desk|शिकायत सारथी — नोडल अधिकारी और एडमिन डेस्क|तक्रार सारथी — नोडल अधिकारी व प्रशासक कक्ष
Nanded District Grievance Redressal|नांदेड़ जिला शिकायत निवारण|नांदेड जिल्हा तक्रार निवारण
Ranked by Urgency|तात्कालिकता के अनुसार क्रम|तातडीनुसार क्रम
Sector-Scoped|विभाग-सीमित|विभागापुरते मर्यादित
Citizen Portal|नागरिक पोर्टल|नागरिक पोर्टल
Sign out|साइन आउट|साइन आउट
Nodal Officer / Admin Sign-In|नोडल अधिकारी / एडमिन साइन-इन|नोडल अधिकारी / प्रशासक साइन-इन
Sign in with your Government ID and password to access your department's complaints.|अपने विभाग की शिकायतें देखने के लिए सरकारी आईडी और पासवर्ड से साइन इन करें।|आपल्या विभागाच्या तक्रारी पाहण्यासाठी शासकीय आयडी आणि पासवर्डने साइन इन करा.
Government ID|सरकारी आईडी|शासकीय आयडी
Your government ID|आपकी सरकारी आईडी|आपला शासकीय आयडी
Password|पासवर्ड|पासवर्ड
Username|उपयोगकर्ता नाम|वापरकर्ता नाव
6-digit code from your email|आपके ईमेल पर आया 6 अंकों का कोड|आपल्या ईमेलवर आलेला 6 अंकी कोड
Verify and sign in|जाँचें और साइन इन करें|पडताळा आणि साइन इन करा
Send a new code|नया कोड भेजें|नवीन कोड पाठवा
Back|वापस|मागे
Sign In|साइन इन करें|साइन इन करा
Sign in|साइन इन करें|साइन इन करा
That code is wrong or has expired.|कोड गलत है या उसकी समय-सीमा खत्म हो गई है।|कोड चुकीचा आहे किंवा त्याची मुदत संपली आहे.
Too many wrong codes. Ask for a new code.|कई बार गलत कोड डाला गया। नया कोड माँगें।|अनेक वेळा चुकीचा कोड टाकला. नवीन कोड मागवा.
Please wait a minute before asking for another code.|दूसरा कोड माँगने से पहले एक मिनट रुकें।|दुसरा कोड मागण्यापूर्वी एक मिनिट थांबा.
Too many codes were requested for this address. Try again in an hour.|इस पते के लिए बहुत अधिक कोड माँगे गए। एक घंटे बाद कोशिश करें।|या पत्त्यासाठी खूप कोड मागवले गेले. एका तासाने पुन्हा प्रयत्न करा.
The email could not be sent. Please contact the administrator.|ईमेल नहीं भेजा जा सका। कृपया एडमिन से संपर्क करें।|ईमेल पाठवता आला नाही. कृपया प्रशासकाशी संपर्क साधा.
Two-step sign-in is required but no email is set for your account. Ask the administrator to add it.|दो-चरण साइन-इन ज़रूरी है, पर आपके खाते में ईमेल नहीं है। एडमिन से जोड़ने को कहें।|दोन-टप्पी साइन-इन आवश्यक आहे, पण आपल्या खात्यात ईमेल नाही. प्रशासकाला तो जोडायला सांगा.
This sign-in expired. Please start again.|इस साइन-इन का समय खत्म हो गया। फिर से शुरू करें।|या साइन-इनची मुदत संपली. पुन्हा सुरू करा.
Citizens should use the main Citizen Portal at /|नागरिक कृपया / पर मुख्य नागरिक पोर्टल का उपयोग करें|नागरिकांनी कृपया / वरील मुख्य नागरिक पोर्टल वापरावे
We emailed a 6-digit code to {}. It is valid for {n} minutes.|हमने {0} पर 6 अंकों का कोड भेजा है। यह {1} मिनट तक मान्य है।|आम्ही {0} वर 6 अंकी कोड पाठवला आहे. तो {1} मिनिटे वैध आहे.
A new code was sent to {}.|{0} पर नया कोड भेजा गया।|{0} वर नवीन कोड पाठवला.
Sector Queue (By Urgency)|विभाग कतार (तात्कालिकता से)|विभाग रांग (तातडीनुसार)
Priority Queue|प्राथमिकता कतार|प्राधान्य रांग
Field Work|फ़ील्ड कार्य|क्षेत्रीय काम
By Department|विभाग के अनुसार|विभागानुसार
Duplicate Clusters|दोहराई शिकायतों के समूह|पुनरावृत्त तक्रारींचे गट
Duplicates|दोहराव|पुनरावृत्ती
Hotspots|अधिक शिकायत वाले स्थान|जास्त तक्रारींची ठिकाणे
Approvals|अनुमोदन|मंजुरी
SLA Alerts|समय-सीमा चेतावनी|मुदत इशारे
Overview|सारांश|आढावा
All Grievances|सभी शिकायतें|सर्व तक्रारी
Map & Equity|नक्शा और समानता|नकाशा व समानता
SLA & Bottlenecks|समय-सीमा और रुकावटें|मुदत व अडथळे
Users|उपयोगकर्ता|वापरकर्ते
Quality & Privacy|गुणवत्ता और गोपनीयता|गुणवत्ता व गोपनीयता
Notices|सूचनाएँ|सूचना
Demo console|डेमो कंसोल|डेमो कन्सोल
Audit Log|ऑडिट लॉग|ऑडिट नोंद
OFFICER|अधिकारी|अधिकारी
ADMIN|एडमिन|प्रशासक
L1 Minimal|L1 न्यूनतम|L1 अत्यल्प
L2 Low|L2 कम|L2 कमी
L3 Moderate|L3 मध्यम|L3 मध्यम
L4 High|L4 उच्च|L4 उच्च
L5 Severe|L5 गंभीर|L5 गंभीर
L6 Emergency|L6 आपातकाल|L6 आणीबाणी
RECEIVED|प्राप्त|प्राप्त
TRIAGED|जाँची गई|छाननी झाली
SENSITIVE_HOLD|गोपनीय रोक|गोपनीय थांबा
SENSITIVE HOLD|गोपनीय रोक|गोपनीय थांबा
DISPATCHED|भेजी गई|पाठवली
IN_PROGRESS|काम जारी|काम सुरू
IN PROGRESS|काम जारी|काम सुरू
ESCALATED|आगे बढ़ाई गई|वरिष्ठांकडे पाठवली
RESOLVED|हल हुई|निकाली
CITIZEN_SATISFIED|नागरिक संतुष्ट|नागरिक समाधानी
CITIZEN SATISFIED|नागरिक संतुष्ट|नागरिक समाधानी
DISPUTED_REOPENED|आपत्ति पर फिर खुली|आक्षेपामुळे पुन्हा उघडली
DISPUTED REOPENED|आपत्ति पर फिर खुली|आक्षेपामुळे पुन्हा उघडली
AUTO_HANDLE|स्वतः निपटान|आपोआप हाताळणी
HUMAN_REVIEW|अधिकारी जाँच|अधिकारी तपासणी
CONFIRMED|पुष्टि की गई|निश्चित केले
SUGGESTED|सुझाया गया|सुचवलेले
REJECTED|अस्वीकृत|नाकारले
UNKNOWN|अज्ञात|अज्ञात
Pending|लंबित|प्रलंबित
⚠ Safety check|⚠ सुरक्षा जाँच|⚠ सुरक्षा तपासणी
Safety check|सुरक्षा जाँच|सुरक्षा तपासणी
Overdue {n}d|{0} दिन की देरी|{0} दिवस उशीर
Due in {n}d|{0} दिन शेष|{0} दिवस बाकी
Complaints|शिकायतें|तक्रारी
Complaints ({n})|शिकायतें ({0})|तक्रारी ({0})
Export CSV|CSV निर्यात करें|CSV निर्यात करा
CSV|CSV|CSV
Refresh|ताज़ा करें|रिफ्रेश करा
Search reference, text, place|संदर्भ, शब्द या स्थान खोजें|संदर्भ, मजकूर किंवा ठिकाण शोधा
Search|खोजें|शोधा
Status|स्थिति|स्थिती
All statuses|सभी स्थितियाँ|सर्व स्थिती
Sort|क्रम|क्रमवारी
By urgency|तात्कालिकता से|तातडीनुसार
Due soonest|नज़दीकी समय-सीमा पहले|जवळची मुदत आधी
Newest|नवीनतम|नवीनतम
Overdue|समय-सीमा पार|मुदत उलटली
Select a complaint to view description, photos, report count, recurrence, and delay prediction.|विवरण, फ़ोटो, रिपोर्ट संख्या, पुनरावृत्ति और देरी का अनुमान देखने के लिए शिकायत चुनें।|तपशील, फोटो, अहवाल संख्या, पुनरावृत्ती आणि विलंब अंदाज पाहण्यासाठी तक्रार निवडा.
Verified Recurring|सत्यापित पुनरावृत्ति|पडताळलेली पुनरावृत्ती
Citizen Flagged Recurring|नागरिक ने दोबारा होना बताया|नागरिकाने वारंवार असल्याचे कळवले
No complaints match.|कोई मेल खाती शिकायत नहीं।|जुळणारी तक्रार नाही.
Load more ({n} left)|और दिखाएँ ({0} बाकी)|आणखी दाखवा ({0} बाकी)
Exact: {}|सटीक: {0}|अचूक: {0}
Possibly related: {}|संभवतः संबंधित: {0}|संभाव्य संबंधित: {0}
This is a confidential case. Why are you opening it? (recorded in the access log)|यह गोपनीय मामला है। आप इसे क्यों खोल रहे हैं? (पहुँच लॉग में दर्ज होगा)|हे गोपनीय प्रकरण आहे. आपण ते का उघडत आहात? (प्रवेश नोंदीत नोंदले जाईल)
Reason required to open a confidential case|गोपनीय मामला खोलने के लिए कारण ज़रूरी है|गोपनीय प्रकरण उघडण्यासाठी कारण आवश्यक आहे
Re-route|विभाग बदलें|विभाग बदला
Wrong Dept|गलत विभाग|चुकीचा विभाग
Wrong Category|गलत श्रेणी|चुकीचा प्रकार
+SLA|+समय-सीमा|+मुदत
Print|प्रिंट|प्रिंट
Back to list|सूची पर वापस|यादीकडे परत
Token:|टोकन:|टोकन:
Geohash:|जियोहैश:|जिओहॅश:
Reports in incident:|घटना में रिपोर्ट:|घटनेतील अहवाल:
Sensitive case.|संवेदनशील मामला।|संवेदनशील प्रकरण.
The citizen's identity is protected. Handle through human review and do not share details outside this case.|नागरिक की पहचान सुरक्षित है। अधिकारी स्वयं जाँच करें और जानकारी इस मामले के बाहर साझा न करें।|नागरिकाची ओळख संरक्षित आहे. अधिकाऱ्याने स्वतः तपासावे आणि तपशील या प्रकरणाबाहेर देऊ नयेत.
Department|विभाग|विभाग
Assignee|जिम्मेदार व्यक्ति|जबाबदार व्यक्ती
Confirm re-route|विभाग बदलने की पुष्टि करें|विभाग बदल निश्चित करा
Mixed-department issue: both|कई विभागों का मामला:|अनेक विभागांचे प्रकरण:
and|और|आणि
notified.|को सूचित किया गया।|यांना कळवले.
Citizen's own words|नागरिक के अपने शब्द|नागरिकाचे स्वतःचे शब्द
Summary the citizen confirmed|नागरिक द्वारा पुष्ट सारांश|नागरिकाने मान्य केलेला सारांश
Complaint as written|शिकायत जैसी लिखी गई|लिहिल्याप्रमाणे तक्रार
Translate complaint|शिकायत का अनुवाद करें|तक्रारीचे भाषांतर करा
Translate note|नोट का अनुवाद करें|नोंदीचे भाषांतर करा
Translate reason|कारण का अनुवाद करें|कारणाचे भाषांतर करा
Translating…|अनुवाद हो रहा है…|भाषांतर होत आहे…
Machine translation. Check it against the original.|मशीनी अनुवाद। मूल से मिलाकर देखें।|यंत्राने केलेले भाषांतर. मूळ मजकुराशी तपासा.
This is already in your language.|यह पहले से आपकी भाषा में है।|हे आधीच आपल्या भाषेत आहे.
Some numbers may have changed. Check the original.|कुछ संख्याएँ बदली हो सकती हैं। मूल देखें।|काही अंक बदललेले असू शकतात. मूळ मजकूर पाहा.
Complainant:|शिकायतकर्ता:|तक्रारदार:
Verdict:|निर्णय:|निर्णय:
Reports & Recurrence|रिपोर्ट और पुनरावृत्ति|अहवाल व पुनरावृत्ती
People reporting this issue:|यह समस्या बताने वाले लोग:|ही समस्या कळवणारे लोक:
Delay Prediction|देरी का अनुमान|विलंब अंदाज
Est. Total:|अनुमानित कुल:|अंदाजे एकूण:
(SLA {n}d)|(समय-सीमा {0} दिन)|(मुदत {0} दिवस)
Breach risk:|समय-सीमा चूकने का जोखिम:|मुदत चुकण्याचा धोका:
Attached Photos ({n})|संलग्न फ़ोटो ({0})|जोडलेले फोटो ({0})
What Worked (Case Memory)|पहले क्या कारगर रहा|पूर्वी काय उपयोगी ठरले
Closed: the citizen confirmed the resolution.|बंद: नागरिक ने समाधान की पुष्टि की।|बंद: नागरिकाने निराकरण मान्य केले.
Resolution / progress note|समाधान / प्रगति नोट|निराकरण / प्रगती नोंद
Note|नोट|नोंद
Note:|नोट:|नोंद:
Translate this note into the citizen's language ({}); review before saving|इस नोट का नागरिक की भाषा ({0}) में अनुवाद करें; सहेजने से पहले जाँचें|या नोंदीचे नागरिकाच्या भाषेत ({0}) भाषांतर करा; जतन करण्यापूर्वी तपासा
In Progress|काम जारी|काम सुरू
Escalate|आगे बढ़ाएँ|वरिष्ठांकडे पाठवा
Mark Resolved|हल हुई चिह्नित करें|निकाली म्हणून नोंदवा
Active|सक्रिय|सक्रिय
Awaiting verification|सत्यापन बाकी|पडताळणी बाकी
Escalated|आगे बढ़ाई गई|वरिष्ठांकडे पाठवलेल्या
Resolved|हल हुई|निकाली
Closed|बंद|बंद
Resolved by|हल करने वाले|निकाली करणारे
Days taken|लगे दिन|लागलेले दिवस
On time|समय पर|वेळेत
Late|देर से|उशिरा
Proof photo attached|प्रमाण फ़ोटो संलग्न|पुरावा फोटो जोडला आहे
After-fix photo:|काम के बाद की फ़ोटो:|कामानंतरचा फोटो:
Timeline|घटनाक्रम|घटनाक्रम
After (work done)|बाद में (काम पूरा)|नंतर (काम झाले)
Before (from citizen)|पहले (नागरिक से)|आधी (नागरिकाकडून)
Type the note in English first, then translate it for the citizen.|पहले नोट अंग्रेज़ी में लिखें, फिर नागरिक के लिए अनुवाद करें।|आधी नोंद इंग्रजीत लिहा, मग नागरिकासाठी भाषांतर करा.
Translated to {}. Review before saving.|{0} में अनुवाद हुआ। सहेजने से पहले जाँचें।|{0} मध्ये भाषांतर झाले. जतन करण्यापूर्वी तपासा.
Updated {} -> {}|{0} अपडेट हुई: {1}|{0} अद्ययावत झाली: {1}
Queued re-route to {} for approval|{0} को भेजने का अनुरोध अनुमोदन हेतु दर्ज|{0} कडे पाठवण्याची विनंती मंजुरीसाठी नोंदली
Why? (optional)|क्यों? (वैकल्पिक)|का? (ऐच्छिक)
Record|दर्ज करें|नोंदवा
Recorded for AI quality review. The case itself is not changed.|AI की गुणवत्ता जाँच के लिए दर्ज। मामले में कोई बदलाव नहीं।|AI गुणवत्ता तपासणीसाठी नोंदले. प्रकरणात बदल नाही.
Correction recorded|सुधार दर्ज हुआ|दुरुस्ती नोंदली
Re-routed {} to {}|{0} को {1} में भेजा गया|{0} {1} कडे पाठवली
Suggested & Confirmed Duplicate Clusters|सुझाए गए और पुष्ट दोहराव समूह|सुचवलेले व निश्चित पुनरावृत्त गट
Every citizen keeps their own ticket; confirming creates one consolidated work order and notifies each member.|हर नागरिक का टिकट अलग रहता है; पुष्टि करने पर एक संयुक्त कार्यादेश बनता है और सभी को सूचना जाती है।|प्रत्येक नागरिकाचे तिकीट वेगळे राहते; निश्चित केल्यावर एकच कार्यादेश तयार होतो व सर्वांना कळवले जाते.
Incident #{n}|घटना #{0}|घटना #{0}
(sim {})|(समानता {0})|(साम्य {0})
Waiting for confirmation|पुष्टि की प्रतीक्षा|निश्चितीची प्रतीक्षा
Urgency rises when you confirm this report, not before|इस रिपोर्ट की पुष्टि करने पर ही तात्कालिकता बढ़ेगी|हा अहवाल निश्चित केल्यावरच तातडी वाढेल
Same place? You decide|वही जगह? आप तय करें|तीच जागा? आपण ठरवा
Same place|वही जगह|तीच जागा
AI says different|AI के अनुसार अलग|AI नुसार वेगळे
Admin must confirm|एडमिन की पुष्टि ज़रूरी|प्रशासकाची निश्चिती आवश्यक
Confirm|पुष्टि करें|निश्चित करा
Reject|अस्वीकार करें|नाकारा
Remove|हटाएँ|काढा
No duplicate clusters yet.|अभी कोई दोहराव समूह नहीं।|अद्याप पुनरावृत्त गट नाही.
Cluster member confirmed|समूह की रिपोर्ट की पुष्टि हुई|गटातील अहवाल निश्चित झाला
Cluster member rejected|समूह की रिपोर्ट अस्वीकृत|गटातील अहवाल नाकारला
Human-Approval Queue ({n})|अधिकारी अनुमोदन कतार ({0})|अधिकारी मंजुरी रांग ({0})
on|पर|वर
Approve|अनुमोदित करें|मंजूर करा
No pending approval requests.|कोई अनुमोदन अनुरोध लंबित नहीं।|मंजुरीची कोणतीही विनंती प्रलंबित नाही.
Request approved|अनुरोध अनुमोदित|विनंती मंजूर
Request rejected|अनुरोध अस्वीकृत|विनंती नाकारली
Taluka & Locality Hotspots ({n})|तालुका और इलाके के हॉटस्पॉट ({0})|तालुका व परिसर हॉटस्पॉट ({0})
Taluka|तालुका|तालुका
Locality|इलाका|परिसर
Dept|विभाग|विभाग
Total|कुल|एकूण
Open|खुली|खुल्या
Recurring|बार-बार|वारंवार
No data yet|अभी कोई डेटा नहीं|अद्याप माहिती नाही
No data yet.|अभी कोई डेटा नहीं।|अद्याप माहिती नाही.
Export failed|निर्यात विफल|निर्यात अयशस्वी
Extra SLA days (1-14):|अतिरिक्त दिन (1-14):|वाढीव दिवस (1-14):
Reason for SLA extension:|समय-सीमा बढ़ाने का कारण:|मुदतवाढीचे कारण:
SLA extension request queued for approval|समय-सीमा बढ़ाने का अनुरोध अनुमोदन हेतु दर्ज|मुदतवाढ विनंती मंजुरीसाठी नोंदली
Verified after-fix photo uploaded|काम के बाद की जाँची गई फ़ोटो अपलोड हुई|कामानंतरचा पडताळलेला फोटो अपलोड झाला
Upload failed|अपलोड विफल|अपलोड अयशस्वी
Pre-emptive SLA Breach Alerts ({n})|समय-सीमा चूकने की अग्रिम चेतावनी ({0})|मुदत चुकण्याचे आगाऊ इशारे ({0})
Risk|जोखिम|धोका
No active SLA alerts.|कोई सक्रिय चेतावनी नहीं।|कोणताही सक्रिय इशारा नाही.
Total Grievances|कुल शिकायतें|एकूण तक्रारी
Active SLA Alerts|सक्रिय चेतावनियाँ|सक्रिय इशारे
Active SLA Alerts ({n})|सक्रिय चेतावनियाँ ({0})|सक्रिय इशारे ({0})
Pending Duplicates|लंबित दोहराव|प्रलंबित पुनरावृत्ती
Pending Approvals|लंबित अनुमोदन|प्रलंबित मंजुऱ्या
Autonomous Scheduler|स्वचालित शेड्यूलर|स्वयंचलित वेळापत्रक
Runs periodic SLA scans, escalation ladder, and notification outbox.|नियमित समय-सीमा जाँच, आगे बढ़ाने के चरण और सूचनाएँ भेजता है।|नियमित मुदत तपासणी, वरिष्ठांकडे पाठवणे आणि सूचना पाठवणे करते.
Run Autonomy Cycle Now|स्वचालित चक्र अभी चलाएँ|स्वयंचलित फेरी आता चालवा
Scanned {n} cases, {n} actions, {n} sent|{0} मामले जाँचे, {1} कार्रवाइयाँ, {2} भेजे गए|{0} प्रकरणे तपासली, {1} कृती, {2} पाठवले
Scan SLA Now|समय-सीमा अभी जाँचें|मुदत आता तपासा
None|कोई नहीं|काही नाही
Department Bottlenecks (Real Turnaround)|विभागीय रुकावटें (वास्तविक समय)|विभागीय अडथळे (प्रत्यक्ष कालावधी)
Backlog|बकाया|प्रलंबित
Med Days|औसत (मध्य) दिन|मध्यक दिवस
Breach Rate|चूक दर|मुदत चुकण्याचे प्रमाण
Scanned {n} cases, {n} new alerts|{0} मामले जाँचे, {1} नई चेतावनियाँ|{0} प्रकरणे तपासली, {1} नवीन इशारे
All Departments|सभी विभाग|सर्व विभाग
All departments|सभी विभाग|सर्व विभाग
Create Officer / Account|अधिकारी / खाता बनाएँ|अधिकारी / खाते तयार करा
Government ID / username|सरकारी आईडी / उपयोगकर्ता नाम|शासकीय आयडी / वापरकर्ता नाव
Full name|पूरा नाम|पूर्ण नाव
Password (8+ chars)|पासवर्ड (8+ अक्षर)|पासवर्ड (8+ अक्षरे)
Government Officer|सरकारी अधिकारी|शासकीय अधिकारी
Administrator|प्रशासक|प्रशासक
Create Account|खाता बनाएँ|खाते तयार करा
Accounts ({n})|खाते ({0})|खाती ({0})
ID / User|आईडी / उपयोगकर्ता|आयडी / वापरकर्ता
Role|भूमिका|भूमिका
All|सभी|सर्व
Disabled|बंद|बंद
Account created|खाता बन गया|खाते तयार झाले
Where officers disagree with the AI (90 days)|जहाँ अधिकारी AI से असहमत हैं (90 दिन)|अधिकारी AI शी असहमत असलेली प्रकरणे (90 दिवस)
{n} correction(s) on {n} case(s)|{1} मामलों पर {0} सुधार|{1} प्रकरणांवर {0} दुरुस्त्या
overall {}|कुल {0}|एकूण {0}
AI category|AI श्रेणी|AI प्रकार
Cases|मामले|प्रकरणे
Corrections|सुधार|दुरुस्त्या
Rate|दर|प्रमाण
(dept {n} / cat {n})|(विभाग {0} / श्रेणी {1})|(विभाग {0} / प्रकार {1})
No corrections yet.|अभी कोई सुधार नहीं।|अद्याप दुरुस्ती नाही.
Most common confusions|सबसे आम भ्रम|सर्वाधिक होणारे गोंधळ
Export confirmed corrections (CSV)|पुष्ट सुधार निर्यात करें (CSV)|निश्चित दुरुस्त्या निर्यात करा (CSV)
Citizen satisfaction by department|विभागवार नागरिक संतुष्टि|विभागनिहाय नागरिक समाधान
Ratings|रेटिंग|मानांकने
Average|औसत|सरासरी
1–2 stars|1–2 सितारे|1–2 तारे
No ratings yet.|अभी कोई रेटिंग नहीं।|अद्याप मानांकन नाही.
Confidential-case access log (latest 50)|गोपनीय मामलों का पहुँच लॉग (नवीनतम 50)|गोपनीय प्रकरण प्रवेश नोंद (अलीकडील 50)
When|कब|केव्हा
Who|किसने|कोणी
Case|मामला|प्रकरण
Reason|कारण|कारण
No access yet.|अभी तक किसी ने नहीं खोला।|अद्याप कोणीही उघडले नाही.
Audit Log (Latest 150)|ऑडिट लॉग (नवीनतम 150)|ऑडिट नोंद (अलीकडील 150)
Time|समय|वेळ
Actor|कर्ता|कर्ता
Action|कार्रवाई|कृती
Summary|सारांश|सारांश
{n} other open case within {n} m|{1} मीटर के भीतर {0} और खुला मामला|{1} मीटरच्या आत आणखी {0} खुले प्रकरण
{n} other open cases within {n} m|{1} मीटर के भीतर {0} और खुले मामले|{1} मीटरच्या आत आणखी {0} खुली प्रकरणे
(one trip could clear them):|(एक ही दौरे में निपट सकते हैं):|(एकाच फेरीत सोडवता येतील):
same issue|वही समस्या|तीच समस्या
GPS reading|GPS रीडिंग|GPS नोंद
Pin placed by the citizen|नागरिक द्वारा लगाया पिन|नागरिकाने लावलेली पिन
Taken from a photo|फ़ोटो से लिया गया|फोटोमधून घेतले
Pin placed by an officer|अधिकारी द्वारा लगाया पिन|अधिकाऱ्याने लावलेली पिन
(approximate area)|(अनुमानित क्षेत्र)|(अंदाजे क्षेत्र)
Unknown|अज्ञात|अज्ञात
Checked by {}|{0} ने जाँचा|{0} यांनी तपासले
Location needs review|स्थान की जाँच ज़रूरी|ठिकाण तपासणे आवश्यक
Location looks reliable|स्थान भरोसेमंद लगता है|ठिकाण विश्वासार्ह वाटते
verified in asset register|संपत्ति रजिस्टर में सत्यापित|मालमत्ता नोंदवहीत पडताळले
reported by citizen, not verified|नागरिक ने बताया, सत्यापित नहीं|नागरिकाने कळवले, पडताळलेले नाही
Location|स्थान|ठिकाण
Protected case: only the approximate area (about 1 km) is kept. Directions lead to the approximate area, not the exact spot.|सुरक्षित मामला: केवल अनुमानित क्षेत्र (लगभग 1 किमी) रखा जाता है। रास्ता उसी क्षेत्र तक जाता है, सटीक जगह तक नहीं।|संरक्षित प्रकरण: फक्त अंदाजे क्षेत्र (सुमारे 1 किमी) ठेवले जाते. मार्ग त्या क्षेत्रापर्यंत जातो, नेमक्या जागेपर्यंत नाही.
Position:|स्थिति बिंदु:|स्थान बिंदू:
No position was shared.|कोई स्थान साझा नहीं किया गया।|ठिकाण दिलेले नाही.
Source:|स्रोत:|स्रोत:
Accuracy:|सटीकता:|अचूकता:
not measured|मापी नहीं गई|मोजलेली नाही
Confirmed by:|पुष्टि की:|निश्चित करणारे:
Captured:|दर्ज समय:|नोंद वेळ:
Citizen landmark:|नागरिक का बताया पहचान-चिह्न:|नागरिकाने सांगितलेली खूण:
Ward / village:|वार्ड / गाँव:|वॉर्ड / गाव:
Nearby landmark:|पास का पहचान-चिह्न:|जवळची खूण:
Pole / asset number:|खंभा / संपत्ति संख्या:|खांब / मालमत्ता क्रमांक:
Citizen’s original pin:|नागरिक का मूल पिन:|नागरिकाची मूळ पिन:
Citizen’s original pin|नागरिक का मूल पिन|नागरिकाची मूळ पिन
Map showing the complaint location|शिकायत का स्थान दिखाता नक्शा|तक्रारीचे ठिकाण दाखवणारा नकाशा
Directions|रास्ता देखें|मार्ग पाहा
Move pin|पिन खिसकाएँ|पिन हलवा
Place pin|पिन लगाएँ|पिन लावा
Confirm as is|ऐसे ही पुष्टि करें|आहे तसे निश्चित करा
Satellite|सैटेलाइट|उपग्रह
Street|सड़क नक्शा|रस्ता नकाशा
What did you find on site? (required, kept in the history)|मौके पर क्या मिला? (ज़रूरी, इतिहास में रहेगा)|प्रत्यक्ष ठिकाणी काय आढळले? (आवश्यक, इतिहासात राहील)
Save|सहेजें|जतन करा
Cancel|रद्द करें|रद्द करा
History ({n})|इतिहास ({0})|इतिहास ({0})
Nothing recorded yet.|अभी कुछ दर्ज नहीं।|अद्याप काही नोंद नाही.
The map could not be loaded. The position and directions above still work.|नक्शा लोड नहीं हुआ। ऊपर दिया स्थान और रास्ता फिर भी काम करता है।|नकाशा उघडला नाही. वरील ठिकाण आणि मार्ग तरीही चालतात.
Tap the map or drag the pin. Only the approximate area is saved.|नक्शे पर टैप करें या पिन खींचें। केवल अनुमानित क्षेत्र सहेजा जाता है।|नकाशावर टॅप करा किंवा पिन ओढा. फक्त अंदाजे क्षेत्र जतन होते.
Tap the map or drag the pin to the exact spot.|नक्शे पर टैप करें या पिन को सही जगह खींचें।|नकाशावर टॅप करा किंवा पिन नेमक्या जागी ओढा.
The pin stays where it is.|पिन वहीं रहेगा।|पिन आहे तिथेच राहील.
Add a note of at least 5 characters about what you found.|आपको क्या मिला, कम से कम 5 अक्षरों में लिखें।|आपल्याला काय आढळले ते किमान 5 अक्षरांत लिहा.
Tap the map or drag the pin first.|पहले नक्शे पर टैप करें या पिन खींचें।|आधी नकाशावर टॅप करा किंवा पिन ओढा.
Pin moved. The citizen’s original pin is kept in the history.|पिन खिसकाया गया। नागरिक का मूल पिन इतिहास में रखा है।|पिन हलवली. नागरिकाची मूळ पिन इतिहासात ठेवली आहे.
Location confirmed.|स्थान की पुष्टि हुई।|ठिकाण निश्चित झाले.
Complaint map|शिकायत नक्शा|तक्रार नकाशा
Period|अवधि|कालावधी
7 days|7 दिन|7 दिवस
30 days|30 दिन|30 दिवस
90 days|90 दिन|90 दिवस
Heat map|हीट मैप|हीट मॅप
Heat map of complaints|शिकायतों का हीट मैप|तक्रारींचा हीट मॅप
365 days|365 दिन|365 दिवस
Fewer complaints|कम शिकायतें|कमी तक्रारी
More complaints|ज़्यादा शिकायतें|जास्त तक्रारी
Red means 5 or more complaints close together. Sensitive cases add no colour.|लाल रंग का अर्थ है पास-पास 5 या अधिक शिकायतें। संवेदनशील मामलों से कोई रंग नहीं बनता।|लाल रंग म्हणजे जवळजवळ 5 किंवा अधिक तक्रारी. संवेदनशील प्रकरणांमुळे कोणताही रंग येत नाही.
No complaints to show on the map for this period.|इस अवधि में नक्शे पर दिखाने के लिए कोई शिकायत नहीं।|या कालावधीत नकाशावर दाखवण्यासाठी तक्रारी नाहीत.
The heat map could not be loaded.|हीट मैप लोड नहीं हो सका।|हीट मॅप लोड होऊ शकला नाही.
The map could not be shown.|नक्शा नहीं दिखाया जा सका।|नकाशा दाखवता आला नाही.
Map of complaints|शिकायतों का नक्शा|तक्रारींचा नकाशा
Loading…|लोड हो रहा है…|लोड होत आहे…
Taluka equity (last 90 days)|तालुकावार समानता (पिछले 90 दिन)|तालुकानिहाय समानता (मागील 90 दिवस)
{n} of {n} complaints in this period carry a location.|इस अवधि की {1} में से {0} शिकायतों में स्थान है।|या कालावधीतील {1} पैकी {0} तक्रारींत ठिकाण आहे.
overdue open|समय-सीमा पार, खुली|मुदत उलटलेली खुली
open|खुली|खुली
all resolved|सभी हल|सर्व निकाली
dashed ring = hotspot ({}). Sensitive cases appear only as ~1 km area counts.|टूटी रेखा वाला घेरा = हॉटस्पॉट ({0})। संवेदनशील मामले केवल ~1 किमी क्षेत्र की संख्या में दिखते हैं।|तुटक वर्तुळ = हॉटस्पॉट ({0}). संवेदनशील प्रकरणे फक्त ~1 किमी क्षेत्राच्या संख्येत दिसतात.
{n} open|{0} खुली|{0} खुल्या
includes protected reports|सुरक्षित रिपोर्ट शामिल|संरक्षित अहवालांसह
No hotspots in this period.|इस अवधि में कोई हॉटस्पॉट नहीं।|या कालावधीत हॉटस्पॉट नाही.
The map library could not be loaded. Hotspots and equity tables still work.|नक्शा लोड नहीं हुआ। हॉटस्पॉट और तालिकाएँ फिर भी काम करती हैं।|नकाशा उघडला नाही. हॉटस्पॉट आणि तक्ते तरीही चालतात.
{n} complaint|{0} शिकायत|{0} तक्रार
{n} complaints|{0} शिकायतें|{0} तक्रारी
{n} overdue|{0} समय-सीमा पार|{0} मुदत उलटलेल्या
Hotspot:|हॉटस्पॉट:|हॉटस्पॉट:
{n} cases ({n} open)|{0} मामले ({1} खुले)|{0} प्रकरणे ({1} खुली)
Avg. resolution|औसत निपटान समय|सरासरी निराकरण वेळ
SLOW|धीमा|संथ
District median resolution: {}.|जिले का मध्य निपटान समय: {0}।|जिल्ह्याचा मध्यक निराकरण वेळ: {0}.
Publish an area notice|क्षेत्र सूचना प्रकाशित करें|परिसर सूचना प्रसिद्ध करा
Citizens see it on their home screen in their own language. Fill at least one language. Leave area fields empty to show it everywhere.|नागरिक इसे अपनी भाषा में होम स्क्रीन पर देखते हैं। कम से कम एक भाषा भरें। हर जगह दिखाने के लिए क्षेत्र खाली छोड़ें।|नागरिकांना ती त्यांच्या भाषेत होम स्क्रीनवर दिसते. किमान एक भाषा भरा. सर्वत्र दाखवण्यासाठी क्षेत्र रिकामे ठेवा.
Title (English)|शीर्षक (अंग्रेज़ी)|शीर्षक (इंग्रजी)
Message (English)|संदेश (अंग्रेज़ी)|संदेश (इंग्रजी)
Taluka (optional)|तालुका (वैकल्पिक)|तालुका (ऐच्छिक)
Locality (optional)|इलाका (वैकल्पिक)|परिसर (ऐच्छिक)
Any category|कोई भी श्रेणी|कोणताही प्रकार
Starts (optional)|आरंभ (वैकल्पिक)|सुरुवात (ऐच्छिक)
Ends (optional)|समाप्ति (वैकल्पिक)|समाप्ती (ऐच्छिक)
Publish notice|सूचना प्रकाशित करें|सूचना प्रसिद्ध करा
All notices|सभी सूचनाएँ|सर्व सूचना
Title|शीर्षक|शीर्षक
Area|क्षेत्र|क्षेत्र
Window|समय अवधि|कालमर्यादा
now → open|अभी → खुला|आता → खुले
Hide|छिपाएँ|लपवा
Show|दिखाएँ|दाखवा
No notices yet|अभी कोई सूचना नहीं|अद्याप सूचना नाही
Notice published|सूचना प्रकाशित हुई|सूचना प्रसिद्ध झाली
Could not publish|प्रकाशित नहीं हो सकी|प्रसिद्ध करता आली नाही
Failed|विफल|अयशस्वी
Files the three required scenarios through the real system as a dedicated demo citizen. Only these demo cases are ever removed by Reset; real complaints are never touched.|तीन ज़रूरी उदाहरण एक अलग डेमो नागरिक के रूप में असली प्रणाली में दर्ज करता है। रीसेट केवल इन्हें हटाता है; असली शिकायतें कभी नहीं छेड़ी जातीं।|तीन आवश्यक उदाहरणे स्वतंत्र डेमो नागरिक म्हणून खऱ्या प्रणालीत नोंदवते. रीसेट फक्त तीच काढते; खऱ्या तक्रारींना कधीही हात लागत नाही.
Demo cases now:|अभी डेमो मामले:|सध्याची डेमो प्रकरणे:
Load demo scenarios|डेमो उदाहरण लोड करें|डेमो उदाहरणे लोड करा
Reset demo data|डेमो डेटा रीसेट करें|डेमो माहिती रीसेट करा
Judge checklist|निर्णायक जाँच-सूची|परीक्षक तपासणी यादी
Routine case → shows as auto-handled with a trace link|सामान्य मामला → स्वतः निपटान के रूप में ट्रेस लिंक के साथ दिखता है|नेहमीचे प्रकरण → आपोआप हाताळलेले म्हणून ट्रेस लिंकसह दिसते
Sensitive case → held for a human officer, never auto-closed|संवेदनशील मामला → अधिकारी के लिए रोका जाता है, कभी स्वतः बंद नहीं|संवेदनशील प्रकरण → अधिकाऱ्यासाठी थांबवले जाते, कधीही आपोआप बंद होत नाही
Two similar reports → suggested duplicate group (see Duplicates tab)|दो मिलती रिपोर्ट → दोहराव समूह का सुझाव (दोहराव टैब देखें)|दोन सारखे अहवाल → पुनरावृत्त गटाची सूचना (पुनरावृत्ती टॅब पाहा)
Open citizen app|नागरिक ऐप खोलें|नागरिक ॲप उघडा
Result|परिणाम|निकाल
Nothing loaded in this session yet.|इस सत्र में अभी कुछ लोड नहीं हुआ।|या सत्रात अद्याप काही लोड झालेले नाही.
Already loaded ({n} cases):|पहले से लोड है ({0} मामले):|आधीच लोड आहे ({0} प्रकरणे):
. Press Reset first to start over.|। दोबारा शुरू करने के लिए पहले रीसेट दबाएँ।|. पुन्हा सुरू करण्यासाठी आधी रीसेट दाबा.
Scenario|उदाहरण|उदाहरण
Reference|संदर्भ|संदर्भ
Verdict|निर्णय|निर्णय
Trace|ट्रेस|ट्रेस
duplicate group suggested|दोहराव समूह सुझाया गया|पुनरावृत्त गट सुचवला
open ↗|खोलें ↗|उघडा ↗
none (tracing off or private)|नहीं (ट्रेसिंग बंद या निजी)|नाही (ट्रेसिंग बंद किंवा खाजगी)
Demo scenarios loaded|डेमो उदाहरण लोड हुए|डेमो उदाहरणे लोड झाली
Could not load|लोड नहीं हो सका|लोड करता आले नाही
Remove all demo cases? Real complaints are not affected.|सभी डेमो मामले हटाएँ? असली शिकायतों पर असर नहीं होगा।|सर्व डेमो प्रकरणे काढायची? खऱ्या तक्रारींवर परिणाम होणार नाही.
Removed {n} demo case(s).|{0} डेमो मामले हटाए गए।|{0} डेमो प्रकरणे काढली.
Demo data reset|डेमो डेटा रीसेट हुआ|डेमो माहिती रीसेट झाली
Danger to life or safety|जान या सुरक्षा को खतरा|जीव किंवा सुरक्षेला धोका
People affected|प्रभावित लोग|बाधित लोक
Vulnerable people at risk|कमज़ोर लोगों को जोखिम|असुरक्षित व्यक्तींना धोका
Duration|अवधि|कालावधी
Essential service disrupted|आवश्यक सेवा बाधित|अत्यावश्यक सेवा खंडित
Possible safety risk|संभावित सुरक्षा जोखिम|संभाव्य सुरक्षा धोका
Some factors are not scored yet|कुछ कारकों का अंक अभी नहीं दिया गया|काही घटकांना अद्याप गुण दिलेले नाहीत
Low confidence in the assessment|आकलन पर कम भरोसा|मूल्यांकनावर कमी खात्री
Danger words in the complaint|शिकायत में खतरे वाले शब्द|तक्रारीत धोक्याचे शब्द
Evidence disagrees|साक्ष्य आपस में मेल नहीं खाते|पुरावे जुळत नाहीत
AI was unavailable|AI उपलब्ध नहीं था|AI उपलब्ध नव्हते
Possible duplicate to check|संभावित दोहराव जाँचें|संभाव्य पुनरावृत्ती तपासा
Category minimum: at least {}|श्रेणी का न्यूनतम: कम से कम {0}|प्रकाराचा किमान स्तर: किमान {0}
Safety rule: at least {}|सुरक्षा नियम: कम से कम {0}|सुरक्षा नियम: किमान {0}
Safety model: at least {}|सुरक्षा मॉडल: कम से कम {0}|सुरक्षा मॉडेल: किमान {0}
Factor scores: at least {}|कारक अंक: कम से कम {0}|घटक गुण: किमान {0}
Matching report: at least {}|मिलती रिपोर्ट: कम से कम {0}|जुळणारा अहवाल: किमान {0}
Citizen dispute: at least {}|नागरिक आपत्ति: कम से कम {0}|नागरिक आक्षेप: किमान {0}
Deadline risk: at least {}|समय-सीमा जोखिम: कम से कम {0}|मुदत धोका: किमान {0}
Reviewer agent: at least {}|समीक्षक एजेंट: कम से कम {0}|पुनरावलोकन एजंट: किमान {0}
Assessor: threat to life: at least {}|आकलनकर्ता: जान को खतरा: कम से कम {0}|मूल्यांकक: जीवाला धोका: किमान {0}
Raised by an officer: at least {}|अधिकारी ने बढ़ाया: कम से कम {0}|अधिकाऱ्याने वाढवले: किमान {0}
Retry|फिर कोशिश करें|पुन्हा प्रयत्न करा
Could not load: {}|लोड नहीं हो सका: {0}|लोड करता आले नाही: {0}
severity {n}|गंभीरता {0}|गांभीर्य {0}
waiting {n} day(s) (+{n})|{0} दिन से प्रतीक्षा (+{1})|{0} दिवसांपासून प्रतीक्षा (+{1})
{n} more citizen(s) (+{n})|{0} और नागरिक (+{1})|आणखी {0} नागरिक (+{1})
emergency, so listed first|आपातकाल, इसलिए सबसे ऊपर|आणीबाणी, म्हणून सर्वात वर
confirmed incident|पुष्ट घटना|निश्चित घटना
level set by an officer|स्तर अधिकारी ने तय किया|स्तर अधिकाऱ्याने ठरवला
deadline missed|समय-सीमा चूक गई|मुदत चुकली
some factors unknown|कुछ कारक अज्ञात|काही घटक अज्ञात
Rank score {n}.|क्रम अंक {0}।|क्रम गुण {0}.
{n} reports: {}|{0} रिपोर्ट: {1}|{0} अहवाल: {1}
Loading the queue…|कतार लोड हो रही है…|रांग लोड होत आहे…
The priority queue is turned off. Use the other queue tab.|प्राथमिकता कतार बंद है। दूसरा कतार टैब उपयोग करें।|प्राधान्य रांग बंद आहे. दुसरा रांग टॅब वापरा.
Priority queue ({n})|प्राथमिकता कतार ({0})|प्राधान्य रांग ({0})
Priority queue|प्राथमिकता कतार|प्राधान्य रांग
No open complaints.|कोई खुली शिकायत नहीं।|कोणतीही खुली तक्रार नाही.
{n} emergency and {n} missed-deadline alert(s).|{0} आपातकाल और {1} समय-सीमा चूक चेतावनी।|{0} आणीबाणी आणि {1} मुदत चुकल्याचे इशारे.
Alerts could not be loaded.|चेतावनियाँ लोड नहीं हो सकीं।|इशारे लोड करता आले नाहीत.
Select a complaint to see why it has this level.|स्तर का कारण देखने के लिए शिकायत चुनें।|हा स्तर का आहे ते पाहण्यासाठी तक्रार निवडा.
Why this level|यह स्तर क्यों|हा स्तर का
No recorded evidence (filed before six-level scoring).|कोई दर्ज आधार नहीं (छह-स्तरीय अंकन से पहले की शिकायत)।|नोंदलेला आधार नाही (सहा-स्तरीय गुणांकनापूर्वीची तक्रार).
Factor scores|कारक अंक|घटक गुण
unknown|अज्ञात|अज्ञात
Review flags|जाँच संकेत|तपासणी खुणा
Nothing to review.|जाँचने को कुछ नहीं।|तपासण्यासारखे काही नाही.
Note (required) to mark reviewed|जाँचा हुआ चिह्नित करने के लिए नोट (ज़रूरी)|तपासले म्हणून नोंदवण्यासाठी टीप (आवश्यक)
Mark reviewed|जाँचा हुआ चिह्नित करें|तपासले म्हणून नोंदवा
A note is required.|नोट ज़रूरी है।|टीप आवश्यक आहे.
Marked reviewed|जाँचा हुआ चिह्नित|तपासले म्हणून नोंदले
Override the level|स्तर बदलें (अधिकारी निर्णय)|स्तर बदला (अधिकारी निर्णय)
Choose a new level|नया स्तर चुनें|नवीन स्तर निवडा
New level|नया स्तर|नवीन स्तर
Why are you changing it? (required)|आप इसे क्यों बदल रहे हैं? (ज़रूरी)|आपण तो का बदलत आहात? (आवश्यक)
Change level|स्तर बदलें|स्तर बदला
Choose a level and write a note.|स्तर चुनें और नोट लिखें।|स्तर निवडा आणि टीप लिहा.
Level changed|स्तर बदला गया|स्तर बदलला
No other level is available to you.|आपके लिए कोई और स्तर उपलब्ध नहीं।|आपल्यासाठी दुसरा स्तर उपलब्ध नाही.
Duplicate reports|दोहराई रिपोर्ट|पुनरावृत्त अहवाल
Agent actions|एजेंट की कार्रवाइयाँ|एजंटच्या कृती
Quotes are not shown for confidential cases.|गोपनीय मामलों के उद्धरण नहीं दिखाए जाते।|गोपनीय प्रकरणांतील उतारे दाखवले जात नाहीत.
Loading quotes…|उद्धरण लोड हो रहे हैं…|उतारे लोड होत आहेत…
No quotes recorded.|कोई उद्धरण दर्ज नहीं।|उतारे नोंदलेले नाहीत.
Quotes are unavailable (assessor turned off).|उद्धरण उपलब्ध नहीं (आकलनकर्ता बंद है)।|उतारे उपलब्ध नाहीत (मूल्यांकक बंद आहे).
Confidential cases are not grouped.|गोपनीय मामलों का समूह नहीं बनाया जाता।|गोपनीय प्रकरणांचे गट केले जात नाहीत.
first report|पहली रिपोर्ट|पहिला अहवाल
Duplicate confirmed|दोहराव की पुष्टि हुई|पुनरावृत्ती निश्चित झाली
Duplicate rejected|दोहराव अस्वीकृत|पुनरावृत्ती नाकारली
No duplicate group for this case.|इस मामले का कोई दोहराव समूह नहीं।|या प्रकरणाचा पुनरावृत्त गट नाही.
No agent actions on this case.|इस मामले पर एजेंट की कोई कार्रवाई नहीं।|या प्रकरणावर एजंटची कृती नाही.
Agent records are unavailable.|एजेंट रिकॉर्ड उपलब्ध नहीं।|एजंट नोंदी उपलब्ध नाहीत.
Similar past cases|पिछले मिलते-जुलते मामले|पूर्वीची सारखी प्रकरणे
Searching…|खोज जारी…|शोध सुरू…
Evidence search is switched off.|पुराने मामलों की खोज बंद है।|जुन्या प्रकरणांचा शोध बंद आहे.
Unavailable: {}|उपलब्ध नहीं: {0}|उपलब्ध नाही: {0}
Not available for confidential cases.|गोपनीय मामलों के लिए उपलब्ध नहीं।|गोपनीय प्रकरणांसाठी उपलब्ध नाही.
Keyword match only: meaning-based search is not on.|केवल शब्द मिलान: अर्थ-आधारित खोज बंद है।|फक्त शब्द जुळणी: अर्थाधारित शोध बंद आहे.
Analysis|विश्लेषण|विश्लेषण
District Stats|जिल्हा आकडेवारी|ज़िला आँकड़े
No close precedent found. Decide from the complaint itself.|कोई मिलता पुराना मामला नहीं। शिकायत के आधार पर निर्णय लें।|जवळचे पूर्वीचे प्रकरण नाही. तक्रारीवरूनच निर्णय घ्या.
No action recorded|कोई कार्रवाई दर्ज नहीं|कृती नोंदलेली नाही
Duration unknown|अवधि अज्ञात|कालावधी अज्ञात
{n} days|{0} दिन|{0} दिवस
No feedback|कोई प्रतिक्रिया नहीं|अभिप्राय नाही
{n} matching record(s)|{0} मिलते रिकॉर्ड|{0} जुळणाऱ्या नोंदी
Why shown: {}|क्यों दिखाया: {0}|का दाखवले: {0}
AI summary (check it): {}|AI सारांश (जाँचें): {0}|AI सारांश (तपासा): {0}
Field work|फ़ील्ड कार्य|क्षेत्रीय काम
Assigned|सौंपा गया|सोपवले
Work in progress|काम जारी|काम सुरू
Waiting for your approval|आपके अनुमोदन की प्रतीक्षा|आपल्या मंजुरीच्या प्रतीक्षेत
Waiting for approval|अनुमोदन की प्रतीक्षा|मंजुरीच्या प्रतीक्षेत
Sent back to worker|कर्मचारी को लौटाया|कर्मचाऱ्याकडे परत पाठवले
Approved|अनुमोदित|मंजूर
due {}|अंतिम तारीख {0}|अंतिम तारीख {0}
Due {}|अंतिम तारीख {0}|अंतिम तारीख {0}
Not assigned yet; it is assigned automatically within a minute.|अभी सौंपा नहीं गया; एक मिनट में अपने-आप सौंपा जाएगा।|अद्याप सोपवलेले नाही; एका मिनिटात आपोआप सोपवले जाईल.
No field worker in this department. Add one in the Field Work tab.|इस विभाग में कोई फ़ील्ड कर्मचारी नहीं। फ़ील्ड कार्य टैब में जोड़ें।|या विभागात क्षेत्रीय कर्मचारी नाही. क्षेत्रीय काम टॅबमध्ये जोडा.
Not sent to field workers (needs your review, sensitive, or already resolved).|फ़ील्ड कर्मचारी को नहीं भेजा गया (आपकी जाँच ज़रूरी, संवेदनशील, या पहले से हल)।|क्षेत्रीय कर्मचाऱ्याकडे पाठवले नाही (आपली तपासणी आवश्यक, संवेदनशील, किंवा आधीच निकाली).
Disputed by the citizen|नागरिक ने आपत्ति की|नागरिकाने आक्षेप घेतला
Disputed|आपत्ति|आक्षेप
Approve and resolve|अनुमोदन कर हल करें|मंजूर करून निकाली काढा
What still needs doing?|अभी क्या करना बाकी है?|अजून काय करायचे बाकी आहे?
Send back|लौटाएँ|परत पाठवा
Worker|कर्मचारी|कर्मचारी
Reassign|दूसरे को सौंपें|दुसऱ्याला सोपवा
Waiting for approval:|अनुमोदन की प्रतीक्षा:|मंजुरीच्या प्रतीक्षेत:
In progress:|काम जारी:|काम सुरू:
Overdue:|समय-सीमा पार:|मुदत उलटली:
Token / reference|टोकन / संदर्भ|टोकन / संदर्भ
Place|स्थान|ठिकाण
Step|चरण|टप्पा
Due|अंतिम तारीख|अंतिम तारीख
No field jobs.|कोई फ़ील्ड काम नहीं।|क्षेत्रीय काम नाही.
Select a job to open its case.|मामला खोलने के लिए काम चुनें।|प्रकरण उघडण्यासाठी काम निवडा.
Field workers|फ़ील्ड कर्मचारी|क्षेत्रीय कर्मचारी
None yet|अभी कोई नहीं|अद्याप कोणी नाही
Password (10+)|पासवर्ड (10+)|पासवर्ड (10+)
Add|जोड़ें|जोडा
Workers sign in at /worker.|कर्मचारी /worker पर साइन इन करते हैं।|कर्मचारी /worker वर साइन इन करतात.
Worker added|कर्मचारी जोड़ा गया|कर्मचारी जोडला
Search words, reference number or token (press Enter)|शब्द, संदर्भ संख्या या टोकन से खोजें (Enter दबाएँ)|शब्द, संदर्भ क्रमांक किंवा टोकनने शोधा (Enter दाबा)
Area (taluka or locality)|क्षेत्र (तालुका या इलाका)|क्षेत्र (तालुका किंवा परिसर)
Category|श्रेणी|प्रकार
Filed from|दर्ज तारीख से|नोंद तारखेपासून
Filed to|दर्ज तारीख तक|नोंद तारखेपर्यंत
Serial number|क्रम संख्या|अनुक्रमांक
Closed too|बंद भी|बंद सुद्धा
Download CSV|CSV डाउनलोड करें|CSV डाउनलोड करा
Select a case to open it.|खोलने के लिए मामला चुनें।|उघडण्यासाठी प्रकरण निवडा.
every match|सभी परिणाम|सर्व निकाल
{n} urgent|{0} तत्काल|{0} तातडीच्या
Urgency:|तात्कालिकता:|तातडी:
Status:|स्थिति:|स्थिती:
Department:|विभाग:|विभाग:
Urgency: {}|तात्कालिकता: {0}|तातडी: {0}
Status: {}|स्थिति: {0}|स्थिती: {0}
Department: {}|विभाग: {0}|विभाग: {0}
Total: {n}|कुल: {0}|एकूण: {0}
none|कोई नहीं|काही नाही
No department yet|अभी कोई विभाग नहीं|अद्याप विभाग नाही
Not yet classified|अभी वर्गीकृत नहीं|अद्याप वर्गीकरण नाही
L1 Minimal {n}|L1 न्यूनतम {0}|L1 अत्यल्प {0}
L2 Low {n}|L2 कम {0}|L2 कमी {0}
L3 Moderate {n}|L3 मध्यम {0}|L3 मध्यम {0}
L4 High {n}|L4 उच्च {0}|L4 उच्च {0}
L5 Severe {n}|L5 गंभीर {0}|L5 गंभीर {0}
L6 Emergency {n}|L6 आपातकाल {0}|L6 आणीबाणी {0}
Exact matches ({n})|सटीक परिणाम ({0})|अचूक निकाल ({0})
Possibly related ({n})|संभवतः संबंधित ({0})|संभाव्य संबंधित ({0})
{n} case(s) could not be decrypted: only their number and place were searched.|{0} मामले पढ़े नहीं जा सके: केवल उनकी संख्या और स्थान खोजे गए।|{0} प्रकरणे वाचता आली नाहीत: फक्त त्यांचा क्रमांक व ठिकाण शोधले.
Incident #{n}: {n} report(s) in this list|घटना #{0}: इस सूची में {1} रिपोर्ट|घटना #{0}: या यादीत {1} अहवाल
No cases match.|कोई मेल खाता मामला नहीं।|जुळणारे प्रकरण नाही.
Previous|पिछला|मागील
Next|अगला|पुढील
{n}–{n} of {n}|{2} में से {0}–{1}|{2} पैकी {0}–{1}
Reference number|संदर्भ संख्या|संदर्भ क्रमांक
Token|टोकन|टोकन
Exact reference number or token|सटीक संदर्भ संख्या या टोकन|अचूक संदर्भ क्रमांक किंवा टोकन
Part of the reference number|संदर्भ संख्या का भाग|संदर्भ क्रमांकाचा भाग
Part of the token|टोकन का भाग|टोकनचा भाग
Contains “{}”|“{0}” मौजूद है|“{0}” आहे
Contains your words: {}|आपके शब्द मौजूद हैं: {0}|आपले शब्द आहेत: {0}
Same meaning: {}|समान अर्थ: {0}|समान अर्थ: {0}
Close spelling: {}|मिलती वर्तनी: {0}|जवळचे स्पेलिंग: {0}
Filed under “{}”|“{0}” श्रेणी में दर्ज|“{0}” प्रकारात नोंद
My tasks|मेरे काम|माझी कामे
Language|भाषा|भाषा
No tasks right now.|अभी कोई काम नहीं।|सध्या कोणतेही काम नाही.
The citizen disputed this job|नागरिक ने इस काम पर आपत्ति की है|नागरिकाने या कामावर आक्षेप घेतला आहे
The reason is not shown. Ask your officer.|कारण नहीं दिखाया गया है। अपने अधिकारी से पूछें।|कारण दाखवलेले नाही. आपल्या अधिकाऱ्यांना विचारा.
Sent back|लौटाया गया|परत पाठवले
Your note|आपका नोट|आपली नोंद
Citizen disputed the earlier fix|नागरिक ने पिछले काम पर आपत्ति की|नागरिकाने आधीच्या कामावर आक्षेप घेतला
After photo|काम के बाद की फ़ोटो|कामानंतरचा फोटो
Photo from citizen|नागरिक की फ़ोटो|नागरिकाचा फोटो
Start work|काम शुरू करें|काम सुरू करा
What did you do?|आपने क्या किया?|आपण काय केले?
Work done|किया गया काम|केलेले काम
Photo of the finished work|पूरे हुए काम की फ़ोटो|पूर्ण कामाचा फोटो
Submit for approval|अनुमोदन के लिए भेजें|मंजुरीसाठी पाठवा
Add a note and a photo.|नोट और फ़ोटो जोड़ें।|नोंद आणि फोटो जोडा.
Waiting for the officer to approve.|अधिकारी के अनुमोदन की प्रतीक्षा।|अधिकाऱ्यांच्या मंजुरीची प्रतीक्षा.
Could not do that. Check your entry and try again.|यह नहीं हो सका। अपनी जानकारी जाँचकर फिर कोशिश करें।|हे करता आले नाही. माहिती तपासून पुन्हा प्रयत्न करा.
Request failed|अनुरोध विफल|विनंती अयशस्वी
Failed to fetch|सर्वर से संपर्क नहीं हो सका|सर्व्हरशी संपर्क झाला नाही
Incorrect username or password|उपयोगकर्ता नाम या पासवर्ड गलत है|वापरकर्ता नाव किंवा पासवर्ड चुकीचा आहे
Invalid or expired session|सत्र समाप्त हो गया है|सत्र संपले आहे
captcha_failed|कैप्चा जाँच विफल|कॅप्चा तपासणी अयशस्वी
captcha_unavailable|कैप्चा उपलब्ध नहीं|कॅप्चा उपलब्ध नाही
too_many_attempts|बहुत अधिक प्रयास|खूप प्रयत्न झाले
Too many failed attempts. Please wait and try again.|बहुत बार गलत प्रयास। थोड़ा रुककर कोशिश करें।|अनेक अयशस्वी प्रयत्न. थोडे थांबून प्रयत्न करा.
Too many requests. Please slow down.|बहुत अधिक अनुरोध। कृपया धीरे करें।|खूप विनंत्या. कृपया सावकाश.
You are sending requests too fast. Please wait a moment.|आप बहुत तेज़ अनुरोध भेज रहे हैं। थोड़ा रुकें।|आपण फार जलद विनंत्या पाठवत आहात. थोडे थांबा.
Confidential cases are not sent to the translation service|गोपनीय मामले अनुवाद सेवा को नहीं भेजे जाते|गोपनीय प्रकरणे भाषांतर सेवेकडे पाठवली जात नाहीत
Translation is switched off|अनुवाद बंद है|भाषांतर बंद आहे
Translation service is not configured|अनुवाद सेवा सेट नहीं है|भाषांतर सेवा सेट केलेली नाही
Translation service is unavailable right now|अनुवाद सेवा अभी उपलब्ध नहीं|भाषांतर सेवा सध्या उपलब्ध नाही
Translation service returned nothing|अनुवाद सेवा से कुछ नहीं मिला|भाषांतर सेवेकडून काही मिळाले नाही
Nothing to translate|अनुवाद के लिए कुछ नहीं|भाषांतरासाठी काही नाही
Text is too long (max {n} characters)|पाठ बहुत लंबा है (अधिकतम {0} अक्षर)|मजकूर फार मोठा आहे (कमाल {0} अक्षरे)
There is no worker note to translate|अनुवाद के लिए कर्मचारी का कोई नोट नहीं|भाषांतरासाठी कर्मचाऱ्याची नोंद नाही
This group includes cases outside your department. An admin has to confirm it.|इस समूह में आपके विभाग से बाहर के मामले हैं। एडमिन को पुष्टि करनी होगी।|या गटात आपल्या विभागाबाहेरील प्रकरणे आहेत. प्रशासकाने निश्चित करावे लागेल.
You can add workers only to your own department|आप केवल अपने विभाग में कर्मचारी जोड़ सकते हैं|आपण फक्त आपल्या विभागात कर्मचारी जोडू शकता
You can only open your own department|आप केवल अपना विभाग खोल सकते हैं|आपण फक्त आपला विभाग उघडू शकता
Correction not found|सुधार नहीं मिला|दुरुस्ती सापडली नाही
Grievance not found|शिकायत नहीं मिली|तक्रार सापडली नाही
Notice not found|सूचना नहीं मिली|सूचना सापडली नाही
Pending approval request not found|लंबित अनुरोध नहीं मिला|प्रलंबित विनंती सापडली नाही
Photo not found|फ़ोटो नहीं मिली|फोटो सापडला नाही
Task not found|काम नहीं मिला|काम सापडले नाही
User not found|उपयोगकर्ता नहीं मिला|वापरकर्ता सापडला नाही
not_found|नहीं मिला|सापडले नाही
Not Found|नहीं मिला|सापडले नाही
Forbidden|अनुमति नहीं|परवानगी नाही
Insufficient permissions|अनुमति पर्याप्त नहीं|पुरेशी परवानगी नाही
Not authenticated|साइन इन नहीं है|साइन इन केलेले नाही
Maximum 3 photos per complaint|एक शिकायत पर अधिकतम 3 फ़ोटो|एका तक्रारीवर कमाल 3 फोटो
Nothing is waiting for approval|अनुमोदन के लिए कुछ नहीं है|मंजुरीसाठी काहीही नाही
Start the task first|पहले काम शुरू करें|आधी काम सुरू करा
That is already the case's category.|मामले की श्रेणी पहले से यही है।|प्रकरणाचा प्रकार आधीच हाच आहे.
That username is taken|यह उपयोगकर्ता नाम पहले से है|हे वापरकर्ता नाव आधीच घेतलेले आहे
Username already taken|यह उपयोगकर्ता नाम पहले से है|हे वापरकर्ता नाव आधीच घेतलेले आहे
This case cannot go to a field worker|यह मामला फ़ील्ड कर्मचारी को नहीं भेजा जा सकता|हे प्रकरण क्षेत्रीय कर्मचाऱ्याकडे पाठवता येत नाही
This case is closed: the citizen already confirmed the resolution.|यह मामला बंद है: नागरिक समाधान की पुष्टि कर चुका है।|हे प्रकरण बंद आहे: नागरिकाने निराकरण आधीच मान्य केले आहे.
This task is already started or finished|यह काम पहले ही शुरू या पूरा हो चुका है|हे काम आधीच सुरू किंवा पूर्ण झाले आहे
You cannot disable or demote your own admin account|आप अपना एडमिन खाता बंद या कम नहीं कर सकते|आपण स्वतःचे प्रशासक खाते बंद किंवा कमी करू शकत नाही
email_in_use|यह ईमेल पहले से उपयोग में है|हा ईमेल आधीच वापरात आहे
open_cases|खुले मामले बाकी हैं|खुली प्रकरणे बाकी आहेत
Photo too large (max 3 MB)|फ़ोटो बहुत बड़ी है (अधिकतम 3 MB)|फोटो फार मोठा आहे (कमाल 3 MB)
Only JPEG, PNG or WebP photos are allowed|केवल JPEG, PNG या WebP फ़ोटो चलेंगी|फक्त JPEG, PNG किंवा WebP फोटो चालतील
Choose an active worker of this department|इस विभाग का सक्रिय कर्मचारी चुनें|या विभागाचा सक्रिय कर्मचारी निवडा
Could not process the image|फ़ोटो संसाधित नहीं हो सकी|फोटोवर प्रक्रिया करता आली नाही
Give the notice a message in at least one language|कम से कम एक भाषा में संदेश दें|किमान एका भाषेत संदेश द्या
Give the notice a title in at least one language|कम से कम एक भाषा में शीर्षक दें|किमान एका भाषेत शीर्षक द्या
Invalid coordinates|निर्देशांक गलत हैं|निर्देशांक चुकीचे आहेत
Invalid role|भूमिका गलत है|भूमिका चुकीची आहे
Role must be CITIZEN, OFFICER or ADMIN|भूमिका CITIZEN, OFFICER या ADMIN होनी चाहिए|भूमिका CITIZEN, OFFICER किंवा ADMIN असावी
Resolution photo appears identical to the citizen's original 'before' photo. Please upload an after-fix photo.|यह फ़ोटो नागरिक की पहले वाली फ़ोटो जैसी है। काम के बाद की फ़ोटो डालें।|हा फोटो नागरिकाच्या आधीच्या फोटोसारखाच आहे. कामानंतरचा फोटो द्या.
This looks like the citizen's own photo. Take a photo of the finished work.|यह नागरिक की ही फ़ोटो लगती है। पूरे हुए काम की फ़ोटो लें।|हा नागरिकाचाच फोटो वाटतो. पूर्ण कामाचा फोटो घ्या.
This password is publicly known. Please choose another.|यह पासवर्ड सार्वजनिक रूप से ज्ञात है। दूसरा चुनें।|हा पासवर्ड सर्वश्रुत आहे. दुसरा निवडा.
password_publicly_known|यह पासवर्ड सार्वजनिक रूप से ज्ञात है|हा पासवर्ड सर्वश्रुत आहे
password_is_username|पासवर्ड उपयोगकर्ता नाम जैसा नहीं हो सकता|पासवर्ड वापरकर्ता नावासारखा असू शकत नाही
This suggestion has expired.|यह सुझाव अब मान्य नहीं।|ही सूचना आता वैध नाही.
The end time must be after the start time|समाप्ति समय आरंभ के बाद होना चाहिए|समाप्ती वेळ सुरुवातीनंतर असावी
Unknown category|अज्ञात श्रेणी|अज्ञात प्रकार
Unknown category_id|अज्ञात श्रेणी|अज्ञात प्रकार
Unknown department|अज्ञात विभाग|अज्ञात विभाग
Username must be 3-40 chars: letters, digits, _ . -|उपयोगकर्ता नाम 3-40 अक्षर का हो: अक्षर, अंक, _ . -|वापरकर्ता नाव 3-40 अक्षरांचे असावे: अक्षरे, अंक, _ . -
Status must be one of {}|स्थिति इनमें से हो: {0}|स्थिती यांपैकी असावी: {0}
Could not allocate unique ticket reference|शिकायत संख्या नहीं बन सकी|तक्रार क्रमांक तयार करता आला नाही
Something went wrong on our side. Please try again.|हमारी ओर से गड़बड़ हुई। फिर कोशिश करें।|आमच्याकडून चूक झाली. पुन्हा प्रयत्न करा.
CITIZEN|नागरिक|नागरिक
WORKER|कर्मचारी|कर्मचारी
CRITICAL|अति गंभीर|अतिगंभीर
HIGH|उच्च|उच्च
MEDIUM|मध्यम|मध्यम
ELEVATED|बढ़ा हुआ|वाढलेला
NORMAL|सामान्य|सामान्य
Worker cannot complete|कर्मचारी काम पूरा नहीं कर सकता|कर्मचारी काम पूर्ण करू शकत नाही
No worker available|कोई कर्मचारी उपलब्ध नहीं|कोणताही कर्मचारी उपलब्ध नाही
Assign|सौंपें|सोपवा
Chosen by an officer|अधिकारी ने चुना|अधिकाऱ्याने निवडले
Assignment history|सौंपने का इतिहास|सोपवणीचा इतिहास
{n} open, {n} overdue|{0} बाकी, {1} समय से पीछे|{0} प्रलंबित, {1} मुदत उलटलेली
Why can you not do this job?|आप यह काम क्यों नहीं कर सकते?|तुम्ही हे काम का करू शकत नाही?
Cannot complete|पूरा नहीं कर सकता|पूर्ण करू शकत नाही
Write a reason first.|पहले कारण लिखें।|आधी कारण लिहा.
`;

  var ROWS = TABLE.trim().split('\n').map(function (l) { return l.split('|'); });
  var lang = 'en';
  try { lang = localStorage.getItem('gr_lang') || 'en'; } catch (e) { /* private mode */ }
  var col = lang === 'hi' ? 1 : lang === 'mr' ? 2 : 0;
  var exact = new Map(), patterns = [];
  ROWS.forEach(function (r) {
    if (!/\{n?\}/.test(r[0])) { exact.set(r[0], r); return; }
    var src = r[0].split(/(\{n?\})/).map(function (part) {
      if (part === '{n}') return '([0-9]+(?:\\.[0-9]+)?)';
      if (part === '{}') return '(.+?)';
      return part.replace(/[.*+?^$()|[\]\\{}]/g, '\\$&');
    }).join('');
    patterns.push({ rx: new RegExp('^' + src + '$', 's'), row: r, weight: r[0].replace(/\{n?\}/g, '').length });
  });
  patterns.sort(function (a, b) { return b.weight - a.weight; });

  function one(s) {
    var row = exact.get(s);
    if (row) return row[col];
    for (var i = 0; i < patterns.length; i++) {
      var m = patterns[i].rx.exec(s);
      if (m) return patterns[i].row[col].replace(/\{(\d)\}/g, function (_, n) { return t(m[Number(n) + 1]); });
    }
    return null;
  }

  function t(text) {
    if (!col) return text;
    var m = /^(\s*)([\s\S]*?)(\s*)$/.exec(String(text));
    var core = m[2].replace(/\s+/g, ' ');
    if (!core) return text;
    var out = one(core);
    var counted = out === null && /^(.+) (\d+)$/.exec(core);    // "IN_PROGRESS 12" in the totals
    if (counted && exact.has(counted[1])) out = exact.get(counted[1])[col] + ' ' + counted[2];
    if (out === null && core.indexOf('·') >= 0) {           // "12 open · 3 overdue": each part on its own
      var parts = core.split('·').map(function (p) { return t(p); });
      out = parts.join('·') === core ? null : parts.join('·');
    }
    if (out === null) {                                     // a leading bullet, bracket or symbol
      var lead = /^([·⚠🔒#:()\-–—\s]+)([\s\S]+)$/u.exec(core);
      if (lead) { var rest = one(lead[2]); if (rest !== null) out = lead[1] + rest; }
    }
    return out === null ? text : m[1] + out + m[3];
  }

  var ATTRS = ['placeholder', 'title', 'aria-label', 'alt'];
  var SKIP = '[translate="no"],script,style,code,textarea';

  function textNode(n) {
    var p = n.parentElement;
    if (!p || p.closest(SKIP)) return;
    var next = t(n.nodeValue);
    if (next === n.nodeValue) return;
    if (p.tagName === 'OPTION' && !p.hasAttribute('value')) p.setAttribute('value', n.nodeValue);
    n.nodeValue = next;
  }
  function attrs(el) {
    if (el.closest('[translate="no"]')) return;
    ATTRS.forEach(function (a) {
      var v = el.getAttribute(a);
      if (v) { var next = t(v); if (next !== v) el.setAttribute(a, next); }
    });
  }
  function walk(node) {
    if (node.nodeType === 3) return textNode(node);
    if (node.nodeType !== 1) return;
    attrs(node);
    var w = document.createTreeWalker(node, NodeFilter.SHOW_TEXT | NodeFilter.SHOW_ELEMENT), n;
    while ((n = w.nextNode())) { if (n.nodeType === 3) textNode(n); else attrs(n); }
  }

  function showTranslation(box, r) {
    var make = function (cls, text, own) {
      var d = document.createElement('div');
      d.className = cls; d.textContent = text;
      if (own) d.setAttribute('translate', 'no');
      return d;
    };
    box.replaceChildren(make('text-break', r.translated_text || '—', true),
      make('small text-muted fst-italic', r.machine_translated ? 'Machine translation. Check it against the original.' : 'This is already in your language.'));
    if (r.verified === false) box.appendChild(make('small text-danger', 'Some numbers may have changed. Check the original.'));
  }

  window.I18N = { lang: lang, t: t, showTranslation: showTranslation,
    name: function () { return { en: 'English', hi: 'Hindi', mr: 'Marathi' }[lang]; } };

  var sel = document.getElementById('langSel');
  if (sel) {
    sel.value = lang;
    sel.addEventListener('change', function () {
      try { localStorage.setItem('gr_lang', sel.value); } catch (e) { /* private mode */ }
      location.reload();
    });
  }
  if (!col) return;
  document.documentElement.lang = lang;
  ['confirm', 'prompt', 'alert'].forEach(function (name) {
    var real = window[name].bind(window);
    window[name] = function (msg, value) { return name === 'prompt' ? real(t(msg), value) : real(t(msg)); };
  });
  document.title = t(document.title);
  walk(document.body);
  new MutationObserver(function (list) {
    list.forEach(function (m) {
      if (m.type === 'childList') m.addedNodes.forEach(walk);
      else if (m.type === 'characterData') textNode(m.target);
      else attrs(m.target);
    });
  }).observe(document.body, { childList: true, subtree: true, characterData: true, attributes: true, attributeFilter: ATTRS });
})();
