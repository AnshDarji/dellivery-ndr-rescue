"""What counts as a clear yes? Nothing is saved without one.

Every word must be a yes or add nothing, so "yes but evening" is not a yes. What adds nothing depends on the question:
"ok send it" agrees to a delivery, but not to sending the order back.
"""

import re

from .spelling import clean, rx, usual

YES_WORDS = set("alright seringa kandippa கண்டிப்பா கண்டிப்பாக கரெக்ட் yes yeah yeh yep yup ya yea yeap yess y k kk ok okay okey okk oki okie sure correct confirm confirmed right done perfect great fine good absolutely agreed exactly certainly indeed "
                "definitely proceed haan han ha haanji hanji hnji ji jee sahi theek thik thk tik pakka bilkul zaroor chalega "
                "हाँ हां हा जी सही ठीक बिल्कुल बिलकुल சரியானது சரியா पक्का कन्फर्म ओके जरूर चलेगा "
                "ஆம் ஆமாம் ஆமா ஆமாங்க சரி சரிங்க சரிதான் அதுதான் அதேதான் சரியாக ஓகே ஓகேங்க உறுதி கன்ஃபார்ம் aam aama sari seri 👍 👌 ✅ 🆗".split())
YES_PHRASES = re.compile(r"go ahead|do it|book it|please book|sounds good|that works|works for me|all good|of course|i (?:confirm|agree|accept)|(?:book |confirm )?kar ?do|(?:बुक |कन्फर्म )?कर दो|பண்ணுங்க|pannunga|pannidunga")
YES_FILLER = set("cool chalo chaliye rahega rahegi रहेगा रहेगी भैया சார் dhaan தான் then it is that this all good please thanks thank you hai kar do karo kijiye go ahead है कर दो कीजिए धन्यवाद நன்றி நன்றிங்க nandri nandringa romba ரொம்ப so very much a lot bahut बहुत bhai bhaiya sir anna akka dhanyavaad dhanyavad dhanyawad shukriya शुक्रिया aapka aapko आपका आपको மிகவும் மிக்க இருக்கு இப்போ ippo".split())
# These add nothing to a yes: "ok book it bro", "ஆமா பண்ணுங்க".
FILLER = YES_FILLER | set("bro yaar da pa thing sounds works for me book done accha acha achha a lot of course same i agree accept madam mam boss dear anna akka thambi "
                          "would will be suits suit nice ye yeh yahi wahi यही वही mera meri sakte sakta hain ho beta uncle aunty didi baba looks look very much so the order parcel "
                          "dhanyavaad dhanyavad dhanyawad shukriya bahut बेटा दीदी अंकल मैडम करो भाई जी अच्छा बहुत शुक्रिया यह बुक "
                          "பண்ணலாம் செய்யலாம் pannalam pannungal பண்ணுங்கள் செய்யுங்கள் உள்ளது இந்த பண்ணுங்க பண்ணிடுங்க பா pannunga pannidunga nga".split())
PLAIN = YES_FILLER | set("bro yaar da pa madam mam boss dear anna akka thambi beta uncle aunty didi baba accha acha achha ye yeh yahi wahi ho hain i agree same nga of course and pannunga pannidunga "
                         "भाई जी अच्छा यह यही वही बेटा दीदी अंकल मैडम பா அண்ணா சார் பண்ணுங்க பண்ணிடுங்க பண்ணுங்கள் செய்யுங்க செய்யுங்கள்".split())  # to a return, only these may stand next to a yes
DELIVER = set("send deliver come bring kardo bhej bhejo bhejna bhejiye bhejiyega dijiye dena dedo aana aao aaiye aaiyega aa jao jana lana le laiye rahega cash ready dunga dungi de "
              "भेजो भेजिए भेजिये भेजना भेज दीजिए दे देना आना आओ आइए आइये ले लाना anuppungal anuppunga anupunga anuppalam vaanga varalam va kudunga kondu "
              "அனுப்பலாம் அனுப்புங்கள் அனுப்புங்க வாங்க வரலாம் கொண்டு குடுங்க கொடுங்க link".split())
WHERE = set("address pata पता முகவரி சரிதான் number pincode landmark same".split())
REATTEMPT, ADDRESS, PREPAID, RTO = "reattempt", "address_update", "prepaid", "rto"
ALSO = {REATTEMPT: DELIVER, PREPAID: DELIVER - set("cash ready dunga dungi de come aana aao".split()) | {"online", "pay"}, RTO: {"wapas", "वापस"}, ADDRESS: WHERE | DELIVER, None: DELIVER | WHERE | {"jao", "jaiye"}}
# The whole message says "do it" to exactly our question: "bhej do" to a delivery, "cancel it" to a return.
DO_IT = {
    REATTEMPT: rx("(?:send|deliver|bring|book)(?: it| (?:the|my) (?:order|parcel))?|come|bhej (?:do|dijiye|dena|dijiyega)|bhejo|bhejiye|aa (?:jao|jaiye|jana)|aao|aaiye|le (?:aao|aana|aaiye)"
                  "|भेज (?:दो|दीजिए|देना)|भेजो|भेजिए|आ (?:जाओ|जाइए|जाना)|आओ|आइए|ले (?:आओ|आना|आइए)|(?:kondu )?vaanga|anuppunga|(?:கொண்டு )?(?:வாங்க|வாருங்கள்)|அனுப்புங்க(?:ள்)?"),
    PREPAID: rx("(?:send|share)(?: me)?(?: the| a)?(?: payment)? link|link (?:bhejo|bhej do|bhej dijiye|send karo|do)|लिंक (?:भेजो|भेज दो|भेज दीजिए|भेजिए)|link anuppunga|லிங்க் அனுப்புங்க(?:ள்)?"),
    RTO: rx("(?:cancel|return)(?: it| this| (?:the|my|this) (?:order|parcel|delivery))?|take(?: it| this)? back(?: (?:the|my) (?:order|parcel))?|le (?:jao|jaiye|jaiyega)|रद्द|कैंसल|रिटर्न|ले (?:जाओ|जाइए)",
            "(?:கேன்சல்|ரிட்டர்ன்|ரத்து|எடுத்துட்டு போ)[^ ]*"),  # not "send it back": to us, or to them again? That needs a yes in front
}
NOW_FINE = re.compile(r"\b(?:now|ab|abhi) (?=(?:it is |is |ye |yeh |sab |hai )*(?:correct|right|fine|ok|okay|good|perfect|sahi|theek))|(?:अब|अभी) (?=(?:ये |यह |सब )*(?:सही|ठीक))", re.I)

# Polite or everyday words around a yes that change nothing: thanks, "I'm sure".
SAID_ANYWAY = re.compile(r"\b(?:i'?m sure|i am sure|thank(?:s| you)(?: (?:very|so) much)?(?: for (?:your|the) help)?)\b", re.I)
# "I will be at home" agrees to a visit or a new address. It is never a yes to sending the order back.
AT_HOME = re.compile(r"(?<!\w)(?:(?:i|he|she|we) will be (?:there|at home|home)|i am (?:available|at home|home)|i want it|don'?t be late|that time is fine|(?:please )?(?:confirm the booking|book the slot)|see you then"
                     r"|(?:main )?(?:ghar (?:pe |par )?(?:hi )?)?(?:rahunga|rahungi|hu|hoon)|मैं घर पर (?:रहूँगा|रहूँगी)|i will pay now|upi se|online karunga)(?!\w)", re.I)
# To an address: "yes please update". Not "yes update the pincode", which corrects it.
UPDATE_IT = re.compile(r"^\S+ (?:please )?update(?: it| kar ?do| karo)?(?: please)?$")

FRIENDLY = re.compile("[\U0001F600-\U0001F601\U0001F603-\U0001F60E\U0001F617-\U0001F61D\U0001F638-\U0001F63D\U0001F642\U0001F64B-\U0001F64C\U0001F64F\u2764\ufe0f\U0001F3FB-\U0001F3FF\U0001F44F]")  # says nothing by itself
JOKING = re.compile("[\U0001F600-\U0001F64F\U0001F923\U0001F92C\U0001F644]|\\b(?:ha ?){2,}\\b|\\bhe ?he|\\blol\\b|^y(?:eah|a|ea),? right\\W*$|(?<!\\w)(?:ho sak\\w+|हो सक[^ ]+)", re.I)  # laughing, angry, sarcastic: ask again
IS_QUESTION = re.compile(r"(?:is|are|was|did|does|has|can|will|would|could|should|kya|क्या) ", re.I)

NO_WORDS = set("no nahi naa mat illa never नहीं मत இல்லை நோ 👎 ❌".split())
NO_FILLER = YES_FILLER - {"kar", "do", "karo", "kijiye", "go", "ahead", "all", "कर", "दो", "कीजिए"} | set("ji yaar bro madam mam जी भाई thanks anna akka da pa nga i".split())


def _words(text: str) -> list[str]:
    text = re.sub(r"([👍👌✅🆗👎❌])", r" \1 ", FRIENDLY.sub(" ", text.lower()))
    return re.sub(r"[.,!।\-]", " ", re.sub(r"([a-z])\1{2,}", r"\1", text)).split()  # yesss, haaan


# "aana" is "come" in Hindi, and "but" in Tamil. "Ok send me the pincode" asks for something.
NOT_THE_ANSWER = re.compile(r"\b(?:seri|aama|sari)\b.*\baana\b|(?:send|give|tell)(?: me)?(?: the| your)? (?:number|pincode|address|landmark)"
                            r"|(?:number|pincode|address|pata|landmark) (?:do|de do|dedo|bhejo|bhej do|batao|dijiye)\b"
                            r"|(?:will|'ll|let me) confirm\b|\bconfirm (?:kar ?(?:dunga|dungi|unga|ungi|ke)|dunga|dungi)\b", re.I)  # "ok I will confirm tomorrow"
# "Ok, I will send the correct address": the one on the screen is not it.
SENDS_ANOTHER = re.compile(r"(?:will|'ll|let me) (?:send|share|give|tell|type|write|update|change|correct)\b|\b(?:dunga|dungi|doonga|doongi|bhejta|bhejti|bhejunga|bhejungi)\b|दूँगा|दूंगा|दूँगी|दूंगी|भेजता|भेजती", re.I)


def is_yes(text: str, question: str | None = None) -> bool:
    """Every word must be a yes-word or filler, so "yes but evening" never counts as a yes. Nor does "yes?".

    A return cannot be undone. "Yes, I will take it" and "yes, the parcel please" want the parcel, so there only plain words may stand next to a yes.
    """
    text = re.sub(r"\bwhy not\b", " ", NOW_FINE.sub("", usual(text)), flags=re.I)
    text = SAID_ANYWAY.sub(" ", text)
    if question != RTO:
        text = AT_HOME.sub(" ", text)
    elif begins_with_yes(text):  # "haan bhej do wapas". Without the yes it may mean: send it to me again
        text = re.sub(r"\bwapas bhej (?:do|dijiye|dena)\b|\bbhej (?:do|dijiye|dena) wapas\b", " ", text)
    if "?" in text or IS_QUESTION.match(text) or NOT_THE_ANSWER.search(text) or JOKING.search(FRIENDLY.sub(" ", text)):
        return False
    if question == ADDRESS and (SENDS_ANOTHER.search(text) or begins_with_yes(text) and UPDATE_IT.match(" ".join(_words(text)))):
        return not SENDS_ANOTHER.search(text)
    if question in DO_IT and DO_IT[question].search(text):
        around = PLAIN if question == RTO else PLAIN | FILLER
        return all(w in YES_WORDS or w in around or w in ALSO[question] for w in _words(DO_IT[question].sub(" ", text)))
    words = _words(text)
    if question == RTO and set(words) <= {"ji", "jee", "जी"}:  # may only mean "I am listening"
        return False
    clear = any(w in YES_WORDS for w in words) or YES_PHRASES.search(" ".join(words))
    around = PLAIN if question == RTO else FILLER | ALSO[question]
    return bool(clear) and all(w in YES_WORDS or w in around for w in words)


def is_no(text: str) -> bool:
    """A bare no: "nahi bhai". Not "not today", "nahi mila" or "no messages": there the no belongs to something else."""
    words = _words(usual(text))
    return any(w in NO_WORDS for w in words) and all(w in NO_WORDS or w in NO_FILLER for w in words)


def begins_with_yes(text: str) -> bool:
    """"Yes, ..." and "That's right, ..."."""
    text = re.sub(r"^(?:that is|it is) ", "", re.sub(r"[.,!।]", " ", usual(clean(text)).lower()).strip())
    return any(word in YES_WORDS for word in text.split()[:1])


# What may stand next to a yes that repeats our question, once the day and the time are taken out. Anything else, and we ask again.
AND_THEN = set("my on at in for by around and any time anytime ko me mein ke aur को में के और la le ku மற்றும் வாருங்கள் வாருங்க".split())
SEND_BACK = rx(r"(?:i )?(?:do not|dont|don't) (?:want|need) (?:it|this)|nahi chahiye|नहीं चाहिए|to (?:the )?(?:sender|seller|shop|company)"
               r"|send|return|take|cancel|back|bhej|bhejo|le|jao|jaiye|kar|dijiye|kijiye|wapas|दीजिए|भेज|भेजो|ले|जाओ|जाइए|वापस|रद्द|कैंसल|रिटर्न",
               "(?:திருப்பி|அனுப்பு|எடுத்து|ரத்து|கேன்சல்|ரிட்டர்ன்|வேண்டாம்|vendam|thiruppi|anuppu)[^ ]*")
def agrees(text: str, u, question: str, day, slot) -> bool:
    """A yes that repeats the question: "Yes, please send it back", "Haan, link bhej dijiye".

    It counts only if it says yes and nothing else, and names no other day, time or address.
    "Yes, and come tomorrow" to an address: the address is agreed, and the day is what we ask about next.
    """
    text, besides = SAID_ANYWAY.sub(" ", usual(clean(text))), SAID_ANYWAY.sub(" ", u.besides)
    if question == RTO:
        besides = SEND_BACK.sub(" ", text)
    elif question in DO_IT:
        besides = DO_IT[question].sub(" ", besides)
    harmless = (PLAIN if question == RTO else FILLER | ALSO[question] | AND_THEN) | YES_WORDS
    repeats = u.intent == question and u.day in (None, day) and u.slot in (None, slot) and not u.another_time
    goes_on = question == ADDRESS and u.intent == REATTEMPT and (u.day or u.slot)
    says_yes = begins_with_yes(text) or question == REATTEMPT and any(word in YES_WORDS for word in _words(besides))  # "tomorrow evening is fine"
    return bool(says_yes and (repeats or goes_on) and (not u.no or question == RTO) and not u.address and "?" not in text and not NOT_THE_ANSWER.search(text)
                and not (question == ADDRESS and SENDS_ANOTHER.search(text))
                and all(word in harmless for word in _words(besides)) and not JOKING.search(FRIENDLY.sub(" ", text)))
