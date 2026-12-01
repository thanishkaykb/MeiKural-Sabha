// ------------------------------------------------------------------ Health camps → "My health reports" (Health ReportMate, in the portal)
// The medical-report functions of ReportMate, shown as a tab of the Health camps page (citizens only):
// upload a report (PDF / photo / text), plain-language explanation, family members, trends and questions.
// Backend: /api/hrm/* (backend/health_reportmate). Records are encrypted on the server and visible only to the citizen.
// Text comes from ReportMate's own translation packs (/api/hrm/pack/<lang>) plus HRM_EXTRA and HR_TX below.
const HR = { map: null, lang: null, members: [], member: null, view: "list", rid: null, chat: {}, status: null };
const HR_TX = {
  ta: { "Title (optional)": "தலைப்பு (விருப்பம்)", "Download original file": "அசல் கோப்பைப் பதிவிறக்கு", "Latest report": "சமீபத்திய அறிக்கை", "Report saved and explained.": "அறிக்கை சேமிக்கப்பட்டு விளக்கப்பட்டது.", "Enter your Health PIN to open your reports.": "உங்கள் அறிக்கைகளைத் திறக்க சுகாதார PIN-ஐ உள்ளிடவும்.", "Unlock": "திற", "Maximum file size": "அதிகபட்ச கோப்பு அளவு", "Only you can see your health reports. Panchayat officials cannot.": "உங்கள் சுகாதார அறிக்கைகளை நீங்கள் மட்டுமே பார்க்க முடியும். ஊராட்சி அலுவலர்களால் பார்க்க முடியாது." },
  hi: { "Title (optional)": "शीर्षक (वैकल्पिक)", "Download original file": "मूल फ़ाइल डाउनलोड करें", "Latest report": "नवीनतम रिपोर्ट", "Report saved and explained.": "रिपोर्ट सहेजी गई और समझाई गई।", "Enter your Health PIN to open your reports.": "अपनी रिपोर्ट खोलने के लिए स्वास्थ्य PIN डालें।", "Unlock": "खोलें", "Maximum file size": "अधिकतम फ़ाइल आकार", "Only you can see your health reports. Panchayat officials cannot.": "आपकी स्वास्थ्य रिपोर्ट केवल आप देख सकते हैं। पंचायत अधिकारी नहीं देख सकते।" },
  te: { "Title (optional)": "శీర్షిక (ఐచ్ఛికం)", "Download original file": "అసలు ఫైల్‌ను డౌన్‌లోడ్ చేయండి", "Latest report": "తాజా నివేదిక", "Report saved and explained.": "నివేదిక సేవ్ చేయబడింది, వివరించబడింది.", "Enter your Health PIN to open your reports.": "మీ నివేదికలు తెరవడానికి ఆరోగ్య PIN నమోదు చేయండి.", "Unlock": "తెరవండి", "Maximum file size": "గరిష్ఠ ఫైల్ పరిమాణం", "Only you can see your health reports. Panchayat officials cannot.": "మీ ఆరోగ్య నివేదికలను మీరు మాత్రమే చూడగలరు. పంచాయతీ అధికారులు చూడలేరు." },
  kn: { "Title (optional)": "ಶೀರ್ಷಿಕೆ (ಐಚ್ಛಿಕ)", "Download original file": "ಮೂಲ ಫೈಲ್ ಡೌನ್‌ಲೋಡ್ ಮಾಡಿ", "Latest report": "ಇತ್ತೀಚಿನ ವರದಿ", "Report saved and explained.": "ವರದಿ ಉಳಿಸಲಾಗಿದೆ ಮತ್ತು ವಿವರಿಸಲಾಗಿದೆ.", "Enter your Health PIN to open your reports.": "ನಿಮ್ಮ ವರದಿಗಳನ್ನು ತೆರೆಯಲು ಆರೋಗ್ಯ PIN ನಮೂದಿಸಿ.", "Unlock": "ತೆರೆಯಿರಿ", "Maximum file size": "ಗರಿಷ್ಠ ಫೈಲ್ ಗಾತ್ರ", "Only you can see your health reports. Panchayat officials cannot.": "ನಿಮ್ಮ ಆರೋಗ್ಯ ವರದಿಗಳನ್ನು ನೀವು ಮಾತ್ರ ನೋಡಬಹುದು. ಪಂಚಾಯತ್ ಅಧಿಕಾರಿಗಳು ನೋಡಲಾರರು." },
  ml: { "Title (optional)": "തലക്കെട്ട് (ഐച്ഛികം)", "Download original file": "യഥാർത്ഥ ഫയൽ ഡൗൺലോഡ് ചെയ്യുക", "Latest report": "ഏറ്റവും പുതിയ റിപ്പോർട്ട്", "Report saved and explained.": "റിപ്പോർട്ട് സേവ് ചെയ്ത് വിശദീകരിച്ചു.", "Enter your Health PIN to open your reports.": "റിപ്പോർട്ടുകൾ തുറക്കാൻ ആരോഗ്യ PIN നൽകുക.", "Unlock": "തുറക്കുക", "Maximum file size": "പരമാവധി ഫയൽ വലുപ്പം", "Only you can see your health reports. Panchayat officials cannot.": "നിങ്ങളുടെ ആരോഗ്യ റിപ്പോർട്ടുകൾ നിങ്ങൾക്ക് മാത്രമേ കാണാനാകൂ. പഞ്ചായത്ത് ഉദ്യോഗസ്ഥർക്ക് കാണാനാകില്ല." },
  bn: { "Title (optional)": "শিরোনাম (ঐচ্ছিক)", "Download original file": "মূল ফাইল ডাউনলোড করুন", "Latest report": "সর্বশেষ রিপোর্ট", "Report saved and explained.": "রিপোর্ট সংরক্ষিত ও ব্যাখ্যা করা হয়েছে।", "Enter your Health PIN to open your reports.": "রিপোর্ট খুলতে আপনার স্বাস্থ্য PIN দিন।", "Unlock": "খুলুন", "Maximum file size": "সর্বোচ্চ ফাইলের আকার", "Only you can see your health reports. Panchayat officials cannot.": "আপনার স্বাস্থ্য রিপোর্ট শুধু আপনিই দেখতে পারেন। পঞ্চায়েত কর্মকর্তারা পারেন না।" },
  mr: { "Title (optional)": "शीर्षक (ऐच्छिक)", "Download original file": "मूळ फाइल डाउनलोड करा", "Latest report": "नवीनतम अहवाल", "Report saved and explained.": "अहवाल जतन केला आणि समजावला.", "Enter your Health PIN to open your reports.": "तुमचे अहवाल उघडण्यासाठी आरोग्य PIN टाका.", "Unlock": "उघडा", "Maximum file size": "कमाल फाइल आकार", "Only you can see your health reports. Panchayat officials cannot.": "तुमचे आरोग्य अहवाल फक्त तुम्हीच पाहू शकता. पंचायत अधिकारी पाहू शकत नाहीत." },
  gu: { "Title (optional)": "શીર્ષક (વૈકલ્પિક)", "Download original file": "મૂળ ફાઇલ ડાઉનલોડ કરો", "Latest report": "નવીનતમ રિપોર્ટ", "Report saved and explained.": "રિપોર્ટ સાચવ્યો અને સમજાવ્યો.", "Enter your Health PIN to open your reports.": "તમારા રિપોર્ટ ખોલવા આરોગ્ય PIN દાખલ કરો.", "Unlock": "ખોલો", "Maximum file size": "મહત્તમ ફાઇલ કદ", "Only you can see your health reports. Panchayat officials cannot.": "તમારા આરોગ્ય રિપોર્ટ ફક્ત તમે જ જોઈ શકો છો. પંચાયત અધિકારીઓ જોઈ શકતા નથી." },
  pa: { "Title (optional)": "ਸਿਰਲੇਖ (ਵਿਕਲਪਿਕ)", "Download original file": "ਮੂਲ ਫ਼ਾਈਲ ਡਾਊਨਲੋਡ ਕਰੋ", "Latest report": "ਤਾਜ਼ਾ ਰਿਪੋਰਟ", "Report saved and explained.": "ਰਿਪੋਰਟ ਸੰਭਾਲੀ ਗਈ ਅਤੇ ਸਮਝਾਈ ਗਈ।", "Enter your Health PIN to open your reports.": "ਆਪਣੀਆਂ ਰਿਪੋਰਟਾਂ ਖੋਲ੍ਹਣ ਲਈ ਸਿਹਤ PIN ਦਰਜ ਕਰੋ।", "Unlock": "ਖੋਲ੍ਹੋ", "Maximum file size": "ਵੱਧ ਤੋਂ ਵੱਧ ਫ਼ਾਈਲ ਆਕਾਰ", "Only you can see your health reports. Panchayat officials cannot.": "ਤੁਹਾਡੀਆਂ ਸਿਹਤ ਰਿਪੋਰਟਾਂ ਸਿਰਫ਼ ਤੁਸੀਂ ਦੇਖ ਸਕਦੇ ਹੋ। ਪੰਚਾਇਤ ਅਧਿਕਾਰੀ ਨਹੀਂ ਦੇਖ ਸਕਦੇ।" },
  or: { "Title (optional)": "ଶୀର୍ଷକ (ଇଚ୍ଛାଧୀନ)", "Download original file": "ମୂଳ ଫାଇଲ ଡାଉନଲୋଡ କରନ୍ତୁ", "Latest report": "ସର୍ବଶେଷ ରିପୋର୍ଟ", "Report saved and explained.": "ରିପୋର୍ଟ ସଞ୍ଚୟ ହେଲା ଓ ବୁଝାଇ ଦିଆଗଲା।", "Enter your Health PIN to open your reports.": "ଆପଣଙ୍କ ରିପୋର୍ଟ ଖୋଲିବାକୁ ସ୍ୱାସ୍ଥ୍ୟ PIN ଦିଅନ୍ତୁ।", "Unlock": "ଖୋଲନ୍ତୁ", "Maximum file size": "ସର୍ବାଧିକ ଫାଇଲ ଆକାର", "Only you can see your health reports. Panchayat officials cannot.": "ଆପଣଙ୍କ ସ୍ୱାସ୍ଥ୍ୟ ରିପୋର୍ଟ କେବଳ ଆପଣ ଦେଖିପାରିବେ। ପଞ୍ଚାୟତ ଅଧିକାରୀ ଦେଖିପାରିବେ ନାହିଁ।" },
  ur: { "Title (optional)": "عنوان (اختیاری)", "Download original file": "اصل فائل ڈاؤن لوڈ کریں", "Latest report": "تازہ ترین رپورٹ", "Report saved and explained.": "رپورٹ محفوظ ہوگئی اور سمجھا دی گئی۔", "Enter your Health PIN to open your reports.": "اپنی رپورٹیں کھولنے کے لیے صحت PIN درج کریں۔", "Unlock": "کھولیں", "Maximum file size": "فائل کا زیادہ سے زیادہ سائز", "Only you can see your health reports. Panchayat officials cannot.": "آپ کی صحت کی رپورٹیں صرف آپ دیکھ سکتے ہیں۔ پنچایت افسران نہیں دیکھ سکتے۔" },
};
// Photo upload labels (Dec 2026)
for (const [l, m] of Object.entries({"ta": {"Choose photos or PDF": "புகைப்படங்கள் அல்லது PDF தேர்வுசெய்", "Remove": "நீக்கு", "Up to {0} photos or files per report.": "ஒரு அறிக்கைக்கு அதிகபட்சம் {0} புகைப்படங்கள் அல்லது கோப்புகள்.", "Camera not available. Choose a photo instead.": "கேமரா கிடைக்கவில்லை. புகைப்படத்தைத் தேர்வுசெய்யவும்.", "Capture": "படம் எடு", "Done": "முடிந்தது", "Reading photo {0} of {1}…": "புகைப்படம் {0} / {1} படிக்கப்படுகிறது…", "Photo reading isn't available in this browser. The photos will still be saved.": "இந்த உலாவியில் புகைப்படங்களைப் படிக்க முடியவில்லை. புகைப்படங்கள் சேமிக்கப்படும்.", "Uploading {0} of {1}…": "{0} / {1} பதிவேற்றப்படுகிறது…", "Photos and files": "புகைப்படங்கள் மற்றும் கோப்புகள்", "Photos are read on this device. Nothing is sent anywhere until you press the button.": "புகைப்படங்கள் இந்தச் சாதனத்திலேயே படிக்கப்படுகின்றன. பொத்தானை அழுத்தும் வரை எதுவும் அனுப்பப்படாது.", "The photos are saved, but no test values could be read from them. Type the values in the text box, add a clearer photo, or upload the lab's PDF.": "புகைப்படங்கள் சேமிக்கப்பட்டன, ஆனால் அவற்றிலிருந்து பரிசோதனை மதிப்புகளைப் படிக்க முடியவில்லை. மதிப்புகளை உரைப் பெட்டியில் தட்டச்சு செய்யவும், தெளிவான புகைப்படம் சேர்க்கவும், அல்லது ஆய்வகத்தின் PDF-ஐப் பதிவேற்றவும்.", "No photos or files yet.": "இன்னும் புகைப்படங்கள் அல்லது கோப்புகள் இல்லை.", "Add photos": "புகைப்படங்கள் சேர்", "Save photos": "புகைப்படங்களைச் சேமி", "Remove this photo?": "இந்தப் புகைப்படத்தை நீக்கவா?", "Removed.": "நீக்கப்பட்டது.", "Photos added. The report was explained again.": "புகைப்படங்கள் சேர்க்கப்பட்டன. அறிக்கை மீண்டும் விளக்கப்பட்டது.", "Photos added.": "புகைப்படங்கள் சேர்க்கப்பட்டன."}, "hi": {"Choose photos or PDF": "फ़ोटो या PDF चुनें", "Remove": "हटाएँ", "Up to {0} photos or files per report.": "एक रिपोर्ट में अधिकतम {0} फ़ोटो या फ़ाइलें।", "Camera not available. Choose a photo instead.": "कैमरा उपलब्ध नहीं है। कोई फ़ोटो चुनें।", "Capture": "फ़ोटो लें", "Done": "हो गया", "Reading photo {0} of {1}…": "फ़ोटो {0} / {1} पढ़ी जा रही है…", "Photo reading isn't available in this browser. The photos will still be saved.": "इस ब्राउज़र में फ़ोटो पढ़ना संभव नहीं है। फ़ोटो फिर भी सहेजी जाएँगी।", "Uploading {0} of {1}…": "{0} / {1} अपलोड हो रहा है…", "Photos and files": "फ़ोटो और फ़ाइलें", "Photos are read on this device. Nothing is sent anywhere until you press the button.": "फ़ोटो इसी डिवाइस पर पढ़ी जाती हैं। बटन दबाने तक कुछ भी नहीं भेजा जाता।", "The photos are saved, but no test values could be read from them. Type the values in the text box, add a clearer photo, or upload the lab's PDF.": "फ़ोटो सहेज ली गईं, लेकिन उनसे जाँच के मान नहीं पढ़े जा सके। मान टेक्स्ट बॉक्स में लिखें, साफ़ फ़ोटो जोड़ें, या लैब की PDF अपलोड करें।", "No photos or files yet.": "अभी कोई फ़ोटो या फ़ाइल नहीं।", "Add photos": "फ़ोटो जोड़ें", "Save photos": "फ़ोटो सहेजें", "Remove this photo?": "यह फ़ोटो हटाएँ?", "Removed.": "हटा दिया गया।", "Photos added. The report was explained again.": "फ़ोटो जोड़ी गईं। रिपोर्ट फिर से समझाई गई।", "Photos added.": "फ़ोटो जोड़ी गईं।"}, "te": {"Choose photos or PDF": "ఫోటోలు లేదా PDF ఎంచుకోండి", "Remove": "తీసివేయండి", "Up to {0} photos or files per report.": "ఒక నివేదికకు గరిష్ఠంగా {0} ఫోటోలు లేదా ఫైళ్లు.", "Camera not available. Choose a photo instead.": "కెమెరా అందుబాటులో లేదు. ఫోటోను ఎంచుకోండి.", "Capture": "ఫోటో తీయండి", "Done": "పూర్తయింది", "Reading photo {0} of {1}…": "ఫోటో {0} / {1} చదువుతోంది…", "Photo reading isn't available in this browser. The photos will still be saved.": "ఈ బ్రౌజర్‌లో ఫోటోలు చదవడం సాధ్యం కాదు. ఫోటోలు మాత్రం సేవ్ అవుతాయి.", "Uploading {0} of {1}…": "{0} / {1} అప్‌లోడ్ అవుతోంది…", "Photos and files": "ఫోటోలు మరియు ఫైళ్లు", "Photos are read on this device. Nothing is sent anywhere until you press the button.": "ఫోటోలు ఈ పరికరంలోనే చదవబడతాయి. బటన్ నొక్కే వరకు ఏదీ పంపబడదు.", "The photos are saved, but no test values could be read from them. Type the values in the text box, add a clearer photo, or upload the lab's PDF.": "ఫోటోలు సేవ్ అయ్యాయి, కానీ వాటి నుండి పరీక్ష విలువలు చదవలేకపోయాం. విలువలను టెక్స్ట్ బాక్స్‌లో టైప్ చేయండి, స్పష్టమైన ఫోటో జోడించండి, లేదా ల్యాబ్ PDF అప్‌లోడ్ చేయండి.", "No photos or files yet.": "ఇంకా ఫోటోలు లేదా ఫైళ్లు లేవు.", "Add photos": "ఫోటోలు జోడించండి", "Save photos": "ఫోటోలు సేవ్ చేయండి", "Remove this photo?": "ఈ ఫోటోను తీసివేయాలా?", "Removed.": "తీసివేయబడింది.", "Photos added. The report was explained again.": "ఫోటోలు జోడించబడ్డాయి. నివేదిక మళ్లీ వివరించబడింది.", "Photos added.": "ఫోటోలు జోడించబడ్డాయి."}, "kn": {"Choose photos or PDF": "ಫೋಟೋಗಳು ಅಥವಾ PDF ಆಯ್ಕೆಮಾಡಿ", "Remove": "ತೆಗೆದುಹಾಕಿ", "Up to {0} photos or files per report.": "ಒಂದು ವರದಿಗೆ ಗರಿಷ್ಠ {0} ಫೋಟೋಗಳು ಅಥವಾ ಫೈಲ್‌ಗಳು.", "Camera not available. Choose a photo instead.": "ಕ್ಯಾಮೆರಾ ಲಭ್ಯವಿಲ್ಲ. ಫೋಟೋ ಆಯ್ಕೆಮಾಡಿ.", "Capture": "ಫೋಟೋ ತೆಗೆಯಿರಿ", "Done": "ಮುಗಿದಿದೆ", "Reading photo {0} of {1}…": "ಫೋಟೋ {0} / {1} ಓದಲಾಗುತ್ತಿದೆ…", "Photo reading isn't available in this browser. The photos will still be saved.": "ಈ ಬ್ರೌಸರ್‌ನಲ್ಲಿ ಫೋಟೋ ಓದಲು ಸಾಧ್ಯವಿಲ್ಲ. ಫೋಟೋಗಳನ್ನು ಉಳಿಸಲಾಗುತ್ತದೆ.", "Uploading {0} of {1}…": "{0} / {1} ಅಪ್‌ಲೋಡ್ ಆಗುತ್ತಿದೆ…", "Photos and files": "ಫೋಟೋಗಳು ಮತ್ತು ಫೈಲ್‌ಗಳು", "Photos are read on this device. Nothing is sent anywhere until you press the button.": "ಫೋಟೋಗಳನ್ನು ಈ ಸಾಧನದಲ್ಲೇ ಓದಲಾಗುತ್ತದೆ. ಬಟನ್ ಒತ್ತುವವರೆಗೆ ಏನನ್ನೂ ಕಳುಹಿಸಲಾಗುವುದಿಲ್ಲ.", "The photos are saved, but no test values could be read from them. Type the values in the text box, add a clearer photo, or upload the lab's PDF.": "ಫೋಟೋಗಳನ್ನು ಉಳಿಸಲಾಗಿದೆ, ಆದರೆ ಅವುಗಳಿಂದ ಪರೀಕ್ಷಾ ಮೌಲ್ಯಗಳನ್ನು ಓದಲಾಗಲಿಲ್ಲ. ಮೌಲ್ಯಗಳನ್ನು ಪಠ್ಯ ಪೆಟ್ಟಿಗೆಯಲ್ಲಿ ಟೈಪ್ ಮಾಡಿ, ಸ್ಪಷ್ಟ ಫೋಟೋ ಸೇರಿಸಿ ಅಥವಾ ಲ್ಯಾಬ್ PDF ಅಪ್‌ಲೋಡ್ ಮಾಡಿ.", "No photos or files yet.": "ಇನ್ನೂ ಫೋಟೋಗಳು ಅಥವಾ ಫೈಲ್‌ಗಳಿಲ್ಲ.", "Add photos": "ಫೋಟೋಗಳನ್ನು ಸೇರಿಸಿ", "Save photos": "ಫೋಟೋಗಳನ್ನು ಉಳಿಸಿ", "Remove this photo?": "ಈ ಫೋಟೋ ತೆಗೆದುಹಾಕಬೇಕೇ?", "Removed.": "ತೆಗೆದುಹಾಕಲಾಗಿದೆ.", "Photos added. The report was explained again.": "ಫೋಟೋಗಳನ್ನು ಸೇರಿಸಲಾಗಿದೆ. ವರದಿಯನ್ನು ಮತ್ತೆ ವಿವರಿಸಲಾಗಿದೆ.", "Photos added.": "ಫೋಟೋಗಳನ್ನು ಸೇರಿಸಲಾಗಿದೆ."}, "ml": {"Choose photos or PDF": "ഫോട്ടോകൾ അല്ലെങ്കിൽ PDF തിരഞ്ഞെടുക്കുക", "Remove": "നീക്കം ചെയ്യുക", "Up to {0} photos or files per report.": "ഒരു റിപ്പോർട്ടിന് പരമാവധി {0} ഫോട്ടോകൾ അല്ലെങ്കിൽ ഫയലുകൾ.", "Camera not available. Choose a photo instead.": "ക്യാമറ ലഭ്യമല്ല. ഒരു ഫോട്ടോ തിരഞ്ഞെടുക്കുക.", "Capture": "ഫോട്ടോ എടുക്കുക", "Done": "കഴിഞ്ഞു", "Reading photo {0} of {1}…": "ഫോട്ടോ {0} / {1} വായിക്കുന്നു…", "Photo reading isn't available in this browser. The photos will still be saved.": "ഈ ബ്രൗസറിൽ ഫോട്ടോ വായിക്കാൻ കഴിയില്ല. ഫോട്ടോകൾ സേവ് ചെയ്യും.", "Uploading {0} of {1}…": "{0} / {1} അപ്‌ലോഡ് ചെയ്യുന്നു…", "Photos and files": "ഫോട്ടോകളും ഫയലുകളും", "Photos are read on this device. Nothing is sent anywhere until you press the button.": "ഫോട്ടോകൾ ഈ ഉപകരണത്തിൽ തന്നെ വായിക്കുന്നു. ബട്ടൺ അമർത്തുന്നതുവരെ ഒന്നും അയയ്ക്കില്ല.", "The photos are saved, but no test values could be read from them. Type the values in the text box, add a clearer photo, or upload the lab's PDF.": "ഫോട്ടോകൾ സേവ് ചെയ്തു, പക്ഷേ അവയിൽ നിന്ന് പരിശോധനാ മൂല്യങ്ങൾ വായിക്കാനായില്ല. മൂല്യങ്ങൾ ടെക്സ്റ്റ് ബോക്സിൽ ടൈപ്പ് ചെയ്യുക, വ്യക്തമായ ഫോട്ടോ ചേർക്കുക, അല്ലെങ്കിൽ ലാബിന്റെ PDF അപ്‌ലോഡ് ചെയ്യുക.", "No photos or files yet.": "ഇതുവരെ ഫോട്ടോകളോ ഫയലുകളോ ഇല്ല.", "Add photos": "ഫോട്ടോകൾ ചേർക്കുക", "Save photos": "ഫോട്ടോകൾ സേവ് ചെയ്യുക", "Remove this photo?": "ഈ ഫോട്ടോ നീക്കം ചെയ്യണോ?", "Removed.": "നീക്കം ചെയ്തു.", "Photos added. The report was explained again.": "ഫോട്ടോകൾ ചേർത്തു. റിപ്പോർട്ട് വീണ്ടും വിശദീകരിച്ചു.", "Photos added.": "ഫോട്ടോകൾ ചേർത്തു."}, "bn": {"Choose photos or PDF": "ছবি বা PDF বেছে নিন", "Remove": "সরান", "Up to {0} photos or files per report.": "একটি রিপোর্টে সর্বোচ্চ {0}টি ছবি বা ফাইল।", "Camera not available. Choose a photo instead.": "ক্যামেরা পাওয়া যাচ্ছে না। একটি ছবি বেছে নিন।", "Capture": "ছবি তুলুন", "Done": "হয়ে গেছে", "Reading photo {0} of {1}…": "ছবি {0} / {1} পড়া হচ্ছে…", "Photo reading isn't available in this browser. The photos will still be saved.": "এই ব্রাউজারে ছবি পড়া যাচ্ছে না। ছবিগুলি তবুও সংরক্ষিত হবে।", "Uploading {0} of {1}…": "{0} / {1} আপলোড হচ্ছে…", "Photos and files": "ছবি ও ফাইল", "Photos are read on this device. Nothing is sent anywhere until you press the button.": "ছবিগুলি এই ডিভাইসেই পড়া হয়। বোতাম না চাপা পর্যন্ত কিছুই পাঠানো হয় না।", "The photos are saved, but no test values could be read from them. Type the values in the text box, add a clearer photo, or upload the lab's PDF.": "ছবিগুলি সংরক্ষিত হয়েছে, কিন্তু সেগুলি থেকে পরীক্ষার মান পড়া যায়নি। মানগুলি টেক্সট বক্সে লিখুন, পরিষ্কার ছবি যোগ করুন, বা ল্যাবের PDF আপলোড করুন।", "No photos or files yet.": "এখনও কোনো ছবি বা ফাইল নেই।", "Add photos": "ছবি যোগ করুন", "Save photos": "ছবি সংরক্ষণ করুন", "Remove this photo?": "এই ছবিটি সরাবেন?", "Removed.": "সরানো হয়েছে।", "Photos added. The report was explained again.": "ছবি যোগ হয়েছে। রিপোর্ট আবার ব্যাখ্যা করা হয়েছে।", "Photos added.": "ছবি যোগ হয়েছে।"}, "mr": {"Choose photos or PDF": "फोटो किंवा PDF निवडा", "Remove": "काढा", "Up to {0} photos or files per report.": "एका अहवालासाठी जास्तीत जास्त {0} फोटो किंवा फाइल्स.", "Camera not available. Choose a photo instead.": "कॅमेरा उपलब्ध नाही. फोटो निवडा.", "Capture": "फोटो घ्या", "Done": "झाले", "Reading photo {0} of {1}…": "फोटो {0} / {1} वाचत आहे…", "Photo reading isn't available in this browser. The photos will still be saved.": "या ब्राउझरमध्ये फोटो वाचता येत नाहीत. फोटो तरीही जतन होतील.", "Uploading {0} of {1}…": "{0} / {1} अपलोड होत आहे…", "Photos and files": "फोटो आणि फाइल्स", "Photos are read on this device. Nothing is sent anywhere until you press the button.": "फोटो याच डिव्हाइसवर वाचले जातात. बटण दाबेपर्यंत काहीही पाठवले जात नाही.", "The photos are saved, but no test values could be read from them. Type the values in the text box, add a clearer photo, or upload the lab's PDF.": "फोटो जतन झाले, पण त्यातून तपासणीची मूल्ये वाचता आली नाहीत. मूल्ये मजकूर पेटीत टाइप करा, स्पष्ट फोटो जोडा किंवा लॅबची PDF अपलोड करा.", "No photos or files yet.": "अजून फोटो किंवा फाइल्स नाहीत.", "Add photos": "फोटो जोडा", "Save photos": "फोटो जतन करा", "Remove this photo?": "हा फोटो काढायचा?", "Removed.": "काढले.", "Photos added. The report was explained again.": "फोटो जोडले. अहवाल पुन्हा समजावला.", "Photos added.": "फोटो जोडले."}, "gu": {"Choose photos or PDF": "ફોટા અથવા PDF પસંદ કરો", "Remove": "દૂર કરો", "Up to {0} photos or files per report.": "એક રિપોર્ટમાં વધુમાં વધુ {0} ફોટા અથવા ફાઇલો.", "Camera not available. Choose a photo instead.": "કૅમેરા ઉપલબ્ધ નથી. ફોટો પસંદ કરો.", "Capture": "ફોટો લો", "Done": "થઈ ગયું", "Reading photo {0} of {1}…": "ફોટો {0} / {1} વાંચી રહ્યા છીએ…", "Photo reading isn't available in this browser. The photos will still be saved.": "આ બ્રાઉઝરમાં ફોટા વાંચી શકાતા નથી. ફોટા તો પણ સાચવાશે.", "Uploading {0} of {1}…": "{0} / {1} અપલોડ થઈ રહ્યું છે…", "Photos and files": "ફોટા અને ફાઇલો", "Photos are read on this device. Nothing is sent anywhere until you press the button.": "ફોટા આ જ ઉપકરણ પર વાંચવામાં આવે છે. બટન દબાવો ત્યાં સુધી કંઈ મોકલાતું નથી.", "The photos are saved, but no test values could be read from them. Type the values in the text box, add a clearer photo, or upload the lab's PDF.": "ફોટા સાચવ્યા, પરંતુ તેમાંથી તપાસનાં મૂલ્યો વાંચી શકાયાં નહીં. મૂલ્યો ટેક્સ્ટ બૉક્સમાં લખો, સ્પષ્ટ ફોટો ઉમેરો અથવા લૅબની PDF અપલોડ કરો.", "No photos or files yet.": "હજુ કોઈ ફોટા કે ફાઇલો નથી.", "Add photos": "ફોટા ઉમેરો", "Save photos": "ફોટા સાચવો", "Remove this photo?": "આ ફોટો દૂર કરવો છે?", "Removed.": "દૂર કર્યું.", "Photos added. The report was explained again.": "ફોટા ઉમેર્યા. રિપોર્ટ ફરી સમજાવ્યો.", "Photos added.": "ફોટા ઉમેર્યા."}, "pa": {"Choose photos or PDF": "ਫ਼ੋਟੋਆਂ ਜਾਂ PDF ਚੁਣੋ", "Remove": "ਹਟਾਓ", "Up to {0} photos or files per report.": "ਇੱਕ ਰਿਪੋਰਟ ਵਿੱਚ ਵੱਧ ਤੋਂ ਵੱਧ {0} ਫ਼ੋਟੋਆਂ ਜਾਂ ਫ਼ਾਈਲਾਂ।", "Camera not available. Choose a photo instead.": "ਕੈਮਰਾ ਉਪਲਬਧ ਨਹੀਂ। ਕੋਈ ਫ਼ੋਟੋ ਚੁਣੋ।", "Capture": "ਫ਼ੋਟੋ ਖਿੱਚੋ", "Done": "ਹੋ ਗਿਆ", "Reading photo {0} of {1}…": "ਫ਼ੋਟੋ {0} / {1} ਪੜ੍ਹੀ ਜਾ ਰਹੀ ਹੈ…", "Photo reading isn't available in this browser. The photos will still be saved.": "ਇਸ ਬ੍ਰਾਊਜ਼ਰ ਵਿੱਚ ਫ਼ੋਟੋ ਪੜ੍ਹਨਾ ਸੰਭਵ ਨਹੀਂ। ਫ਼ੋਟੋਆਂ ਫਿਰ ਵੀ ਸੰਭਾਲੀਆਂ ਜਾਣਗੀਆਂ।", "Uploading {0} of {1}…": "{0} / {1} ਅੱਪਲੋਡ ਹੋ ਰਿਹਾ ਹੈ…", "Photos and files": "ਫ਼ੋਟੋਆਂ ਅਤੇ ਫ਼ਾਈਲਾਂ", "Photos are read on this device. Nothing is sent anywhere until you press the button.": "ਫ਼ੋਟੋਆਂ ਇਸੇ ਡਿਵਾਈਸ 'ਤੇ ਪੜ੍ਹੀਆਂ ਜਾਂਦੀਆਂ ਹਨ। ਬਟਨ ਦਬਾਉਣ ਤੱਕ ਕੁਝ ਵੀ ਨਹੀਂ ਭੇਜਿਆ ਜਾਂਦਾ।", "The photos are saved, but no test values could be read from them. Type the values in the text box, add a clearer photo, or upload the lab's PDF.": "ਫ਼ੋਟੋਆਂ ਸੰਭਾਲ ਲਈਆਂ ਗਈਆਂ, ਪਰ ਉਹਨਾਂ ਤੋਂ ਜਾਂਚ ਦੇ ਮੁੱਲ ਨਹੀਂ ਪੜ੍ਹੇ ਜਾ ਸਕੇ। ਮੁੱਲ ਟੈਕਸਟ ਬਾਕਸ ਵਿੱਚ ਲਿਖੋ, ਸਾਫ਼ ਫ਼ੋਟੋ ਜੋੜੋ ਜਾਂ ਲੈਬ ਦੀ PDF ਅੱਪਲੋਡ ਕਰੋ।", "No photos or files yet.": "ਅਜੇ ਕੋਈ ਫ਼ੋਟੋ ਜਾਂ ਫ਼ਾਈਲ ਨਹੀਂ।", "Add photos": "ਫ਼ੋਟੋਆਂ ਜੋੜੋ", "Save photos": "ਫ਼ੋਟੋਆਂ ਸੰਭਾਲੋ", "Remove this photo?": "ਕੀ ਇਹ ਫ਼ੋਟੋ ਹਟਾਉਣੀ ਹੈ?", "Removed.": "ਹਟਾ ਦਿੱਤਾ।", "Photos added. The report was explained again.": "ਫ਼ੋਟੋਆਂ ਜੋੜੀਆਂ ਗਈਆਂ। ਰਿਪੋਰਟ ਦੁਬਾਰਾ ਸਮਝਾਈ ਗਈ।", "Photos added.": "ਫ਼ੋਟੋਆਂ ਜੋੜੀਆਂ ਗਈਆਂ।"}, "or": {"Choose photos or PDF": "ଫଟୋ କିମ୍ବା PDF ବାଛନ୍ତୁ", "Remove": "ହଟାନ୍ତୁ", "Up to {0} photos or files per report.": "ଗୋଟିଏ ରିପୋର୍ଟରେ ସର୍ବାଧିକ {0}ଟି ଫଟୋ କିମ୍ବା ଫାଇଲ।", "Camera not available. Choose a photo instead.": "କ୍ୟାମେରା ଉପଲବ୍ଧ ନାହିଁ। ଏକ ଫଟୋ ବାଛନ୍ତୁ।", "Capture": "ଫଟୋ ଉଠାନ୍ତୁ", "Done": "ହୋଇଗଲା", "Reading photo {0} of {1}…": "ଫଟୋ {0} / {1} ପଢ଼ାଯାଉଛି…", "Photo reading isn't available in this browser. The photos will still be saved.": "ଏହି ବ୍ରାଉଜରରେ ଫଟୋ ପଢ଼ିହେବ ନାହିଁ। ଫଟୋଗୁଡ଼ିକ ତଥାପି ସଞ୍ଚୟ ହେବ।", "Uploading {0} of {1}…": "{0} / {1} ଅପଲୋଡ ହେଉଛି…", "Photos and files": "ଫଟୋ ଓ ଫାଇଲ", "Photos are read on this device. Nothing is sent anywhere until you press the button.": "ଫଟୋଗୁଡ଼ିକ ଏହି ଡିଭାଇସରେ ହିଁ ପଢ଼ାଯାଏ। ବଟନ ଦବାଇବା ପର୍ଯ୍ୟନ୍ତ କିଛି ପଠାଯାଏ ନାହିଁ।", "The photos are saved, but no test values could be read from them. Type the values in the text box, add a clearer photo, or upload the lab's PDF.": "ଫଟୋଗୁଡ଼ିକ ସଞ୍ଚୟ ହେଲା, କିନ୍ତୁ ସେଥିରୁ ପରୀକ୍ଷା ମୂଲ୍ୟ ପଢ଼ିହେଲା ନାହିଁ। ମୂଲ୍ୟଗୁଡ଼ିକ ଟେକ୍ସଟ ବକ୍ସରେ ଲେଖନ୍ତୁ, ସ୍ପଷ୍ଟ ଫଟୋ ଯୋଡ଼ନ୍ତୁ କିମ୍ବା ଲ୍ୟାବର PDF ଅପଲୋଡ କରନ୍ତୁ।", "No photos or files yet.": "ଏପର୍ଯ୍ୟନ୍ତ କୌଣସି ଫଟୋ କିମ୍ବା ଫାଇଲ ନାହିଁ।", "Add photos": "ଫଟୋ ଯୋଡ଼ନ୍ତୁ", "Save photos": "ଫଟୋ ସଞ୍ଚୟ କରନ୍ତୁ", "Remove this photo?": "ଏହି ଫଟୋ ହଟାଇବେ କି?", "Removed.": "ହଟାଗଲା।", "Photos added. The report was explained again.": "ଫଟୋ ଯୋଡ଼ାଗଲା। ରିପୋର୍ଟ ପୁଣି ବୁଝାଇ ଦିଆଗଲା।", "Photos added.": "ଫଟୋ ଯୋଡ଼ାଗଲା।"}, "ur": {"Choose photos or PDF": "تصاویر یا PDF منتخب کریں", "Remove": "ہٹائیں", "Up to {0} photos or files per report.": "ایک رپورٹ میں زیادہ سے زیادہ {0} تصاویر یا فائلیں۔", "Camera not available. Choose a photo instead.": "کیمرہ دستیاب نہیں۔ کوئی تصویر منتخب کریں۔", "Capture": "تصویر لیں", "Done": "ہو گیا", "Reading photo {0} of {1}…": "تصویر {0} / {1} پڑھی جا رہی ہے…", "Photo reading isn't available in this browser. The photos will still be saved.": "اس براؤزر میں تصاویر پڑھنا ممکن نہیں۔ تصاویر پھر بھی محفوظ ہو جائیں گی۔", "Uploading {0} of {1}…": "{0} / {1} اپ لوڈ ہو رہا ہے…", "Photos and files": "تصاویر اور فائلیں", "Photos are read on this device. Nothing is sent anywhere until you press the button.": "تصاویر اسی آلے پر پڑھی جاتی ہیں۔ بٹن دبانے تک کچھ نہیں بھیجا جاتا۔", "The photos are saved, but no test values could be read from them. Type the values in the text box, add a clearer photo, or upload the lab's PDF.": "تصاویر محفوظ ہو گئیں، لیکن ان سے ٹیسٹ کی قدریں نہیں پڑھی جا سکیں۔ قدریں ٹیکسٹ باکس میں لکھیں، صاف تصویر شامل کریں، یا لیب کی PDF اپ لوڈ کریں۔", "No photos or files yet.": "ابھی کوئی تصویر یا فائل نہیں۔", "Add photos": "تصاویر شامل کریں", "Save photos": "تصاویر محفوظ کریں", "Remove this photo?": "یہ تصویر ہٹائیں؟", "Removed.": "ہٹا دیا گیا۔", "Photos added. The report was explained again.": "تصاویر شامل ہو گئیں۔ رپورٹ دوبارہ سمجھائی گئی۔", "Photos added.": "تصاویر شامل ہو گئیں۔"}})) HR_TX[l] = Object.assign(HR_TX[l] || {}, m);
const ht = (s, ...a) => { let o = (HR.map && HR.map[s]) || s; a.forEach((x, i) => { o = o.split("{" + i + "}").join(x); }); return o; };
const HR_LEVEL = [["Normal", "ok"], ["Worth noting", "w"], ["See a doctor soon", "b"], ["Urgent", "b"]];
const hrLevel = l => HR_LEVEL[Math.max(0, Math.min(3, l | 0))];
const hrDate = iso => { if (!iso) return "–"; const d = new Date(iso + "T00:00:00Z"); return isNaN(d) ? esc(iso) : new Intl.DateTimeFormat(loc(), { timeZone: "UTC", day: "numeric", month: "short", year: "numeric" }).format(d); };
const hrWho = m => m ? (m.is_self ? ht("Me") : m.name) : "";
const hrCur = () => HR.members.find(m => m.id === HR.member) || HR.members.find(m => m.is_self) || HR.members[0];

async function hrLoadText() {
  if (HR.lang === LANG) return;
  let map = {};
  if (LANG !== "en") { try { map = await api("/api/hrm/pack/" + LANG) || {}; } catch (e) { map = {}; } }
  HR.map = Object.assign(map, (typeof HRM_EXTRA !== "undefined" && HRM_EXTRA[LANG]) || {}, HR_TX[LANG] || {});
  HR.lang = LANG;
}
// Tabs shown at the top of the Health camps page for citizens: "Health camps" | "My health reports"
const healthTabs = on => ME && ME.role === "citizen" ? `<div class="tabs htabs mb" role="tablist">
  <a href="#health" role="tab" aria-selected="${on === "camps"}">${ic("heart")} ${esc(t("n_health"))}</a>
  <a href="#hrm" role="tab" aria-selected="${on === "reports"}">${ic("pulse")} ${esc(ht("My Medical Reports"))}</a></div>` : "";

async function pgHealthReports(v, alive) {
  await hrLoadText(); if (!alive()) return;
  $$('[data-r="health"]').forEach(a => a.classList.add("on"));
  v.innerHTML = page(t("n_health"), "", `${healthTabs("reports")}<div id="hrBody"><div class="empty">${t("loading")}</div></div>`);
  const box = $("#hrBody", v);
  try { HR.members = await api("/api/hrm/members"); }
  catch (e) { if (!alive()) return; if (e.status === 423) return hrLock(box, alive); box.innerHTML = `<div class="msg show b">${esc(e.message)}</div>`; return; }
  if (!alive()) return;
  if (!HR.members.some(m => m.id === HR.member)) HR.member = (HR.members.find(m => m.is_self) || HR.members[0] || {}).id;
  if (!HR.status) { try { HR.status = await api("/api/hrm/status"); } catch (e) { HR.status = { max_upload_mb: 10 }; } }
  hrShow(box, alive);
}
function hrGo(box, alive, view, rid) { HR.view = view; HR.rid = rid ?? null; hrShow(box, alive); box.scrollIntoView({ block: "start", behavior: "smooth" }); }
async function hrShow(box, alive) {
  box.innerHTML = `<div class="empty">${t("loading")}</div>`;
  try {
    if (HR.view === "report" && HR.rid) await hrReport(box, alive);
    else if (HR.view === "add") await hrAdd(box, alive);
    else if (HR.view === "trends") await hrTrends(box, alive);
    else if (HR.view === "ask") await hrAsk(box, alive);
    else await hrList(box, alive);
  } catch (e) { if (!alive()) return; if (e.status === 423) return hrLock(box, alive); box.innerHTML = `<div class="msg show b">${esc(e.message)}</div>`; }
}
const hrPeople = () => `<div class="hr-people">${HR.members.map(m => `<button type="button" class="chip${m.id === HR.member ? " on" : ""}" data-m="${m.id}">${esc(hrWho(m))}${m.is_self ? "" : ` <small>${esc(ht(m.relation))}</small>`}</button>`).join("")}<button type="button" class="chip add" id="hrAddM">+ ${esc(ht("Add a family member"))}</button></div>`;
const hrBar = cur => `<div class="hr-bar">${[["list", "All reports"], ["add", "Upload Medical Report"], ["trends", "Health Trends"], ["ask", "AI Health Assistant"]]
  .map(([k, l]) => `<button type="button" class="btn ${cur === k ? "p" : "o"} sm" data-v="${k}">${esc(ht(l))}</button>`).join("")}</div>`;
function hrWire(box, alive) {
  $$("[data-v]", box).forEach(b => b.addEventListener("click", () => hrGo(box, alive, b.dataset.v)));
  $$("[data-m]", box).forEach(b => b.addEventListener("click", () => { HR.member = +b.dataset.m; hrShow(box, alive); }));
  $("#hrAddM", box)?.addEventListener("click", () => hrMemberDlg(box, alive));
}
const hrNote = () => `<p class="hint">🔒 ${esc(ht("Only you can see your health reports. Panchayat officials cannot."))}</p>`;
const hrDisclaimer = () => `<p class="hr-disc" role="note">${esc(ht((HR.status && HR.status.disclaimer) || "Health ReportMate explains reports in simple words. It is not a doctor and does not diagnose or prescribe."))}</p>`;

async function hrList(box, alive) {
  const m = hrCur(), reps = await api("/api/hrm/reports" + (m ? "?member_id=" + m.id : "")); if (!alive()) return;
  box.innerHTML = `${hrBar("list")}${hrPeople()}${hrNote()}
    ${reps.length ? `<div class="card">${reps.map(r => { const L = hrLevel(r.level); return `<button type="button" class="li hr-item" data-r="${r.id}"><span><b>${esc(r.title)}</b><br><small class="muted">${esc(hrWho(m))} · ${hrDate(r.report_date)}</small></span>${pill(L[1], ht(L[0]))}</button>`; }).join("")}</div>`
      : `<div class="card">${empty(ht("No reports here yet"))}<p class="muted">${esc(ht("Add a blood test, scan or X-ray report. You can paste the text, upload the PDF from the lab, or take a photo."))}</p><button type="button" class="btn p" data-v="add">${esc(ht("Upload Medical Report"))}</button></div>`}`;
  hrWire(box, alive);
  $$(".hr-item", box).forEach(b => b.addEventListener("click", () => hrGo(box, alive, "report", +b.dataset.r)));
}

// ---- photos: pick several, take them with the camera, remove any of them; read them in the browser (offline OCR)
function hrShrink(file, maxSide = 2000, quality = 0.85) {  // phone photos are resized in the browser before upload (Vercel takes up to 4.5 MB a request)
  return new Promise(res => {
    if (!file.type.startsWith("image/") || (file.size < 900e3 && file.type === "image/jpeg")) return res(file);
    const img = new Image(), url = URL.createObjectURL(file);
    img.onload = () => { const k = Math.min(1, maxSide / Math.max(img.width, img.height)), c = document.createElement("canvas");
      c.width = Math.round(img.width * k); c.height = Math.round(img.height * k); const g = c.getContext("2d"); g.fillStyle = "#fff"; g.fillRect(0, 0, c.width, c.height); g.drawImage(img, 0, 0, c.width, c.height);
      c.toBlob(b => { URL.revokeObjectURL(url); res(b ? new File([b], (file.name || "photo").replace(/\.\w+$/, "") + ".jpg", { type: "image/jpeg" }) : file); }, "image/jpeg", quality); };
    img.onerror = () => { URL.revokeObjectURL(url); res(file); };
    img.src = url;
  });
}
const hrMobile = () => /Android|iPhone|iPad|iPod/i.test(navigator.userAgent) || (navigator.maxTouchPoints > 1 && /Macintosh/.test(navigator.userAgent));
// A list of chosen photos/files with thumbnails and a remove button on each. Returns { items(), clear() }.
function hrPicker(el, onChange) {
  const items = [], max = (HR.status && HR.status.max_files) || 12;
  el.innerHTML = `<div class="hr-thumbs" aria-live="polite"></div>
    <p class="mini"><label class="btn o sm" style="cursor:pointer">📎 ${esc(ht("Choose photos or PDF"))}<input type="file" multiple accept=".pdf,.txt,.png,.jpg,.jpeg,.webp,application/pdf,image/*" hidden></label>
    <button type="button" class="btn o sm hr-cam">📷 ${esc(ht("Take a photo"))}</button><input type="file" accept="image/*" capture="environment" class="hr-camin" hidden></p>`;
  const thumbs = $(".hr-thumbs", el);
  const draw = () => {
    thumbs.innerHTML = items.map((x, i) => `<figure class="hr-thumb">${x.url ? `<img src="${x.url}" alt="">` : `<span class="doc">${esc((x.file.name.split(".").pop() || "file").toUpperCase())}</span>`}
      <figcaption>${esc(x.file.name)}</figcaption><button type="button" class="x" data-i="${i}" aria-label="${esc(ht("Remove"))}">✕</button></figure>`).join("");
    onChange && onChange(items.length);
  };
  const add = list => { for (const f of list) { if (items.length >= max) { toast(ht("Up to {0} photos or files per report.", max), true); break; }
    items.push({ file: f, url: f.type.startsWith("image/") ? URL.createObjectURL(f) : null }); } draw(); };
  $('input[multiple]', el).addEventListener("change", e => { add([...e.target.files]); e.target.value = ""; });
  $(".hr-camin", el).addEventListener("change", e => { add([...e.target.files]); e.target.value = ""; });
  $(".hr-cam", el).addEventListener("click", () => {
    if (hrMobile() || !(navigator.mediaDevices && navigator.mediaDevices.getUserMedia)) return $(".hr-camin", el).click();  // phone: its own camera app
    hrWebcam(add, () => $(".hr-camin", el).click());
  });
  thumbs.addEventListener("click", e => { const b = e.target.closest(".x"); if (!b) return; const [x] = items.splice(+b.dataset.i, 1); if (x && x.url) URL.revokeObjectURL(x.url); draw(); });
  draw();
  return { items: () => items.map(x => x.file), clear: () => { items.splice(0).forEach(x => x.url && URL.revokeObjectURL(x.url)); draw(); } };
}
// Laptop / desktop webcam: live preview, take as many pictures as needed.
async function hrWebcam(add, fallback) {
  let stream;
  try { stream = await navigator.mediaDevices.getUserMedia({ video: { facingMode: "environment", width: { ideal: 1920 }, height: { ideal: 1080 } }, audio: false }); }
  catch (e) { toast(ht("Camera not available. Choose a photo instead."), true); return fallback(); }
  const b = openDlg(ht("Take a photo"), `<video class="hr-video" autoplay playsinline muted></video>
    <p class="mini"><button type="button" class="btn p" id="hrSnap">📷 ${esc(ht("Capture"))}</button> <button type="button" class="btn o" id="hrSnapDone">${esc(ht("Done"))}</button> <span class="muted" id="hrSnapN"></span></p>`, true);
  const v = $(".hr-video", b); v.srcObject = stream; let n = 0;
  const stop = () => stream.getTracks().forEach(t => t.stop());
  dlg.addEventListener("close", stop, { once: true });
  $("#hrSnap", b).addEventListener("click", () => {
    if (!v.videoWidth) return;
    const c = document.createElement("canvas"); c.width = v.videoWidth; c.height = v.videoHeight; c.getContext("2d").drawImage(v, 0, 0);
    c.toBlob(bl => { if (!bl) return; n++; add([new File([bl], `camera-${Date.now()}.jpg`, { type: "image/jpeg" })]); $("#hrSnapN", b).textContent = "✓ " + n; }, "image/jpeg", 0.9);
  });
  $("#hrSnapDone", b).addEventListener("click", () => dlg.close());
}
// Offline OCR in the browser (Tesseract.js, files in /ocr). Nothing leaves the device for this step.
let hrTess = null;
function hrLoadTess() {
  if (window.Tesseract) return Promise.resolve();
  return hrTess = hrTess || new Promise((res, rej) => { const sc = document.createElement("script"); sc.src = "/ocr/tesseract.min.js"; sc.onload = res; sc.onerror = () => { hrTess = null; rej(new Error("ocr")); }; document.head.appendChild(sc); });
}
async function hrOcr(files, onProgress) {
  const imgs = files.filter(f => f.type.startsWith("image/"));
  if (!imgs.length) return "";
  await hrLoadTess();
  let cur = 0;
  const w = await Tesseract.createWorker("eng", 1, { workerPath: "/ocr/worker.min.js", corePath: "/ocr/", langPath: "/ocr", workerBlobURL: false, gzip: true,
    logger: m => { if (m.status === "recognizing text") onProgress(cur, imgs.length, m.progress); else if (cur === 0) onProgress(0, imgs.length, 0); } });
  const out = [];
  try { for (; cur < imgs.length; cur++) { onProgress(cur, imgs.length, 0); const r = await w.recognize(imgs[cur]); out.push(r.data.text || ""); } }
  finally { await w.terminate(); }
  return out.join("\n").trim();
}
function hrSend(url, fd, onProgress) {
  return new Promise((res, rej) => {
    const x = new XMLHttpRequest(); x.open("POST", url); x.setRequestHeader("X-SP-Request", "1");
    x.upload.onprogress = ev => ev.lengthComputable && onProgress && onProgress(ev.loaded / ev.total);
    x.onerror = () => rej(new Error(ht("Upload failed. Check the internet connection and try again.")));
    x.onload = () => { let d = {}; try { d = JSON.parse(x.responseText); } catch (er) {}
      if (x.status === 413) return rej(new Error(ht("The file is too large. Take a photo instead, or upload a smaller PDF.")));
      let msg = d && d.detail; if (Array.isArray(msg)) msg = msg.map(y => y.msg).join(" ");
      x.status < 300 ? res(d) : rej(Object.assign(new Error(ht(msg || t("err_generic"))), { status: x.status })); };
    x.send(fd);
  });
}
// Prepare chosen files: shrink photos, check sizes, read photo text. Shows progress in `bar` / `note`.
async function hrPrepare(files, bar, note) {
  const mb = (HR.status && HR.status.max_upload_mb) || 4, ready = [];
  for (const f of files) { const s = await hrShrink(f); if (s.size > mb * 1048576) throw new Error(ht("The file is too large. Take a photo instead, or upload a smaller PDF.") + " (" + f.name + ")"); ready.push(s); }
  let text = "";
  if (ready.some(f => f.type.startsWith("image/"))) {
    bar.hidden = false;
    try { text = await hrOcr(ready, (i, n, p) => { note.textContent = ht("Reading photo {0} of {1}…", i + 1, n); bar.firstElementChild.style.width = Math.round((i + p) / n * 100) + "%"; }); }
    catch (e) { text = ""; note.textContent = ht("Photo reading isn't available in this browser. The photos will still be saved."); }
  }
  return { files: ready, text };
}
async function hrUploadRest(rid, files, bar, note, read) {  // one file per request: stays under the hosting upload limit
  for (let i = 0; i < files.length; i++) {
    note.textContent = ht("Uploading {0} of {1}…", i + 2, files.length + 1);
    const fd = new FormData(); fd.append("files", files[i], files[i].name || "upload"); if (read) fd.append("ocr", "1");
    await hrSend(`/api/hrm/reports/${rid}/files`, fd, p => bar.firstElementChild.style.width = Math.round(p * 100) + "%");
  }
}
async function hrAdd(box, alive) {
  const samples = await api("/api/hrm/samples").catch(() => []); if (!alive()) return;
  const m = hrCur(), mb = (HR.status && HR.status.max_upload_mb) || 4, today = new Date().toISOString().slice(0, 10);
  box.innerHTML = `${hrBar("add")}<form id="hrF" class="card">
    <p class="muted">${esc(ht("Upload the PDF from the lab, take a photo of the report, or copy the report text and paste it below. The report is analysed by built-in medical language rules and stored encrypted."))}</p>
    <div class="g2"><div><label for="hrM">${esc(ht("Whose report is this?"))}</label><select id="hrM" name="member_id">${HR.members.map(x => `<option value="${x.id}"${x.id === (m && m.id) ? " selected" : ""}>${esc(x.is_self ? ht("Me") + " (" + x.name + ")" : x.name + " – " + ht(x.relation))}</option>`).join("")}</select></div>
      <div><label for="hrD">${esc(ht("Report date"))}</label><input id="hrD" type="date" name="report_date" max="${today}"><small class="muted">${esc(ht("Leave empty to read it from the report"))}</small></div></div>
    <label for="hrT">${esc(ht("Title (optional)"))}</label><input id="hrT" name="title" maxlength="120">
    <label>${esc(ht("Photos and files"))}</label><div id="hrPick"></div>
    <small class="muted">${esc(ht("Photos are read on this device. Nothing is sent anywhere until you press the button."))} ${esc(ht("Maximum file size"))}: ${mb} MB</small>
    <label for="hrX">${esc(ht("…or paste the report text"))}</label><textarea id="hrX" name="text" rows="6" maxlength="60000" placeholder="Haemoglobin 11.2 g/dL  13.0 - 17.0"></textarea>
    ${samples.length ? `<p class="mini"><label for="hrS">${esc(ht("Try a sample:"))}</label> <select id="hrS" style="width:auto"><option value="">${esc(ht("Choose…"))}</option>${samples.map((s, i) => `<option value="${i}">${esc(s.file.replace(".txt", "").replace(/_/g, " "))}</option>`).join("")}</select></p>` : ""}
    <div class="hr-prog" id="hrP" hidden><i></i></div><p class="muted" id="hrN" aria-live="polite"></p>
    <p class="mini"><button class="btn p" id="hrGo">${esc(ht("Explain this report"))}</button></p>
    <div class="msg" id="hrE" role="alert"></div></form>`;
  hrWire(box, alive);
  const pick = hrPicker($("#hrPick", box));
  $("#hrS", box)?.addEventListener("change", e => { if (e.target.value !== "") $("#hrX", box).value = samples[+e.target.value].text; });
  $("#hrF", box).addEventListener("submit", async e => {
    e.preventDefault(); const err = $("#hrE", box), btn = $("#hrGo", box), bar = $("#hrP", box), note = $("#hrN", box); err.className = "msg";
    const chosen = pick.items();
    if (!chosen.length && $("#hrX", box).value.trim().length < 15) return say(err, false, esc(ht("Paste the report text, or upload the report as a PDF or photo.")));
    await busy(btn, async () => {
      try {
        const { files, text } = await hrPrepare(chosen, bar, note); if (!alive()) return;
        const fd = new FormData();
        fd.append("member_id", $("#hrM", box).value); fd.append("report_date", $("#hrD", box).value); fd.append("title", $("#hrT", box).value.trim());
        fd.append("text", [$("#hrX", box).value, text].filter(Boolean).join("\n")); if (text) fd.append("ocr", "1");
        if (files[0]) fd.append("files", files[0], files[0].name || "upload");
        bar.hidden = false; note.textContent = files.length > 1 ? ht("Uploading {0} of {1}…", 1, files.length) : ht("Reading your report…");
        const r = await hrSend("/api/hrm/reports", fd, p => bar.firstElementChild.style.width = Math.round(p * 100) + "%");
        await hrUploadRest(r.id, files.slice(1), bar, note, !!text);
        pick.clear(); HR.member = +$("#hrM", box).value;
        toast(ht(r.report_type === "unknown" ? "The photos are saved, but no test values could be read from them. Type the values in the text box, add a clearer photo, or upload the lab's PDF." : "Report saved and explained."), r.report_type === "unknown");
        hrGo(box, alive, "report", r.id);
      } catch (ex) { bar.hidden = true; note.textContent = ""; if (ex.status === 423) return hrLock(box, alive); say(err, false, esc(ex.message)); }
    });
  });
}
// Photos and files kept with a saved report: view, remove, add more at any time.
function hrGallery(el, r, reload) {
  const isImg = f => (f.mime || "").startsWith("image/");
  const src = f => `/api/hrm/reports/${r.id}/files/${f.id}`;
  el.innerHTML = `<h3>${esc(ht("Photos and files"))} (${r.files.length})</h3>
    <div class="hr-thumbs">${r.files.map(f => `<figure class="hr-thumb">${isImg(f) ? `<a href="${src(f)}" target="_blank" rel="noopener"><img src="${src(f)}" alt="" loading="lazy"></a>` : `<a class="doc" href="${src(f)}?download=1">${esc((f.mime.split("/")[1] || "file").toUpperCase())}</a>`}
      <figcaption>${hrDate(new Date(f.created_at * 1000).toISOString().slice(0, 10))}</figcaption><button type="button" class="x" data-f="${f.id}" aria-label="${esc(ht("Remove"))}">✕</button></figure>`).join("") || `<p class="muted">${esc(ht("No photos or files yet."))}</p>`}</div>
    <details class="hr-addmore"><summary class="btn o sm">+ ${esc(ht("Add photos"))}</summary><div class="hr-addp"></div>
      <div class="hr-prog" hidden><i></i></div><p class="muted hr-n" aria-live="polite"></p><p><button type="button" class="btn p sm hr-save" disabled>${esc(ht("Save photos"))}</button></p></details>`;
  $$(".x[data-f]", el).forEach(b => b.addEventListener("click", async () => {
    if (!confirm(ht("Remove this photo?"))) return;
    try { await api(`/api/hrm/reports/${r.id}/files/${b.dataset.f}`, { method: "DELETE" }); toast(ht("Removed.")); reload(); } catch (e) { toast(e.message, true); }
  }));
  const save = $(".hr-save", el), bar = $(".hr-prog", el), note = $(".hr-n", el);
  const pick = hrPicker($(".hr-addp", el), n => save.disabled = !n);
  save.addEventListener("click", () => busy(save, async () => {
    try {
      const { files, text } = await hrPrepare(pick.items(), bar, note);
      let again = false;
      for (let i = 0; i < files.length; i++) {
        note.textContent = ht("Uploading {0} of {1}…", i + 1, files.length);
        const fd = new FormData(); fd.append("files", files[i], files[i].name || "upload");
        if (text) fd.append("ocr", "1");
        if (i === 0 && text) fd.append("text", text);
        const d = await hrSend(`/api/hrm/reports/${r.id}/files`, fd, p => bar.firstElementChild.style.width = Math.round(p * 100) + "%");
        again = again || d.reanalysed;
      }
      pick.clear(); toast(ht(again ? "Photos added. The report was explained again." : "Photos added.")); reload();
    } catch (e) { bar.hidden = true; note.textContent = ""; toast(e.message, true); }
  }));
}

function hrLine(e, lab, prev) {
  const L = hrLevel(e.level); let extra = "";
  if (lab && lab.value != null && (lab.low != null || lab.high != null)) {
    const lo = lab.low ?? 0, hi = lab.high ?? (lo * 2 || lab.value * 1.5);
    const min = Math.min(lo * 0.6, lab.value * 0.9), max = Math.max(hi * 1.3, lab.value * 1.1), pct = x => Math.max(0, Math.min(100, (x - min) / ((max - min) || 1) * 100));
    extra = `<div class="hr-range" aria-hidden="true"><div class="trk"><div class="nb" style="left:${pct(lo)}%;width:${pct(hi) - pct(lo)}%"></div><div class="dt l${L[1]}" style="left:${pct(lab.value)}%"></div></div>
      <div class="lb"><span>${esc(ht("Low"))}</span><span>${esc(ht("Normal range"))}</span><span>${esc(ht("High"))}</span></div></div>`;
    if (prev) { const d = lab.value - prev.value; extra += `<small class="muted">${d > 0 ? "▲" : d < 0 ? "▼" : "●"} ${num(prev.value)} · ${hrDate(prev.date)}</small>`; }
  }
  return `<div class="hr-line l${L[1]}"><div class="src">${esc(e.source || "")}</div><div>${esc(e.text)}</div>${extra}</div>`;
}
async function hrReport(box, alive) {
  const r = await api(`/api/hrm/reports/${HR.rid}?lang=${encodeURIComponent(LANG)}`); if (!alive()) return;
  const res = r.result, tr = r.translated, m = HR.members.find(x => x.id === r.member_id), L = hrLevel(res.overall_level), known = res.report_type !== "unknown";
  HR.member = r.member_id;
  const labs = Object.fromEntries((res.labs || []).map(l => [l.key, l]));
  const lines = res.explanation.map((e, i) => ({ ...e, text: tr.explanation[i] || e.plain })).sort((a, b) => b.level - a.level);
  const imp = res.impression.map((e, i) => ({ ...e, text: tr.impression[i] || e.plain }));
  box.innerHTML = `${hrBar("")}<div class="card">
    <p><button type="button" class="btn o sm" data-v="list">← ${esc(ht("All reports"))}</button></p>
    <h2>${esc(r.title)}</h2><p class="muted">${esc(hrWho(m))} · ${hrDate(r.report_date)}${res.modality ? " · " + esc(res.modality) : ""}</p>
    <div class="hr-verdict l${known ? L[1] : "w"}">${known ? `<p>${pill(L[1], ht(L[0]))}</p>` : ""}<p class="big">${esc(known ? tr.headline : ht(res.headline))}</p><button type="button" class="btn o sm" id="hrSay">🔊 ${esc(ht("Listen"))}</button></div>
    ${tr.critical.length ? `<div class="msg show b"><b>${esc(ht("Please act on this"))}</b><ul>${tr.critical.map(c => `<li>${esc(c)}</li>`).join("")}</ul></div>` : ""}
    ${imp.length ? `<h3>${esc(ht("Doctor's conclusion"))}</h3>${imp.map(e => hrLine(e)).join("")}` : ""}
    ${lines.length ? `<h3>${esc(ht(res.labs.length && !imp.length ? "Your results, line by line" : "Everything in the report"))}</h3>
    ${lines.map(e => hrLine(e, labs[e.lab], r.previous[e.lab])).join("")}` : ""}
    <div id="hrGal" class="hr-gal"></div>
    ${known ? `<h3>${esc(ht("What you can do"))}</h3>
    <div class="g2"><div class="card soft"><b>${esc(ht("Suggestions"))}</b><ul>${tr.tips.map(x => `<li>${esc(x)}</li>`).join("")}</ul></div>
      <div class="card soft"><b>${esc(ht("Who to show this to"))}</b>${res.suggestions.doctors.length ? `<ul>${res.suggestions.doctors.map(d => `<li>${esc(ht(d))}</li>`).join("")}</ul>` : `<p>${esc(ht("Your family doctor at the next routine visit."))}</p>`}
        <p class="muted"><small>${esc(ht("These are general suggestions, not a diagnosis or prescription."))}</small></p></div></div>` : ""}
    ${r.retest.length ? `<p class="muted">${esc(ht("Remind me to repeat these tests"))}: ${r.retest.map(x => `<b>${esc(x.name)}</b> (${hrDate(x.date)})`).join(", ")}</p>` : ""}
    ${hrDisclaimer()}
    <p class="mini"><button type="button" class="btn p sm" data-v="ask">${esc(ht("Ask about this report"))}</button>
      <button type="button" class="btn o sm" id="hrPrint">${esc(t("print"))}</button>
      <button type="button" class="btn bad sm" id="hrDel">${esc(ht("Delete report"))}</button></p></div>`;
  HR.askRid = r.id;
  hrWire(box, alive);
  hrGallery($("#hrGal", box), r, () => { if (alive()) hrShow(box, alive); });
  $("#hrPrint", box).addEventListener("click", () => window.print());
  $("#hrSay", box).addEventListener("click", () => hrSpeak([tr.headline, ...tr.critical, ...imp.map(x => x.text), ...lines.filter(l => l.level > 0).map(l => l.text)].join(". ")));
  $("#hrDel", box).addEventListener("click", async () => {
    if (!confirm(ht("Delete this report permanently?"))) return;
    try { await api(`/api/hrm/reports/${r.id}`, { method: "DELETE" }); toast(ht("Report deleted.")); hrGo(box, alive, "list"); } catch (e) { toast(e.message, true); }
  });
}
function hrSpeak(text) {
  if (!("speechSynthesis" in window)) return;
  speechSynthesis.cancel();
  const u = new SpeechSynthesisUtterance(text);
  const code = ((HR.status && HR.status.languages) || []).find(l => l.code === LANG);
  u.lang = (code && code.speech) || "en-IN"; speechSynthesis.speak(u);
}

async function hrTrends(box, alive) {
  const m = hrCur(), d = await api("/api/hrm/trends?member_id=" + m.id); if (!alive()) return;
  const keys = Object.keys(d);
  const spark = pts => { if (pts.length < 2) return ""; const vs = pts.map(p => p.value), lo = Math.min(...vs), hi = Math.max(...vs), w = 120, h = 30;
    const xy = pts.map((p, i) => `${(i / (pts.length - 1) * w).toFixed(1)},${(h - 3 - (hi === lo ? 0.5 : (p.value - lo) / (hi - lo)) * (h - 6)).toFixed(1)}`).join(" ");
    return `<svg class="hr-spark" viewBox="0 0 ${w} ${h}" aria-hidden="true"><polyline points="${xy}" fill="none" stroke="currentColor" stroke-width="2"/></svg>`; };
  box.innerHTML = `${hrBar("trends")}${hrPeople()}<div class="card"><h3>${esc(ht("How my results are changing"))}</h3>
    ${keys.length ? `<div class="tblwrap"><table><thead><tr><th>${esc(ht("Report"))}</th><th>${esc(ht("Latest"))}</th><th>${esc(ht("Trend"))}</th><th>${esc(ht("Date"))}</th></tr></thead><tbody>${keys.map(k => { const s = d[k], p = s.points, last = p[p.length - 1];
      return `<tr><td><b>${esc(ht(s.name))}</b></td><td>${pill(last.status === "normal" ? "ok" : "w", num(last.value) + " " + (s.unit || ""))}</td><td>${spark(p)}<br><small class="muted">${p.map(x => num(x.value)).join(" → ")}</small></td><td>${hrDate(last.date)}</td></tr>`; }).join("")}</tbody></table></div>`
      : empty(ht("No test results to compare yet"))}</div>`;
  hrWire(box, alive);
}

async function hrAsk(box, alive) {
  const m = hrCur(), reps = await api("/api/hrm/reports?member_id=" + m.id); if (!alive()) return;
  if (!reps.some(r => r.id === HR.askRid)) HR.askRid = null;
  const key = m.id + ":" + (HR.askRid || ""), log = (HR.chat[key] = HR.chat[key] || []);
  const sugg = ["Explain my latest blood test.", "Is this report serious?", "Compare my previous and current reports.", "What questions should I ask my doctor?", "What should I eat?", "Which doctor should I see?"];
  box.innerHTML = `${hrBar("ask")}${hrPeople()}<div class="card">
    <label for="hrR">${esc(ht("Report"))}</label><select id="hrR">${reps.length ? `<option value="">${esc(ht("Latest report"))}</option>` + reps.map(r => `<option value="${r.id}"${r.id === HR.askRid ? " selected" : ""}>${esc(r.title)} · ${hrDate(r.report_date)}</option>`).join("") : `<option value="">${esc(ht("No reports yet"))}</option>`}</select>
    <div class="hr-chips">${sugg.map(s => `<button type="button" class="chip" data-q="${esc(s)}">${esc(ht(s))}</button>`).join("")}</div>
    <div class="hr-chat" id="hrMsgs" aria-live="polite"></div>
    <form id="hrQf" class="hr-comp"><input id="hrQ" maxlength="1000" autocomplete="off" placeholder="${esc(ht("Ask anything about this report…"))}" aria-label="${esc(ht("Ask anything about this report…"))}"><button class="btn p">${esc(ht("Send"))}</button></form>
    ${hrDisclaimer()}</div>`;
  hrWire(box, alive);
  const msgs = $("#hrMsgs", box);
  const draw = () => { msgs.innerHTML = (log.length ? log : [{ role: "bot", text: ht("Hello! I've read this report. Ask me what any word or value means, what to eat, or which doctor to see.") }])
    .map(x => `<div class="hr-msg ${x.role}">${esc(x.text)}</div>`).join(""); msgs.scrollTop = msgs.scrollHeight; };
  draw();
  const send = async (text, shown) => {
    text = (text || "").trim(); if (!text) return;
    log.push({ role: "user", text: shown || text }); draw(); $("#hrQ", box).value = "";
    try { const r = await api("/api/hrm/chat", { method: "POST", body: { member_id: m.id, report_id: +$("#hrR", box).value || null, message: text, lang: LANG, history: log.slice(-7, -1) } });
      if (!alive()) return; log.push({ role: "bot", text: r.answer }); draw(); }
    catch (e) { log.pop(); draw(); toast(e.message, true); }
  };
  $("#hrQf", box).addEventListener("submit", e => { e.preventDefault(); send($("#hrQ", box).value); });
  $$("[data-q]", box).forEach(b => b.addEventListener("click", () => send(b.dataset.q, b.textContent)));
}

function hrMemberDlg(box, alive) {
  const rel = ["Mother", "Father", "Wife", "Husband", "Son", "Daughter", "Grandmother", "Grandfather", "Sister", "Brother", "Other"];
  const b = openDlg(ht("Add a family member"), `<form id="hrMf"><label for="hmN">${esc(ht("Name"))}</label><input id="hmN" maxlength="80" required>
    <div class="g3"><div><label for="hmR">${esc(ht("Relation"))}</label><select id="hmR">${rel.map(x => `<option value="${x}">${esc(ht(x))}</option>`).join("")}</select></div>
      <div><label for="hmA">${esc(ht("Age"))}</label><input id="hmA" type="number" min="0" max="120"></div>
      <div><label for="hmG">${esc(ht("Gender"))}</label><select id="hmG"><option value="F">${esc(ht("Female"))}</option><option value="M">${esc(ht("Male"))}</option><option value="O">${esc(ht("Other"))}</option></select></div></div>
    <p class="mt"><button class="btn p">${esc(ht("Add"))}</button></p><div class="msg" id="hmE"></div></form>`);
  $("#hrMf", b).addEventListener("submit", async e => {
    e.preventDefault();
    try { const age = $("#hmA", b).value;
      const r = await api("/api/hrm/members", { method: "POST", body: { name: $("#hmN", b).value.trim(), relation: $("#hmR", b).value, age: age === "" ? null : +age, gender: $("#hmG", b).value } });
      HR.members = await api("/api/hrm/members"); HR.member = (r && r.id) || HR.member; dlg.close(); if (alive()) hrShow(box, alive); }
    catch (err) { say($("#hmE", b), false, esc(err.message)); }
  });
}

function hrLock(box, alive) {
  box.innerHTML = `<form class="card" id="hrLk" style="max-width:420px"><h3>🔒 ${esc(ht("Health PIN"))}</h3><p>${esc(ht("Enter your Health PIN to open your reports."))}</p>
    <input id="hrPin" type="password" inputmode="numeric" autocomplete="off" maxlength="12" aria-label="${esc(ht("Health PIN"))}"><p class="mt"><button class="btn p">${esc(ht("Unlock"))}</button></p><div class="msg" id="hrLe"></div></form>`;
  $("#hrLk", box).addEventListener("submit", async e => {
    e.preventDefault();
    try { await api("/api/hrm/unlock", { method: "POST", body: { pin: $("#hrPin", box).value } }); render(); }
    catch (err) { say($("#hrLe", box), false, esc(err.message)); }
  });
}
