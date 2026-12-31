import i18n from 'i18next'; import { initReactI18next } from 'react-i18next'
export const LOCALE: Record<string,string> = { mr:'mr-IN', hi:'hi-IN', en:'en-IN' }
const st = (a:string[],b:string[]) => Object.fromEntries(a.flatMap((x,i)=>[[`s${i}`,x],[`d${i}`,b[i]]]))
const en = { brand:'JanSeva', h1:'Your voice, heard by the district.', p:'Report a civic problem in your own language. Our AI routes it to the right department and keeps you informed at every step.',
  register:'Register a Grievance', track:'Track My Complaint', nav_home:'Home', nav_mine:'My Grievances', nav_updates:'Updates', nav_profile:'Profile',
  describe:'Describe the problem and where it is', ph:'e.g. Streetlights not working near Vazirabad, Nanded', send:'Send', confirm_title:'Please check your complaint', confirm:'Confirm & Register',
  issue:'Issue', where:'Location', urgency:'Urgency', registered:'Complaint registered', refno:'Reference number', sensitive:'This is marked sensitive. Your identity is protected and it is sent for priority review.',
  login:'Login', signup:'Sign up', username:'Username', password:'Password', fullname:'Full name', logout:'Logout', login_need:'Please log in to file or track a complaint.',
  empty:'You have not filed any complaint yet.', due:'Expected by', yes_resolved:'Yes, resolved', reopen:'No, reopen', resolved_q:'Was your issue really resolved?', thanks:'Thank you!', reopened:'Complaint reopened.',
  total:'Total', inprog:'In progress', done:'Resolved', updates_note:'Live summary of your complaints.', staff:'You are signed in as staff. Open the staff workspace.', open_staff:'Open staff workspace',
  language:'Language', role:'Account', err:'Something went wrong. Please try again.', wait:'Please wait…', original:'Your original complaint', how:'Written in any language - we keep your words exactly as you wrote them.',
  ...st(['Complaint Registered','Complaint Reviewed','Forwarded to Department','Under Investigation','Resolution In Progress','Resolved'],
  ['We received your complaint.','Our system checked and categorised it.','Sent to the responsible department.','The department is investigating the issue.','Work to fix the issue is under way.','The issue has been resolved.']) }
const hi = { brand:'जनसेवा', h1:'आपकी आवाज़, जिले तक पहुँचे।', p:'अपनी भाषा में नागरिक समस्या दर्ज करें। हमारा AI उसे सही विभाग तक पहुँचाता है और हर चरण की जानकारी देता है।',
  register:'शिकायत दर्ज करें', track:'मेरी शिकायत ट्रैक करें', nav_home:'मुख्य पृष्ठ', nav_mine:'मेरी शिकायतें', nav_updates:'जानकारी', nav_profile:'प्रोफ़ाइल',
  describe:'समस्या और उसका स्थान बताइए', ph:'जैसे: नांदेड के वजीराबाद में स्ट्रीट लाइट बंद है', send:'भेजें', confirm_title:'कृपया अपनी शिकायत जाँचें', confirm:'पुष्टि करें और दर्ज करें',
  issue:'समस्या', where:'स्थान', urgency:'प्राथमिकता', registered:'शिकायत दर्ज हो गई', refno:'संदर्भ क्रमांक', sensitive:'यह संवेदनशील के रूप में चिह्नित है। आपकी पहचान सुरक्षित है और इसे प्राथमिकता से देखा जाएगा।',
  login:'लॉग इन', signup:'साइन अप', username:'उपयोगकर्ता नाम', password:'पासवर्ड', fullname:'पूरा नाम', logout:'लॉग आउट', login_need:'शिकायत दर्ज करने या देखने के लिए लॉग इन करें।',
  empty:'आपने अभी तक कोई शिकायत दर्ज नहीं की है।', due:'अपेक्षित तिथि', yes_resolved:'हाँ, हल हो गई', reopen:'नहीं, फिर खोलें', resolved_q:'क्या आपकी समस्या सच में हल हुई?', thanks:'धन्यवाद!', reopened:'शिकायत फिर से खोली गई।',
  total:'कुल', inprog:'प्रगति में', done:'हल हुई', updates_note:'आपकी शिकायतों का लाइव सारांश।', staff:'आप स्टाफ के रूप में लॉग इन हैं। स्टाफ कार्यक्षेत्र खोलें।', open_staff:'स्टाफ कार्यक्षेत्र खोलें',
  language:'भाषा', role:'खाता', err:'कुछ गड़बड़ हो गई। कृपया फिर कोशिश करें।', wait:'कृपया प्रतीक्षा करें…', original:'आपकी मूल शिकायत', how:'किसी भी भाषा में लिखें - आपके शब्द जैसे हैं वैसे ही सुरक्षित रहते हैं।',
  ...st(['शिकायत दर्ज','शिकायत की समीक्षा','विभाग को भेजी गई','जाँच जारी','समाधान कार्य जारी','समाधान हो गया'],
  ['हमें आपकी शिकायत मिल गई है।','हमारे सिस्टम ने इसे जाँचकर वर्गीकृत किया।','जिम्मेदार विभाग को भेज दी गई।','विभाग समस्या की जाँच कर रहा है।','समस्या सुधारने का काम चल रहा है।','समस्या का समाधान हो गया है।']) }
const mr = { brand:'जनसेवा', h1:'तुमचा आवाज, जिल्ह्यापर्यंत.', p:'तुमच्या भाषेत नागरी समस्या नोंदवा. आमचे AI ती योग्य विभागाकडे पाठवते आणि प्रत्येक टप्प्यावर माहिती देते.',
  register:'तक्रार नोंदवा', track:'माझी तक्रार तपासा', nav_home:'मुख्यपृष्ठ', nav_mine:'माझ्या तक्रारी', nav_updates:'माहिती', nav_profile:'प्रोफाइल',
  describe:'समस्या आणि ठिकाण सांगा', ph:'उदा. नांदेडमधील वजिराबाद येथे पथदिवे बंद आहेत', send:'पाठवा', confirm_title:'कृपया तुमची तक्रार तपासा', confirm:'खात्री करा आणि नोंदवा',
  issue:'समस्या', where:'ठिकाण', urgency:'प्राधान्य', registered:'तक्रार नोंदवली गेली', refno:'संदर्भ क्रमांक', sensitive:'ही तक्रार संवेदनशील म्हणून नोंदली आहे. तुमची ओळख सुरक्षित आहे आणि ती प्राधान्याने तपासली जाईल.',
  login:'लॉग इन', signup:'साइन अप', username:'वापरकर्ता नाव', password:'पासवर्ड', fullname:'पूर्ण नाव', logout:'लॉग आउट', login_need:'तक्रार नोंदवण्यासाठी किंवा पाहण्यासाठी लॉग इन करा.',
  empty:'तुम्ही अजून कोणतीही तक्रार नोंदवलेली नाही.', due:'अपेक्षित तारीख', yes_resolved:'होय, सुटली', reopen:'नाही, पुन्हा उघडा', resolved_q:'तुमची समस्या खरोखर सुटली का?', thanks:'धन्यवाद!', reopened:'तक्रार पुन्हा उघडली.',
  total:'एकूण', inprog:'प्रगतीत', done:'सुटल्या', updates_note:'तुमच्या तक्रारींचा थेट सारांश.', staff:'तुम्ही स्टाफ म्हणून लॉग इन आहात. स्टाफ कार्यक्षेत्र उघडा.', open_staff:'स्टाफ कार्यक्षेत्र उघडा',
  language:'भाषा', role:'खाते', err:'काहीतरी चुकले. कृपया पुन्हा प्रयत्न करा.', wait:'कृपया थांबा…', original:'तुमची मूळ तक्रार', how:'कोणत्याही भाषेत लिहा - तुमचे शब्द जसेच्या तसे जपले जातात.',
  ...st(['तक्रार नोंदवली','तक्रारीचे पुनरावलोकन','विभागाकडे पाठवली','चौकशी सुरू','निराकरणाचे काम सुरू','निराकरण झाले'],
  ['आम्हाला तुमची तक्रार मिळाली आहे.','आमच्या प्रणालीने तिची तपासणी करून वर्गवारी केली.','जबाबदार विभागाकडे पाठवली आहे.','विभाग समस्येची चौकशी करत आहे.','समस्या सोडवण्याचे काम सुरू आहे.','समस्या सोडवली गेली आहे.']) }
const saved = localStorage.getItem('gr_lang')
i18n.use(initReactI18next).init({ resources:{ en:{translation:en}, hi:{translation:hi}, mr:{translation:mr} },
  lng: saved && LOCALE[saved] ? saved : 'mr', fallbackLng:'en', interpolation:{escapeValue:false} })
i18n.on('languageChanged', l => { localStorage.setItem('gr_lang', l); document.documentElement.lang = l })
document.documentElement.lang = i18n.language
export default i18n
