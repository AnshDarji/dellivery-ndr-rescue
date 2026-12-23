"""What counts as a clear yes? Nothing is saved without one.

Every word must be a yes or add nothing, so "yes but evening" is not a yes. What adds nothing depends on the question:
"ok send it" agrees to a delivery, but not to sending the order back.
"""

import re

from .spelling import clean, rx, usual

YES_WORDS = set("yes yeah yeh yep yup ya yea yeap yess y k kk ok okay okey okk oki okie sure correct confirm confirmed right done perfect great fine good absolutely agreed exactly certainly indeed "
                "definitely proceed haan han ha haanji hanji hnji ji jee sahi theek thik thk tik pakka bilkul zaroor chalega "
                "हाँ हां हा जी सही ठीक बिल्कुल पक्का कन्फर्म ओके जरूर चलेगा "
                "ஆம் ஆமாம் ஆமா ஆமாங்க சரி சரிங்க சரிதான் அதுதான் அதேதான் சரியாக ஓகே ஓகேங்க உறுதி கன்ஃபார்ம் aam aama sari seri 👍 👌 ✅ 🆗".split())
YES_PHRASES = re.compile(r"go ahead|do it|book it|please book|sounds good|that works|works for me|all good|i (?:confirm|agree|accept)|(?:book |confirm )?kar ?do|(?:बुक |कन्फर्म )?कर दो|பண்ணுங்க|pannunga|pannidunga")
YES_FILLER = set("it is that this all good please thanks thank you hai kar do karo kijiye go ahead है कर दो कीजिए धन्यवाद நன்றி நன்றிங்க nandri nandringa romba ரொம்ப so very much a lot bahut बहुत bhai bhaiya sir anna akka dhanyavaad dhanyavad dhanyawad shukriya शुक्रिया".split())
# These add nothing to a yes: "ok book it bro", "ஆமா பண்ணுங்க".
FILLER = YES_FILLER | set("bro yaar da pa thing sounds works for me book done accha acha achha a lot of course same i agree accept madam mam boss dear anna akka thambi "
                          "would will be suits suit nice ye yeh yahi wahi यही वही mera meri sakte sakta hain ho beta uncle aunty didi baba looks look very much so the order parcel "
                          "dhanyavaad dhanyavad dhanyawad shukriya bahut बेटा दीदी अंकल मैडम करो भाई जी अच्छा बहुत शुक्रिया यह बुक "
                          "பண்ணலாம் செய்யலாம் pannalam pannungal பண்ணுங்கள் செய்யுங்கள் உள்ளது இந்த பண்ணுங்க பண்ணிடுங்க பா pannunga pannidunga nga".split())
DELIVER = set("send deliver come bring kardo bhej bhejo bhejna bhejiye bhejiyega dijiye dena dedo aana aao aaiye aaiyega aa jao jana lana le laiye rahega cash ready dunga dungi de "
              "भेजो भेजिए भेजिये भेजना भेज दीजिए दे देना आना आओ आइए आइये ले लाना anuppungal anuppunga anupunga anuppalam vaanga varalam va kudunga kondu "
              "அனுப்பலாம் அனுப்புங்கள் அனுப்புங்க வாங்க வரலாம் கொண்டு குடுங்க கொடுங்க link".split())
TAKE_BACK = set("cancel return back send take wapas le jao jaiye jaiyega bhej dijiye bhejo वापस रद्द कैंसल ले जाओ जाइए भेज दीजिए रिटर्न திருப்பி அனுப்புங்க எடுத்துக்கோங்க கேன்சல் ரிட்டர்ன் anuppunga eduthukonga".split())
WHERE = set("address pata पता முகவரி சரிதான் number pincode landmark same".split())
REATTEMPT, ADDRESS, PREPAID, RTO = "reattempt", "address_update", "prepaid", "rto"
ALSO = {REATTEMPT: DELIVER, PREPAID: DELIVER | {"online", "pay"}, RTO: TAKE_BACK, ADDRESS: WHERE | DELIVER, None: DELIVER | WHERE | {"jao", "jaiye"}}
BACK = rx("back|cancel|return|wapas|le (?:jao|jaiye|jaiyega)|वापस|रद्द|कैंसल|रिटर्न|ले (?:जाओ|जाइए)", "திருப்பி|கேன்சல்|ரிட்டர்ன்|எடுத்து|edu(?:th|tt)")
SEND = rx("send|bhej\\w*|dijiye|(?:kar|bhej) do|भेज[^ ]*", "anup|அனுப்ப")  # to you, or back? Only a return cannot be undone, so there we ask again
NOW_FINE = re.compile(r"\b(?:now|ab|abhi) (?=(?:it is |is |ye |yeh |sab |hai )*(?:correct|right|fine|ok|okay|good|perfect|sahi|theek))|(?:अब|अभी) (?=(?:ये |यह |सब )*(?:सही|ठीक))", re.I)

FRIENDLY = re.compile("[\U0001F600-\U0001F601\U0001F603-\U0001F60E\U0001F617-\U0001F61D\U0001F638-\U0001F63D\U0001F642-\U0001F643\U0001F64B-\U0001F64C\U0001F64F\u2764\ufe0f\U0001F3FB-\U0001F3FF\U0001F44F]")  # says nothing by itself
JOKING = re.compile("[\U0001F600-\U0001F64F\U0001F923\U0001F92C\U0001F644]|\\b(?:ha ?){2,}\\b|\\bhe ?he|\\blol\\b|^yeah,? right\\W*$", re.I)  # laughing, angry, sarcastic: ask again
IS_QUESTION = re.compile(r"(?:is|are|was|did|does|has|can|will|would|could|should|kya|क्या) ", re.I)

NO_WORDS = set("no nahi naa mat illa never नहीं मत இல்லை நோ 👎 ❌".split())
NO_FILLER = YES_FILLER - {"kar", "do", "karo", "kijiye", "go", "ahead", "all", "कर", "दो", "कीजिए"} | set("ji yaar bro madam mam जी भाई thanks anna akka da pa nga i".split())


def _words(text: str) -> list[str]:
    text = re.sub(r"([👍👌✅🆗👎❌])", r" \1 ", FRIENDLY.sub(" ", text.lower()))
    return re.sub(r"[.,!।\-]", " ", re.sub(r"([a-z])\1{2,}", r"\1", text)).split()  # yesss, haaan


def is_yes(text: str, question: str | None = None) -> bool:
    """Every word must be a yes-word or filler, so "yes but evening" never counts as a yes. Nor does "yes?"."""
    text = NOW_FINE.sub("", usual(text))
    if "?" in text or IS_QUESTION.match(text) or JOKING.search(FRIENDLY.sub(" ", text)):
        return False
    if question == RTO and SEND.search(text) and not BACK.search(text):
        return False
    words = _words(text)
    clear = any(w in YES_WORDS for w in words) or YES_PHRASES.search(" ".join(words))
    return bool(clear) and all(w in YES_WORDS or w in FILLER or w in ALSO[question] for w in words)


def is_no(text: str) -> bool:
    """A bare no: "nahi bhai". Not "not today", "nahi mila" or "no messages": there the no belongs to something else."""
    words = _words(usual(text))
    return any(w in NO_WORDS for w in words) and all(w in NO_WORDS or w in NO_FILLER for w in words)


def begins_with_yes(text: str) -> bool:
    """"Yes, ..." and "That's right, ..."."""
    text = re.sub(r"^(?:that is|it is) ", "", re.sub(r"[.,!।]", " ", usual(clean(text)).lower()).strip())
    return any(word in YES_WORDS for word in text.split()[:1])


BUT = rx("but|instead|actually|wait|change|except|unless|if|later|first|only|before|hold on|lekin|magar|par|ruko|ruk|baad|pehle|agar|now|right now"
         "|लेकिन|मगर|पर|रुको|रुकिए|अगर|बाद में|पहले", "ஆனா|பிறகு|முதல்ல|இரு|மாற்ற")


def agrees(text: str, u, question: str, day, slot) -> bool:
    """A yes that repeats the question: "Yes, please send it back", "Haan, link bhej dijiye".

    It counts only if it begins with a yes, says nothing else, and names no other day, time or address.
    """
    text = usual(clean(text))
    return bool(begins_with_yes(text) and u.intent == question and (not u.no or question == RTO) and not u.address
                and "?" not in text and not BUT.search(text) and not JOKING.search(FRIENDLY.sub(" ", text))
                and u.day in (None, day) and u.slot in (None, slot))
