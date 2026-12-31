/* Track 5 strings: filing a complaint (review, sending, errors, success, voice, photos, draft).
   Loaded right after i18n.js. Hindi and Marathi were written by the developer and need native review.
   Placeholders: {n} {s} {max} are replaced by FILE.f(key, {..}). */
const FL = {
  en: {
    kept: 'We kept what you wrote.', again: 'Start again', photoAgain: 'Photos cannot be saved on this phone. Add them again if you reload the page.',
    revT: 'Check your complaint', revSub: 'Nothing is sent until you press Send.',
    revDesc: 'What you wrote', revLoc: 'Place', revPh: 'Photos', revNoPh: 'No photo (optional)', revCons: 'Consent',
    locGps: 'Pinned on the map (about {n} m)', locWeak: 'Approximate position. The landmark you typed helps the officer find the place.',
    locText: 'Address you typed', locNone: 'No place added yet',
    consentOk: 'I agree to share this complaint with the department so they can act on it.',
    edit: 'Back and edit', send: 'Send complaint', sending: 'Sending…', retry: 'Try again',
    rmPhoto: 'Remove photo {n}', photoAlt: 'Your photo {n}', counter: '{n} of {max} characters', counterOver: 'Too long: {n} of {max} characters. Please shorten it.',
    errOffline: 'No connection right now. Your complaint is saved on this phone and will be sent when you are online.',
    errTimeout: 'The server took too long. Your complaint is saved on this phone and will be sent again. It will not be filed twice.',
    errPhoto: 'The photo is too large or not a supported picture. Remove it or choose another one. Your text is kept.',
    errInvalid: 'Something in the form needs a change. Check the description and the place, then try again. Nothing was lost.',
    errWait: 'Too many tries. You can send again in {s} seconds.', errServer: 'The server had a problem. Nothing was lost. Please try again.',
    okT: 'Your complaint is registered', refL: 'Reference number', copy: 'Copy', copied: 'Copied', copyFail: 'Could not copy. Select the number and copy it by hand.',
    nextT: 'What happens next', nextB: 'Your complaint goes through these steps:', track: 'Track this complaint', another: 'File another complaint', home: 'Home',
    tokL: 'Group number',
    offT: 'Saved on this phone', offB: 'It will be sent when you are online. The reference number will appear here and in My complaints. Your photos are saved with it.',
    pendT: 'Waiting to be sent', pendRetry: 'Send now', pendDel: 'Delete', pendGone: 'Deleted from this phone.', pendSent: 'Sent. Reference number:',
    micAsk: 'Allow the microphone when your phone asks.', micRec: 'Recording… {s} s of {max} s', micStop: 'Stop recording', micProc: 'Turning your voice into text…',
    micDone: 'Check the text, change it if needed, then send.', micDenied: 'The microphone is blocked. Open your browser’s site settings, allow the microphone for this site, then try again.',
    micFail: 'We could not understand that. Try again or type.', micMax: 'You can record up to {max} seconds.',
    aCam: 'Add photo', aPin: 'My location', aMic: 'Speak', aSpk: 'Listen', aClose: 'Close', aBack: 'Back',
    simBack: 'Back to my complaint', fullErr: 'Please check the highlighted field.',
    enh: 'Improve wording', ph: 'Add photo', gp: 'My location',
    vdown2: 'Voice service is unavailable. Use the microphone button for your browser’s speech recognition, or type.', micHint: 'Recording… use the stop button to finish.',
    errConflict: 'This may already be registered. Check My complaints first. Pressing Send again files a new report.', joinGone: 'Not sent: it could not be added to the similar complaint, which may have expired. Press Send again to choose.', noSave: 'Not saved on this phone: storage is full or blocked, or you are signed out. Nothing was sent. Keep this screen open and try again.', stConflict: 'This may already be registered. Check My complaints before sending it as a new report.', stJoin: 'It can no longer be added to the similar complaint. You can send it as a separate report.', stFailed: 'The server did not accept this (error {n}).', stPhoto: 'Registered as {ref}. A photo is still waiting to be sent.', checkMine: 'Check my complaints', sendNew: 'Send as new report', sendAlone: 'Send separately', qAttention: 'A saved report needs your attention.', loAsk: 'Unsent reports on this phone: {n}. What should happen to them?', loKeep: 'Keep them and log out', loDiscard: 'Delete them and log out', loStay: 'Stay signed in'
  },
  hi: {
    kept: 'आपने जो लिखा था, हमने सँभालकर रखा है।', again: 'फिर से शुरू करें', photoAgain: 'फ़ोटो इस फ़ोन में सहेजी नहीं जा सकतीं। पेज दोबारा खुलने पर उन्हें फिर से जोड़ें।',
    revT: 'अपनी शिकायत जाँचें', revSub: 'भेजें दबाने तक कुछ भी नहीं भेजा जाएगा।',
    revDesc: 'आपने क्या लिखा', revLoc: 'स्थान', revPh: 'फ़ोटो', revNoPh: 'कोई फ़ोटो नहीं (वैकल्पिक)', revCons: 'सहमति',
    locGps: 'नक्शे पर चिह्नित (लगभग {n} मीटर)', locWeak: 'अनुमानित स्थान। आपके लिखे लैंडमार्क से अधिकारी को जगह खोजने में मदद मिलती है।',
    locText: 'आपका लिखा पता', locNone: 'अभी कोई स्थान नहीं जोड़ा',
    consentOk: 'मैं सहमत हूँ कि यह शिकायत विभाग के साथ साझा की जाए ताकि वे कार्रवाई कर सकें।',
    edit: 'वापस जाकर बदलें', send: 'शिकायत भेजें', sending: 'भेज रहे हैं…', retry: 'फिर कोशिश करें',
    rmPhoto: 'फ़ोटो {n} हटाएँ', photoAlt: 'आपकी फ़ोटो {n}', counter: '{max} में से {n} अक्षर', counterOver: 'बहुत लंबा: {max} में से {n} अक्षर। कृपया छोटा करें।',
    errOffline: 'अभी कनेक्शन नहीं है। आपकी शिकायत इस फ़ोन में सहेजी गई है और ऑनलाइन होने पर भेज दी जाएगी।',
    errTimeout: 'सर्वर ने बहुत देर लगाई। आपकी शिकायत इस फ़ोन में सहेजी गई है और फिर भेजी जाएगी। यह दो बार दर्ज नहीं होगी।',
    errPhoto: 'फ़ोटो बहुत बड़ी है या समर्थित तस्वीर नहीं है। उसे हटाएँ या दूसरी चुनें। आपका लिखा हुआ सुरक्षित है।',
    errInvalid: 'फ़ॉर्म में कुछ बदलना ज़रूरी है। विवरण और स्थान जाँचकर फिर कोशिश करें। कुछ भी खोया नहीं है।',
    errWait: 'बहुत ज़्यादा कोशिशें। आप {s} सेकंड बाद फिर भेज सकते हैं।', errServer: 'सर्वर में समस्या हुई। कुछ भी खोया नहीं है। कृपया फिर कोशिश करें।',
    okT: 'आपकी शिकायत दर्ज हो गई है', refL: 'संदर्भ क्रमांक', copy: 'कॉपी करें', copied: 'कॉपी हो गया', copyFail: 'कॉपी नहीं हो सका। नंबर चुनकर हाथ से कॉपी करें।',
    nextT: 'आगे क्या होगा', nextB: 'आपकी शिकायत इन चरणों से गुज़रती है:', track: 'इस शिकायत की स्थिति देखें', another: 'एक और शिकायत दर्ज करें', home: 'होम',
    tokL: 'समूह क्रमांक',
    offT: 'इस फ़ोन में सहेजी गई', offB: 'ऑनलाइन होने पर यह भेज दी जाएगी। संदर्भ क्रमांक यहाँ और मेरी शिकायतें में दिखेगा। आपकी फ़ोटो भी साथ सहेजी गई हैं।',
    pendT: 'भेजे जाने की प्रतीक्षा में', pendRetry: 'अभी भेजें', pendDel: 'हटाएँ', pendGone: 'इस फ़ोन से हटा दी गई।', pendSent: 'भेज दी गई। संदर्भ क्रमांक:',
    micAsk: 'फ़ोन पूछे तो माइक्रोफ़ोन की अनुमति दें।', micRec: 'रिकॉर्डिंग जारी… {max} में से {s} सेकंड', micStop: 'रिकॉर्डिंग रोकें', micProc: 'आपकी आवाज़ को लिखित रूप में बदल रहे हैं…',
    micDone: 'लिखा हुआ जाँचें, ज़रूरत हो तो बदलें, फिर भेजें।', micDenied: 'माइक्रोफ़ोन बंद है। ब्राउज़र की साइट सेटिंग खोलें, इस साइट के लिए माइक्रोफ़ोन की अनुमति दें और फिर कोशिश करें।',
    micFail: 'हम यह समझ नहीं पाए। फिर कोशिश करें या टाइप करें।', micMax: 'आप {max} सेकंड तक रिकॉर्ड कर सकते हैं।',
    aCam: 'फ़ोटो जोड़ें', aPin: 'मेरी लोकेशन', aMic: 'बोलें', aSpk: 'सुनें', aClose: 'बंद करें', aBack: 'वापस',
    simBack: 'अपनी शिकायत पर वापस जाएँ', fullErr: 'कृपया चिह्नित जगह जाँचें।',
    enh: 'शब्द सुधारें', ph: 'फ़ोटो जोड़ें', gp: 'मेरी लोकेशन',
    vdown2: 'वॉइस सेवा अभी उपलब्ध नहीं है। ब्राउज़र की स्पीच पहचान के लिए माइक्रोफ़ोन बटन दबाएँ, या टाइप करें।', micHint: 'रिकॉर्डिंग जारी… पूरा करने के लिए रोकें बटन दबाएँ।',
    errConflict: 'हो सकता है यह पहले ही दर्ज हो चुकी हो। पहले मेरी शिकायतें देखें। फिर से भेजें दबाने पर नई शिकायत दर्ज होगी।', joinGone: 'नहीं भेजी गई: इसे मिलती-जुलती शिकायत में जोड़ा नहीं जा सका, उसकी समय-सीमा खत्म हो सकती है। चुनने के लिए फिर से भेजें दबाएँ।', noSave: 'इस फ़ोन में सहेजी नहीं गई: जगह भरी है या बंद है, या आप लॉग आउट हैं। कुछ नहीं भेजा गया। यह स्क्रीन खुली रखें और फिर कोशिश करें।', stConflict: 'हो सकता है यह पहले ही दर्ज हो चुकी हो। नई शिकायत के रूप में भेजने से पहले मेरी शिकायतें देखें।', stJoin: 'अब इसे मिलती-जुलती शिकायत में नहीं जोड़ा जा सकता। आप इसे अलग शिकायत के रूप में भेज सकते हैं।', stFailed: 'सर्वर ने इसे स्वीकार नहीं किया (त्रुटि {n})।', stPhoto: '{ref} के रूप में दर्ज हुई। एक फ़ोटो अभी भेजी जानी बाकी है।', checkMine: 'मेरी शिकायतें देखें', sendNew: 'नई शिकायत के रूप में भेजें', sendAlone: 'अलग से भेजें', qAttention: 'एक सहेजी गई शिकायत पर आपको ध्यान देना है।', loAsk: 'इस फ़ोन पर बिना भेजी शिकायतें: {n}। इनका क्या करें?', loKeep: 'इन्हें रखें और लॉग आउट करें', loDiscard: 'इन्हें हटाएँ और लॉग आउट करें', loStay: 'लॉग इन रहें'
  },
  mr: {
    kept: 'तुम्ही जे लिहिले होते ते आम्ही जपून ठेवले आहे.', again: 'पुन्हा सुरू करा', photoAgain: 'फोटो या फोनमध्ये साठवता येत नाहीत. पेज पुन्हा उघडल्यास ते पुन्हा जोडा.',
    revT: 'तुमची तक्रार तपासा', revSub: 'पाठवा दाबेपर्यंत काहीही पाठवले जाणार नाही.',
    revDesc: 'तुम्ही काय लिहिले', revLoc: 'ठिकाण', revPh: 'फोटो', revNoPh: 'फोटो नाही (ऐच्छिक)', revCons: 'संमती',
    locGps: 'नकाशावर खूण केली (सुमारे {n} मीटर)', locWeak: 'अंदाजे ठिकाण. तुम्ही लिहिलेल्या खुणेमुळे अधिकाऱ्याला जागा शोधायला मदत होते.',
    locText: 'तुम्ही लिहिलेला पत्ता', locNone: 'अजून ठिकाण जोडलेले नाही',
    consentOk: 'ही तक्रार विभागाला कारवाईसाठी दिली जावी याला माझी संमती आहे.',
    edit: 'मागे जाऊन बदला', send: 'तक्रार पाठवा', sending: 'पाठवत आहे…', retry: 'पुन्हा प्रयत्न करा',
    rmPhoto: 'फोटो {n} काढा', photoAlt: 'तुमचा फोटो {n}', counter: '{max} पैकी {n} अक्षरे', counterOver: 'खूप मोठे: {max} पैकी {n} अक्षरे. कृपया लहान करा.',
    errOffline: 'आत्ता कनेक्शन नाही. तुमची तक्रार या फोनमध्ये साठवली आहे आणि ऑनलाइन आल्यावर पाठवली जाईल.',
    errTimeout: 'सर्व्हरला खूप वेळ लागला. तुमची तक्रार या फोनमध्ये साठवली आहे आणि पुन्हा पाठवली जाईल. ती दोनदा नोंदवली जाणार नाही.',
    errPhoto: 'फोटो खूप मोठा आहे किंवा चालणारे चित्र नाही. तो काढा किंवा दुसरा निवडा. तुमचा मजकूर जपून ठेवला आहे.',
    errInvalid: 'फॉर्ममध्ये काही बदल आवश्यक आहे. वर्णन आणि ठिकाण तपासून पुन्हा प्रयत्न करा. काहीही गमावलेले नाही.',
    errWait: 'खूप प्रयत्न झाले. तुम्ही {s} सेकंदांनी पुन्हा पाठवू शकता.', errServer: 'सर्व्हरमध्ये अडचण आली. काहीही गमावलेले नाही. कृपया पुन्हा प्रयत्न करा.',
    okT: 'तुमची तक्रार नोंदवली गेली आहे', refL: 'संदर्भ क्रमांक', copy: 'कॉपी करा', copied: 'कॉपी झाले', copyFail: 'कॉपी करता आले नाही. क्रमांक निवडून हाताने कॉपी करा.',
    nextT: 'पुढे काय होते', nextB: 'तुमची तक्रार या टप्प्यांतून जाते:', track: 'या तक्रारीची स्थिती पाहा', another: 'आणखी एक तक्रार नोंदवा', home: 'मुख्यपृष्ठ',
    tokL: 'गट क्रमांक',
    offT: 'या फोनमध्ये साठवली', offB: 'ऑनलाइन आल्यावर ती पाठवली जाईल. संदर्भ क्रमांक येथे आणि माझ्या तक्रारींमध्ये दिसेल. तुमचे फोटोही सोबत साठवले आहेत.',
    pendT: 'पाठवण्याच्या प्रतीक्षेत', pendRetry: 'आता पाठवा', pendDel: 'काढून टाका', pendGone: 'या फोनमधून काढली.', pendSent: 'पाठवली. संदर्भ क्रमांक:',
    micAsk: 'फोनने विचारल्यास मायक्रोफोनला परवानगी द्या.', micRec: 'रेकॉर्डिंग सुरू… {max} पैकी {s} सेकंद', micStop: 'रेकॉर्डिंग थांबवा', micProc: 'तुमच्या आवाजाचे लिखित रूपांतर करत आहोत…',
    micDone: 'मजकूर तपासा, हवे तर बदला, मग पाठवा.', micDenied: 'मायक्रोफोन बंद आहे. ब्राउझरच्या साइट सेटिंग उघडा, या साइटसाठी मायक्रोफोनला परवानगी द्या आणि पुन्हा प्रयत्न करा.',
    micFail: 'आम्हाला ते समजले नाही. पुन्हा प्रयत्न करा किंवा टाइप करा.', micMax: 'तुम्ही {max} सेकंदांपर्यंत रेकॉर्ड करू शकता.',
    aCam: 'फोटो जोडा', aPin: 'माझे स्थान', aMic: 'बोला', aSpk: 'ऐका', aClose: 'बंद करा', aBack: 'मागे',
    simBack: 'माझ्या तक्रारीकडे परत जा', fullErr: 'कृपया खूण केलेली जागा तपासा.',
    enh: 'शब्दरचना सुधारा', ph: 'फोटो जोडा', gp: 'माझे स्थान',
    vdown2: 'व्हॉइस सेवा सध्या उपलब्ध नाही. ब्राउझरच्या स्पीच ओळखीसाठी मायक्रोफोन बटण दाबा, किंवा टाइप करा.', micHint: 'रेकॉर्डिंग सुरू… पूर्ण करण्यासाठी थांबवा बटण दाबा.',
    errConflict: 'ही कदाचित आधीच नोंदवली गेली असेल. आधी माझ्या तक्रारी पाहा. पुन्हा पाठवा दाबल्यास नवीन तक्रार नोंदवली जाईल.', joinGone: 'पाठवली नाही: ती मिळत्याजुळत्या तक्रारीत जोडता आली नाही, तिची मुदत संपली असेल. निवडण्यासाठी पुन्हा पाठवा दाबा.', noSave: 'या फोनमध्ये साठवली नाही: जागा भरली आहे किंवा बंद आहे, किंवा तुम्ही लॉग आउट आहात. काहीही पाठवले नाही. ही स्क्रीन उघडी ठेवा आणि पुन्हा प्रयत्न करा.', stConflict: 'ही कदाचित आधीच नोंदवली गेली असेल. नवीन तक्रार म्हणून पाठवण्यापूर्वी माझ्या तक्रारी पाहा.', stJoin: 'आता ती मिळत्याजुळत्या तक्रारीत जोडता येणार नाही. तुम्ही ती वेगळी तक्रार म्हणून पाठवू शकता.', stFailed: 'सर्व्हरने ही स्वीकारली नाही (त्रुटी {n}).', stPhoto: '{ref} म्हणून नोंदवली. एक फोटो अजून पाठवायचा आहे.', checkMine: 'माझ्या तक्रारी पाहा', sendNew: 'नवीन तक्रार म्हणून पाठवा', sendAlone: 'वेगळी पाठवा', qAttention: 'एका साठवलेल्या तक्रारीकडे तुमचे लक्ष हवे आहे.', loAsk: 'या फोनवरील न पाठवलेल्या तक्रारी: {n}. त्यांचे काय करायचे?', loKeep: 'त्या ठेवा आणि लॉग आउट करा', loDiscard: 'त्या काढून टाका आणि लॉग आउट करा', loStay: 'लॉग इन राहा'
  }
};
/* The old strings in i18n.js use emoji as icons (sparkles, camera, pin, mic, stop). The PRD forbids emoji icons,
   so the same keys are overridden here without editing i18n.js. */
['en', 'hi', 'mr'].forEach(l => {
  SJ[l].enh = FL[l].enh;
  QF[l].ph = FL[l].ph; QF[l].gp = FL[l].gp;
  XT[l].vdown2 = FL[l].vdown2; XT[l].rec = FL[l].micHint;
  XT[l].chips = XT[l].chips.map(c => c === '\u2753' ? '?' : c);
  if (SJ[l].tr) SJ[l].tr = String(SJ[l].tr).replace(/^\s*\u{1F310}\s*/u, '');
});
