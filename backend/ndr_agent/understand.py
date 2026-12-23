"""Rules that turn one customer message into structured meaning, in English, Hinglish, Hindi and Tamil.

This only reads the message; engine.py decides what to do. Conflicting meanings return no intent,
so the customer is asked instead of guessed at. `Understanding` is also the contract for the LLM
that will handle messages these rules do not understand.
"""

import datetime as dt
import re
import unicodedata
from dataclasses import dataclass, field

from .digipin import WRITTEN as DIGIPIN

REATTEMPT, ADDRESS, PREPAID, RTO = "reattempt", "address_update", "prepaid", "rto"
OPT_OUT, ABUSE, PRICE, HUMAN, WHO = "opt_out", "abuse", "price", "human", "who"
CALL_FIRST, NEIGHBOUR, GUARD = "call_first", "neighbour", "guard"  # what the rider should know

# \b is unreliable here: Hindi and Tamil vowel signs do not count as word characters.
_L = r"[\w\u0900-\u0963\u0966-\u097f\u0b80-\u0bff]"  # without the Hindi full stop: "सुबह।" ends in सुबह


def clean(text: str) -> str:
    """Normalise look-alike spellings but keep the case, since addresses are sent on as typed."""
    text = unicodedata.normalize("NFC", text).replace("\u093c", "")  # nukta: फ़ोन = फोन
    text = re.sub(r"[\u200b-\u200d\ufeff]", "", text).replace("’", "'")
    text = "".join(str(unicodedata.digit(c)) if c.isdigit() and not c.isascii() else c for c in text)
    return re.sub(r"\s+", " ", text).strip()


# People type fast: "kl ghr pe nhi hu". One table turns such spellings into the usual ones, for reading only; addresses stay as typed.
_SHORT = {
    "to morrow": "tomorrow", "fried day": "friday", "mourning": "morning", "thu": "thursday", "fri": "friday", "bee four": "before", "jarur": "zaroor", "jaroor": "zaroor",
    "kare": "kiye", "kita": "kitta", "cal": "call",
    "nhi": "nahi", "nai": "nahi", "nt": "not", "mt": "mat", "bnd": "band", "kl": "kal", "prso": "parso", "kr": "kar", "kro": "karo", "krdo": "kar do", "krna": "karna",
    "krke": "karke", "kru": "karu", "krwao": "karwao", "ghr": "ghar", "phle": "pehle", "bfr": "before", "aftr": "after", "phn": "phone", "bt": "but", "glt": "galat",
    "galt": "galat", "pta": "pata", "adress": "address", "adres": "address", "addrs": "address", "aya": "aaya", "ordr": "order", "mgwaya": "mangwaya", "chaiye": "chahiye",
    "shyd": "shayad", "msgs": "msg", "h": "hai", "hu": "hoon", "hun": "hoon", "no1": "nobody", "ila": "illa", "ilaa": "illa", "yarume": "yaarume", "yaru": "yaaru", "orutharum": "yaarum",
    "naliku": "nalaiku", "nalaki": "nalaiku", "inaiku": "innaiku", "ईवनिंग": "शाम", "मॉर्निंग": "सुबह", "आफ्टरनून": "दोपहर", "नही": "नहीं", "केंसेल": "कैंसल", "केंसल": "कैंसल",
    "कैंसेल": "कैंसल", "ऑडर": "ऑर्डर", "हु": "हूँ", "हूं": "हूँ", "நாலக்கி": "நாளை", "நாளக்கி": "நாளை", "ஈவினிங்": "மாலை", "மார்னிங்": "காலை", "இல்ல": "இல்லை", "யாருமே": "யாரும்",
    "ஒருத்தரும்": "யாரும்"}
_SHORT_RX = re.compile(rf"(?<!{_L})(?:{'|'.join(sorted(_SHORT, key=len, reverse=True))})(?!{_L})", re.I)


def usual(text: str) -> str:
    return _SHORT_RX.sub(lambda m: _SHORT[m.group().lower()], text)


def _rx(words: str = "", stems: str = ""):
    """`words` match whole; `stems` match a word's beginning (Tamil adds suffixes)."""
    options = [rf"(?:{words})(?!{_L})"] if words else []
    options += [f"(?:{stems})"] if stems else []
    return re.compile(rf"(?<!{_L})(?:{'|'.join(options)})", re.I)


SLOTS = {
    "morning": _rx("(?:before|b4|by) (?:noon|12)|12 (?:baje )?se pehle|mornings?|mornin|morn|mrng|mrning|subah|subha|subh|sbh|savere|sawere|सुबह|सवेरे", "காலை|kaalai|kalaila"),
    "afternoon": _rx("afternoons?|aftrnoon|aftr noon|afternun|(?<!before )(?<!b4 )(?<!by )noon|after lunch|dopahar|dopeher|दोपहर", "மதிய|madhiyam|mathiyam"),
    "evening": _rx("evenings?|evenin|evng|eve|tonight|2nite|night|shaam|sham|shyam|raat|शाम|रात", "மாலை|இரவு|சாயங்கால|maalai|saa?y[ao]?n?gal"),
}
RELATIVE_DAYS = [  # longest first: "day after tomorrow" contains "tomorrow"
    (2, _rx("day after (?:tomorrow|tommorow|tomorow|tmrw|tmr|tom)|day after|parso|parson|parsoo|परसों|परसो", r"நாளை ?மறுநாள்|நாளன்னைக்கு|நாளை மறு|naalai marunaal|naalann?a?ik+u|nalann?a?ik+u")),
    (1, _rx("tomorrow|tommorow|tomorow|tommorrow|tomarrow|tmrow|tmrw|tmr|tom|2moro|2morrow|tomo|kal|kl|कल", "நாளை|naalai|nalaiku")),
    (0, _rx("today|2day|tonight|2nite|aaj|aj|आज", "இன்று|இன்னைக்|innaik|indhaikku")),
]
WEEKDAYS = [
    _rx("monday|som(?= ko)|somwar|somvar|सोमवार", "திங்கள்|thingal"),
    _rx("tuesday|mangal(?= ko)|mangalwar|mangalvar|मंगलवार", "செவ்வாய்|sevvai|chevvai"),
    _rx("wednesday|wed|budh|budhwar|budhvar|बुधवार", "புதன்|budhan|pudhan"),
    _rx("thursday|thurs|guru(?= ko)|guruwar|guruvar|veervar|गुरुवार", "வியாழ|viyazh|viyaal"),
    _rx("friday|shukra(?= ko)|shukrawar|shukravar|शुक्रवार", "வெள்ளிக்கிழமை|வெள்ளி|velli"),
    _rx("saturday|shani(?= ko)|shaniwar|shanivar|शनिवार", "சனிக்கிழமை|சனி|sani ?kizh"),
    _rx("sunday|raviwar|ravivar|itwar|रविवार|इतवार", "ஞாயிறு|ஞாயிற்று|nyayir|nyaayir"),
]
MONTHS = ["jan", "feb", "mar", "apr", "may", "jun", "jul", "aug", "sep", "oct", "nov", "dec"]
CALENDAR = re.compile(rf"(?<!\d)(\d{{1,2}})(?:st|nd|rd|th)? ?(?:(jan|feb|mar|apr|may|jun|jul|aug|sep|oct|nov|dec)(?:uary|ruary|ch|il|e|y|ust|t|tember|ober|ember)?|tarikh|तारीख|தேதி)(?!{_L})", re.I)
SLASHED = re.compile(r"(?<![\d/-])(\d{1,2})[/-](\d{1,2})(?![\d/-])")  # "23/12"; also a house number, so only a near date counts
ORDINAL = re.compile(  # "on 24th", "24th afternoon", but not "4th floor"
    rf"(?<!{_L})(?:on (?:the )?)?(\d{{1,2}})(?:st|nd|rd|th)(?!{_L})(?! ?(?:floor|cross|main|street|road|block|phase|stage|lane|sector|avenue))", re.I)
CLOCK = re.compile(rf"(?<!\d)(\d{{1,2}})(?::\d\d)? ?(?:(am|pm|baje|bje|बजे)(?!{_L})|(மணி|mani(?:kku)?))", re.I)
# "office in the morning" rules the morning out; "office me hu, shaam ko aana" does not rule the evening out.
AFTER_HOUR = re.compile(r"\b(?:after|around|post) (\d{1,2})(?!\d| ?(?:st|nd|rd|th|days?|hours?|hrs?|min|rupees|rs|jan|feb|mar|apr|may|jun|jul|aug|sep|oct|nov|dec|am|pm|%))|\b(?:at (\d{1,2})(?= ?(?:$|[,.]|tomorrow|today|sharp|o.clock))|between (\d{1,2})(?!\d))|(?<!\d)(\d{1,2}) (?:ke baad|के बाद|மணிக்கு மேல|(?:se|से) \d{1,2}(?!\d))", re.I)
THAN = _rx(r"than (?:the )?\w+")  # "evening is better than morning"
TIME_AFTER = re.compile(r"\b(?:after|between|around) \d|\d ke baad", re.I)
TILL_HOUR = re.compile(r"\b(?:till|until|upto|up to) \d{1,2}(?!\d)|\d ?(?:baje )?tak\b", re.I)
BUSY_BEFORE = re.compile(r"\b(?:at work|busy|away|out|not free|office)\b(?:(?!\b(?:hu|hun|hoon|hai|rahunga|rahungi|come|send|deliver)\b)[^,.])*$", re.I)
# "kal" is also yesterday: "kal koi nahi aaya", "कल मिल गया था".
YESTERDAY = re.compile(r"(?<!\w)(?:kal|kl|कल)(?!\w)(?:(?!bhej|aana|aao|aa ja|deliver|de do|भेज|आना|आओ)[^,.।])*?(?:aaya|aya|aaye|gaya|gya|tha|thi|mila|kiya|आया|आए|गया|था|थी|मिला|किया)(?!\w)", re.I)
NOT_BEFORE = re.compile(r"(?:\bnot|\btill|\buntil|\bdon't come|\bexcept) (?:on )?$", re.I)
NOT_AFTER = re.compile(r"^(?:[\u0b80-\u0bff]*|k+u) ?(?:ko |me |mein |को |में |vara |வர )?(?:sota|soti|sone|busy|kaam|office|nahi|nahin|nhi|mat|नहीं|मत|வேண்டாம்|முடியாது|vendaa?m|mudiya\w+|(?:illa|இல்லை)(?= ?(?:[,.]|$)))", re.I)
# "Not tomorrow, the next day": counts from the day named before it, and only if that day was turned down.
NEXT_DAY = _rx(r"(?:the )?next day|(?:the )?day after(?: that)?(?! (?:tom|tmr|tmw|2m))|agle din|uske (?:agle din|baad (?:wale|vale) din)|(?:उसके )?अगले दिन|उसके बाद (?:वाले )?दिन",
               "adutha na+l|(?<!naalai )marunaal|அடுத்த நாள்|(?<!நாளை)(?<!நாளை )மறுநாள்")
AFTER_THAT = re.compile(r"(?:day after that|uske (?:agle|baad (?:wale|vale)) din|उसके (?:अगले|बाद(?: वाले)?) दिन|(?:அதுக்கு|அதற்கு|adhuku|athuku) (?:அடுத்த நாள்|adutha na+l))$", re.I)
TURNED_DOWN = _rx("not|no|can't|cant|cannot|won't|wont|busy|away|out|office|travelling|traveling|bahar|nahi|nahin|nhi|mat|नहीं|मत|बाहर|व्यस्त|ऑफिस", "mudiya|vendaa?m|illa(?!na)|முடியாது|வேண்டாம்|இல்லை|மாட்டே")
OR_ELSE = re.compile(r"(?:\bor|\bya|\billana|\bif not|\botherwise|\bwarna|या|அல்லது|இல்லனா)[ ,]*(?:on )?$|\billa ?$", re.I)

DELIVERY_CUE = _rx(
    "deliver|delivery|redeliver|come|send|bring|want|home|available|works|fine|ok|okay|please|pls|free"
    "|bhej|bhejo|bhejna|bhej dena|bhijwa|bhijwana|aana|aao|aa jao|aa jana|aa sakte|chahiye|theek|thik|ghar|le aao|kar do|de do|de dena|dedo|le lunga|le loonga|chalega|better|again|back on|any ?time|any ?day|kabhi bhi|koi bhi din|cash|paise|paisa|dunga|dungi|doonga|doongi"
    "|भेज|भेजो|भेजना|भिजवा|आना|आओ|आइए|आ जाइए|चाहिए|ठीक|घर|ले आओ|दे दो|ले लूंगा|ले लूँगा|कभी भी|किसी भी दिन|पैसे|नकद|कैश|दूंगा|दूँगा|दूंगी|दूँगी",
    "வேண்டும்|வாருங்கள்|வாங்க|அனுப்பு|கொண்டு|வரலாம்|சரி|பணம்|எப்போ வேணா|vaanga|venum|anuppu")

OPT_OUT_RX = _rx(
    r"never (?:message|text|contact|call) me|(?:don't|dont|do not) want (?:to (?:receive|get) )?(?:any |these |your |more |such )*(?:messages?|msgs?|texts?|sms)|no more (?:messages?|msgs?|texts?|sms)|(?:do ?n[o']?t|stop) send(?:ing)? (?:me )?(?:these |any |more |such )*(?:messages?|msgs?|texts?|sms)|(?:remove|delete) my (?:number|contact)|leave me alone|unsubscribe|opt ?out|(?<!non[ -])stop (?:messag|text|send|contact|call|whatsapp)\w*|do ?n[o']?t (?:message|text|contact|call) me"
    r"|band (?:karo|kar do|kro) (?:ye |yeh |sab |saare )*(?:message|messages|msg|sms)|(?:bhejna|message|messages|msg|sms) (?:karna |bhejna )?band (?:karo|kar do|kro|kijiye)"
    r"|(?:message|messages|msg|sms) (?:nahi|nahin|nhi) chahiye|(?:message|messages|msg|sms) (?:mat|nahi|na) (?:kijiye|kijiyega|bhejiye|karo|kro|bhejo|bhejna|karna|kijiye)"
    r"|(?:मैसेज|मेसेज|संदेश) (?:भेजना |करना )?(?:बंद|मत|नहीं चाहिए)|भेजना बंद",
    "ஸ்டாப்|நிறுத்து|(?:மெசேஜ்|செய்தி|குறுஞ்செய்தி)[^ ]* (?:அனுப்பாதீ|அனுப்ப வேண்டாம்|பண்ணாதீ|பண்ண வேண்டாம்)|(?:message|msg) (?:kooda |kuda |ethuvum )?(?:(?:anuppa|anupa|panna|pana)(?:dh|th|d)|(?:anuppa|panna) (?:vendam|vendaam|venam|venaam))")
AUTO_REPLIES = _rx(r"stop (?:sending |with )?(?:me )?(?:these |this |your |the )?(?:auto\w*|otto|bot|robot|machine)(?: \w+)?")  # wants a person, not silence
STOP_WORD = _rx("stop|स्टॉप")
ONLY_STOP = re.compile(r"(?:roko|band karo|niruthu\w*|रोको|बंद करो|நிறுத்து[^ ]*)", re.I)  # alone it means us; "bakwas band karo" does not
NOT_A_STOP = _rx("(?:bus|metro|auto|tram|petrol|non|one) ?-?stop|stop by|stop (?:ke|k) (?:paas|pass)|near \\w* ?stop|stop delivery|stop the delivery|don't stop|dont stop|do not stop")

ABUSE_RX = _rx(
    "idiot|idiots|useless|stupid|fool|fools|go to hell|worst|shut up|bastard|bastards|fuck|fucking|bullshit"
    "|bekaar|bekar|pagal|bewakoof|bewkoof|dimaag mat khao|dimag mat|chutiya|kamine|saale"
    "|बेकार|पागल|बेवकूफ|परेशान मत|दिमाग मत",
    "பயனற்ற|தொல்லை|முட்டாள்|வேஸ்ட்")
NO_PRICE = _rx("no (?:refund|discount|offer)|(?:refund|discount) (?:nahi|nahin|nhi)|(?:without|bina|forget)(?: the| about the)? (?:refund|discount)|(?:रिफंड|डिस्काउंट|छूट) नहीं")
PRICE_RX = _rx(
    r"(?:return|give back|give) my money|money back|(?:rupees|rs\.?|₹ ?\d+) (?:off|less|kam)|(?:paise|paisa) (?:wapas|vapas)|discount|refund|cashback|coupon|offer|less price|reduce the price|(?:price|daam|rate) (?:thoda |kuch )?kam|(?:thoda|kuch) kam|kam (?:ho|hoga|kijiye)|kam karo|kam kar do|free delivery|\d+ ?% off"
    "|पैसे (?:वापस|वापिस)|छूट|डिस्काउंट|रिफंड|(?:दाम|कीमत) (?:थोड़ा |थोड़े |कुछ )?कम|कम (?:करो|कर दो|कीजिए|करिए|हो सकता|होगा)", "தள்ளுபடி|டிஸ்கவுண்ட்|ரீஃபண்ட்|விலை.? ?(?:[^ ]+ )?குறை|பணம் திரும்ப")
HUMAN_RX = _rx("help|human|agent|representative|customer care|(?:talk|speak) (?:to|with) (?:someone|a person|your|the|a)|manager|senior|supervisor|complaint|complain|shikayat"
               r"|(?:someone |please |pls |can you )?call me|(?:call|phone|fon) (?:karo|kro|karna|kijiye|karein|kariye|pannunga)|kisi se baat|insaan se baat|baat (?:karwao|karni|karao|karwa)"
               "|wrong (?:number|person)|(?:galat|rong|wrong) (?:number|no|nmbr)|गलत (?:नंबर|नम्बर)"
               "|मदद|किसी से बात|से बात कर|हेल्प|मैनेजर|सीनियर|शिकायत|(?:फोन|कॉल) (?:करो|करें|कीजिए|करिए|कर दो)",
               "உதவி|ஹெல்ப்|மேனேஜர்|(?:பேச|pesa) ?(?:வேண்டும்|ணும்|num)|(?:கால்|போன்) பண்ணு|அழையுங்க|(?:தவறான|தப்பான|ராங்) (?:எண்|நம்பர்)")
RECEIVED_RX = _rx(  # only when nothing in the message is negative or a question
    r"(?:got|received) (?:it (?:yesterday|today|already)|(?:the|my) (?:parcel|order|package|delivery))|already (?:got|received|delivered)|mil (?:gaya|gya|chuka)"
    "|मिल (?:गया|चुका)", "கிடைத்து|கிடைச்ச|வந்துடுச்சு|வந்துவிட்டது|kedachi|kidaichi|vandhuduchu")
NOT_YET = _rx("not|never|haven't|havent|yet|when|kab|nahi|nahin|nhi|abhi tak|नहीं|कब", "இல்லை|எப்போ|illa|varala|eppo")

# Is this message real? Fake "failed delivery" messages are a common fraud, so this deserves a straight answer.
NO_MACHINE = _rx(  # "bot venam" turns down the bot, not the parcel
    r"(?:bot|machine|computer|robot|मशीन|कंप्यूटर|रोबोट) (?:se |से )?(?:nahi|nahin|नहीं|venaa?m|vendaa?m)|(?:no|not) (?:a |the )?(?:bot|machine|computer|robot)"
    r"|(?:insaan|insan|इंसान|human|agent|person) (?:se|से|kitta|kooda|kuda|oda)|(?:manushan\w*|aal|aalu) (?:kooda|kuda|kitta|kita)",
    "(?:கம்ப்யூட்டர்|மெஷின்|ரோபோ|பாட்) வேண்டாம்|மனுஷங்க|ஆளோட|ஆளிடம்|ஆளுங்க கிட்ட")
WHO_RX = _rx(
    r"how (?:do|can|will|would|should) i (?:know|trust|believe|be sure)|(?:why|can|should) (?:should )?i trust|(?:real|genuine|true|legit) (?:message|msg|sms)|otp|one time password"
    r"|(?:asli|sach|genuine|real) (?:hai|message|msg|sms)|(?:kaise|kese|kyu|kyun) (?:maanu|manu|maan lu|bharosa|vishwas|yakeen|pata)|(?:असली|सच्चा) (?:है|मैसेज)|ओटीपी"
    r"|who (?:is this|are you|r u|r you)|scam|fraud|farzi|farji|फर्जी|doubt|डाउट|फेक|fake (?:delivery )?(?:message|msg|sms|link)|(?:is this|is it|are you)(?: message| msg)? (?:real|genuine|legit|really|actually|true|safe)"
    r"|(?:how|where) (?:did you|did u|do you|you) (?:get|got|have) my (?:number|no|contact)|(?:aap|tum|ye|yeh) kaun|kaun (?:hai|ho|hain|bol)|dhokha|number (?:kahan|kaha|kidhar|kaise)"
    "|(?:आप|तुम|ये|यह) कौन|कौन (?:हो|हैं|है|बोल)|धोखा|फ्रॉड|स्कैम|ठगी|नंबर (?:कहाँ|कहां|कैसे)", "உண்மையான|உண்மையா|உண்மையிலேயே|நிஜமா|நம்புற|nambur|nijama|real ah|ஓடிபி|நம்புவது|யாரு(?!ம)|யார் நீ|மோசடி|ஏமாற்று|நம்பர் எப்படி|yaaru(?!m)")
# The courier wrote "customer not available", and the customer says nobody came.
NOBODY_CAME = _rx(
    r"(?:no ?one|nobody) (?:has |ever |even )?(?:came|come|rang|called|visited|knocked|showed)|(?:never|didn't|did not|didnt) (?:even )?(?:came|come|called me|call me|ring|rang|visit|show up|showed up|knock)"
    r"|without (?:coming|calling|ringing|visiting)|i was (?:at )?home (?:all|the whole|whole|only|waiting)|fake (?:attempt|delivery(?! (?:msg|message))|remark|update)|(?:a|is|are) (?:lie|lying)"
    r"|koi (?!nahi)(?:\w+ ){1,2}(?:nahi|nahin) aaya|koi (?:bhi )?(?:nahi|nahin|nhi) (?:aaya|aya|aaye)|koi (?:bhi )?(?:aaya|aya) (?:hi |bhi )?(?:nahi|nahin|nhi)|(?:call|phone|fon) (?:bhi |tak |hi )*(?:nahi|nahin|nhi) (?:kiya|aaya|aya|ki)"
    r"|(?:bell|ghanti) (?:bhi |tak )?(?:nahi|nahin|nhi)|bina (?:aaye|aye|aae|call|phone|bataye)|jhooth|jhoot|jhuth|jhut"
    "|कोई (?!नहीं)(?:[^ ,.]+ ){1,2}नहीं (?:आया|आए)|कोई (?:भी )?नहीं (?:आया|आए)|कोई (?:भी )?आया (?:ही |भी )?नहीं|(?:फोन|कॉल) (?:भी |तक |ही )*नहीं (?:किया|आया)|घंटी (?:भी |तक )?नहीं|बिना (?:आए|आये|फोन|कॉल|बताए)|झूठ",
    "யாரும் (?:வரவே|வரல|வரவில்லை)|(?:போன்|கால்) (?:பண்ணவே|பண்ணல|பண்ணவில்லை|வரவே|வரல)|பொய்(?! மெசேஜ்)|yaarum(?:e)? (?:varala|varave|varale)|(?:call|phone) (?:pannala|pannave|varala)")
ASKS_WHEN = _rx(
    r"when (?:will|is|can|would)|where(?: is|'s| s)? (?:my|the)|(?:try|come|send|deliver)(?: it)? again|redeliver"
    r"|kab (?:tak )?(?:aayega|ayega|aaega|aega|milega|aaoge|aayenge|deliver|aa raha)|(?:order|parcel|saman|samaan) (?:kahan?|kidhar)|(?:phir|fir) ?se|dobara"
    "|कब (?:तक )?(?:आएगा|आयेगा|मिलेगा|आओगे|आएंगे)|(?:ऑर्डर|पार्सल|सामान) (?:कहाँ|कहां)|फिर से|दोबारा", "எப்போ|எப்ப |எங்கே|எங்க |மறுபடி|மீண்டும்|திரும்ப அனுப்பு|eppo|enga irukk|marubadi|thirumba anuppu")
NOT_ONLINE = _rx(
    r"(?:don't|dont|do not|not|won't|will not|can't|cannot|no) (?:want to |want )?(?:pay |do |make )?online(?: payment)?|online (?:payment |pay )?(?:is )?(?:nahi|nahin|nhi|mat|na|not)(?: \w+)?"
    "|ऑनलाइन (?:पेमेंट |भुगतान )?नहीं", "ஆன்லைன்[^ ]* வேண்டாம்|online vendam")
ALREADY_PAID = _rx("already paid|paid already|have paid|pay kar diya|payment kar diya|payment ho gaya|पेमेंट कर दिया|भुगतान कर दिया")
PREPAID_RX = _rx(
    r"pay online|online pay|online (?:is|works|theek|thik|sahi|chalega|hi)|(?:ok|okay|then|yes|haan|via|through|toh|to) online|online payment|online (?:kar|de|dun|du|transfer|bhej|ho)\w*|pay now|upi|gpay|g pay|google pay|phonepe|phone pe|paytm|payment link|card payment|pay (?:by|with|using) (?:card|upi)|debit card|credit card|(?:send|share)(?: me)?(?: the| a)? link|link (?:bhej|do|de|send|share)\w*"
    "|prepaid|ऑनलाइन|यूपीआई|पेटीएम|फोन ?पे|गूगल पे|जीपे|कार्ड से|लिंक (?:भेज|भेजो|दो)", "ஆன்லை|யுபிஐ|லிங்க்|ஜிபே|கூகுள் பே|போன்பே")
NOT_ORDERED = _rx(
    r"(?:never|not|didn't|didnt|did not) (?:order|ordered|place|placed)|wasn't me|not my (?:order|parcel)|(?:isn't|is not|not) mine|fake order"
    r"|mera (?:order |parcel |saman |samaan )?(?:nahi|nahin|nhi) (?:hai|h)|mera (?:order|parcel) (?:hi )?(?:nahi|nahin) (?:hai|ye)|(?:order|parcel|saman|samaan) mera (?:nahi|nahin|nhi)|(?:सामान|ऑर्डर|पार्सल) मेरा नहीं|मेरा (?:ऑर्डर |पार्सल |सामान )?नहीं|(?:किसने|कौन) [^,.]*मैंने नहीं किया"
    r"|order (?:hi )?(?:nahi|nahin|nhi) (?:kiya|diya)|(?:nahi|nahin|nhi) (?:mangaya|mangwaya|mangayi)|(?:mangaya|mangwaya) (?:hi )?(?:nahi|nahin|nhi)"
    "|(?:ऑर्डर|आर्डर) (?:ही )?नहीं (?:किया|दिया)|नहीं (?:मंगाया|मँगाया|मंगवाया|मँगवाया)|(?:मंगाया|मँगाया|मंगवाया) (?:ही )?नहीं",
    "என் (?:பார்சல்|ஆர்டர்) இல்லை|என்னுடையது இல்லை|ஆர்டர் (?:செய்யவில்லை|செய்யல|செய்யவே|பண்ணல|பண்ணவே|பண்ணவில்லை|போடல|போடவே|போடவில்லை)|order (?:eh |ae |e )?(?:pannala|panala|pannave|podala|podave|seiyala)|(?:naan|nan) (?:order )?(?:podala|pannala|panala|vaangala)|நான் (?:வாங்கல|போடல|பண்ணல)")
NOT_WANTED = _rx(
    r"cancel|return|(?:take|send) (?:it |this |the order |the parcel |this order )?back|don't want|dont want|do not want|not interested|no longer (?:want|need)|(?:don't|dont|do not) need|not (?:needed|required|necessary)|no need|changed my mind"
    r"|ordered (?:it )?by mistake|galti se order|(?:zarurat|jarurat|zaroorat|jaroorat) (?:nahi|nahin|nhi)|le (?:jao|jaiye|jaiyega|jaao)|(?:nahi|nahin|nhi) (?:chahiye|lena)"
    r"|wapas (?:le|bhej|kar)\w*|vapas (?:le|bhej|kar)\w*|रद्द|कैंसल|कैंसिल|वापस|ले जाओ|गलती से ऑर्डर|जरूरत नहीं|नहीं (?:चाहिए|लेना)",
    "வேண்டாம்|திருப்பி|ரத்து|கேன்சல்|தேவையில்லை|தேவை இல்லை|எடுத்துட்டு போ|vendam|vendaam|venaam|venam|theva ?illa|thevai ?illa")
CANCELS = _rx("cancel|return|wapas|vapas|रद्द|कैंसल|कैंसिल|वापस", "ரத்து|திருப்பி|கேன்சல்")
KEEP_ORDER = _rx("cod nahi chahiye|cash on delivery nahi chahiye")
# "I didn't cancel", "I never refused it", "cancel mat karo": the opposite of a cancel. Reading this wrong returns a parcel.
# Only what the customer did or orders us not to do. "Cancel nahi hua" (it was not cancelled) is a complaint, not a denial.
NOT_CANCELLED = _rx(
    r"(?:don't|dont|do not|not|never|didn't|didnt|haven't|havent) (?:ever |even |want to )?(?:cancel(?:led|ed)?|return(?:ed)?|refused?|reject(?:ed)?)"
    r"|(?:cancel|return|wapas|vapas|refuse|reject|mana) (?:mat|nahi|nahin|nhi|na) (?:kar|kiya|kro|karo|karna|karein|kijiye|chahiye|bhej)\w*|(?:cancel|return|wapas|vapas) (?:mat|na|(?:nahi|nahin|nhi)(?= *(?:[.,!]|$)))"
    r"|(?:रद्द|कैंसल|कैंसिल|वापस|मना|रिफ्यूज) (?:मत|नहीं) (?:कर|किया|कीजिए|भेज|चाहिए)[^ ]*",
    "ரத்து செய்ய(?: வேண்டாம்|வில்லை|ல)|திருப்பி அனுப்ப(?: வேண்டாம்|வில்லை|ல|ச் சொல்லவில்லை)|(?:கேன்சல்|ரிட்டர்ன்) (?:வேண்டாம்|பண்ணல|பண்ணவில்லை|செய்யவில்லை|பண்ண வேண்டாம்)|மறுக்க(?:வில்லை|ல)|(?:cancel|return) (?:pannala|pannave|panna ?(?:vendam|vendaam))")
STILL_OPEN = _rx("yet|still|abhi tak|abhi bhi|अभी तक|अभी भी", "இன்னும்|innum")  # "you have not cancelled it yet"
OTHERS = re.compile(r"\b(?:you|u|they|he|she|courier|rider|boy|guy|aap|aapne|usne|unhone|tumne)\b[^.,?!]{0,14}$", re.I)
_OTP = r"(?:otp|one time password|ओटीपी|ஓடிபி)"
OTP_SENT = re.compile(rf"(?<!no ){_OTP}[ :,-]*(?:(?:is|hai|number|code|है)[ :,-]+)?\d[\d ]{{2,11}}\d(?!\d)|(?<!\d)\d{{4,8}} (?:(?:is|hai|ye|है) (?:mera |मेरा |my |the )*{_OTP}|{_OTP}[ .!]*$)", re.I)
OTP_TALK = re.compile(rf"(?:no |what is (?:the |an )?)?{_OTP}(?: (?:nahi|nahin|nhi|not|didn't|did not|never|नहीं)(?: \w+)?)?", re.I)  # about an OTP, so never part of an address
# Only these three, and only as codes: the courier never gets the customer's own words, which could hold a name or a number.
_NOT_BEFORE = re.compile(r"\b(?:don't|dont|do not|does not|never|not|didn't|didnt|did not|without|no need(?: to)?|need not|he|she|they|rider|boy|guy)\b[^.,?!]{0,14}$", re.I)
WITHOUT = _rx("bina|बिना")  # "do not come without a call" asks for one
_NOT_INSIDE = _rx("nahi|nahin|nhi|mat|na|not|diya|diye|kiya|gaya|tha|नहीं|मत|दिया|किया|था", "வேண்டாம்|வில்லை")  # refused, or already past
_DO = r"(?: (?:ek baar )?(?:kar|kr|karna|karke|karo|kijiye|karein|dena|do|dijiye|dijiyega|dein|jaana|jana)(?: (?:lena|dena|do|dijiye|dijiyega|jaana|jana))?)?"
_DO_HI = r"(?: (?:कर|करना|करके|करो|कीजिए|करें|देना|दो|दीजिए|दें|जाना)(?: (?:लेना|देना|दो|दीजिए|जाना))?)?"
_ONCE = r"(?:ek baar |ek |zaroor )?"
REQUESTS = {
    CALL_FIRST: _rx(
        r"(?:call|phone|ring|contact)(?: me| us)?(?: once| up)? (?:first|before(?: coming| you come| you reach| reaching| delivery| delivering| arriving)?|when you (?:reach|arrive|come|are)(?: here| there)?|on (?:arrival|reaching)|after reaching)|call \S+ before (?:coming|delivery|you come|reaching)"
        r"|(?:aane|aney|ane|nikalne|delivery) (?:se|k|ke) (?:pehle|pahle|phle) " + _ONCE + r"(?:call|phone|fon)" + _DO + r"|(?:pahunch|pohoch|pahuch)\w* (?:kar |ke |par )?" + _ONCE + r"(?:call|phone|fon)" + _DO + r"|(?:pehle|pahle) " + _ONCE + r"(?:call|phone|fon)" + _DO +
        r"|(?:आने|निकलने|डिलीवरी) से पहले (?:एक बार |एक )?(?:कॉल|फोन)" + _DO_HI + r"|पहुँ?ं?च ?कर (?:कॉल|फोन)" + _DO_HI + r"|पहले (?:एक बार |एक )?(?:कॉल|फोन)" + _DO_HI +
        r"|(?:call|phone|fon) kar ?ke (?:aa?na|aao|aaiye|aaiyega|lana|laana|le aana|bhejna|bhejo)|bina (?:call|phone|bataye)(?: kiye)? (?:mat|nahi|na) (?:aana|aao|jana|bhejna)|(?:call|phone) zaroor kar\w*|(?:call|phone) kar ?ke$|with a (?:phone )?call|miss(?:ed)? call (?:kudu\w*|de\w*)|(?:ring|call) my phone(?: before \w+)?"
        r"|(?:कॉल|फोन) करके (?:आना|आओ|आइए|आइएगा|लाना|ले आना|भेजना)|बिना (?:कॉल|फोन|बताए)(?: किए)? (?:मत|नहीं|ना) (?:आना|आओ)",
        r"(?:call|phone) pan+[ie]+t+u(?: (?:vaa?nga|vaa?|kondu)\w*)?|vara(?:dhu|thu|dhuku|thuku|dhukku|thukku) ?mun+a?a?di (?:call|phone) pan+u\w*|(?:கால்|போன்) பண்ணிட்டு (?:வா|கொண்டு)[^ ]*(?: வா[^ ]*)?|"
        "(?:வருவதற்கு|வரதுக்கு|வரும்) ?(?:முன்|முன்னாடி|முன்பு)[^ ]* (?:கால்|போன்|அழை)[^ ]*(?: பண்ணு[^ ]*)?|வந்ததும் (?:கால்|போன்)(?: பண்ணு[^ ]*)?"),
    NEIGHBOUR: _rx(
        r"(?:leave|give|drop|hand|keep|deliver)(?: it| this| the parcel| the order| parcel)?(?: over)? (?:with|to|at)(?: my| the| our)? (?:next door )?neighbou?r(?:s|'s)?(?: place| house)?"
        r"|(?:padosi|pados|padosan|padoshi)(?: ke| ki| mein| me| wale)*(?: ghar)? ?(?:ko|ke paas|ke yahan|mein|me)? ?(?:de|chhod|chod|rakh|pakda|thama|dedo|dena|dijiye)" + _DO +
        r"|(?:पड़ोसी|पडोसी|पड़ोस|पडोस)(?: को| के पास| के यहाँ| में)? (?:दे|छोड़|छोड|रख|दीजिए|देना)" + _DO_HI,
        r"(?:neighbou?r|pakkathu veet\w*) (?:kitta|la) k[ou]du\w*|"
        "பக்கத்து வீட்ட[^ ]* (?:கொடு|குடு)[^ ]*|அண்டை வீட்ட[^ ]* (?:கொடு|குடு)[^ ]*"),
    GUARD: _rx(
        r"(?:leave|give|drop|hand|keep|deliver)(?: it| this| the parcel| the order| parcel)?(?: over)? (?:with|to|at)(?: my| the| our)? (?:security(?: guard| desk)?|guard|watchman)"
        r"|(?:security|guard|watchman|chowkidar)(?: wale| guard)? (?:ko|ke paas|par|pe) (?:de|chhod|chod|rakh|pakda|thama|dedo|dena|dijiye)" + _DO +
        r"|(?:गार्ड|सिक्योरिटी|चौकीदार|वॉचमैन)(?: वाले)? (?:को|के पास|पर) (?:दे|छोड़|छोड|रख|दीजिए|देना)" + _DO_HI,
        r"(?:security|watchman|guard) (?:kitta|la) k[ou]du\w*|(?:செக்யூரிட்டி|வாட்ச்மேன்|காவலாளி)[^ ]* (?:கொடு|குடு)[^ ]*"),
}

AWAY_RX = _rx(  # future only: "ghar pe nahi tha" (was not home) is just an apology
    r"(?:i'll|i will|i'm going to|we will|we'll) be (?:busy|out|away|travelling|traveling|at work|in office|at the office|in a meeting)|out of (?:town|station) (?:till|until|on|tomorrow)"
    r"|(?:office|bahar|busy|gaon|safar) (?:mein |me |par |pe )?(?:rahunga|rahungi|rahenge|hounga|hoonga|hungi|jaunga|jaungi)|(?:बाहर|ऑफिस में|ऑफ़िस में|व्यस्त) (?:रहूंगा|रहूँगा|रहूंगी|रहूँगी|रहेंगे|जाऊंगा|जाऊँगा)"
    r"|(?:won't|wont|will not|not going to|can't|cannot) be (?:at |in )?(?:home|available|there|around)"
    r"|not (?:at )?(?:home|available)|(?:nahi|nahin|nhi) (?:hounga|hoonga|hungi|hoongi|rahunga|rahungi|milunga|milungi)"
    r"|(?:ghar|home) (?:pe |par |mein |me )?(?:koi )?(?:nahi|nahin) (?:hoon|hai|rahega|hoga|honge)|koi (?:nahi|nahin) (?:rahega|hoga|hai)|bahar hoon"
    "|घर (?:पे |पर |में )?(?:कोई )?नहीं (?:हूँ|है|रहेगा|होगा)|कोई नहीं (?:रहेगा|होगा|है)|बाहर हूँ|नहीं (?:रहूंगा|रहूँगा|रहूंगी|रहूँगी|मिलूंगा|मिलूँगा|होऊंगा|होऊँगा)", "இருக்க மாட்டே|இருக்க மாட்டாங்க|(?:வீட்ல|வீட்டுல|வீட்டில்|ஊர்ல|ஊரில்) இல்லை|(?:veetla|veetula|veettula|oorla|urla) illa")

CLAUSE = re.compile(r"[,.;।]| but | lekin | magar | लेकिन | मगर | ஆனா(?:ல்)? ", re.I)
ADDRESS_FINE = _rx(
    r"address (?:is |toh |to |bhi )?(?:correct|right|fine|ok|same|sahi|theek|wahi)|same address|(?:पता|एड्रेस) (?:तो |भी )?(?:सही|ठीक|वही)", "முகவரி (?:சரி|அதே)|அதே முகவரி|address sari")
ASKS_ADDRESS = _rx(  # we never tell an address, and asking for one is not a wish to change it
    r"(?:what|which)(?:'s| is| was)? (?:the |my |your )?address|(?:tell|give|show|send) me (?:the |my )?address|address (?:kya hai|batao|bata do)|पता (?:क्या है|बताओ|बताइए)")
DONT_KNOW = _rx("pata (?:nahi|nahin)|पता नहीं")  # "pata" is an address, and also "known"
ADDRESS_CUE = _rx(
    "address|galat pata|pincode|pin code|pin|landmark|house no|flat no|makan|pata galat|ghar ka number|पता|पिनकोड|पिन|मकान", "முகவரி|பின்கோடு")
WANT_RX = _rx("want it|want this|want this order|still want|i want|chahiye|venum|चाहिए", "வேண்டும்")
NEGATE_RX = _rx("no|nope|not|wrong|incorrect|change|nahi|nahin|nhi|galat|mat|badlo|नहीं|गलत|मत|बदलो", "இல்லை|தவறு|வேண்டாம்|மாற்று|illa|👎|❌")
# A clear yes needs one of these words or phrases, and nothing in the message that is not listed here.
YES_WORDS = set("yes yeah yeh yep yup ya yess y k kk ok okay okey okk oki okie sure correct confirm confirmed right done perfect great fine good absolutely agreed exactly certainly indeed "
                "definitely haan han haa ha haanji hanji ji sahi theek thik tik pakka bilkul zaroor chalega "
                "हाँ हां हा जी सही ठीक बिल्कुल पक्का कन्फर्म ओके जरूर चलेगा "
                "ஆம் ஆமாம் ஆமா ஆமாங்க சரி சரிங்க சரிதான் அதுதான் அதேதான் சரியாக ஓகே உறுதி கன்ஃபார்ம் aam aama aamaam aamanga sari seri 👍 👌 ✅ 🆗".split())
YES_PHRASES = re.compile(r"go ahead|do it|book it|please book|sounds good|that works|works for me|all good|(?:book |confirm )?kar ?do|(?:बुक |कन्फर्म )?कर दो|பண்ணுங்க|pannunga")
YES_FILLER = set("it's its it is that that's this all good please pls thanks thank you hai h kar do karo kijiye go ahead "
                 "है कर दो कीजिए धन्यवाद நன்றி bhai bhaiya sir".split())
# These add nothing to a yes: "haan bhej do", "ok book it bro", "ஆமா பண்ணுங்க".
WITH_YES = YES_FILLER | set("bro yaar da thing sounds works for me book send kardo bhej dijiye done accha acha achha "
                            "a lot ab now again of course same abhi अब "
                            "would will be suits suit nice ye yeh yahi wahi mera meri sakte sakta hain ho aa "
                            "பண்ணலாம் செய்யலாம் அனுப்பலாம் pannalam anuppalam "
                            "beta uncle aunty didi madam mam boss dear anna akka thambi baba le jao jaiye बेटा दीदी अंकल मैडम ले जाओ जाइए "
                            "looks look bhejo bhejna bhejiye anuppungal pannungal भेजो भेजिए भेजिये அனுப்புங்கள் பண்ணுங்கள் செய்யுங்கள் "
                            "dhanyavaad dhanyavad dhanyawad shukriya bahut the address very much so "
                            "करो दीजिए भेज बुक भाई जी अच्छा बहुत शुक्रिया यह पता உள்ளது இந்த முகவரி பண்ணுங்க அனுப்புங்க pannunga anuppunga nga".split())
SMILE = re.compile("[\U0001F600-\U0001F64F\u2764\ufe0f\U0001F3FB-\U0001F3FF\U0001F64F\U0001F44F]")  # says nothing by itself


@dataclass
class Address:
    line1: str | None = None
    landmark: str | None = None
    pincode: str | None = None
    bad_pincode: str | None = None  # digits that were clearly meant as a pincode but cannot be one
    digipin: str | None = None  # the exact place, when the customer shares it
    area: str | None = None  # an address line without a house number: many villages have none

    def __bool__(self):  # `area` alone does not make a message an address
        return any((self.line1, self.landmark, self.pincode, self.bad_pincode, self.digipin))

    @property
    def landmark_line(self) -> str | None:
        """What the courier reads next to the street: a known place, the exact place, or both."""
        return ", ".join(filter(None, (self.landmark, self.digipin and f"DIGIPIN {self.digipin}"))) or None


@dataclass
class Understanding:
    intent: str | None = None
    day: dt.date | None = None
    slot: str | None = None
    address: Address = field(default_factory=Address)
    rto_reason: str | None = None
    yes: bool = False
    no: bool = False
    by: str = "rules"  # who read it: rules, examples or llm
    nobody_came: bool = False  # they say the courier never came or called
    requests: list[str] = field(default_factory=list)  # what the rider should know, only as our own codes
    refused: bool = False  # "don't leave it with the guard"
    sent_otp: bool = False  # they typed a one-time password. We never ask for one


def understand(raw: str, today: dt.date) -> Understanding:
    written = clean(raw)
    text = usual(written)
    requests, refused = [], False
    for code, rx in REQUESTS.items():
        if m := rx.search(text):
            if _NOT_BEFORE.search(text[:m.start()]) or _NOT_INSIDE.search(m[0]) and not WITHOUT.match(m[0]) or _NOT_INSIDE.match(text[m.end():].strip()):
                refused = True
            else:  # read once, then out of the way: "yes, call me first" is a yes with a request
                requests.append(code)
                written = rx.sub(" ", written, count=1)
                text = text[:m.start()] + " " + text[m.end():]
    asks_otp, sent_otp = bool(OTP_TALK.search(text)), bool(OTP_SENT.search(text))
    text, written = (re.sub(r"\s+", " ", OTP_TALK.sub(" ", OTP_SENT.sub(" ", t))).strip() for t in (text, written))
    u = Understanding(yes=is_yes(text), no=bool(NEGATE_RX.search(text)), requests=requests, refused=refused, sent_otp=sent_otp)
    u.nobody_came = bool(NOBODY_CAME.search(text))
    u.day, u.slot = find_day(YESTERDAY.sub("", text), today), find_slot(text)
    if is_opt_out(text):
        u.intent = OPT_OUT
        return u
    away = bool(AWAY_RX.search(text))
    if away:  # the day named there does not work; another part of the message may name one that does
        rest = ", ".join(part for part in CLAUSE.split(text) if not AWAY_RX.search(part))
        u.day, u.slot = find_day(YESTERDAY.sub("", rest), today), find_slot(rest)
        if _next_day(text):  # "not free tomorrow. Next day evening": the first part says which day is meant
            u.day = find_day(text, today)
        if not u.day and (free := find_day(YESTERDAY.sub("", text), today)) and sum(len(rx.findall(text)) for _, rx in RELATIVE_DAYS) + sum(len(rx.findall(text)) for rx in WEEKDAYS) > 1:
            u.day, u.slot = free, u.slot or find_slot(text)  # no comma between them: "kal ghar pe nahi hoon parso subah aana"
        if u.slot and not u.day and TILL_HOUR.search(text):  # "in a meeting till 3 tomorrow, so come after 4"
            u.day = find_day(YESTERDAY.sub("", text), today)
        away = u.no = not (u.day or u.slot)

    asks_address = ASKS_ADDRESS.search(text)
    u.address = Address() if asks_address else parse_address(written)
    # "aaj nahi, kal": two days named and one left over is a choice, even without a word like "come".
    named = [rx for _, rx in RELATIVE_DAYS] + WEEKDAYS
    chosen = u.day is not None and (sum(len(rx.findall(text)) for rx in named) > 1 or bool(_next_day(text)))
    several = u.day is None and not away and sum(len(rx.findall(text)) for rx in named) > 1  # "Wednesday or Thursday"
    cue, words = chosen or several or bool(DELIVERY_CUE.search(text)), len(text.split())
    wants = set()
    if ADDRESS_FINE.search(text) and not u.address and not u.no:
        wants.add(REATTEMPT)
    elif not asks_address and ADDRESS_CUE.search(DONT_KNOW.sub(" ", text)) or (u.address.line1 and (u.address.pincode or u.address.landmark)):
        wants.add(ADDRESS)
    elif several or u.day and u.slot or ((u.day or u.slot) and (cue or words <= 2)):
        wants.add(REATTEMPT)
    text = NOT_ONLINE.sub(" ", text)  # "no online payment, I will pay cash" is about cash, not about the order
    m = NOT_CANCELLED.search(text)
    denies = bool(m) and not STILL_OPEN.search(text) and not OTHERS.search(text[:m.start()])
    text = NOT_CANCELLED.sub(" ", text)  # what is left may still be a cancel: "I never refused it, cancel it now"
    denies = denies and not NOT_WANTED.search(text)
    keep = KEEP_ORDER.search(text)
    if not keep and NOT_ORDERED.search(text):
        wants.add(RTO)
        u.rto_reason = "customer says not ordered"
    elif not keep and NOT_WANTED.search(NO_MACHINE.sub(" ", text)):
        wants.add(RTO)
        u.rto_reason = "customer does not want it"
    if REATTEMPT in wants and u.nobody_came:
        wants.discard(RTO)  # "he cancelled it without coming, send it on Wednesday"
    if REATTEMPT in wants and (chosen or u.day and u.slot and cue) and not CANCELS.search(text) and not NOT_ORDERED.search(text):
        wants.discard(RTO)  # "not tomorrow, come on Wednesday evening"
    if PREPAID_RX.search(text):
        wants.add(PREPAID)
    needs_person = AUTO_REPLIES.search(text) or HUMAN_RX.search(text) or NO_MACHINE.search(text) or RECEIVED_RX.search(text) and not NOT_YET.search(text)
    who = asks_otp or WHO_RX.search(text) and not u.nobody_came
    if not wants and not (needs_person or who) and (
            away or denies or u.requests or u.nobody_came or ASKS_WHEN.search(text) or not u.no and WANT_RX.search(text)):
        wants.add(REATTEMPT)

    if ALREADY_PAID.search(text):
        u.intent = HUMAN  # a payment dispute is not ours to settle
    elif PRICE_RX.search(NO_PRICE.sub(" ", text) if wants else text) and ADDRESS not in wants:
        u.intent = PRICE
    elif len(wants) == 1:
        u.intent = wants.pop()
    elif ABUSE_RX.search(text):
        u.intent = ABUSE
    elif needs_person:
        u.intent = HUMAN
    elif not wants and who:
        u.intent = WHO
    return u


CAME, NOBODY, NOT_RECEIVED = "came", "nobody", "not_received"  # did the promised parcel come?
HAVE_IT = _rx("(?:have|got|received) (?:it|them|the parcel|my parcel|the order|my order|the package)|received|delivered|(?:mil|aa) (?:gaya|gya|gayi|chuka)(?: hai| tha)?|(?:मिल|आ) (?:गया|गयी|गई|चुका)(?: है| था)?",
              "கிடைத்துவிட்டது|கிடைத்தது|கிடைச்சிடுச்சு|கிடைச்சது|வந்துடுச்சு|வந்துவிட்டது|வாங்கிட்டேன்|வாங்கிவிட்டேன்|kedachiduchu|kidaichiduchu|vandhuduchu")
# With these words around it, "I have it" is still a plain yes. Any other word, and a person reads it.
AROUND = YES_WORDS | YES_FILLER | set("i we my the a parcel package order it today yesterday already now just morning afternoon evening safely well time on in this so much very "
                                      "mera meri mujhe humko hume hamein maine humne ko aaj kal subah shaam dopahar parcel wala shukriya dhanyavaad dhanyavad dhanyawad ab abhi "
                                      "मुझे हमें मेरा मैंने पार्सल ऑर्डर आज कल सुबह शाम को शुक्रिया भाई எனக்கு பார்சல் ஆர்டர் இன்று நேற்று".split())
NOT_GOT = _rx(
    r"(?:not|never|didn't|didnt|haven't|havent|don't|dont|nobody|no one) (?:yet |even )?(?:have|get|got|gotten|receive|received|delivered|come|came|reached|arrived)|not yet|(?:nahi|nahin|nhi) (?:mila|mili|aaya|aya|pahuncha)|(?:mila|mili|aaya|aya) (?:hi )?(?:nahi|nahin|nhi)"
    "|नहीं (?:मिला|मिली|आया|पहुँचा|पहुंचा)|(?:मिला|आया) (?:ही )?नहीं", "கிடைக்க(?:வில்லை|ல|வே)|வர(?:வில்லை|ல|வே இல்லை)|kidaikkala|varala")


def has_it(raw: str) -> bool:
    """"I have it", "haan bhai mil gaya": says plainly that the parcel is there, and nothing else."""
    text = re.sub(r"[.,!।]", " ", SMILE.sub(" ", clean(raw).lower()))
    return bool(HAVE_IT.search(text)) and all(word in AROUND for word in HAVE_IT.sub(" ", text).split())


def read_visit(raw: str, u: Understanding) -> str | None:
    """The answer to "Did you get it?". None when it is not clear: then a person looks at it."""
    text = clean(raw)
    if NOT_GOT.search(text):
        return NOBODY if u.nobody_came and not HAVE_IT.search(text) else NOT_RECEIVED
    if u.nobody_came:
        return NOBODY
    if u.yes or has_it(raw):
        return CAME
    if HAVE_IT.search(text):  # "it shows delivered, I have nothing"
        return None
    return NOT_RECEIVED if u.no and len(text.split()) <= 3 or u.intent == REATTEMPT else None


CHANGES_MIND = re.compile(r"\.\.|—|\b(?:sorry|sry|wait|actually|hold on|instead|arre|chhodo|nahi nahi|nhi nhi|illa illa|ila ila)\b", re.I)


def is_twisted(text: str) -> bool:
    """Long, or with a change of mind in it. Rules find words; here the order and the "wait, no" matter, so the AI reads it too."""
    return len(text.split()) >= 8 or bool(CHANGES_MIND.search(text))


def with_second_opinion(u: Understanding, ai: Understanding | None, unclear: bool = False) -> Understanding:
    """The AI says what is wanted, the rules add dates and requests. A STOP, a yes and money are never the AI's to decide.

    `unclear`: the rules found nothing, so a similar example of ours is welcome too when the AI gives no answer.
    """
    if ai is None or ai.by != "llm" and not unclear or u.yes or u.intent in (OPT_OUT, PRICE):
        return u
    ai.day, ai.slot = ai.day or u.day, ai.slot or u.slot
    ai.address, ai.requests, ai.refused, ai.nobody_came = u.address, u.requests, u.refused, ai.nobody_came or u.nobody_came
    ai.yes, ai.no, ai.sent_otp = False, u.no and ai.intent == u.intent, u.sent_otp  # only the customer's own words can be a yes
    return ai


def is_opt_out(text: str) -> bool:
    text = AUTO_REPLIES.sub(" ", usual(text))
    if OPT_OUT_RX.search(text):
        return True
    if NOT_A_STOP.search(text):
        return False
    # "STOP. I do not want this": one part of the message that says only stop is enough. So is our own word in capitals.
    return any(ONLY_STOP.fullmatch(part.strip()) or STOP_WORD.search(part) and len(part.split()) <= 3 for part in re.split(r"[.,!।\n]", text)) \
        or bool(re.search(r"(?<!\w)STOP(?!\w)", text)) and not text.isupper()


def is_yes(text: str) -> bool:
    """Every word must be a yes-word or filler, so "yes but evening" never counts as a yes. Nor does "yes?"."""
    if "?" in text or re.match(r"(?:is|are|was|did|does|has|can|will|would|could|should|kya|क्या) ", text, re.I):
        return False
    text = re.sub(r"([👍👌✅🆗])", r" \1 ", SMILE.sub(" ", text.lower()))
    text = re.sub(r"([a-z])\1{2,}", r"\1", text)  # yesss, haaan
    words = re.sub(r"[.,!।\-]", " ", text).split()
    clear = any(w in YES_WORDS for w in words) or YES_PHRASES.search(" ".join(words))
    return bool(clear) and all(w in YES_WORDS or w in WITH_YES for w in words)


def begins_with_yes(text: str) -> bool:
    """"Yes, ..." and "That's right, ..."."""
    text = re.sub(r"^(?:that's|thats|that is|it's|it is) ", "", re.sub(r"[.,!।]", " ", clean(text).lower()))
    return any(word in YES_WORDS for word in text.split()[:1])


BUT = _rx("but|instead|actually|wait|change|except|unless|if|later|first|only|before|hold on|lekin|magar|par|ruko|ruk|baad|pehle|agar"
          "|लेकिन|मगर|पर|रुको|रुकिए|अगर|बाद में|पहले", "ஆனா|பிறகு|முதல்ல|இரு|மாற்ற")


def agrees(text: str, u: Understanding, question: str, day: dt.date | None, slot: str | None) -> bool:
    """A yes that repeats the question: "Yes, please send it back", "Haan, link bhej dijiye".

    It counts only if it begins with a yes, says nothing else, and names no other day, time or address.
    """
    text = clean(text)
    return bool(begins_with_yes(text) and u.intent == question and not u.no and not u.address
                and "?" not in text and not BUT.search(text)
                and u.day in (None, day) and u.slot in (None, slot))


def _kept(rx, text: str) -> tuple[bool, str]:
    """Whether rx matches without being negated, plus the text with every match blanked out."""
    found = False
    for m in rx.finditer(text):
        before = text[:m.start()]
        if not (NOT_BEFORE.search(before) or BUSY_BEFORE.search(before) or NOT_AFTER.search(text[m.end():])):
            found = True
    return found, rx.sub(lambda m: "#" * len(m.group()), text)


def find_slot(text: str) -> str | None:
    text = THAN.sub("", text)
    found = [name for name, rx in SLOTS.items() if _kept(rx, text)[0]]
    if not found and (m := CLOCK.search(text)):
        return _slot_at(int(m[1]), (m[2] or "").lower())
    if not found and (m := AFTER_HOUR.search(text)):
        return _slot_at(int(next(filter(None, m.groups()))), "")
    return found[0] if len(found) == 1 else None


def _slot_at(hour: int, unit: str) -> str | None:
    """"5 baje" has no am or pm; deliveries happen by day, so 9 to 11 is morning and 4 to 8 evening."""
    if unit == "am" or unit != "pm" and 9 <= hour <= 11:
        return "morning"
    if hour in (12, 1, 2, 3):
        return "afternoon"
    return "evening" if 4 <= hour <= 8 else None


def find_day(text: str, today: dt.date) -> dt.date | None:
    """One clear day, or None when there is none or several."""
    if m := _next_day(text):
        return _day_after_the_last_one(text[:m.start()], today, bool(AFTER_THAT.search(text[:m.end()])))
    days, whole = set(), text
    for offset, rx in RELATIVE_DAYS:
        hit, text = _kept(rx, text)
        if hit:
            days.add(today + dt.timedelta(days=offset))
    for weekday, rx in enumerate(WEEKDAYS):
        if _kept(rx, text)[0]:
            days.add(today + dt.timedelta(days=(weekday - today.weekday()) % 7))
    for m in ORDINAL.finditer(text):
        if day := _calendar_day(int(m[1]), None, today):
            days.add(day)
    for m in SLASHED.finditer(text):
        day = _calendar_day(int(m[1]), MONTHS[int(m[2]) - 1], today) if 1 <= int(m[2]) <= 12 else None
        if day and (day - today).days <= 10:
            days.add(day)
    for m in CALENDAR.finditer(text):
        day = _calendar_day(int(m[1]), m[2], today)
        if day:
            days.add(day)
    return days.pop() if len(days) == 1 else _day_left_over(whole, today, days)


def _day_left_over(text: str, today: dt.date, days: set) -> dt.date | None:
    """"Not home tomorrow, Wednesday is fine": of several days, the only one without a "no" around it.

    Each day owns the words up to the next day. A "not" right before a day belongs to that day.
    """
    named, rest = [], text
    for offset, rx in [*RELATIVE_DAYS, *(((i - today.weekday()) % 7, rx) for i, rx in enumerate(WEEKDAYS))]:
        named += [(m.start(), m.end(), today + dt.timedelta(days=offset)) for m in rx.finditer(rest)]
        rest = rx.sub(lambda m: "#" * len(m.group()), rest)
    named.sort()
    free = set()
    for i, (start, end, day) in enumerate(named):
        own = text[end:named[i + 1][0] if i + 1 < len(named) else len(text)]
        before = text[named[i - 1][1] if i else 0:start]
        refused = NOT_BEFORE.search(before) or BUSY_BEFORE.search(re.split(r"[,.;।]", before)[-1]) or TURNED_DOWN.search(NOT_BEFORE.sub("", own))
        if not refused:
            free.add(day)
    return free.pop() if len(free) == 1 and len(days) > 1 else None


def _next_day(text: str) -> re.Match | None:
    """"The next day" as a wish. "The next day I am away" is not one."""
    m = NEXT_DAY.search(text)
    return m if m and not TURNED_DOWN.search(re.split(r"[,.;।]", text[m.end():])[0]) else None


def _day_after_the_last_one(before: str, today: dt.date, clear: bool) -> dt.date | None:
    """`clear`: "a wedding tomorrow, the day AFTER THAT" can only mean one day."""
    if OR_ELSE.search(before) or not (clear or TURNED_DOWN.search(before)):
        return None  # "tomorrow or the next day": we ask
    named = [(n, rx) for n, rx in RELATIVE_DAYS] + [((i - today.weekday()) % 7, rx) for i, rx in enumerate(WEEKDAYS)]
    found = []
    for n, rx in named:
        found += [(m.start(), n) for m in rx.finditer(before)]
        before = rx.sub(lambda m: "#" * len(m.group()), before)
    return today + dt.timedelta(days=max(found)[1] + 1) if found else None


def _calendar_day(day: int, month: str | None, today: dt.date) -> dt.date | None:
    """The next date with this day number (and month, if given)."""
    for ahead in range(366):
        d = today + dt.timedelta(days=ahead)
        if d.day == day and (month is None or MONTHS[d.month - 1] == month.lower()):
            return d
    return None


# --- addresses ---
_PIN_LABEL = r"(?:pin ?code|pin|पिन ?कोड|पिन|பின்கோடு|பின்)?\s*(?:is|:|-|no\.?)?\s*"
_PIN = re.compile(rf"{_PIN_LABEL}(?<![\d/-])(\d{{3}} \d{{3}}|\d{{4,7}})(?![\d/-])", re.I)
_LEAD = re.compile(
    r"^.*?(?:(?:full|correct|new|sahi|my|mera|right)? ?address(?: is)? ?:|(?:address|location) (?:has |is |was )?(?:changed|change|shifted|updated) (?:to|hokar)|(?:address|pata|पता|एड्रेस|முகவரி) ?(?:is|hai|है)? ?[:=]|(?:address|pata) is(?! (?:wrong|correct|right|incorrect|not|the same|same|ok|fine))|(?:correct|sahi|new|naya) (?:address|pata) (?:hai )?(?=\d|flat|house|h no|plot|makan)|(?:shifted|moved) to|(?:new )?address (?:should|would|will) be|new address(?: is)?|naya address(?: hai)?|नया पता(?: है)?|புதிய முகவரி|the address is wrong\.?|wrong address\.?"
    r"|address galat hai\.?|(?:galat|galt|glt) (?:pata|pta|address|adress) (?:hai|h)\.?|(?:house no|number) (?:is )?missing(?: tha| hai)?\.?|ghar ka number missing tha\.?"
    r"|पता गलत है[।.]?|முகவரி தவறு\.?)\s*", re.I)
_IT_IS = re.compile(r"^(?:it is|it's|its|which is|that is|that's|the rest is|rest is|yeh hai|address is|my address is|mera address)\s+", re.I)
_LANDMARK = [
    re.compile(r"^(?:(?:the |my |nearest |nearby )?landmark(?: is| hai)?|near|opposite|opp\.?|behind|beside|next to)[: ]+(.+)$", re.I),
    re.compile(r"^(.+?) (?:ke|k) (?:paas|pass|saamne|samne|peeche|bagal)(?: mein)?(?: hai)?$", re.I),
    re.compile(r"^(.+?) के (?:पास|सामने|पीछे)(?: है)?$"),
    re.compile(r"^(.+?) (?:அருகில்|எதிரில்|பக்கத்தில்)$"),
]


PLACE = _rx("village|post|ward|thana|tehsil|taluk|district|dist|colony|nagar|gaon|gaanv|gram|tola|mohalla|muhalla|basti|bazaar|bazar|chowk|road|street|gali|lane|marg|vihar|puram|pur|theru|oor"
            "|गाँव|गांव|ग्राम|टोला|मोहल्ला|मुहल्ला|बस्ती|बाजार|चौक|रोड|गली|मार्ग|नगर|वार्ड|थाना|जिला|कॉलोनी", "தெரு|ஊர்|கிராம|நகர்|சாலை|காலனி|வார்டு")
QUESTION = _rx("tell me|what|who|why|how|when|which|hello|hi|hey|kya|kaun|kyu|kyun|kaise|kab|namaste|क्या|कौन|क्यों|कैसे|कब|नमस्ते|हेलो", "என்ன|யார்|ஏன்|எப்படி|எப்போ|வணக்கம்|enna|epdi|yaaru|yen")
TALK = _rx("i|i'm|i've|my|sorry|think|please|it|you|typed|wrong|oh|actually|hi|hello|the|main|maine|mera|galat|maaf|ho gaya|मैं|मैंने|मेरा|गलत|माफ", "நான்|என்|தவறு|மன்னி")
SENTENCE = r"[,\n]|(?<=[^\W\d_]{3})[.!।] +(?=[^\W\d_])"  # not after "No." or "M.G."
HOUSE_IS = re.compile(r"^(?:the |my |mera |meri )?(?:house|flat|door|plot|makan|makaan|ghar ka) (?:number|no\.?|nambar) (?:is|hai) +(?=\S*\d)", re.I)
LEFTOVERS = {"the", "my", "and", "is", "aur", "hai", "mera", "और", "है", "மற்றும்", "the area"}
IN_ONE_BREATH = re.compile(r"(\d[^,\n]*?) +((?:near|opposite|opp\.?|behind|beside|next to|(?:nearest )?landmark(?: is)?:?) )", re.I)  # "12 rose road near sbi atm"
NO_NUMBER = _rx(r"no (?:house|flat|door) (?:number|no)|(?:house|flat|door|ghar ka|makan ka|makaan)? ?(?:number|no|nambar) (?:nahi|nahin|nhi|illa)|(?:don't|dont|do not) have (?:a |any )?(?:house |flat |door )?number"
                "|नंबर नहीं|नम्बर नहीं", "எண் இல்லை|நம்பர் இல்லை")


def _is_house_number(text: str, m: re.Match) -> bool:
    """"Apartment 1204, Tower 3": four digits with more address after them. A pincode comes last or has its name."""
    return m[1].isdigit() and len(m[1]) == 4 and m[0].strip() == m[1] and "pin" not in text[:m.start()][-14:].lower() \
        and bool(re.match(r"[, ]+[^\W\d_]{3}", text[m.end():])) and not _LANDMARK[0].match(text[m.end():].strip(" ,"))


# "pin 400001 sorry, pehle 411001 likh diya tha": a corrected mistake, not the pincode
OLD_BEFORE = re.compile(r"\b(?:pehle|pahle|earlier|old|purana|galat|wrong|not)(?: \w+){0,2}\W*$|(?:पहले|पुराना|गलत)\W*$", re.I)
OLD_AFTER = re.compile(r"^\W*(?:(?:was|is|galat|pehle|earlier|wrong|nahi|nhi|गलत|पहले|नहीं)\b(?! correct| right)|likh diya)", re.I)


def parse_address(text: str) -> Address:
    text, a = clean(text), Address()
    if m := DIGIPIN.search(text):
        a.digipin, text = m[1].replace("-", "").upper(), DIGIPIN.sub("", text)
    pins = [m for m in _PIN.finditer(text) if not _is_house_number(text, m)]
    current = [m for m in pins if not (OLD_BEFORE.search(text[:m.start(1)]) or OLD_AFTER.search(text[m.end(1):]))]
    for m in current or pins:
        digits = m[1].replace(" ", "")
        if len(digits) == 6 and digits[0] != "0":
            a.pincode, a.bad_pincode = digits, None
        elif not a.pincode:
            a.bad_pincode = digits
    rest = text
    for m in reversed(pins):
        rest = rest[:m.start()] + rest[m.end():]
    while (shorter := _LEAD.sub("", rest)) != rest:  # "House no is missing. Full address: ..."
        rest = shorter
    rest = _IT_IS.sub("", re.sub(r"\bopp\. ?", "opposite ", rest, flags=re.I))
    line = []
    for part in (p.strip(" .।-!") for p in re.split(SENTENCE, IN_ONE_BREATH.sub(r"\1, \2", rest))):
        part = HOUSE_IS.sub("", _IT_IS.sub("", part))
        if part.lower() in LEFTOVERS or is_yes(part):
            continue
        landmark = next((m[1] for rx in _LANDMARK if (m := rx.match(part))), None)
        if landmark:
            a.landmark = landmark
        elif part:
            line.append(part)
    # "Sorry, I typed it wrong. Flat 9, Rose Apartments": the words before the house number are talk, not address.
    first = next((i for i, part in enumerate(line) if re.search(r"\d", part)), 0)
    line = [part for i, part in enumerate(line) if i >= first or not TALK.search(part)]
    # A deliverable line needs a house number; without one this may be ordinary text, or a village.
    is_time = line and (any(rx.search(line[0]) for rx in (ORDINAL, CALENDAR, CLOCK, TIME_AFTER)) or SLASHED.search(line[0]) and find_slot(line[0])) and not PLACE.search(line[0])  # "24th afternoon"
    if line and re.search(r"\d", line[0]) and not is_time:
        a.line1 = ", ".join(line)
    elif line and not NO_NUMBER.search(rest):
        a.area = ", ".join(line)
    return a


_NUMBER = r"\d+[a-z]?(?:/\d+)?"
_HOME = r"flat|house|door|plot|makan|makaan|ghar|फ्लैट|फ़्लैट|मकान|घर|பிளாட்|வீட்டு"
HOME_NUMBER = re.compile(rf"(?:{_HOME})(?: ka| का)? ?(?:number|no\.?|nambar|नंबर|எண்)?(?: is| hai| है)? ({_NUMBER})", re.I)
NOT_NUMBER = re.compile(rf"\bnot (?:{_HOME})? ?{_NUMBER}|{_NUMBER} (?:nahi|nahin|nhi|नहीं|இல்லை)", re.I)


def fix_number(line: str | None, text: str) -> str | None:
    """"No, it's flat 18, not 8": the saved line with only that number changed. The customer is asked again."""
    said = NOT_NUMBER.sub("", clean(text))
    new, old = HOME_NUMBER.search(said), list(HOME_NUMBER.finditer(line or "")) or list(re.finditer(rf"({_NUMBER})", line or ""))
    if not new or len(re.findall(r"\d+", said)) != 1 or len(old) != 1 or len(said.split()) > 9:
        return None
    return line[:old[0].start(1)] + new[1] + line[old[0].end(1):]


# --- language ---
_HINGLISH = _rx("hai|haan|nahi|nahin|nhi|kal|parso|subah|shaam|dopahar|mein|kya|karo|kar|bhej|bhejo|bhaiya|ghar|mera|tha|ko|ho"
                "|chahiye|theek|sahi|aaj|batao|mujhe|tum|galat|ke|do|toh|phir|mat|wapas|ji|abhi")
_TANGLISH = _rx("", "naalai|nalaiku|kaalai|maalai|vendam|vendaam|venum|vaanga|aamaam|seri")
_ENGLISH = _rx("the|is|it|i|my|you|please|want|can|what|yes|tomorrow|correct|wrong|deliver|this|me|not|sorry|pay")


def detect_language(raw: str, current: str | None) -> str | None:
    """Language to reply in. Text with no clue ("STOP", "411021") keeps the current one."""
    text = clean(raw)
    if re.search(r"[\u0b80-\u0bff]", text):
        return "ta"
    if re.search(r"[\u0900-\u097f]", text):
        return "hi"
    if _TANGLISH.search(text):
        return "ta"
    hinglish, english = len(_HINGLISH.findall(text)), len(_ENGLISH.findall(text))
    if hinglish > english:
        return "hinglish"
    return "en" if english else current
