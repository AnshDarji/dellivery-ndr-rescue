"""Every sentence a customer can receive. Fixed templates only: no model ever writes these.

Hindi and Tamil wording still needs a native speaker's review before a real rollout.
"""

import datetime as dt
import re

LANGUAGES = ("en", "hinglish", "hi", "ta")

# order: en, hinglish, hi, ta
_T = {
    "open_CUSTOMER_NOT_REACHABLE": (
        "Hi, we tried to deliver your {brand} order but couldn't reach you. Do you still want it? If yes, tell us a day and morning, afternoon or evening. Reply STOP to opt out.",
        "Hi, aapka {brand} order deliver karne aaye the par aapse baat nahi ho payi. Kya aapko order chahiye? Agar haan, toh din aur subah, dopahar ya shaam bata dijiye. Message band karne ke liye STOP likhein.",
        "नमस्ते, हम आपका {brand} ऑर्डर देने आए थे पर आपसे संपर्क नहीं हो पाया। क्या आपको ऑर्डर चाहिए? अगर हाँ, तो दिन और सुबह, दोपहर या शाम बताइए। मैसेज बंद करने के लिए STOP लिखें।",
        "வணக்கம், உங்கள் {brand} ஆர்டரை டெலிவரி செய்ய முயன்றோம், ஆனால் உங்களைத் தொடர்பு கொள்ள முடியவில்லை. ஆர்டர் வேண்டுமா? வேண்டும் என்றால் எந்த நாள், எந்த நேரம் வசதி என்று சொல்லுங்கள்: காலை, மதியம் அல்லது மாலை. செய்திகளை நிறுத்த STOP என அனுப்புங்கள்."),
    "open_ADDRESS_ISSUE": (
        "Hi, we couldn't find the address for your {brand} order. Please send your house number and street, a nearby landmark, and the pincode. Reply STOP to opt out.",
        "Hi, aapke {brand} order ka address nahi mila. Please ghar ka number aur gali, paas ka landmark aur pincode bhejiye. Message band karne ke liye STOP likhein.",
        "नमस्ते, आपके {brand} ऑर्डर का पता नहीं मिला। कृपया मकान नंबर, गली, पास की कोई जानी-मानी जगह (लैंडमार्क) और पिनकोड भेजिए। मैसेज बंद करने के लिए STOP लिखें।",
        "வணக்கம், உங்கள் {brand} ஆர்டருக்கான முகவரியைக் கண்டுபிடிக்க முடியவில்லை. உங்கள் வீட்டு எண், தெரு, அருகிலுள்ள தெரிந்த இடம் மற்றும் பின்கோடை அனுப்புங்கள். செய்திகளை நிறுத்த STOP என அனுப்புங்கள்."),
    "open_FUTURE_DELIVERY_REQUESTED": (
        "Hi, you asked us to deliver your {brand} order later. Which day suits you, and morning, afternoon or evening? Reply STOP to opt out.",
        "Hi, aapne {brand} order baad mein mangwaya tha. Kaunsa din theek rahega, aur subah, dopahar ya shaam? Message band karne ke liye STOP likhein.",
        "नमस्ते, आपने अपना {brand} ऑर्डर बाद में डिलीवर करने के लिए कहा था। कौन सा दिन ठीक रहेगा, और सुबह, दोपहर या शाम? मैसेज बंद करने के लिए STOP लिखें।",
        "வணக்கம், உங்கள் {brand} ஆர்டரைப் பிறகு டெலிவரி செய்யச் சொன்னீர்கள். எந்த நாள் வசதி, காலை, மதியம் அல்லது மாலை? செய்திகளை நிறுத்த STOP என அனுப்புங்கள்."),
    "open_CUSTOMER_REFUSED": (
        "Hi, your {brand} order was marked as refused. Do you still want it? If yes, tell us a day and morning, afternoon or evening. Reply STOP to opt out.",
        "Hi, aapka {brand} order refused mark hua hai. Kya aapko order chahiye? Agar haan, toh din aur subah, dopahar ya shaam bata dijiye. Message band karne ke liye STOP likhein.",
        "नमस्ते, हमारे रिकॉर्ड में है कि आपने {brand} ऑर्डर लेने से मना किया था। क्या आपको यह ऑर्डर अभी भी चाहिए? अगर हाँ, तो दिन और सुबह, दोपहर या शाम बताइए। मैसेज बंद करने के लिए STOP लिखें।",
        "வணக்கம், உங்கள் {brand} ஆர்டரை நீங்கள் வாங்க மறுத்ததாகப் பதிவாகியுள்ளது. ஆர்டர் இன்னும் வேண்டுமா? வேண்டும் என்றால் எந்த நாள், எந்த நேரம் வசதி என்று சொல்லுங்கள்: காலை, மதியம் அல்லது மாலை. செய்திகளை நிறுத்த STOP என அனுப்புங்கள்."),
    "open_COD_NOT_READY": (
        "Hi, we couldn't deliver your {brand} order because the cash wasn't ready. Would you like to pay online, or should we come another day? Reply STOP to opt out.",
        "Hi, cash ready nahi tha isliye aapka {brand} order deliver nahi hua. Online pay karenge, ya hum kisi aur din aayein? Message band karne ke liye STOP likhein.",
        "नमस्ते, नकद (कैश) तैयार न होने के कारण आपका {brand} ऑर्डर डिलीवर नहीं हो पाया। क्या आप ऑनलाइन पेमेंट करेंगे, या हम किसी और दिन आएँ? मैसेज बंद करने के लिए STOP लिखें।",
        "வணக்கம், பணம் தயாராக இல்லாததால் உங்கள் {brand} ஆர்டரை டெலிவரி செய்ய முடியவில்லை. ஆன்லைனில் பணம் செலுத்துகிறீர்களா, அல்லது வேறொரு நாள் வரலாமா? செய்திகளை நிறுத்த STOP என அனுப்புங்கள்."),
    "nobody_came": (
        "Sorry about that. I have noted that nobody came.",
        "Asuvidha ke liye maaf kijiye. Humne note kar liya hai ki koi nahi aaya tha.",
        "असुविधा के लिए माफ़ कीजिए। हमने नोट कर लिया है कि कोई नहीं आया था।",
        "சிரமத்திற்கு மன்னிக்கவும். யாரும் வரவில்லை என்று குறித்துக்கொண்டோம்."),
    "who_we_are": (
        "This is Dellivery, the courier for your {brand} order. We never ask for an OTP, PIN or card number in this chat.",
        "Hum Dellivery hain, aapke {brand} order ke courier. Hum is chat mein kabhi OTP, PIN ya card number nahi maangte.",
        "हम Dellivery कूरियर से हैं और आपका {brand} ऑर्डर डिलीवर कर रहे हैं। हम इस चैट में कभी OTP, PIN या कार्ड नंबर नहीं माँगते।",
        "நாங்கள் உங்கள் {brand} ஆர்டரை டெலிவரி செய்யும் Dellivery கூரியர். இந்த மெசேஜில் OTP, PIN அல்லது கார்டு எண்ணை ஒருபோதும் கேட்க மாட்டோம்."),
    "who_we_are_amount": (
        "This is Dellivery, the courier for your {brand} order. You can check it yourself: your order is for ₹{amount}. We never ask for an OTP, PIN or card number in this chat.",
        "Hum Dellivery hain, aapke {brand} order ke courier. Aap khud dekh sakte hain: aapka order ₹{amount} ka hai. Hum is chat mein kabhi OTP, PIN ya card number nahi maangte.",
        "हम Dellivery कूरियर से हैं और आपका {brand} ऑर्डर डिलीवर कर रहे हैं। आप खुद जाँच सकते हैं: आपका ऑर्डर ₹{amount} का है। हम इस चैट में कभी OTP, PIN या कार्ड नंबर नहीं माँगते।",
        "நாங்கள் உங்கள் {brand} ஆர்டரை டெலிவரி செய்யும் Dellivery கூரியர். நீங்களே சரிபார்க்கலாம்: உங்கள் ஆர்டர் தொகை ₹{amount}. இந்த மெசேஜில் OTP, PIN அல்லது கார்டு எண்ணை ஒருபோதும் கேட்க மாட்டோம்."),
    "no_otp": (
        "Please don't share an OTP here or with a caller. We never ask for it, and we did not use it.",
        "Please OTP yahan ya kisi caller ko mat dijiye. Hum OTP kabhi nahi maangte, aur humne ise use nahi kiya.",
        "कृपया OTP यहाँ या किसी कॉल करने वाले को मत दीजिए। हम OTP कभी नहीं माँगते, और हमने आपके OTP का इस्तेमाल नहीं किया है।",
        "OTP-ஐ இங்கேயோ போன் செய்பவரிடமோ சொல்ல வேண்டாம். நாங்கள் ஒருபோதும் OTP கேட்க மாட்டோம், நீங்கள் அனுப்பிய OTP-ஐப் பயன்படுத்தவும் இல்லை."),
    "ask_day": (
        "Which day should we come? We can deliver up to {last}.",
        "Kis din aayein? Hum {last} tak deliver kar sakte hain.",
        "किस दिन आएँ? हम {last} तक डिलीवर कर सकते हैं।",
        "எந்த நாள் வரலாம்? {last} வரை டெலிவரி செய்ய முடியும்."),
    "hello": (
        "Hello! This is about your {brand} delivery.",
        "Namaste! Yeh chat aapki {brand} delivery ke baare mein hai.",
        "नमस्ते! हम आपकी {brand} डिलीवरी के बारे में मैसेज कर रहे हैं।",
        "வணக்கம்! இது உங்கள் {brand} டெலிவரி பற்றியது."),
    "amount": (
        "Your order amount is ₹{amount}. You pay only when you get the parcel.",
        "Aapka order ₹{amount} ka hai. Paise tabhi dene hain jab parcel mile.",
        "आपका ऑर्डर ₹{amount} का है। पैसे पार्सल मिलने पर ही देने हैं।",
        "உங்கள் ஆர்டர் தொகை ₹{amount}. பார்சல் கிடைக்கும்போது மட்டும் பணம் கொடுத்தால் போதும்."),
    "sorry": (
        "Sorry about the trouble.",
        "Asuvidha ke liye maaf kijiye.",
        "असुविधा के लिए माफ़ कीजिए।",
        "சிரமத்திற்கு மன்னிக்கவும்."),
    "thats_fine": (
        "No problem, that's fine.",
        "Theek hai, koi dikkat nahi.",
        "जी, इसमें कोई दिक्कत नहीं है।",
        "சரி, அதில் பிரச்சினை இல்லை."),
    "first_address": (
        "Okay. Let's confirm the address first, then book delivery for that day.",
        "Theek hai. Pehle address confirm kar lete hain, phir us din ki delivery book karte hain.",
        "जी, नोट कर लिया। पहले हमें सही पता चाहिए, फिर उस दिन की डिलीवरी बुक करेंगे।",
        "குறித்துக்கொண்டோம். முதலில் சரியான முகவரி தேவை, பிறகு அந்த நாளுக்கு டெலிவரியைப் பதிவு செய்வோம்."),
    "still_line1": (
        "Thank you. We still need your house or flat number and the street name.",
        "Thank you. Ab house ya flat number aur gali ka naam bhi bata dijiye.",
        "धन्यवाद। हमें आपका मकान या फ़्लैट नंबर और गली का नाम भी चाहिए।",
        "நன்றி. உங்கள் வீட்டு எண் அல்லது ஃபிளாட் எண்ணும், தெருவின் பெயரும் இன்னும் தேவை."),
    "exact_time": (
        "We can't give an exact time, only morning, afternoon or evening.",
        "Hum exact time nahi bata payenge, sirf subah, dopahar ya shaam bata sakte hain.",
        "हम यह नहीं बता पाएँगे कि ठीक कितने बजे आएँगे, सिर्फ़ इतना कि सुबह, दोपहर या शाम।",
        "எத்தனை மணிக்கு என்று சரியாகச் சொல்ல முடியாது. காலை, மதியம் அல்லது மாலை என்று மட்டுமே சொல்ல முடியும்."),
    "cannot_arrange": (
        "Sorry, we can't arrange that in this chat.",
        "Maaf kijiye, chat par yeh nahi ho payega.",
        "माफ़ कीजिए, इस चैट से यह नहीं हो पाएगा।",
        "மன்னிக்கவும், அதை இந்தச் சாட் மூலம் எங்களால் ஏற்பாடு செய்ய முடியாது."),
    "take_your_time": (
        "Sure, take your time. Just reply here when you're ready.",
        "Theek hai, jab time mile, aaram se yahin reply kar dijiyega.",
        "जी, ठीक है। जब समय मिले, आराम से यहीं जवाब दे दीजिएगा।",
        "சரி, அவசரம் இல்லை. உங்களுக்கு வசதிப்படும்போது இங்கேயே பதில் அனுப்புங்கள்."),
    "ask_want": (
        "Do you still want your order? If yes, which day should we come?",
        "Kya aapko apna order chahiye? Agar haan, toh kis din aayein?",
        "क्या आपको अपना ऑर्डर चाहिए? अगर हाँ, तो हम किस दिन आएँ?",
        "உங்களுக்கு ஆர்டர் வேண்டுமா? வேண்டும் என்றால், எந்த நாள் வரலாம்?"),
    "ask_cod": (
        "Would you like to pay online, or should we come another day?",
        "Online pay karenge, ya hum kisi aur din aayein?",
        "क्या आप ऑनलाइन पेमेंट करेंगे, या हम किसी और दिन आएँ?",
        "ஆன்லைனில் பணம் செலுத்துகிறீர்களா, அல்லது வேறொரு நாள் வரலாமா?"),
    "ask_slot": (
        "On {day}, what time suits you: morning, afternoon or evening?",
        "{day} ko kaunsa time theek rahega: subah, dopahar ya shaam?",
        "{day} को कौन सा समय ठीक रहेगा: सुबह, दोपहर या शाम?",
        "{day} அன்று எந்த நேரம் வசதி: காலை, மதியம் அல்லது மாலை?"),
    "day_unavailable": (
        "Sorry, we won't be able to come then.",
        "Maaf kijiye, hum tab nahi aa payenge.",
        "माफ़ कीजिए, हम तब नहीं आ पाएँगे।",
        "மன்னிக்கவும், அப்போது எங்களால் வர முடியாது."),
    "sunday": (
        "We don't deliver on Sundays. The nearest day is {day}.",
        "Sunday ko delivery nahi hoti. Sabse paas ka din {day} hai.",
        "रविवार को डिलीवरी नहीं होती। सबसे पास का दिन {day} है।",
        "ஞாயிற்றுக்கிழமை டெலிவரி இல்லை. மிக நெருங்கிய நாள் {day}."),
    "confirm_reattempt": (
        "Should we deliver on {day}, in the {slot}? Reply YES to confirm.",
        "{day} ko {slot} mein deliver karein? Confirm karne ke liye HAAN likhein.",
        "क्या हम {day} {slot} डिलीवरी कर दें? पक्का करने के लिए हाँ लिखें।",
        "{day} அன்று {slot} டெலிவரி செய்யலாமா? உறுதிப்படுத்த ஆம் என அனுப்புங்கள்."),
    "confirm_reattempt_with": (
        "Should we deliver on {day}, in the {slot}? We will tell the rider: {requests}. Reply YES to confirm.",
        "{day} ko {slot} mein deliver karein? Hum rider ko batayenge: {requests}. Confirm karne ke liye HAAN likhein.",
        "{day} की {slot} को डिलीवर करें? हम डिलीवरी वाले को बता देंगे: {requests}। पक्का करने के लिए हाँ लिखें।",
        "{day} அன்று {slot} டெலிவரி செய்யலாமா? டெலிவரி செய்பவரிடம் சொல்வோம்: {requests}. உறுதிப்படுத்த ஆம் என அனுப்புங்கள்."),
    "done_reattempt": (
        "Done. Your delivery is booked for {day}, in the {slot}.",
        "Ho gaya. Aapki delivery {day} ko {slot} ke liye book hai.",
        "जी, बुक हो गया। आपकी डिलीवरी {day} की {slot} के लिए बुक है।",
        "சரி, உறுதி செய்யப்பட்டது. உங்கள் டெலிவரி {day} அன்று {slot} பதிவு செய்யப்பட்டுள்ளது."),
    "booked_for": (
        "Your delivery is booked for {day}, in the {slot}.",
        "Aapki delivery {day} ko {slot} ke liye book hai.",
        "आपकी डिलीवरी {day} की {slot} के लिए बुक है।",
        "உங்கள் டெலிவரி {day} அன்று {slot} பதிவு செய்யப்பட்டுள்ளது."),
    "visit_question": (
        "Your {brand} parcel was planned for {day}, in the {slot}. Did you get it?",
        "Aapka {brand} parcel {day} ko {slot} mein aana tha. Kya aapko mil gaya?",
        "आपका {brand} पार्सल {day} की {slot} को आना था। क्या आपको मिल गया?",
        "உங்கள் {brand} பார்சல் {day} அன்று {slot} வர வேண்டியது. உங்களுக்குக் கிடைத்ததா?"),
    "visit_came": (
        "Thank you. We have noted that you have your parcel.",
        "Shukriya. Humne note kar liya hai ki parcel aapko mil gaya.",
        "धन्यवाद। हमने नोट कर लिया है कि पार्सल आपको मिल गया।",
        "நன்றி. பார்சல் உங்களுக்குக் கிடைத்ததாகக் குறித்துக்கொண்டோம்."),
    "visit_missed": (
        "Thank you for telling us. We have noted it, and our team will look at it and get back to you.",
        "Batane ke liye shukriya. Humne note kar liya hai. Humari team iski jaanch karke aapse sampark karegi.",
        "बताने के लिए धन्यवाद। हमने नोट कर लिया है। हमारी टीम इसकी जाँच करके आपसे संपर्क करेगी।",
        "சொன்னதற்கு நன்றி. குறித்துக்கொண்டோம். எங்கள் குழு இதைச் சரிபார்த்து உங்களைத் தொடர்புகொள்ளும்."),
    "ask_line1": (
        "Please send your house or flat number with the street or area.",
        "Please ghar ya flat number, gali ya area ke saath bhejiye.",
        "कृपया मकान या फ़्लैट नंबर, गली या इलाके के साथ भेजिए।",
        "உங்கள் வீடு அல்லது ஃபிளாட் எண், தெரு மற்றும் பகுதியின் பெயரை அனுப்புங்கள்."),
    "ask_landmark": (
        "What is a well-known place near you, such as a shop, school or temple?",
        "Aapke paas koi jaani-maani jagah batayein, jaise dukaan, school ya mandir.",
        "आपके पास की कोई जानी-मानी जगह बताइए, जैसे दुकान, स्कूल या मंदिर।",
        "உங்கள் வீட்டிற்கு அருகிலுள்ள கடை, பள்ளி அல்லது கோயில் போன்ற தெரிந்த இடத்தைச் சொல்லுங்கள்."),
    "ask_pincode": (
        "What is your 6-digit pincode?",
        "Aapka 6 digit ka pincode kya hai?",
        "आपका 6 अंकों का पिनकोड क्या है?",
        "உங்கள் 6 இலக்க பின்கோடு என்ன?"),
    "bad_pincode": (
        "The pincode {pincode} doesn't look right. Please send the 6-digit pincode.",
        "Pincode {pincode} sahi nahi lag raha. Please 6 digit ka pincode bhejiye.",
        "पिनकोड {pincode} सही नहीं लग रहा। कृपया 6 अंकों का पिनकोड भेजिए।",
        "பின்கோடு {pincode} தவறாக இருப்பது போல் தெரிகிறது. சரியான 6 இலக்க பின்கோடை அனுப்புங்கள்."),
    "not_serviceable": (
        "We can't deliver to pincode {pincode}. Please check it and send it again.",
        "Pincode {pincode} par delivery nahi ho sakti. Please check karke dobara bhejiye.",
        "पिनकोड {pincode} पर डिलीवरी नहीं हो सकती। कृपया जाँचकर दोबारा भेजिए।",
        "பின்கோடு {pincode}-க்கு டெலிவரி செய்ய முடியாது. சரிபார்த்து மீண்டும் அனுப்புங்கள்."),
    "confirm_address_update": (
        "Is this address correct? {line1}, near {landmark}, {pincode}. Reply YES to confirm.",
        "Kya yeh address sahi hai? {line1}, {landmark} ke paas, {pincode}. Confirm karne ke liye HAAN likhein.",
        "क्या यह पता सही है? {line1}, {landmark} के पास, {pincode}। पक्का करने के लिए हाँ लिखें।",
        "இந்த முகவரி சரியா? {line1}, {landmark} அருகில், {pincode}. உறுதிப்படுத்த ஆம் என அனுப்புங்கள்."),
    "done_address_update": (
        "Thank you, your address is updated.",
        "Shukriya, aapka address update ho gaya.",
        "धन्यवाद, आपका पता अपडेट हो गया।",
        "நன்றி, உங்கள் புதிய முகவரி பதிவு செய்யப்பட்டுவிட்டது."),
    "confirm_prepaid": (
        "Should we switch this order to online payment and send you a payment link? Reply YES to confirm.",
        "Kya is order ko online payment mein badal kar payment link bhejein? Confirm karne ke liye HAAN likhein.",
        "क्या इस ऑर्डर को ऑनलाइन पेमेंट में बदलकर पेमेंट लिंक भेजें? पक्का करने के लिए हाँ लिखें।",
        "இந்த ஆர்டரை ஆன்லைன் பேமெண்டிற்கு மாற்றி பேமெண்ட் லிங்க் அனுப்பலாமா? உறுதிப்படுத்த ஆம் என அனுப்புங்கள்."),
    "done_prepaid": (
        "Here is your payment link: {link}\nOur team will arrange the delivery after payment.",
        "Yeh raha aapka payment link: {link}\nPayment ke baad humari team delivery arrange karegi.",
        "यह रहा आपका पेमेंट लिंक: {link}\nपेमेंट होने के बाद हमारी टीम डिलीवरी करवा देगी।",
        "உங்கள் பேமெண்ட் லிங்க்: {link}\nபணம் செலுத்திய பிறகு எங்கள் குழு டெலிவரியை ஏற்பாடு செய்யும்."),
    "confirm_rto": (
        "Should we cancel the delivery and send this order back? Reply YES to confirm.",
        "Kya delivery cancel karke order wapas bhej dein? Confirm karne ke liye HAAN likhein.",
        "क्या डिलीवरी रद्द करके ऑर्डर वापस भेज दें? पक्का करने के लिए हाँ लिखें।",
        "டெலிவரியை ரத்து செய்து ஆர்டரைத் திருப்பி அனுப்பலாமா? உறுதிப்படுத்த ஆம் என அனுப்புங்கள்."),
    "done_rto": (
        "Done. The order will be sent back and we won't attempt delivery again.",
        "Ho gaya. Order wapas bhej diya jayega aur hum dobara delivery ke liye nahi aayenge.",
        "हो गया। ऑर्डर वापस भेज दिया जाएगा और हम दोबारा डिलीवरी के लिए नहीं आएँगे।",
        "உறுதி செய்யப்பட்டது. ஆர்டர் திருப்பி அனுப்பப்படும், மீண்டும் டெலிவரிக்கு வரமாட்டோம்."),
    "ask_change": (
        "No problem, nothing has been changed. What would you like instead: another day, a new address, online payment or a return?",
        "Koi baat nahi, kuch badla nahi gaya hai. Aap kya chahenge: doosra din, naya address, online payment ya return?",
        "कोई बात नहीं, कोई बदलाव नहीं किया गया है। आप क्या चाहेंगे: दूसरा दिन, नया पता, ऑनलाइन पेमेंट या ऑर्डर वापस भेजना?",
        "பரவாயில்லை, எதுவும் மாற்றப்படவில்லை. இப்போது என்ன செய்யலாம்: வேறு நாள் டெலிவரி, புதிய முகவரி, ஆன்லைன் பேமெண்ட் அல்லது ஆர்டரைத் திருப்பி அனுப்புவது?"),
    "redirect": (
        "Sorry, here I can only help with your {brand} delivery: another day, a new address, online payment or a return.",
        "Maaf kijiye, yahan hum sirf aapki {brand} delivery mein madad kar sakte hain: doosra din, naya address, online payment ya return.",
        "माफ़ कीजिए, यहाँ हम सिर्फ़ आपकी {brand} डिलीवरी में मदद कर सकते हैं: दिन बदलना, पता बदलना, ऑनलाइन पेमेंट या ऑर्डर वापस भेजना।",
        "மன்னிக்கவும், இங்கே உங்கள் {brand} டெலிவரி தொடர்பாக மட்டுமே உதவ முடியும்: வேறு நாள், புதிய முகவரி, ஆன்லைன் பேமெண்ட் அல்லது ஆர்டரைத் திருப்பி அனுப்புவது."),
    "no_promise": (
        "I'm not able to change the price of this order. I can book another delivery day or arrange a return. Which would you like?",
        "Hum is order ka price nahi badal sakte. Hum doosre din delivery kar sakte hain ya order wapas bhej sakte hain. Aap kya chahenge?",
        "हम इस ऑर्डर की कीमत नहीं बदल सकते। हम दूसरे दिन डिलीवरी कर सकते हैं या ऑर्डर वापस भेज सकते हैं। आप क्या चाहेंगे?",
        "இந்த ஆர்டரின் விலையை மாற்ற முடியாது. வேறு நாள் டெலிவரி செய்யலாம் அல்லது ஆர்டரைத் திருப்பி அனுப்பலாம். எது உங்களுக்குச் சரி?"),
    "close_politely": (
        "Sorry for the trouble. We'll leave it here. If you'd like to talk to our team, reply HELP.",
        "Pareshani ke liye maaf kijiye. Hum yahin rukte hain. Humari team se baat karni ho toh HELP likhein.",
        "परेशानी के लिए माफ़ कीजिए। हम यह चैट यहीं बंद करते हैं। हमारी टीम से बात करनी हो तो HELP लिखें।",
        "சிரமத்திற்கு மன்னிக்கவும். இத்துடன் நிறுத்துகிறோம். எங்கள் குழுவுடன் பேச HELP என அனுப்புங்கள்."),
    "opt_out": (
        "You won't receive any more messages from us about this.",
        "Ab aapko is baare mein humse koi message nahi aayega.",
        "अब आपको इस बारे में हमारी ओर से कोई मैसेज नहीं आएगा।",
        "இது குறித்து இனி எங்களிடமிருந்து எந்தச் செய்தியும் வராது."),
    "reminder": (
        "A quick reminder: we are waiting for your reply about your {brand} order.",
        "Ek reminder: aapke {brand} order ke baare mein aapke jawab ka intezaar hai.",
        "याद दिलाने के लिए: आपके {brand} ऑर्डर के बारे में आपके जवाब का इंतज़ार है।",
        "நினைவூட்டல்: உங்கள் {brand} ஆர்டர் பற்றி உங்கள் பதிலுக்காகக் காத்திருக்கிறோம்."),
    "handoff": (
        "I'm passing this to our team. A team member will get back to you, and the automatic replies stop here.",
        "Hum aapka message apni team ko bhej rahe hain. Team se koi aapse baat karega. Ab yahan automatic reply nahi aayenge.",
        "हम आपकी बात अपनी टीम तक पहुँचा रहे हैं। टीम से कोई आपसे बात करेगा। अब यहाँ ऑटोमैटिक जवाब नहीं आएँगे।",
        "இதை எங்கள் குழுவுக்கு அனுப்புகிறோம். அவர்களில் ஒருவர் உங்களைத் தொடர்புகொள்வார். இனி இங்கே ஆட்டோமேட்டிக் பதில்கள் வராது."),
    "outcome_unclear": (
        "We have your request, but it isn't confirmed yet. Our team will check and confirm it with you.",
        "Aapki request mil gayi hai, par abhi confirm nahi hui. Humari team check karke aapko confirm karegi.",
        "आपकी जानकारी मिल गई है, पर अभी पक्का नहीं हुआ है। हमारी टीम जाँचकर आपको बताएगी।",
        "உங்கள் தகவல் கிடைத்தது, ஆனால் இன்னும் உறுதியாகவில்லை. எங்கள் குழு சரிபார்த்து உங்களுக்கு உறுதிப்படுத்தும்."),
}

SLOT_NAMES = {
    "en": {"morning": "morning", "afternoon": "afternoon", "evening": "evening"},
    "hinglish": {"morning": "subah", "afternoon": "dopahar", "evening": "shaam"},
    "hi": {"morning": "सुबह", "afternoon": "दोपहर", "evening": "शाम"},
    "ta": {"morning": "காலை", "afternoon": "மதியம்", "evening": "மாலை"},
}
# What the customer wants the rider to know. The courier gets the English line, the customer their own language.
REQUEST_NAMES = {
    "en": {"call_first": "call before coming", "neighbour": "leave it with a neighbour", "guard": "give it to the security guard"},
    "hinglish": {"call_first": "aane se pehle call karein", "neighbour": "padosi ko de dein", "guard": "security guard ko de dein"},
    "hi": {"call_first": "आने से पहले कॉल करें", "neighbour": "पार्सल पड़ोसी को दे दें", "guard": "पार्सल सिक्योरिटी गार्ड को दे दें"},
    "ta": {"call_first": "வருவதற்கு முன் போன் செய்யவும்", "neighbour": "பக்கத்து வீட்டில் கொடுக்கவும்", "guard": "செக்யூரிட்டியிடம் கொடுக்கவும்"},
}


def courier_note(requests: list[str], nobody_came: bool) -> str:
    """The note on a booking. Our own words only: a customer's words could hold a name, a number or an address."""
    parts = ["customer says nobody came last time"] if nobody_came else []
    if requests:
        parts.append("Customer asks: " + ", ".join(REQUEST_NAMES["en"][code] for code in requests))
    return ". ".join(parts) or "customer chat"


_EN_MONTHS = "Jan Feb Mar Apr May Jun Jul Aug Sep Oct Nov Dec".split()
_DAY_NAMES = {
    "en": ("Monday Tuesday Wednesday Thursday Friday Saturday Sunday".split(), _EN_MONTHS),
    "hinglish": ("Somwar Mangalwar Budhwar Guruwar Shukrawar Shaniwar Raviwar".split(), _EN_MONTHS),
    "hi": ("सोमवार मंगलवार बुधवार गुरुवार शुक्रवार शनिवार रविवार".split(),
           "जनवरी फ़रवरी मार्च अप्रैल मई जून जुलाई अगस्त सितंबर अक्टूबर नवंबर दिसंबर".split()),
    "ta": ("திங்கள் செவ்வாய் புதன் வியாழன் வெள்ளி சனி ஞாயிறு".split(),
           "ஜனவரி பிப்ரவரி மார்ச் ஏப்ரல் மே ஜூன் ஜூலை ஆகஸ்ட் செப்டம்பர் அக்டோபர் நவம்பர் டிசம்பர்".split()),
}

# Ready answers, to tap in the chat or to press on the phone. They are read like any other message.
CHOICES = {
    "en": {"yes": ["Yes", "No"], "slot": ["Morning", "Afternoon", "Evening"], "pay": ["Pay online", "Another day"],
           "want": ["tomorrow morning", "tomorrow evening", "I don't want it, take it back"],
           "visit": ["I have it", "They came, but I did not get it", "Nobody came"]},
    "hinglish": {"yes": ["haan ji", "nahi"], "slot": ["Subah", "Dopahar", "Shaam"], "pay": ["Online pay karunga", "Doosre din aana"],
                 "want": ["kal subah bhej do", "kal shaam ko aana", "nahi chahiye, wapas le jao"],
                 "visit": ["Mil gaya", "Aaye the, par parcel nahi mila", "Koi nahi aaya"]},
    "hi": {"yes": ["हाँ", "नहीं"], "slot": ["सुबह", "दोपहर", "शाम"], "pay": ["ऑनलाइन पेमेंट", "किसी और दिन"],
           "want": ["कल सुबह भेज दीजिए", "कल शाम को भेज दीजिए", "नहीं चाहिए, वापस ले जाइए"],
           "visit": ["मिल गया", "आए थे, पर पार्सल नहीं मिला", "कोई नहीं आया"]},
    "ta": {"yes": ["ஆம்", "இல்லை"], "slot": ["காலை", "மதியம்", "மாலை"], "pay": ["ஆன்லைன் பேமெண்ட்", "வேறொரு நாள்"],
           "want": ["நாளை காலை வாருங்கள்", "நாளை மாலை வாருங்கள்", "வேண்டாம், திருப்பி அனுப்புங்கள்"],
           "visit": ["கிடைத்துவிட்டது", "வந்தார்கள், ஆனால் பார்சல் கிடைக்கவில்லை", "யாரும் வரவில்லை"]},
}
# Spoken on the phone after the message itself.
PRESS = {"en": "Press {key}: {choice}.", "hinglish": "{key} dabaiye: {choice}.", "hi": "{key} दबाइए: {choice}।", "ta": "{key} அழுத்தவும்: {choice}."}
A_PERSON = {"en": "talk to our team", "hinglish": "humari team se baat", "hi": "हमारी टीम से बात", "ta": "எங்கள் குழுவுடன் பேச"}


# Ready replies for the team, so that someone who does not read Tamil can still answer a Tamil customer.
# (what it says in plain English, then the text in: en, hinglish, hi, ta)
TEAM_REPLIES = [
    ("We read your messages and will call you", (
        "Hello, this is the Dellivery team. We have read your messages and will call you.",
        "Namaste, hum Dellivery team se hain. Humne aapke messages padh liye hain aur aapko call karenge.",
        "नमस्ते, हम Dellivery टीम से हैं। हमने आपके मैसेज पढ़ लिए हैं और आपको कॉल करेंगे।",
        "வணக்கம், நாங்கள் Dellivery குழுவினர். உங்கள் மெசேஜ்களைப் படித்தோம், உங்களுக்கு போன் செய்வோம்.")),
    ("Which day and time should we come?", (
        "Which day should we come, and at what time: morning, afternoon or evening?",
        "Hum kis din aayein, aur kis time: subah, dopahar ya shaam?",
        "हम किस दिन आएँ, और किस समय: सुबह, दोपहर या शाम?",
        "எந்த நாள் வரலாம், எந்த நேரம்: காலை, மதியம் அல்லது மாலை?")),
    ("Please send your address again", (
        "Please send your full address again, with a landmark and the 6-digit pincode.",
        "Please apna poora address dobara bhejiye, landmark aur 6 digit pincode ke saath.",
        "कृपया पास की जानी-मानी जगह (लैंडमार्क) और 6 अंकों के पिनकोड के साथ अपना पूरा पता दोबारा भेजिए।",
        "உங்கள் முழு முகவரியை, அருகிலுள்ள தெரிந்த இடம் மற்றும் 6 இலக்க பின்கோடுடன் மீண்டும் அனுப்புங்கள்.")),
    ("Sorry, we are checking with the courier", (
        "We are sorry for the trouble. We are checking this with the courier.",
        "Pareshani ke liye maaf kijiye. Hum courier se baat karke check kar rahe hain.",
        "परेशानी के लिए माफ़ कीजिए। हम कूरियर से बात करके इसकी जाँच कर रहे हैं।",
        "சிரமத்திற்கு மன்னிக்கவும். கூரியரிடம் இதைச் சரிபார்க்கிறோம்.")),
    ("This is done, thank you", (
        "This is done. Thank you for your patience.",
        "Yeh ho gaya hai. Intezaar karne ke liye dhanyavaad.",
        "आपका काम हो गया है। इंतज़ार करने के लिए धन्यवाद।",
        "இப்போது முடிந்துவிட்டது. காத்திருந்ததற்கு நன்றி.")),
]


def team_replies(language: str) -> list[dict]:
    return [{"means": means, "text": texts[LANGUAGES.index(language)]} for means, texts in TEAM_REPLIES]


def choices(language: str, pending: bool, expecting: str | None) -> list[str]:
    kind = "yes" if pending else {"slot": "slot", "day": "want", "want": "want", "change": "want", "pay": "pay", "visit": "visit"}.get(expecting or "want")
    return CHOICES[language][kind] if kind else []


def phone_keys(language: str, answers: list[str]) -> list[dict]:
    """The phone menu: what to press, what is said, and the message it sends."""
    keys = [(str(i), answer, answer) for i, answer in enumerate(answers, 1)] + [("0", A_PERSON[language], "HELP")]
    return [{"key": key, "say": PRESS[language].format(key=key, choice=choice), "sends": sends} for key, choice, sends in keys]


# No template may even mention these, which makes a promise impossible rather than unlikely.
PROMISE_WORDS = re.compile(
    r"refund|discount|cashback|coupon|\bfree\b|\boffer|\bmuft|रिफंड|छूट|डिस्काउंट|मुफ्त|தள்ளுபடி|ரீஃபண்ட்|இலவச", re.I)


# --- what our own team may not write ---
# Somebody on the client's desk once offered 10% off, and the brand sent them the bill. The agent has no such sentence;
# people type freely, so their words are checked. It stops the usual ways to say it, not every possible one.
# The strongest rule is simple: the only amount anybody may write is the amount of this order.
_SUM = r"(?:(?:₹|rs\.?|inr) ?\d+|\d+ ?(?:₹|rs|rupees?|rupa?ya|rupa?ye|रुपये|रुपए|ரூபாய்|%|percent|per cent|प्रतिशत))"
_AMOUNT = re.compile(r"(?:₹|\brs\.?|\binr) ?(\d[\d,]*)|(\d[\d,]*) ?(?:₹|rs\b|rupees?\b|rupa?ya\b|rupa?ye\b|रुपये|रुपए|ரூபாய்)", re.I)
_LESS = r"(?:off|less|back|kam|wapas|vapas|कम|वापस|குறை\w*|திரும்ப|தள்ளுபடி)"
MONEY_PROMISE = re.compile(
    rf"refund|discount|cash ?back|coupon|voucher|money back|\bmuft\b|special (?:offer|price)|{_SUM}(?: ka| tak)? {_LESS}|{_LESS} (?:by )?{_SUM}"
    r"|(?:reduce|lower|adjust|cut) (?:the |your )?(?:amount|price|bill|cost)|compensation|half (?:the )?price|1/2 price|wallet|cheaper|\bsast[aie]\b|सस्त[ाेी]|மலிவ|(?:give|send|get|free|small|surprise|add)\w*(?: \w+){0,3} gift|\bgift (?:card|voucher|for you|from us)|\bon us\b"
    r"|\b(?:return|credit|give back|send back) (?:you )?(?:your |the )?(?:money|amount)|\bwaiv|reimburs|(?:paisa|paise|amount) (?:lauta|laut)\w*|(?:पैसे|पैसा) लौटा"
    r"|instead of (?:₹|rs\.? ?)?\d|\d ki jagah|\d (?:के बजाय|की जगह)"
    r"|\bfree (?:delivery|shipping|of|gift|home)|for free|delivery (?:is |will be )?free|paise wapas|paisa wapas|(?:price|daam|rate) (?:thoda |kuch )?kam"
    r"|रिफंड|छूट|डिस्काउंट|मुफ्त|मुफ़्त|फ्री|(?:पैसे|पैसा) वापस|(?:दाम|कीमत) (?:थोड़ा |कुछ )?कम|தள்ளுபடி|ரீஃபண்ட்|இலவச|பணம் திரும்ப", re.I)
NOTHING_TO_PAY = re.compile(  # here the "not" is the promise
    r"(?:don't|dont|do not|won't|need not|no need to) (?:have to |need to )?pay(?! (?:online|now|in advance|by|before|again|twice|extra|more|any|anyone|anybody|on (?:the )?phone|through))|(?<!no )no (?:delivery )?(?:charge|cost|fee)s?\b|without paying"
    r"|(?<!extra )(?<!additional )(?<!hidden )charges? (?:nahi|nahin|nhi)|(?:चार्ज|शुल्क) नहीं|கட்டணம் (?:இல்லை|கிடையாது)", re.I)
_REFUSES = re.compile(r"\b(?:no|not|never|cannot|can't|cant|won't|don't|unable|nahi|nahin|nhi)\b|नहीं|मत|முடியாது|இல்லை|கிடையாது|மாட்டோம்", re.I)
_POLITE = re.compile(r"no (?:worries|worry|problem|issues?)|don'?t worry|koi baat (?:nahi|nahin|nhi)|(?:chinta|tension) (?:mat|na)|कोई बात नहीं|चिंता मत|கவலை வேண்டாம்", re.I)  # a "no" that refuses nothing
_SENDS_THEM_ON = re.compile(r"\b(?:contact|ask|talk to|speak to|reach|check with|se baat)\b|से बात|தொடர்பு", re.I)  # "for a refund please ask the shop"
_WE_WILL = re.compile(r"\b(?:will|we'll|i'll|you'll|get|denge|dunga|milega|milenge|mil jay\w*)\b|देंगे|दूंगा|मिलेगा|தருவோம்", re.I)
_BARE_AMOUNT = re.compile(r"\bpay (?:only |just )?(\d{2,})(?![\d:]| ?(?:min|hour|day|am\b|pm\b|%))|(?<!\d)(\d{2,}) (?:de do|de dena|dena|dijiye|दे दो|दीजिए)", re.I)  # "just pay 300"


def promises_money(text: str, amount: float | None = None) -> bool:
    """`amount` is what this order costs. "I give you 10% off" does. "Sorry, no discount" does not. Each part counts alone: "not 10%, but 5% off" does."""
    text = _POLITE.sub(" ", text)
    parts = re.split(r",(?!\d)|[;!?\n।]|\.(?!\d| ?\d)|\bbut\b|\blekin\b|\bpar\b|लेकिन|ஆனால்", text)
    def another_amount(part: str) -> bool:
        return amount is not None and any(int((a or b).replace(",", "")) != int(amount) for a, b in _AMOUNT.findall(part) + _BARE_AMOUNT.findall(part))
    def only_sends_them_on(part: str) -> bool:
        return bool(_SENDS_THEM_ON.search(part)) and not _WE_WILL.search(part)
    return any(NOTHING_TO_PAY.search(part) or not _REFUSES.search(part) and not only_sends_them_on(part) and (MONEY_PROMISE.search(part) or another_amount(part)) for part in parts)


# Next to the date in a question: people notice a wrong "tomorrow" sooner than a wrong date.
_NEAR_DAYS = {"en": ("today", "tomorrow"), "hinglish": ("aaj", "kal", "parso"), "hi": ("आज", "कल", "परसों"), "ta": ("இன்று", "நாளை", "நாளை மறுநாள்")}

_NEAR_NOTE = re.compile(rf" \((?:{'|'.join(word for words in _NEAR_DAYS.values() for word in words)})\)")


def only_dates(text: str) -> str:
    """The same sentence without "(tomorrow)", to compare it with one from another day."""
    return _NEAR_NOTE.sub("", text)


def format_day(day: dt.date, language: str, today: dt.date | None = None) -> str:
    weekdays, months = _DAY_NAMES[language]
    ahead = (day - today).days if today else -1
    near = f" ({_NEAR_DAYS[language][ahead]})" if 0 <= ahead < len(_NEAR_DAYS[language]) else ""
    return f"{weekdays[day.weekday()]}, {day.day} {months[day.month - 1]}{near}"


# A brand can ask for a formal first message. Hindi and Tamil openings are already formal.
FORMAL_GREETING = {"en": "Dear customer, ", "hinglish": "Namaste, "}


KEPT = {"en": "House and street as on your order", "hinglish": "Ghar aur gali order wali hi", "hi": "घर और गली ऑर्डर वाली ही", "ta": "வீடு, தெரு ஆர்டரில் உள்ளபடி"}


def house_line(line1: str | None, kept: str | None, language: str) -> str | None:
    """The line from the order is named and not read out. Whatever they added or changed is always read out."""
    return line1.replace(kept, KEPT[language], 1) if line1 and kept else line1


def has_template(name: str) -> bool:
    return name in _T


def render(name: str, language: str, tone: str = "warm", today: dt.date | None = None, **values) -> str:
    """`today` adds "(tomorrow)" to a date. Only for questions that are answered now, not for what is read again later."""
    for key, value in values.items():
        if isinstance(value, dt.date):
            values[key] = format_day(value, language, today)
    if values.get("slot"):
        values["slot"] = SLOT_NAMES[language][values["slot"]]
    if "requests" in values:
        values["requests"] = ", ".join(REQUEST_NAMES[language][code] for code in values["requests"])
    if "amount" in values:
        values["amount"] = f"{values['amount']:,.0f}"
    text = _T[name][LANGUAGES.index(language)]
    if tone == "formal" and name.startswith("open_") and language in FORMAL_GREETING:
        text = FORMAL_GREETING[language] + text.removeprefix("Hi, ")
    return text.format(**values)


def all_templates():
    for name, texts in _T.items():
        yield from ((name, language, text) for language, text in zip(LANGUAGES, texts, strict=True))
    for means, texts in TEAM_REPLIES:
        yield from ((means, language, text) for language, text in zip(LANGUAGES, texts, strict=True))
