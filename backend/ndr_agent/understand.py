"""What does one customer message mean? English, Hinglish, Hindi and Tamil.

The message is read in layers. Each layer takes out the words it has understood, so they cannot mean something else
later on: the "no" in "no need to call" does not turn down the parcel.

This only reads; engine.py decides what to do. Conflicting meanings give no intent, so the customer is asked instead
of guessed at. `Understanding` is also the form in which the AI's reading arrives.
"""

import datetime as dt
import re
from dataclasses import dataclass, field, replace

from .address import PLACE, Address, parse_address
from .spelling import LETTER, clean, rx, usual
from .when import When, read_when, without_times
from .yes import ADDRESS, FRIENDLY, PREPAID, REATTEMPT, RTO, YES_FILLER, YES_WORDS, is_yes

OPT_OUT, ABUSE, PRICE, HUMAN, WHO = "opt_out", "abuse", "price", "human", "who"
CALL_FIRST, NEIGHBOUR, GUARD = "call_first", "neighbour", "guard"  # what the rider should know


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
    refused: list[str] = field(default_factory=list)  # what the rider should not do: "don't leave it with the guard"
    sent_otp: bool = False  # they typed a one-time password. We never ask for one
    not_then: set = field(default_factory=set)  # days and times that do not suit
    days: int = 0  # how many different days were named
    any_time: bool = False  # "any time is fine"
    too_far: bool = False  # "next week": later than we can book
    another_time: bool = False  # "next week", "some other day", "morning or evening": not one time that we can book
    besides: str = ""  # what they wrote apart from a day, a time and requests for the rider. Stays in memory
    greets: bool = False  # nothing but a hello
    asks: list[str] = field(default_factory=list)  # fair questions, by the name of the sentence that answers them
    not_ready: bool = False  # "wait", "let me ask my wife"
    complains: bool = False  # "the same drama every day": a sorry, not "I can only help with"
    somebody_there: bool = False  # "my brother will be at home"
    away: bool = False  # not there now, or back on a later day
    by_name: bool = False  # the day was said as a weekday: "Monday"
    asks_when: bool = False  # "where is my parcel?"
    refuses: bool = False  # some "no" or "stop" is left that is not about a day, a call or money
    also_wants: bool = False  # next to a STOP: "no messages, just bring it tomorrow". The team should see that


# --- STOP ---
_MSG = r"(?:message|messaging|texting|whatsapp|notifications?|spam\w*)"
_BETWEEN = (r"(?: (?:send|sending|want|to|get|receive|receiving|call|or|and|me|us|with|all|any|anymore|these|those|this|that|your|the|such|so|many|more|further|please|nonsense|useless|stupid"
            r"|auto\w*|delivery|promotional|of|on)){0,6}")
_NOT_STOP = r"(?<!not )(?<!never )(?<!cannot )(?<!mat )"
NO_MESSAGES = rx(
    rf"(?:do not|never|no need to|{_NOT_STOP}stop|quit|no more|enough){_BETWEEN} {_MSG}|no(?: more)? {_MSG}(?!(?: or \w+)? (?:came|received|yet|from|nahi|mat))"
    rf"|(?:do not|never|{_NOT_STOP}stop|quit|no need to)(?: (?:please|even|ever|try to|you|dare|to)){{0,2}} (?:contact|spam|ping|write to)\w*"
    r"|leave me(?: alone|$|(?= *[.,!]))|unsubscribe|opt(?: me)? ?out|dnd|(?:remove|delete|erase|take|block) (?:me|my (?:number|no|contact|name)|this number)(?: (?:off|out|from|of|in) .*)?"
    r"|(?:message|whatsapp)(?: (?!aaya|mila|band)\w+){0,2} (?:band(?! (?:mat|nahi|na))|mat (?:kar|bhej|kij|do|dena|de)\w*|nahi (?:chahiye|karna|bhejna|karo|bhejo|karein))|message(?: (?!mat|nahi)\w+){0,6} (?:band karo|band kar do|stop)$"
    r"|बंद (?:करो|करें|कीजिए|कर दो)(?: (?:ये|यह|सब|सारे|अब|अपने)){0,3} मैसेज"
    r"|band (?:karo|kar do|karein|kijiye|kariye|kar|kare)(?: (?:ye|yeh|sab|saare|sare|faltu|bakwas|apne|mujhe|bhejna|karna)){0,3} message"
    r"|contact(?: \w+)? mat (?:kar|kij)\w*|number (?:\w+ )?(?:hata|nikal|delete|remove|mita)\w*|list se (?:hata|nikal)\w*"
    r"|(?:मैसेज|संदेश)(?: (?!बंद)[^ ]+){0,2} (?:बंद(?! (?:मत|ना|नहीं|न))|मत (?:कर|भेज|कीजिए|दे|दो)[^ ]*|नहीं (?:चाहिए|करना|भेजना|करें|भेजें))"
    r"|संपर्क मत (?:कर|कीजिए)[^ ]*|(?:नंबर|नम्बर) (?:हटा|निकाल|डिलीट)[^ ]*",
    r"(?:message|whatsapp|மெசேஜ|செய்தி|குறுஞ்செய்தி)[^ ]*(?: [^ ]+){0,2} (?:vendam|niruth\w*|nirutha\w*|stop|வேண்டாம்|நிறுத்து[^ ]*|ஸ்டாப்)")
STOP = rx(r"stop|optout|band (?:karo|kar do|karein|kariye|kijiye|kar)|bas karo|bas kijiye|स्टॉप|बंद (?:करो|कर दो|करें|कीजिए)|बस करो|ஸ்டாப்", r"niruth(?!a vendam)\w*|நிறுத்(?!த வேண்டாம்)[^ ]*")
HOLD_ON = rx("roko|रोको")  # a STOP only when it is the whole message: "roko, main neeche aa raha hoon"
# Around a STOP these add nothing. Any other word, and something else is to be stopped: "stop the return", "bus stop".
AROUND_STOP = set("it is this that now please ok okay bro sir yaar yar bhai bhaiya all everything immediately i said just ji abhi sab ye yeh kar karo do kijiye karein kariye pannunga pannu panna enough sending "
                  "bhejna भेजना करो कर दो कीजिए करें ये यह सब अब अभी ab message messages and thanks thank you hello hi me us calling mujhe मुझे कृपया प्लीज भाई जी saar anna madam mam thx inimel இனிமேல் mel".split())
AUTO_REPLIES = rx(r"stop (?:sending |with )?(?:me )?(?:these |this |your |the )?(?:auto\w*|otto|bot|robot|machine)(?: (?:reply|replies|answers?|responses?|bot|system))?(?! (?:message|whatsapp))")  # wants a person, not silence
NO_CALLS = rx(
    r"(?:do not|never|stop|no need (?:to|for|of)|no need|no|without|not need(?: to| a| any)?)(?: (?:please|even|ever|me|any|more|a|to)){0,2} (?:call|calls|calling|phone|phoning|ring|ringing)(?: me| us)?(?: again| please| anymore| now| today)*(?! (?:came|received|from|yet|nahi))"
    r"|(?:call|calls|phone)(?: \w+)? mat (?:kar|kij|do|dena|lag)\w*|(?:call|phone)(?: (?:ki|karne|ka|bhi|koi)){0,3} (?:zarurat )?nahi(?: (?:chahiye|karna|karo|karein))|(?:call|phone) (?:karne )?ki zarurat nahi"
    r"|(?:कॉल|फोन)(?: [^ ]+)? मत (?:कर|कीजिए|दे)[^ ]*|(?:कॉल|फोन) (?:करने )?की जरूरत नहीं|(?:कॉल|फोन) नहीं (?:चाहिए|करना)", r"(?:call|phone|கால்|போன்)[^ ]* (?:panna |பண்ண |வர )?(?:vendam|வேண்டாம்)")
NO_NEED = rx(r"(?:no|not) need(?!.* (?:again|anymore|any more))|zarurat nahi|जरूरत नहीं")  # "no need to call" is polite. "Do not call me" is a demand


IN_PEACE = rx(  # "stop bothering me": a STOP too, but next to an insult the chat is closed politely
    rf"(?:do not|never|{_NOT_STOP}stop|quit|no need to)(?: (?:please|even|ever|try to|you|dare|to)){{0,2}} (?:disturb|bother|harass|irritat|annoy)\w*|(?:pareshan|pareshaan|tang|disturb|irritate|bother)(?: \w+)? mat (?:kar|kij)\w*"
    r"|(?:परेशान|तंग|डिस्टर्ब) मत (?:कर|कीजिए)[^ ]*", r"(?:thollai|torture|disturb|th?ondh?a?ra?vu|தொல்லை|தொந்தரவு|டிஸ்டர்ப்)(?: [^ ]+)?(?: [^ ]+)? (?:vendam|வேண்டாம்)")


def _only(allowed: set, text: str) -> bool:
    return all(word in allowed for word in re.sub(r"[.,!?।]", " ", text.lower()).split())


CALL_TIMES = re.compile(NO_CALLS.pattern + r"(?: (?:at night|at work|in the \w+|(?:after|before) \d+(?: ?[ap]m)?|during \w+))?", re.I)  # "don't call me at night"


def is_opt_out(raw: str, question: str | None = None) -> bool:
    """`question`: while a booking waits for a yes, "roko" means hold on, not silence."""
    text = AUTO_REPLIES.sub(" ", usual(clean(raw)))
    if NO_MESSAGES.search(text) or IN_PEACE.search(text) and not ABUSE_RX.search(text) or not question and HOLD_ON.search(text) and _only(AROUND_STOP, HOLD_ON.sub(" ", text)):
        return True
    if NO_CALLS.search(text) and not NO_NEED.search(text) and _only(AROUND_STOP, NO_CALLS.sub(" ", text)):  # nothing but "stop calling me": they want to be left alone
        return True
    # "STOP. I do not want this": one part of the message that says only stop is enough.
    return any(STOP.search(part) and _only(AROUND_STOP, STOP.sub(" ", part)) for part in re.split(r"[.,!?।\n]| - ", FRIENDLY.sub(" ", text)))


# --- words that must not be mistaken for something else ---
POLITE = rx(  # a "no" that turns nothing down, a "morning" that is no time
    r"good (?:morning|afternoon|evening|night|day)|happy (?:new year|christmas|diwali)|no (?:problem|prob|issues?|worries|worry|tension|doubt)|koi (?:dikkat|problem|baat|issue|tension|pareshani) nahi"
    r"|shubh \w+|शुभ [^ ]+|कोई (?:दिक्कत|बात|परेशानी|प्रॉब्लम) नहीं", "பிரச்சனை இல்லை|prach?ana(?:i|ye)? illa|parava ?(?:illa|yilla)|பரவாயில்ல|[^ ]+ வணக்கம்")
_OTP = r"(?:otp|one time password|ओटीपी|ஓடிபி)"
OTP_SENT = re.compile(rf"(?<!no ){_OTP}[ :,-]*(?:(?:is|hai|number|code|है)[ :,-]+)?\d[\d ]{{2,11}}\d(?!\d)|(?<!\d)\d{{4,8}} (?:(?:is|hai|ye|है) (?:mera |मेरा |my |the )*{_OTP}|{_OTP}[ .!]*$)", re.I)
OTP_TALK = re.compile(rf"(?:no |what is (?:the |an )?)?{_OTP}(?: (?:nahi|not|did not|never|नहीं)(?: \w+)?)?", re.I)  # about an OTP, so never part of an address
_THING = (r"(?:refunds?|discounts?|offers?|coupons?|cashback|money|paisa|paise|cash|cod|cash on delivery|delay|online payment|online pay|online|payment|upi|gpay|g pay|google pay|phonepe|phone pe|paytm|payment link|link|card|app|bots?|robot|machine|computer|help|bill|bag"
          r"|रिफंड|डिस्काउंट|छूट|पैसे|पैसा|ऑनलाइन पेमेंट|ऑनलाइन भुगतान|ऑनलाइन|यूपीआई|जीपे|फोनपे|पेटीएम|लिंक|कार्ड|मशीन|रोबोट|देरी|மெஷின்|கம்ப்யூட்டர்|ரோபோ|பாட்|ரீஃபண்ட்|டிஸ்கவுண்ட்|ஆன்லைன்[^ ]*|யுபிஐ|ஜிபே|லிங்க்)")
NOT_THE_PARCEL = rx(  # something else is turned down: "refund nahi chahiye, parcel chahiye"
    rf"(?:no need|do not need|do not want|will not|cannot|do not|no|not|without|bina|forget|बिना)(?: (?:to|for|of|any|a|the|your|more|extra|by|pay|do|make|use|have|through|via|about|want)){{0,4}} {_THING}(?: payment| pay)?"
    rf"|{_THING}(?: (?:bhi|ka|ki|ke|koi|se|is|से))? (?:nahi|नहीं|mat|मत|na|not)(?: (?:chahiye|lena|karna|karunga|karungi|karenge|required|needed|hai|चाहिए|लेना|करना|है))?|{_THING}(?: ki| की)? (?:zarurat|जरूरत) (?:nahi|नहीं)"
    rf"|{_THING}(?: kitta| la| oda)? (?:vendam|வேண்டாம்|thevai ?illa|தேவையில்லை|illa|இல்லை)")
NO_MACHINE = rx(  # wants a person
    r"(?:bot|machine|computer|robot|मशीन|कंप्यूटर|रोबोट) (?:se |से )?(?:nahi|नहीं|vendam)|(?:no|not) (?:a |the )?(?:bot|machine|computer|robot)"
    r"|(?:insaan|insan|इंसान|human|agent|person) (?:se|से|kitta|kooda|kuda|oda)|(?:manushan\w*|aal|aalu) (?:kooda|kuda|kitta)",
    "(?:கம்ப்யூட்டர்|மெஷின்|ரோபோ|பாட்) வேண்டாம்|மனுஷங்க|ஆளோட|ஆளிடம்|ஆளுங்க கிட்ட")

# --- requests for the rider. Only these three, and only as codes: the courier never gets the customer's own words, which could hold a name or a number ---
_DO_NOT = re.compile(  # but "if I am not there, leave it with the guard" is a request
    r"\b(?:do not|does not|never|not|did not|without|no need|need not)(?: (?:you|ever|even|please|to|just|ask|want|wish|them|him|rider))* $", re.I)
_A_STORY = re.compile(r"\b(?:he|she|they|rider|boy|guy|why|did)\b[^.,?!]{0,14}$", re.I)  # "the boy did not call me": neither a wish nor a refusal
WITHOUT = rx("bina|बिना")  # "do not come without a call" asks for one
_NOT = "nahi|mat|not|vendam|diya|diye|kiya|gaya|tha|नहीं|मत|दिया|किया|था|last time"  # refused, or already past
_REFUSED_INSIDE, _REFUSED_AFTER = rx(rf"na|ना|{_NOT}", "வேண்டாம்|வில்லை"), rx(_NOT, "வேண்டாம்|வில்லை")  # "de do na" at the end is a "please"
_DO = r"(?: (?:ek baar )?(?:kar|karna|karke|karo|kijiye|karein|dena|do|dijiye|dijiyega|dein|jaana|jana)(?: (?:lena|dena|do|dijiye|dijiyega|jaana|jana))?)?"
_DO_HI = r"(?: (?:कर|करना|करके|करो|कीजिए|करें|देना|दो|दीजिए|दें|जाना)(?: (?:लेना|देना|दो|दीजिए|जाना))?)?"
_ONCE = r"(?:ek baar |ek |zaroor |hi )?"
_ARRIVE = r"(?:you |the rider |he )?(?:come|comes|coming|reach|reaches|reaching|arrive|arrives|arriving|are|get|deliver|delivering|delivery|start|starting|here|there|near)(?: here| there| home| the gate| gate(?: \d+)?| down| near)?"
_WHO = r"(?: (?:bhaiya|bhai|sahab|saab|ji|uncle|aunty|aunti|anna|akka|wale|wala|वाले|अंकल|आंटी|भैया|साहब|जी))?"
_GIVE = r"(?:(?:mat|na|nahi) )?(?:de|chh?odna|rakhna|chhod|chod|rakh|pakda|thama|dedo|dedena|dena|dijiye|saunp)"
_GIVE_HI = r"(?:(?:मत|ना|न|नहीं) )?(?:दे|छोडना|रखना|छोड|रख|दीजिए|देना)"
REQUESTS = {
    CALL_FIRST: rx(
        rf"(?:please )?(?:ask (?:the |your )?(?:rider|boy|driver|delivery boy|delivery guy) to )?(?:call|phone|ring|contact)(?: me| us)?(?: once| up)?(?: (?:first|\d+ min\w* (?:before|earlier)(?: {_ARRIVE})?|before(?: (?:coming|delivery|\d+ min\w*|{_ARRIVE}))?|(?:when|once|after|as soon as) {_ARRIVE}|on (?:arrival|reaching|coming)(?: (?:the )?gate(?: \d+)?)?|from (?:the )?gate(?: \d+)?))"
        rf"|(?:stop|come|reach|wait) (?:at |to )?(?:the )?gate(?: \d+)?(?: and| then)? (?:call|phone|ring)(?: me)?"
        rf"|(?:ask|tell) (?:the |your )?(?:rider|boy|driver|delivery boy|delivery guy) to (?:call|phone|ring)(?: me)?"
        rf"|(?:call|phone)(?: \w+)? before (?:coming|delivery|{_ARRIVE})|(?:call|phone)(?: me)?(?=(?: \w+){{1,3}} (?:before|when you) (?:coming|come|reach|delivery))"
        rf"|(?:aane|aney|ane|nikalne|delivery) (?:se|ke) pehle {_ONCE}(?:call|phone){_DO}|(?:pahunch|pohoch|pahuch)\w* (?:kar |ke |par )?{_ONCE}(?:call|phone){_DO}|pehle {_ONCE}(?:call|phone){_DO}"
        rf"|(?:neeche |gate pe |ghar )?(?:aake|aakar|aa ?ke|aa ?kar|aane par|aane pe|jab (?:bhi )?(?:aao|aaye|aana|pahuncho|aaoge)(?: to| tab)?) {_ONCE}(?:call|phone){_DO}"
        rf"|(?:call|phone){_DO} (?:aane|nikalne|delivery) se pehle|(?:जब (?:आओ|आएं|पहुंचो)(?: तो| तब)?|आकर|आके|आने पर|नीचे आकर) (?:एक बार |एक )?(?:कॉल|फोन){_DO_HI}|(?:कॉल|फोन){_DO_HI} आने से पहले"
        rf"|(?:आने|निकलने|डिलीवरी) से पहले (?:एक बार |एक )?(?:कॉल|फोन){_DO_HI}|पहुँ?ं?च ?कर (?:कॉल|फोन){_DO_HI}|पहले (?:एक बार |एक )?(?:कॉल|फोन){_DO_HI}"
        r"|(?:call|phone) kar ?ke (?:hi )?(?:aa?na|aao|aaiye|aaiyega|lana|laana|le aana|bhejna|bhejo)|bina (?:call|phone|bataye)(?: (?:kiye|kare|kar|karke|ke))? (?:mat|nahi|na) (?:aana|aao|jana|jaana|bhejna)|(?:call|phone) zaroor kar\w*|(?:call|phone) kar ?ke$"
        r"|(?:call|phone) kar lena|with a (?:phone )?call|miss(?:ed)? call (?:kudu\w*|de\w*)|(?:ring|call) my phone(?: before \w+)?"
        r"|(?:कॉल|फोन) करके (?:ही )?(?:आना|आओ|आइए|आइएगा|लाना|ले आना|भेजना)|बिना (?:कॉल|फोन|बताए)(?: किए)? (?:मत|नहीं|ना) (?:आना|आओ)|(?:कॉल|फोन) कर लेना",
        r"(?:call|phone) pan+[ie]+t+u(?: (?:vaa?nga|vaa?|kondu)\w*)?|(?:call|phone) panni vaa?nga|munnadi(?:ye)? (?:oru )?(?:call|phone)(?: pan+u\w*)?|"
        r"(?:delivery boy )?var(?:a|um|r?a)?(?:dh?|th?|r?r?ath?)?\w*(?: ?munnadi\w*)? (?:oru )?(?:call|phone) pan+u\w*|vandh?(?:a|adhum|ona|u|uttu|udane)\w* (?:oru )?(?:call|phone) pan+u\w*|"
        "(?:கால்|போன்) பண்ணிட்டு (?:வா|வர|கொண்டு)[^ ]*(?: வா[^ ]*)?|கூப்பிட்டு வா[^ ]*|"
        "(?:வர்?ற?(?:துக்கு|வதற்கு|ும்போது|ும் ?போது|ப்ப|ும்)|வருவதற்கு|வரும்)[^ ]* ?(?:முன்[^ ]* )?(?:ஒரு )?(?:கால்|போன்|அழை|கூப்பிடு)[^ ]*(?: பண்ணு[^ ]*)?|வந்த?(?:ா|தும்|துட்டு|துடன்|வுடன்|ததும்|ுட்டு)[^ ]* (?:ஒரு )?(?:கால்|போன்|கூப்பிடு)[^ ]*(?: பண்ணு[^ ]*)?"),
    NEIGHBOUR: rx(
        r"(?:leave|give|drop|hand|keep|deliver)(?: it| this| the parcel| the order| parcel)?(?: over)? (?:with|to|at)(?: my| the| our| a| any| some)? (?:next door )?neighbou?r(?:s|'s)?(?: place| house)?"
        r"|(?:leave|give|drop|hand|keep|deliver)(?: it| this| the parcel| parcel)?(?: over)? (?:with|to|at)(?: my| the| our)?(?: \w+)? next door"
        r"|(?:leave|give|drop|keep)(?: it| the parcel| parcel)? next door|(?:my |the )?neighbou?rs? (?:will|can) (?:receive|take|collect)(?: it| the parcel)?"
        rf"|(?:padosi|pados|padosan|padoshi|bagal wale|bagal wali|bagal)(?: ke| ki| mein| me| wale)*(?: \w+)?{_WHO}(?: ghar)? ?(?:ko|ke paas|ke yahan?|ke ghar|mein|me)? ?{_GIVE}{_DO}"
        rf"|(?:पड़ोसी|पडोसी|पड़ोस|पडोस|बगल वाले)(?: [^ ]+)?{_WHO}(?: को| के पास| के यहाँ| में)? {_GIVE_HI}{_DO_HI}",
        r"(?:neighbou?r|pak+a(?:th|dh|t)+u ve+t+\w*|pak+a(?:th|dh|t)+u ve+(?:du|d)\w*)(?: (?:kitta|la))? k[ou]du\w*(?: vendam)?|"
        "(?:பக்கத்து|அண்டை) வீ[^ ]*(?: [^ ]+)?(?: கிட்ட)? (?:கொடு|குடு)[^ ]*(?: வேண்டாம்)?"),
    GUARD: rx(
        r"(?:leave|give|drop|hand|keep|deliver)(?: it| this| the parcel| the order| parcel)?(?: over)? (?:with|to|at|near)(?: my| the| our| a| any)? (?:security(?: guard| desk| gate)?|guard|watchman)"
        r"|(?:the )?(?:security(?: guard)?|guard|watchman) (?:will|can) (?:receive|take|collect)(?: it| the parcel)?"
        rf"|(?:security|guard|watchman|chowkidar)(?: guard| gate)?{_WHO} (?:ko|ke paas|par|pe) {_GIVE}{_DO}"
        rf"|(?:गार्ड|सिक्योरिटी|चौकीदार|वॉचमैन){_WHO} (?:को|के पास|पर) {_GIVE_HI}{_DO_HI}",
        r"(?:security|watchman|guard)(?: (?:anna|akka|uncle|aal))?(?: (?:kitta|la))? k[ou]du\w*(?: vendam)?|(?:செக்யூரிட்டி|செக்யூரிட்டி|வாட்ச்மேன்|காவலாளி)[^ ]*(?: கிட்ட)? (?:கொடு|குடு|வச்சி|வைச்சி)[^ ]*(?: வேண்டாம்)?"),
}

# --- complaints: the parcel never came ---
NOBODY_CAME = rx(
    r"nobody (?:has |ever |even )?(?:came|come|rang|called|visited|knocked|showed|turned up)|(?:never|did not) (?:even )?(?:came|come|called me|call me|ring|rang|visit|show up|showed up|knock)"
    r"|without (?:coming|calling|ringing|visiting)|i was (?:at )?home (?:all|the whole|whole|only|waiting)|fake (?:attempt|delivery(?! message)|remark|update)|(?:a|is|are|stop) (?:lie|lying)"
    r"|(?:rider|courier|delivery (?:boy|guy|wala|wale)|driver|banda|aadmi)(?: (?:bhi|to|toh|hi|ne))* nahi (?:aaya|aaye)|(?:rider|boy|guy|courier|usne|unhone)(?: ne)?(?: \w+)? nahi diya|(?:i|we) (?:have )?waited|waited (?:all|the whole|for)|(?:wait|intezaa?r) (?:kiya|kar raha)"
    r"|koi (?!nahi)(?:\w+ ){1,2}nahi aaya|koi (?:bhi )?nahi (?:aaya|aaye)|koi (?:bhi )?aaya (?:hi |bhi )?nahi|(?:call|phone) (?:bhi |tak |hi )*nahi (?:kiya|aaya|ki)"
    r"|(?:bell|ghanti) (?:bhi |tak )?nahi|bina (?:aaye|aye|aae|call|phone|bataye)|jhooth|jhoot|jhuth|jhut|not true|untrue|that is false"
    "|(?:राइडर|कूरियर|डिलीवरी (?:बॉय|वाला|वाले)|लड़का|आदमी)(?: (?:भी|तो|ही|ने))* नहीं (?:आया|आए|दिया)|नहीं दिया (?:उसने|उन्होंने|राइडर)|इंतजार किया|कोई (?!नहीं)(?:[^ ,.]+ ){1,2}नहीं (?:आया|आए)|कोई (?:भी )?नहीं (?:आया|आए)|कोई (?:भी )?आया (?:ही |भी )?नहीं|(?:फोन|कॉल) (?:भी |तक |ही )*नहीं (?:किया|आया)|घंटी (?:भी |तक )?नहीं|बिना (?:आए|आये|फोन|कॉल|बताए)|झूठ",
    "யாரும் (?:வரல|வராம)|yaarume? varama|(?:போன்|கால்) (?:பண்ணல|வரல)|பொய்(?! மெசேஜ்)|(?:yaarume?|rider|courier|delivery boy|ரைடர்|டெலிவரி பாய்) (?:varala|வரல)|(?:call|phone) (?:pannala|varala)")
NOT_GOT = rx(
    r"(?:not|never|did not|have not|has not|do not|nobody) (?:yet |even |been )?(?:have|get|got|gotten|receive|received|delivered|come|came|reached|arrived)|not yet|(?<!samajh )(?<!samajh me )(?<!samajh mein )nahi (?:mila|mili|aaya|pahuncha|hua|hui)|(?:hona|honi) (?:tha|thi)|(?:होना|होनी) (?:था|थी)|(?:mila|mili|aaya) (?:hi )?nahi"
    "|(?<!समझ )(?<!समझ में )नहीं (?:मिला|मिली|आया|पहुँचा|पहुंचा|हुआ|हुई)|(?:मिला|आया) (?:ही )?नहीं", "கிடைக்க(?:வில்லை|ல|வே)|வரல|kidaikkala|kidaikala|kidaikale|varala")

# --- sending the order back ---
_BACK = r"(?:cancel\w*|return\w*|rto|refus\w+|reject\w*|(?:send|sent|sending|take|took|taken|taking|bring|go|going|goes|gone)(?: (?:it|this|that|the|my|order|parcel|product)){0,2} back)"
_BACK_HI = r"(?:cancel|return|wapas|refuse|reject|mana)"
_ASKED = (r"(?: (?:ever|even|really|please|want to|need to|going to|trying to|wish to|have to|to|ask|asked|asking|tell|told|say|said|saying|let|request|requested|for|a|any|you|anyone|them|him|me"
          r"|want it|want it to|want this to|let it|let them|the|my|order|parcel|be|get|do|did|dare)){0,5}")
NOT_CANCELLED = rx(  # "I didn't cancel", "don't send it back": the opposite. Reading this wrong returns a parcel
    rf"(?:not|never|no need|stop){_ASKED} {_BACK}(?: (?:it|this|my order|the order|the parcel|anything))?|no (?:cancel\w*|return)(?! (?:it|this|the|my|order|please|kar))|cancel (?:the |this |my )?(?:return|cancellation|cancel request)"
    r"|(?:do not|never|mat) stop(?: \w+){0,2} (?:delivery|order|parcel)|(?:parcel|order|delivery|पार्सल|ऑर्डर) (?:mat|मत) (?:roko|rok\w*|रोको|रोकना)"
    rf"|{_BACK_HI} (?:karne |karna |bhejne )?(?:ko |ki |ke liye |karne )?(?:mat|nahi|na) (?:kar|kiya|karo|karna|karein|kijiye|chahiye|bhej|bola|kaha|boli)\w*|{_BACK_HI} (?:karne |bhejne )?ki zarurat nahi|{_BACK_HI} (?:mat|na|nahi(?= *(?:[.,!]|$)))"
    r"|(?:रद्द|कैंसल|वापस|मना|रिफ्यूज|रिटर्न) (?:करने (?:को |की )?)?(?:मत|नहीं|जरूरत नहीं) ?(?:कर|किया|कीजिए|भेज|चाहिए|बोला|कहा)?[^ .,!]*",
    r"(?:ரத்து|திருப்பி|கேன்சல்|ரிட்டர்ன்|cancel|return|thiruppi|thirupi)(?: [^ ]+)? (?:வேண்டாம்|vendam|பண்ணல|செய்யல|அனுப்பல|சொல்லல|pannala|anuppala|sollala)|(?:கேன்சல்|ரிட்டர்ன்|திருப்பி|ரத்து) வேண்டாம்"
    r"|மறுக்க(?:வில்லை|ல)|திருப்பி அனுப்பச் சொல்லல|(?:வேண்டாம்|வேணாம்|vendam)(?:னு|ன்னு| ?nu| endru)? ?(?:(?:naan|நான்) )?(?:சொல்லல|sollala)|(?:வேண்டாம்|vendam)(?:னு|ன்னு| ?nu)? (?:யார்|யாரு|yaaru?) (?:சொன்ன|sonn)[^ ]*|(?:yaaru?|யார்|யாரு) (?:sonn|சொன்ன)[^ ]* (?:vendam|வேண்டாம்|வேணாம்)(?: ?nu|னு)?|(?:refuse|மறுக்க|cancel) (?:pannala|பண்ணல)|vendam illa(?= ve)|வேண்டாம் இல்லை(?= வே)")
STILL_OPEN = rx("yet|still|abhi tak|abhi bhi|अभी तक|अभी भी", "இன்னும்|innum")  # "you have not cancelled it yet"
OTHERS = re.compile(r"\b(?:you|they|he|she|courier|rider|boy|guy|aap|aapne|usne|unhone|tumne)\b[^.,?!]{0,14}$", re.I)
OR_ELSE = rx(rf"(?:otherwise|or else|else|if not|nahi toh?|warna|varna|नहीं तो|वरना)(?!{LETTER})[^.!?]*", r"illana[^.!?]*|illati[^.!?]*|இல்லனா[^.!?]*|இல்லாட்டி[^.!?]*")  # "send it tomorrow, otherwise cancel": the wish comes first
TOO_FAR = rx(  # later than the days we can book
    r"(?:next|coming|agle|agli) (?:week|month|year|hafte|haftey|mahine|maheene|saal)|(?:1st|first|start|beginning|end) of (?:the |next |this )?(?:month|week|year)|month ?end|after (?:a|one|two|1|2|some|few) (?:weeks?|months?)|in (?:a|one|1|2|two) (?:weeks?|months?)"
    r"|(?:hafte|mahine|maheene) (?:ke )?baad|mahine ki (?:pehli|1|aakhri|last)\w*|(?:salary|tankhwah|pagar) (?:ke baad|aane|milne|after)|after (?:my )?salary"
    r"|(?:अगले|आने वाले) (?:हफ्ते|सप्ताह|महीने|साल)|(?:हफ्ते|महीने) (?:के )?बाद|महीने (?:की पहली|के आखिर|के अंत)|(?:सैलरी|तनख्वाह) (?:के बाद|मिलने|आने)", "अगले महीने|அடுத்த (?:வார|மாத|மாச)|adutha (?:va+ra|week|ma+[sdt]|month)|sambalam (?:vandh|ku)")
# Fair questions, each under the name of our sentence that answers it. They are no miss: we answer and go on where we were.
QUESTIONS = {
    "amount": rx(
        r"how much(?! (?:time|longer|more time|days?|off|less|discount|will you (?:reduce|cut)))|what(?: is| will be)? (?:the |my )?(?:total |order |bill )?(?:amount|price|bill|total|cost)|(?:amount|price|bill|total|rate) (?:kya|kitn[aei]|please|\?)"
        r"|(?:will|do|would|should) i (?:be charged|have to pay|need to pay|pay (?:any|extra))|(?:any|extra|cancellation|return|delivery) (?:charges?|fees?)|is it (?:cash on delivery|cod)|(?:cash on delivery|cod) (?:hai|ah|right|na)"
        r"|kitn[aei] (?:paisa|paise|rupa?y\w*|rupees?|cash|amount|dena|deni|dene|ka|ke|ki|hua|hai|lagega|lagenge|payment)|(?:paisa|paise|cash) kitn[aei]|kitna(?= *\W*$)|(?:paise|paisa|charges?) (?:bhi )?(?:lagenge|lagega|lagte|katenge|dene (?:honge|padenge)|dena (?:hoga|padega))"
        r"|कितन[ाेी] (?:पैसे|पैसा|रुपये|रुपए|कैश|का|के|की|देना|देने|देनी|हुआ|है|लगेगा|लगेंगे|पेमेंट)|(?:पैसे|पैसा|दाम|कीमत|बिल|अमाउंट) कितन[ाेी]|कितना(?= *\W*$)|(?:पैसे|पैसा|चार्ज) (?:लगेंगे|लगेगा|लगते|कटेंगे|देने होंगे|देना होगा)|कैश ऑन डिलीवरी है",
        "எவ்வளவு(?! (?:நேரம்|நாள்))|எத்தனை ரூபா|(?:பணம்|காசு) (?:கட்டணுமா|கொடுக்கணுமா|தரணுமா|கட்ட வேண்டுமா)|கேஷ் ஆன் டெலிவரியா|(?:kaasu|kasu|panam|cash) (?:kattan|kudu+k+an|tharan)uma|e(?:v+a?l+a?v?[ou]|vlo|vlow)(?! (?:neram|naal|mani))"),
    "exact_time": rx(
        r"(?:at |by )?what (?:exact )?(?:time|timing)(?! (?:is it|suits))|(?:exact|approx\w*|specific) (?:time|timing)|kitne baje|kis (?:time|samay|waqt)|(?:time|timing) (?:batao|bata do|bataiye|kya)|कितने बजे|किस (?:समय|टाइम|वक्त)",
        "எத்தன[ை]? மணி|எந்த (?:நேரம்|டைம்)|et+h?ana?i? mani|enna time|en(?:dh|th)a (?:time|neram)"),
    "cannot_arrange": rx(  # opening the box first, a card machine, the rider's number: we cannot settle that in a chat
        r"open (?:it|the (?:order|parcel|box|packet|package|product)|parcel|box|packet|package|pann?i|karke dekh\w*)|(?:check|see|inspect|try) (?:it |the \w+ |parcel |product )?before (?:i )?(?:pay|paying|payment|taking|buying)|khol ?(?:ke|kar) (?:dekh|check)\w*|(?:check|try) (?:karke|karne ke baad) (?:paise|pay|lunga|lungi)|(?:card|swipe|pos) machine"
        r"|(?:delivery|courier) (?:boy|guy|man|person|agent|partner)(?:'s| ka| oda)? (?:phone |contact |mobile )?(?:number|contact)|(?:rider|driver)(?:'s| ka)? (?:phone |contact |mobile )?(?:number|contact)|bring (?:some |the )?change|(?:chh?ut+[ae]|khul+[ae])(?= (?:le|lana|paise))"
        r"|(?:pay|payment) (?:half|in parts)|(?:half|aadha|part) payment|emi|खोल ?(?:के|कर) (?:देख|चेक)[^ ]*|(?:कार्ड|स्वाइप) मशीन|डिलीवरी (?:बॉय|वाले) का (?:फोन |मोबाइल )?नंबर|राइडर का नंबर|छुट्टे|आधा पेमेंट",
        "திறந்து பார்|(?:கார்டு|கார்ட்) மெஷின்|டெலிவரி (?:பாய்|பையன்)[^ ]* (?:நம்பர்|எண்)|சில்லறை"),
}
NOT_READY = rx(  # "wait", "busy now", "let me ask at home": no answer yet, and no hurry
    r"wait|(?:one|just a|give me a|a) (?:minute|min|sec|second|moment)|1 (?:minute|min|sec)|hold on|later|busy|in a meeting|driving|let me (?:check|think|see|ask|confirm)|(?:i|we) will (?:tell|let you know|inform|reply|check|confirm|update|call you|text you|message you)|thinking"
    r"|ruko|rukiye|ruk jao|ek (?:minute|min|second|sec)|baad mein|thodi der|soch(?:ke|na|ta|ti| ke| kar| raha| rahi)|bata(?:ta|ti|unga|ungi)(?: hoon)?|puch(?:ke|kar|na| ke| kar)|dekh(?:ta|ti|unga|ungi)(?: hoon)?|meeting mein"
    r"|रुको|रुकिए|एक मिनट|बाद में|थोडी देर|व्यस्त|सोच(?:कर|ना|ता|ती| कर| के| रहा| रही)|बता(?:ता|ती|ऊँगा|ऊंगा|ऊँगी|ऊंगी)(?: हूँ)?|पूछ ?(?:कर|के)|मीटिंग में",
    "(?:கொஞ்சம் )?(?:பொறுங்க|பொறுமை)|கொஞ்சம் (?:பொறு|இரு)|konjam (?:poru|iru|wait)|ஒரு (?:நிமிஷ|நிமிட|செகண்ட்)|அப்புறம்|பிறகு|பிஸி|வெயிட்|யோசி|சொல்(?:றேன்|கிறேன்|லுறேன்)|கேட்டு|oru (?:nimi?sh?[ai]m|nimidam|min)|ap+[au]*ram|yosi|sol+u?ren|ket+u ")
DONT_KNOW = re.compile(  # nothing else: "no idea who ordered this" says more
    r"\W*(?:(?:i |i am )?(?:do not know|no idea|not sure)|(?:mujhe |abhi )*pata nahi|(?:मुझे |अभी )*पता नहीं|(?:enaku |enakku )?theriya(?:la|lai|vil+ai)|(?:எனக்கு )?தெரிய(?:வில்லை|ல|லை))(?: (?:yet|now|abhi|exactly|sir|bro|yaar|bhai|hai|है|अभी))*\W*", re.I)
COMPLAINS = rx(  # about us, but no insult
    r"(?:same|every ?day|daily|always|again and again)(?: \w+){0,2} (?:drama|story|problem|excuse|nonsense|thing)|(?:fed up|sick of|tired of)|(?:bad|poor|pathetic|terrible|worst|horrible|useless) (?:service|experience)|disappointed|frustrat\w*|irritat\w*|not happy|harass\w*"
    r"|(?:roz|har baar|hamesha|daily|phir|wahi)(?: \w+){0,2} (?:natak|drama|kahani|problem|bahana)|natak|(?:ghatiya|bekar|bekaar|kharab|third class|bakwas) service|pareshan (?:ho gaya|ho gayi|kar diya|hoon)|tang (?:aa gaya|aa gayi)|mazaak"
    r"|नाटक|(?:घटिया|बेकार|खराब) सर्विस|परेशान (?:हो गया|हो गयी|हो गई|कर दिया|हूँ)|तंग आ|मजाक", "டிராமா|மோசமான சர்வீஸ்|கடுப்பா|வெறுத்து|தொல்லையா|(?:daily|dhinamum|eppavum) (?:idhe|same)|kadupp|mosamana service")
WHICH_ORDER = rx(  # we tell them the shop and the amount
    r"(?:which|what) (?:order|parcel|item|product|package)(?! (?:amount|value|total|price|status|number|id))|what (?:is|was) (?:in )?(?:it|the (?:order|parcel|item|product|package))(?! (?:amount|value|total|price|status|number|id))|what(?: is|'s)? (?:in|inside)(?: the| my)? (?:order|parcel|package|box)|what did i order|what is this(?= *(?:$|[?.,!]|for|about|message))|(?:ye|yeh) kya hai|kya hai (?:ye|yeh)|(?:यह|ये) क्या है|idhu enna|enna idhu|இது என்ன|என்ன இது"
    r"|kaun ?s[aei] (?:order|parcel|saman|samaan|item|product)|(?:order|parcel|packet|isme|isme(?:in)?) (?:mein |ke andar )?kya hai|kya hai (?:parcel|order|packet|isme)\w*|kya (?:order kiya|mangwaya)|kis ?(?:ka|cheez ka) (?:order|parcel)"
    r"|कौन ?स[ाेी] (?:ऑर्डर|पार्सल|सामान)|(?:ऑर्डर|पार्सल|इस|इसमें) ?(?:में )?क्या है|क्या है (?:पार्सल|ऑर्डर|इसमें)|क्या मँगवाया|किसका (?:ऑर्डर|पार्सल)",
    "எந்த (?:ஆர்டர்|பார்சல்|பொருள்)|என்ன (?:ஆர்டர்|பார்சல்|பொருள்)|பார்ச[^ ]* (?:உள்ள |உள்ளே )?என்ன|en(?:dh|th)a (?:order|parcel|item|product)|enna (?:order|parcel|item|product)|parcel (?:la |ulla |le )?enna")
JUST_WHO = re.compile(r"\W*(?:who|kaun|कौन|யார்|யாரு|yaaru|yaar(?= ?idhu)|safe|is (?:it|this) safe|safe (?:hai|ah|aa)(?: kya)?|(?:kya )?safe hai|सुरक्षित है(?: क्या)?|क्या (?:यह )?सुरक्षित है|பாதுகாப்பான[^ ]*|பாதுகாப்பா[^ ]*)(?: (?:hai|है|idhu|இது|இவர்|bro|bhai|ji))?\W*", re.I)
# Money at the door instead of online: that is another delivery.
PAYS_CASH = rx(
    r"(?:will |want to |can |i |ll )pay (?:by |in |with |the )?cash|cash (?:only|(?:ready|available)(?! (?:illa|nahi|not))|hi|tayy?ar|arranged|is (?:ready|there|available)|(?:de )?(?:dunga|dungi|denge|dega|degi)|hai|de)(?! nahi)|(?:paise|paisa|money) (?:ready|tayy?ar|is ready|rakh\w* hai|de (?:dunga|dungi|denge))"
    r"|(?:कैश|नकद|पैसे|पैसा) (?:ही |तो )?(?:(?:दे )?(?:दूँगा|दूंगा|दूँगी|दूंगी|देंगे)|तैयार|रेडी|से)",
    "(?:பணம்|கேஷ்|காசு) (?:தான் |ரெடி(?![^ ]* இல்லை)|தரு|தரே|தர்ரே|கொடுக்கிறே|குடுக்குறே)|பணமாக|(?:cash|kaasu|kasu|panam) (?:dhaan |dhan |thaan |than )?(?:tharu|thare|kudu|ready(?! illa)|iruk)")
JUST_CASH = re.compile(r"\W*(?:by |in |with |only )?(?:cash|कैश|नकद|கேஷ்|பணம்)(?: (?:only|please|hi|se|la|dhaan|ही|से|தான்))*\W*", re.I)
NO_ONLINE = rx(
    r"(?:no|not|do not|cannot)(?: (?:have|use|want|using|do|any|a|to|pay|by|with|through|via)){0,3} (?:online|upi|gpay|google pay|phonepe|paytm|card)|(?:online|upi|gpay|google pay|phonepe|paytm|card)(?: (?:payment|bhi|ka|se|toh))? (?:nahi|illa|vendam)"
    r"|(?:ऑनलाइन|यूपीआई|जीपे|फोनपे|पेटीएम|कार्ड)(?: (?:पेमेंट|भी|से|तो))? नहीं", "(?:ஆன்லைன்|யுபிஐ|ஜிபே|upi)[^ ]*(?: பேமெண்ட்)? (?:இல்லை|வேண்டாம்)")
AT_THE_DOOR = rx(
    r"(?:pay|give|paying)(?: \w+){0,3} (?:to |at )?(?:the )?(?:delivery (?:boy|guy|man|person|agent)|rider|driver|door)|(?:pay|payment|paise|cash) (?:on delivery|at (?:the )?(?:door|delivery)|when (?:it|the parcel) (?:comes|arrives|reaches))|(?:delivery (?:boy|wale|wala)|rider) ko (?:hi )?(?:\w+ )?(?:kar |de )?(?:dunga|dungi|denge)"
    r"|(?:डिलीवरी (?:बॉय|वाले)|राइडर) को (?:ही )?(?:[^ ]+ )?(?:दे |कर )?(?:दूँगा|दूंगा|दूँगी|दूंगी|देंगे)", "டெலிவரி (?:பாய்|பையன்)[^ ]* (?:[^ ]+ )?(?:கொடு|குடு|தரு)|delivery boy (?:kitta|ku|kku) (?:\\w+ )?(?:pan|kudu|tharu|thare)")
ONLINE = re.compile(  # to "pay online, or another day?": the word alone is enough, and "how?" asks for the link
    r"\W*(?:(?:by |via |with |pay )?(?:online|card|upi|gpay|link)(?: (?:please|se|hi|la|payment|only|pay|bhejo|karo))*|(?:how|kaise|कैसे|எப்படி|ep+a?di)(?: (?:to pay|do i pay|pay|kar(?:u|na|na hai|ein)|hoga|करें|करना है|பண்ணணும்|pannanum|pannuradhu))*"
    r"|which app|kaunsa app|kis app (?:se|par|pe)|ऑनलाइन|कार्ड(?: से)?|ஆன்லைன்[^ ]*|கார்டு)\W*", re.I)
SOON = re.compile(  # to "which day?" or "what time?": the first free one
    r"\W*(?:(?:please|just) )?(?:(?:send|deliver|come|bring)(?: it)? )?(?:as (?:soon|early|fast) as (?:possible|you can)|asap|early|soon|quickly|fast|(?:jitn[ia] )?jaldi(?: jaldi)?(?: ho sake| ho)?|(?:जितनी )?जल्दी(?: हो सके)?|जल्द से जल्द|சீக்கிர[^ ]*|se+k+ira\w*)"
    r"(?: (?:please|bhejo|bhej do|aao|aana|भेजो|भेज दो|आना|vaanga|anuppunga|வாங்க|அனுப்புங்க))*\W*", re.I)
ASKS_STATUS = rx(  # after a booking: "is it confirmed?"
    r"is it (?:confirmed|confirm|booked|done|final|ok|sure)|confirmed\?|(?:confirm|pakka|book|booking|final)(?: (?:ho|hai|kar))?(?: (?:gaya|gayi|diya))?(?: hai)? na|(?:order |delivery )?status|track\w*|कन्फर्म(?: हो गया| है)? ?ना|पक्का(?: है)? ना|स्टेटस",
    "(?:கன்ஃபார்ம்|கன்பார்ம்|உறுதி) ஆயி|(?:confirm|booking) aayi|confirm ah")
ANOTHER_DAY = rx(
    r"(?:another|other|different|some other) (?:day|date|time)|(?:doosr[aei]|dusr[aei]|kisi aur|koi aur|alag) (?:din|date|time)|(?:दूसर[ाेी]|किसी और|कोई और|अलग) (?:दिन|समय|टाइम)", "வே(?:றொரு|று|ற) (?:ஒரு )?(?:நாள்|நேர)|ve(?:ra|ro+ru|ru) (?:oru )?(?:naal|day|time)")
EXCHANGE = rx(  # not ours to decide, so a person looks
    r"(?:different|another|other|wrong|new|dusra|doosra|dusri|alag|galat) (?:colou?r|size|product|model|item|design|piece|pillow|mattress)|exchange|replace(?:ment)?|change (?:the )?(?:colou?r|size|product|item|design)"
    r"|(?:damaged?|broken|torn|defective|leaking)|(?:phat[ai]|toot[ai]|tut[ai]|kharab) (?:hua|hui|tha|thi|hai|nikla)|(?:फटा|टूटा|खराब) (?:हुआ|था|है|निकला)|(?:साइज|कलर|रंग) (?:बदल|दूसरा|गलत)[^ ]*", "உடைஞ்ச|கிழிஞ்ச|டேமேஜ்|odanj|kizhinj")
SOMEBODY_THERE = rx(  # somebody else takes it: good news, not off topic
    r"(?:mother|father|mom|mum|dad|wife|husband|brother|sister|son|daughter|parents|family|roommate|flatmate|someone|somebody|maid) (?:is|will|can)(?: be)? (?:at |there |)?(?:home|there|receive|take|collect|pay|available)"
    r"|(?:mummy|mumma|maa|papa|bhai|bhaiya|behen|biwi|wife|husband|ghar wale|ghar pe koi|koi) (?:(?!nahi)\w+ ){0,5}(?:le lenge|le legi|le lega|le lengi|rahenge|rahegi|rahega|rahengi|(?:ghar|home|wahan) (?:pe |par |mein |me )?(?:hoga|hogi|honge|hai|hain))|(?:मम्मी|पापा|भाई|पत्नी|बीवी|घर वाले|कोई)(?: (?!नहीं)[^ ]+){0,4} (?:ले लेंगे|ले लेगी|ले लेगा|रहेंगे|रहेंगी|रहेगी|रहेगा|घर (?:पर |पे |में )?(?:होगा|होगी|होंगे|है|हैं))", r"(?:amma|appa|anna|akka|thambi|thangachi|wife|husband|paiyan|ponnu|அம்மா|அப்பா|அண்ணன்|அக்கா|தம்பி|தங்கை|மனைவி|கணவர்|பையன்|பொண்ணு)(?: [^ ]+){0,3} (?:vaangi\w*|irupp?\w*|வாங்கி[^ ]*|இருப்ப[^ ]*)")
GREETING = set("hi hii hiii hello helo hlo hey heyy hai namaste namaskar namaskaram vanakkam salam salaam sir madam mam ji bhai bhaiya anna akka there good morning afternoon evening gm "
               "नमस्ते नमस्कार हेलो हैलो हाय जी भाई भैया सर வணக்கம் ஹலோ ஹாய் அண்ணா சார்".split())
SAYS_HELLO = set("hi hii hiii hello helo hlo hey heyy namaste namaskar namaskaram vanakkam salam salaam gm नमस्ते नमस्कार हेलो हैलो हाय வணக்கம் ஹலோ ஹாய்".split())
WHO_CANCELLED = rx(  # "why did you cancel?", "cancel kyu hua": a complaint, not a wish
    rf"(?:why|who|when was|did you|did he|did they)(?! (?:can|will|do|did|have) not)(?: \w+){{0,4}} {_BACK}|(?:you|he|she|they|rider|boy|guy|courier|usne|unhone|aapne|tumne|rider ne|boy ne|kisne|किसने|उसने|आपने)(?: (?:have|has|had|just|already|order|parcel|ko|ne|mera|my|the|kyu|क्यों|ऑर्डर|पार्सल)){{0,3}} (?:cancelled|returned|refused|rejected|took it back|cancel (?:kar|kiya)\w*|wapas (?:le|kar|bhej)\w*|कैंसल (?:कर|किया)[^ ]*)"
    rf"|(?:is|was|got|has been|have been|been|shows?|says?|showing|it says)(?: (?:my|the|it|this|order|parcel|been|as)){{0,3}} (?:cancelled|returned|refused|rejected)"
    r"|(?:cancel|return|wapas|refuse|कैंसल|रद्द|वापस|रिटर्न) (?:kyu|kyun|kyo|kaise|kisne|kab|to nahi|क्यों|कैसे|किसने|कब)(?: \w+| [^ ,.]+){0,3}|(?:kyu|kyun|kyo|kisne|क्यों|किसने) (?:\S+ ){0,2}(?:cancel|return|wapas|कैंसल|रद्द|वापस)(?: (?:kar|kiya|ho|hua|le|कर|किया|हो|हुआ|ले)\S*)?(?: (?:diya|gaya|gaye|दिया|गया|गए)\S*)?"
    r"|(?:cancel|return|कैंसल|रद्द) (?:ho gaya|ho gayi|hua|hui|dikha\w*|bata\w*|हो गया|हुआ|दिखा[^ ]*)", "(?:ஏன்|யாரு|யார்) [^ ]*(?: [^ ]+)? ?(?:கேன்சல்|ரத்து|ரிட்டர்ன்|திருப்பி)[^ ]*(?: [^ ]+)?|(?:yen|yaaru) (?:\\S+ )?(?:cancel|return)\\w*(?: \\S+)?")
COMES_HOME = rx(  # the person returns, not the parcel
    r"(?:i|we|he|she|i am|i will|we will|will|when i|after i|once i|till i|until i)(?: will| am)? (?:return|returning|be back|come back|coming back|get back|am back|back)(?! (?:it|this|the|my|order|parcel|product|to you))"
    r"|return(?:ing)? (?:from (?:the |my )?\w+|home|on|at|after)|(?:return|returning) (?:my|the|your) call|return (?:policy|period|window)|wapas (?:aa|aana|aao|aaunga|aaungi|aaiye|try|deliver)\w*|वापस (?:आ|आना|आओ|आऊंगा|आऊंगी)[^ ]*")
AGAIN = rx("", "திருப்பி (?:கொண்டு|வா|எப்|வரு)[^ ]*|thirup+i (?:kondu|va|ep)\\w*")  # "bring it again"
NOT_ORDERED = rx(
    r"(?:never|not|did not) (?:order|ordered|place|placed)|was not me|not my (?:order|parcel)|(?:is not|not) mine|fake order"
    r"|mera (?:order |parcel |saman |samaan )?nahi hai|mera (?:order|parcel) (?:hi )?nahi (?:hai|ye)|(?:order|parcel|saman|samaan) mera nahi(?! (?:aaya|mila))|(?:सामान|ऑर्डर|पार्सल) मेरा नहीं(?! (?:आया|मिला|पहुँ?ं?चा))|मेरा (?:ऑर्डर |पार्सल |सामान )?नहीं(?= है| हैं| *[.,!।]| *$)|(?:किसने|कौन) [^,.]*मैंने नहीं किया"
    r"|(?<!rider ne )(?<!usne )(?<!boy ne )(?<!unhone )order (?:hi )?nahi (?:kiya|diya)(?! (?:usne|rider|unhone|boy))|nahi (?:mangaya|mangwaya|mangayi)|(?:mangaya|mangwaya) (?:hi )?nahi"
    "|ऑर्डर (?:ही )?नहीं (?:किया|दिया(?! उस))|नहीं (?:मंगाया|मँगाया|मंगवाया|मँगवाया)|(?:मंगाया|मँगाया|मंगवाया) (?:ही )?नहीं",
    "என் (?:பார்சல்|ஆர்டர்) இல்லை|என்னுடையது இல்லை|ஆர்டர் (?:செய்யல|செய்யவே|பண்ணல|போடல|போடவே)|order (?:eh |ae |e )?(?:pannala|podala|podave|seiyala)|(?:naan|nan) (?:order )?(?:podala|pannala|vaangala)|நான் (?:வாங்கல|போடல|பண்ணல)")
_WEAK_NO = r"changed my mind|no need|not (?:needed|required|necessary)|do not need|no longer need"  # "changed my mind, I want it" is no refusal
NOT_WANTED = rx(
    rf"cancel|return|rto|(?:take|send) (?:it |this |the order |the parcel |this order |my order |parcel |order )?back|do not want|not want(?: it| this)?|not interested|no longer want|{_WEAK_NO}"
    r"|ordered (?:it )?by mistake|galti se order|zarurat nahi|(?<!paise )(?<!paisa )(?<!cash )le (?:jao|jaiye|jaiyega|jaao)|nahi (?:chahiye|lena|(?:le )?(?:lunga|lungi|lenge))|chahiye (?:hi |bhi |to |toh )?nahi|(?:will not|will never|not going to) (?:take|accept|receive|keep)"
    r"|(?:do not (?:deliver|bring|send|come)(?: it| this| (?:the|my|this) (?:order|parcel|delivery))?(?: again| anymore| please)?|mat (?:bhejo|bhejna|bhejiye|laao|lao|laana|lana|le aao|le aana)|(?:bhejna|laana|lana|bhejo) mat|मत (?:भेजो|भेजना|भेजिए|लाओ|लाना|ले आओ|ले आना))(?= *(?:$|[.,!।]))"
    r"|नहीं (?:ले )?(?:लूँगा|लूंगा|लूँगी|लूंगी|लेंगे)|stop (?:the |my |this )?(?:order|delivery|parcel)|(?:order|delivery) (?:stop|niruth\w*|band|rok\w*)(?! mat)"
    r"|wapas (?:le|bhej|kar)\w*|रद्द|कैंसल|रिटर्न|वापस(?= (?:भेज|ले|कर|लौटा)| *$)|(?<!पैसे )ले जाओ|गलती से ऑर्डर|जरूरत नहीं|नहीं (?:चाहिए|लेना)|(?:ऑर्डर|डिलीवरी) (?:बंद|रोक)[^ ]*",
    "(?:வாங்க|எடுக்க) மாட்ட|(?:vaanga|edukka) maatt|வேண்டாம்|திருப்பி|ரத்து|கேன்சல்|ரிட்டர்ன்|தேவையில்லை|தேவை இல்லை|எடுத்துட்டு போ|vendam|theva ?illa|thevai ?illa|thirup+i|(?:ஆர்டர்?|டெலிவரி|பார்சல்)[^ ]* (?:நிறுத்|ஸ்டாப்)[^ ]*")
WEAK_NO = rx(_WEAK_NO)
CANCELS = rx("cancel|return|wapas|रद्द|कैंसल|वापस|रिटर्न", "ரத்து|திருப்பி|கேன்சல்|ரிட்டர்ன்")
WANTS_IT = rx(  # the parcel itself, said plainly
    r"want (?:it|this|that|my \w+|the \w+|this order)(?! (?:to )?(?:be )?(?:cancel|return|sent back|taken back|back|money))|(?:mujhe|parcel|order|saman|samaan) chahiye(?! (?:hi |bhi |to |toh )?nahi)|(?:parcel|order) (?:de do|bhej do|venum)|venum(?! ?(?:illa|na|naa|ah))|(?<=[,.!] )(?:mujhe )?chahiye(?! (?:hi |bhi |to |toh )?nahi)|(?<=[,.!।] )(?:मुझे )?चाहिए(?! (?:ही |भी |तो )?नहीं)|(?<=[,.!] )i want (?:it|this)"
    r"|(?<!not )(?:will|can|would) (?:take|accept|keep|receive)(?: (?:it|this|that|delivery|(?:the|my) (?:order|parcel|package|delivery))(?! (?:back|away))|(?= *(?:$|[.,!])))|(?<!not )bring (?:it|(?:the|my) (?:order|parcel|package))(?! back)"
    r"|(?<!nahi )(?:le|rakh) (?:lunga|lungi|lenge|leta hoon|leti hoon)|(?<!mat )(?<!nahi )le (?:aao|aana|aaiye|aaiyega)|(?<!नहीं )(?:ले|रख) (?:लूँगा|लूंगा|लूँगी|लूंगी|लेंगे)|(?<!मत )(?<!नहीं )ले (?:आओ|आना|आइए|आइएगा)"
    "|(?:मुझे|पार्सल|ऑर्डर|सामान) चाहिए(?! (?:ही |भी |तो )?नहीं)|(?:पार्सल|ऑर्डर|सामान) (?:दे दो|भेज दो)", "வேண்டும்(?! என்றா)|(?:வாங்கி|எடுத்து)க்(?:க[ிு]?றேன்|கிறோம்|கொள்கிறேன்|கலாம்)|கொண்டு வா|(?:vaangi|eduthu)k(?:k?[iua]ren|kolgiren|alam)|kondu va+(?:nga|rungal)")

# --- everything else ---
AWAY = rx(  # no day named, only "I won't be there then"
    r"(?:i will|we will|going to) be (?:busy|out|away|travelling|traveling|at work|in office|at the office|in a meeting)|out of (?:town|station)|(?:will not|not going to|cannot) be (?:at |in )?(?:home|available|there|around)"
    r"|(?:office|bahar|busy|gaon|safar) (?:mein |me |par |pe )?(?:rahunga|rahungi|rahenge|hounga|hoonga|hungi|jaunga|jaungi)|(?:बाहर|ऑफिस में|व्यस्त) (?:रहूंगा|रहूँगा|रहूंगी|रहूँगी|रहेंगे|जाऊंगा|जाऊँगा)"
    r"|not (?:at )?(?:home|available)|nobody (?:is )?(?:at |in )?home|nahi (?:hounga|hoonga|hungi|hoongi|rahunga|rahungi|milunga|milungi)|(?:ghar|home) (?:pe |par |mein |me )?(?:koi )?nahi (?:hoon|hai|rahega|hoga|honge)|koi nahi (?:rahega|hoga|hai)|bahar hoon"
    "|घर (?:पे |पर |में )?(?:कोई )?नहीं (?:हूँ|है|रहेगा|होगा)|कोई नहीं (?:रहेगा|होगा|है)|बाहर हूँ|नहीं (?:रहूंगा|रहूँगा|रहूंगी|रहूँगी|मिलूंगा|मिलूँगा|होऊंगा|होऊँगा)",
    "இருக்க மாட்டே|இருக்க மாட்டாங்க|irukka maatten|(?:வீட்ல|வீட்டுல|வீட்டில்|ஊர்ல|ஊரில்) (?:யாரும் )?இல்லை|(?:veetla|veetula|veettula|oorla|urla) (?:yaarume? )?illa")
NO_CASH = rx(r"(?<!had )(?:no|not have|not having) (?:any |enough |the )?(?:cash|money)(?! (?:that|then|at that|last))|(?:cash|paise|paisa) nahi hai|(?:cash|money) (?:is |was )?not (?:ready|available|arranged|there)|(?:cash|paise|paisa) (?:ready|arrange|taiyar) nahi|(?:cash|paise) (?:khatam|kam)|(?:cash is |cash )short|पैसे नहीं है|कैश नहीं है|कैश (?:तैयार|रेडी) नहीं", "(?:காசு|பணம்|கேஷ்) இல்லை|(?:kaasu|kasu|panam|cash) illa")
ADDRESS_FINE = rx(
    r"address (?:is |was |to |toh |bhi |ekdum |bilkul |already |the |hi ){0,3}(?:correct|right|fine|ok|same|sahi|theek|wahi|not wrong)|same address|wahi address|(?:do not|not|never) (?:change|changed)(?: my| the)? address|address (?:not |do not )?chang\w* (?:mat|nahi)\w*"
    r"|(?:पता|एड्रेस) (?:तो |भी |एकदम |बिल्कुल |ही ){0,2}(?:सही|ठीक|वही)|वही पता", "முகவரி (?:சரி|அதே)|அதே முகவரி|address (?:sari|seri)|ade address")
ASKS_ADDRESS = rx(  # we never tell an address, and asking for one is not a wish to change it
    r"(?:what|which)(?: is| was)? (?:the |my |your )?address|(?:tell|give|show|send) me (?:the |my )?address|address (?:kya hai|batao|bata do)|पता (?:क्या है|बताओ|बताइए)")
KEEPS_ADDRESS = rx("address nahi (?:dunga|dungi|denge|de raha|de sakta|bataunga)|(?:not|will not|cannot|do not want to) (?:sharing|giving|share|give|tell)(?: you)? (?:my |the )?address|पता नहीं (?:दूंगा|दूँगा|दूंगी|बताऊंगा)")  # they do not trust us yet
KNOWS = rx("pata (?:nahi|hai|karo|chala|chal)|पता (?:नहीं|है|करो|चला)|मुझे पता|(?:makan|मकान) (?:pe|par|me|mein|पे|पर|में)")  # "pata" is an address, and also "known"
ADDRESS_CUE = rx("(?:naya|naye|nayi) (?:ghar|makan|flat)|(?:नया|नए) (?:घर|मकान|फ्लैट)|घर छोड़[^ ]*|(?:shifted|moved) (?:to|house|home|from)|(?:have|has|am) shifted|new (?:place|flat|house)|(?:changed|badla|badal) (?:my )?(?:house|home|flat|ghar)|(?:ghar|makan|flat) badal\\w*|shift ho (?:gaya|gaye|gayi)|घर बदल[^ ]*|शिफ्ट|address|galat pata|pincode|pin code|pin|landmark|house no|flat no|makan|pata galat|ghar ka number|पता|एड्रेस|पिनकोड|पिन|मकान", "முகவரி|பின்கோடு|வீடு மாறி|veedu maari")
WANT = rx("want it|want this|want this order|want my|still want|i want|chahiye|venum|चाहिए", "வேண்டும்")
NOT_NOW = rx("not now|abhi nahi|ippo (?:illa|vendam)|अभी नहीं|இப்(?:போ|ப|பொ) (?:இல்லை|வேண்டாம்)")
_NEW_MIND = r"changed (?:my|the) mind|(?:mann?|mood|iraada) badal\w*|मन बदल[^ ]*", "(?:மனசு|மனம்) மாறி|manasu maari"
CHANGED_MIND = rx(*_NEW_MIND)
NEGATE = rx("no|not|wrong|incorrect|change|nahi|galat|mat|badlo|never|cannot|nobody|roko|thapp[ua]|नहीं|गलत|मत|बदलो|रोको|" + _NEW_MIND[0], _NEW_MIND[1] + "|தப்பு|இல்லை|தவறு|வேண்டாம்|மாற்று|illa|vendam|👎|❌")
DELIVERY_CUE = rx(
    "deliver|delivery|redeliver|come|stop (?:at|near|by|here)|send|bring|want|home|available|works|fine|ok|okay|please|free|bhej|bhejo|bhejna|bhej dena|bhijwa|bhijwana|aana|aao|aa jao|aa jana|aa sakte|chahiye|theek|thik|ghar|le aao|kar do|de do|de dena|dedo"
    "|le lunga|le loonga|chalega|better|again|back on|any ?time|any ?day|kabhi bhi|koi bhi din|cash|paise|paisa|dunga|dungi|doonga|doongi|भेज|भेजो|भेजना|भिजवा|आना|आओ|आइए|आ जाइए|चाहिए|ठीक|घर|ले आओ|दे दो|ले लूंगा|ले लूँगा|कभी भी|किसी भी दिन|पैसे|नकद|कैश|दूंगा|दूँगा|दूंगी|दूँगी",
    "வேண்டும்|வாருங்கள்|வாங்க|அனுப்பு|கொண்டு|வரலாம்|சரி|பணம்|எப்போ வேணா|vaanga|venum|anuppu")
JUST_BRING_IT = rx(  # a wish without a day
    r"(?:send|deliver|bring|redeliver)(?: me)?(?: it| the parcel| my parcel| my order| the order| the package| asap| please| again)|just (?:come|deliver|send)|please (?:come|deliver|send)|do deliver|come (?:please|soon|again|fast)"
    r"|bhej (?:do|dijiye|dena|dijiyega)|bhejo|bhejiye|aa (?:jao|jaiye|jana)|aao|aaiye|le (?:aao|aana)|de (?:do|dijiye|dena)|dedo|(?:aana|laiye|laiyega|aaiyega|bhejna|bhejiyega) *$|deliver (?:kar\w*|kijiye)|jaldi|asap|again|भेज (?:दो|दीजिए|देना)|भेजो|भेजिए|आ (?:जाओ|जाइए|जाना)|आओ|ले (?:आओ|आना)|दे (?:दो|दीजिए|देना)|(?:आना|भेजना|आइएगा|भेजिएगा) *$|जल्दी",
    rf"vaanga|varalam|anuppu(?:nga)?|kudu(?:nga|thud)|kodu(?:nga|thud)|kondu va|seekira|வாங்க(?!{LETTER})|வரலாம்|அனுப்பு|(?:குடு|கொடு)(?:ங்க|த்து)|கொண்டு வா|சீக்கிர")
ANY_TIME = rx(r"any ?time|any ?day|whenever|whatever time|kabhi bhi|kisi bhi (?:din|time|samay)|koi bhi (?:din|time)|jab bhi|कभी भी|किसी भी (?:दिन|समय)|कोई भी (?:दिन|समय)", "eppo ve[nm]a\\w*|eppo venum\\w*|எப்போ வேணா[^ ]*|எப்ப வேணா[^ ]*|எப்போது வேண்டுமானாலும்|எந்த (?:நாளும்|நேரமும்|டைமும்|நாள் வேணா|நேரம் வேணா)|en(?:dh|th)a (?:na+l(?:um| ve)|nera+m(?:um| ve)|time(?:um| ve))")

ABUSE_RX = rx(
    "idiot|idiots|useless|shameless|besharam|nikamm\\w*|bakwas|ghatiya|stupid|fool|fools|go to hell|worst|shut up|bastard|bastards|fuck|fucking|bullshit|bekaar|bekar|pagal|bewakoof|bewkoof|dimaag mat khao|dimag mat|chutiy\\w*|kamine|saale|harami|kutt[ae]|morons?|^\\W*(?:just |go |you )?get lost\\W*$|gandu|madarchod|bhenchod|poda|loosu|naaye|payale"
    "|बेकार|पागल|बेवकूफ|दिमाग मत|निकम्म[^ ]*|बकवास|घटिया|बेशर्म", "பயனற்ற|முட்டாள்|வேஸ்ட்|நாயே|போடா|லூசு")
PRICE_RX = rx(
    r"(?:return|give back|give) my money|money back|(?:rupees|rs\.?|₹ ?\d+) (?:off|less|kam)|(?:paise|paisa) wapas|discount|refund|cashback|coupon|offer|less price|reduce the price|(?:new|lower|old|lesser|better|reduced|current) (?:rate|price)|\d+ less|(?:price|daam|rate) (?:thoda |kuch )?kam|(?:thoda|kuch) kam(?= (?:kar|ho|kij|price|rate|daam|paise|me|mein)| *$)|kam (?:ho|hoga|kijiye)|kam karo|kam kar do|free delivery|delivery free|free (?:me|mein) (?:do|dedo|bhej)\w*|\d+ ?% off"
    "|पैसे (?:वापस|वापिस)|डिलीवरी (?:फ्री|मुफ्त)|(?:फ्री|मुफ्त) (?:डिलीवरी|में)|छूट|डिस्काउंट|रिफंड|(?:दाम|कीमत) (?:थोड़ा |थोड़े |कुछ )?कम|कम (?:करो|कर दो|कीजिए|करिए|हो सकता|होगा)", "தள்ளுபடி|டிஸ்கவுண்ட்|ரீஃபண்ட்|விலை.? ?(?:[^ ]+ )?குறை|பணம் திரும்ப|(?:காசு|பணம்|பைசா|kaasu|kasu|panam) (?:திருப்பி|திரும்ப|thirup+i|thirumba)")
CALL_ME = rx(r"(?:someone |please |can you |kindly )?(?:call|phone|ring) me|call back|(?:return|give) (?:my|me a) call|(?:call|phone) (?:karo|karna|kijiye|karein|kariye|pannunga)|(?:फोन|कॉल) (?:करो|करें|कीजिए|करिए|कर दो)", "(?:கால்|போன்) பண்ணு|அழையுங்க|கூப்பிடு")
WRONG_PERSON = rx("wrong (?:number|person)|(?:galat|rong|wrong) (?:number|no|nmbr)|(?:गलत|रॉन्ग|रांग|राँग) (?:नंबर|नम्बर)", "(?:தவறான|தப்பான|ராங்) (?:எண்|நம்பர்)")  # must not cancel somebody else's order
HUMAN_RX = rx("legal (?:action|notice|case)|consumer (?:court|forum|cell)|(?:inform|call|go to|complain to)(?: the)? police|police (?:mein|me|ko|case|bula\\w*)|lawyer|vakil|उपभोक्ता|पुलिस (?:में|को)|कानूनी|human|agent|representative|customer care|(?:talk|speak) (?:to|with) (?:someone|a person|your|the|a)|manager|senior|supervisor|complaint|complain|shikayat|kisi se baat|insaan se baat|baat (?:karwao|karni|karao|karwa)|^\\W*(?:please |pls |i |(?:can|could) (?:you|someone|anyone) )*(?:need |want )?help(?: me)?(?: with (?:this|it|my \\w+))?(?: please| pls)?\\W*$"
              "|(?:need|want) help|help (?:chahiye|karo|kijiye|kariye|karein|kar ?do)"
              "|मदद|किसी से बात|से बात कर|हेल्प|मैनेजर|सीनियर|शिकायत",
              "உதவி|ஹெல்ப்|மேனேஜர்|(?:பேச|pesa) ?(?:வேண்டும்|ணும்|num|venum)|pesunga|பேசுங்க")
RECEIVED_RX = rx(  # only when nothing in the message is negative or a question
    r"(?:got|received) (?:it (?:yesterday|today|already)|(?:the|my) (?:parcel|order|package|delivery))|already (?:got|received|delivered)|mil (?:gaya|gya|chuka)|मिल (?:गया|चुका)", "கிடைத்து|கிடைச்ச|வந்துடுச்சு|வந்துருச்சு|வந்துவிட்டது|வாங்கிட்ட|kedachi|kidaichi|van(?:dh|th)u(?:du|ru)chu|va+ngit+[ae]n")
NOT_YET = rx("not|never|yet|when|kab|nahi|abhi tak|नहीं|कब", "இல்லை|எப்போ|illa|varala|eppo")
# Is this message real? Fake "failed delivery" messages are a common fraud, so this deserves a straight answer.
WHO_RX = rx(
    r"how (?:do|can|will|would|should) i (?:know|trust|believe|be sure)|(?:why|can|should) (?:should )?i trust|(?:real|genuine|true|legit) message|otp|one time password|(?:asli|sach|genuine|real) (?:hai|message)|(?:kaise|kese|kyu|kyun) (?:maanu|manu|maan lu|bharosa|vishwas|yakeen|pata)|(?:असली|सच्चा) (?:है|मैसेज)|ओटीपी"
    r"|who (?:is this|are you)|scam\w*|phishing|spoof|fraud|farzi|farji|फर्जी|doubt|डाउट|फेक|fake (?:delivery )?(?:message|link)|(?:is this|is it|are you)(?: message)? (?:real|genuine|legit|really|actually|true|safe)"
    r"|(?:how|where) (?:did you|do you|you) (?:get|got|have) my (?:number|no|contact)|(?:aap|tum|ye|yeh) kaun|kaun (?:hai|ho|hain|bol)|dhokha|number (?:kahan|kaha|kidhar|kaise)"
    "|(?:आप|तुम|ये|यह) कौन|कौन (?:हो|हैं|है|बोल)|धोखा|फ्रॉड|स्कैम|ठगी|नंबर (?:कहाँ|कहां|कैसे)", "உண்மையான|உண்மையா|உண்மையிலேயே|நிஜமா|நம்புற|nambur|nijama|real ah|ஓடிபி|நம்புவது|யாரு(?!ம)|யார் நீ|மோசடி|ஏமாற்று|நம்பர் எப்படி|yaaru(?!m)")
ASKS_WHEN = rx(
    r"waiting (?:since|for|all day|from)|(?:still|been) waiting|kab se (?:wait|intezaar)\w*|intezaa?r|इंतजार|when (?:will|is|can|would)|where(?: is| are|'s| s)? (?:my|the)|(?:try|come|send|deliver)(?: it)? again|redeliver|kab (?:tak )?(?:aayega|ayega|aaega|aega|milega|aaoge|aayenge|deliver|aa raha)|(?:order|parcel|saman|samaan) (?:kahan?|kidhar)|(?:phir|fir) ?se|dobara|try (?:once|one) more|once more|one more (?:time|try)|ek baar aur"
    "|कब (?:तक )?(?:आएगा|आयेगा|मिलेगा|आओगे|आएंगे)|(?:ऑर्डर|पार्सल|सामान) (?:कहाँ|कहां)|(?:कहाँ|कहां) (?:है|हैं)|फिर से|दोबारा", "எப்போ|எப்ப |எங்கே|எங்க |மறுபடி|மீண்டும்|திரும்ப அனுப்பு|eppo|enga irukk|marubadi|thirumba anuppu|innoru (?:thadava|murai|vaati)|இன்னொரு (?:தடவை|முறை)|varuma|varuv[ie]+nga|வருமா|வருவீங்க")
NOT_PAID = rx("not paid|unpaid|to be paid|will be paid|nothing paid|paid nothing|not yet paid")
ALREADY_PAID = rx(
    r"already paid|paid already|have paid|(?:i|we|amount|money|bill) (?:was |is |am )?(?:already )?paid|paid (?:by|via|through|using|with|online|it|for it|in full|the amount)|(?:is|already|a|its|this) prepaid|prepaid (?:order|parcel|hai|h)|pay kar (?:diya|chuka|chuki)|payment (?:(?!nahi|not|will|kab)\w+ ){0,3}(?:kar diya|ho gaya|ho chuka|done|completed?|made|successful)|(?:amount|money|paise|paisa) (?:is |was |got |already )?(?:deducted|debited|cut|kat gaya|kat gaye|de diy\w*|de chuk\w*)"
    "|(?:पेमेंट|भुगतान) (?:कर दिया|हो गया|कर चुका)|पैसे (?:दे दिए|दे चुका|कट गए)", "(?:payment|pay|panam|பணம்|பேமெண்ட்|காசு) (?:already )?(?:panniten|pannitten|kattiten|kudutten|kuduthuten|கட்டிட்டேன்|பண்ணிட்டேன்|குடுத்துட்டேன்|கொடுத்துட்டேன்)")
PREPAID_RX = rx(
    r"pay online|online pay|online (?:is|works|theek|thik|sahi|chalega|hi)|(?:ok|okay|then|yes|haan|via|through|toh|to) online|online payment|online (?:kar|de|dun|du|transfer|bhej|ho)\w*|pay now|upi|gpay|g pay|google pay|phonepe|phone pe|paytm|payment link|card payment|pay (?:by|with|using) (?:card|upi)|debit card|credit card|(?:send|share)(?: me)?(?: the| a)? link|link (?:bhej|do|de|send|share)\w*"
    "|prepaid|ऑनलाइन|यूपीआई|पेटीएम|फोन ?पे|गूगल पे|जीपे|कार्ड से|लिंक (?:भेज|दो|दे)[^ ]*", "ஆன்லை|யுபிஐ|லிங்க்|ஜிபே|கூகுள் பே|போன்பே")


CHANGES_MIND = re.compile(r"\.\.+|\b(?:(?:oh |arre |no |nahi |illa )*(?:sorry|sry|wait(?! (?:till|until|for|kar))|hold on|actually)|arre|chhodo|nahi nahi|illa illa|no no)\b(?: (?:no|nahi|illa)\b)?"
                          rf"|(?<!{LETTER})(?:अरे(?: नहीं)*|नहीं नहीं|रुको(?: नहीं)?|सॉरी(?: नहीं)?|माफ (?:कीजिए|करना)|இல்லை இல்லை|ஐயோ|சாரி(?: இல்லை)?|மன்னிக்கவும்|வெயிட்)(?!{LETTER})", re.I)


def understand(raw: str, today: dt.date, question: str | None = None) -> Understanding:
    """`question`: what waits for a yes. "Ok send it" agrees to a delivery, not to a return."""
    if question != RTO:  # a wish to the rider, not a "no". But nobody says it about a parcel that goes back
        raw = re.sub(r"\bdon'?t be late\b", "", raw, flags=re.I)
    u = _understand(raw, today, question)
    parts = [part for part in CHANGES_MIND.split(usual(clean(raw))) if part.strip(" .,!?")]
    if len(parts) < 2 or u.intent in (OPT_OUT, WHO) or u.address:
        return u
    then = _understand(parts[-1], today, question)  # "Thursday... no wait, Friday evening": what comes last counts
    says_nothing_new = then.intent == u.intent and not (then.day or then.slot or then.not_then)
    if then.intent in (None, OPT_OUT, WHO) or then.address or says_nothing_new:
        return u
    if then.intent == REATTEMPT and not (then.day or then.not_then):  # "tomorrow morning... no wait, evening"
        then.day = _understand(parts[0], today, question).day
    then.requests, then.refused = list(dict.fromkeys(u.requests + then.requests)), u.refused or then.refused
    then.nobody_came, then.days, then.refuses, then.yes = u.nobody_came, u.days, u.refuses, u.yes
    return then


@dataclass
class Notes:
    """What one step of the reading finds and a later step needs. Nobody outside sees it."""
    said: str  # in our usual words. After the first step, without requests for the rider
    written: str  # as typed, for an address
    text: str = ""  # `said` without "I never cancelled it", "or else ..." and "I will be back home"
    left: str = ""  # `text` without days and times: what they say about the parcel itself
    when: When | None = None
    asks_otp: bool = False
    told: bool = False  # "the boy did not call me": a story, not a request
    keeps: bool = False  # "I never cancelled it"
    comes_home: bool = False
    away: bool = False  # not there now
    who: bool = False  # "who are you?"
    has_it: bool = False  # "I already got it"
    person: bool = False  # "let me talk to somebody"


def _understand(raw: str, today: dt.date, question: str | None) -> Understanding:
    """Step by step: a STOP, requests for the rider, day and time, small signs, and at the end the one thing they want."""
    written = clean(raw)
    text = POLITE.sub(" ", usual(written))
    if is_opt_out(written, question):
        return _read_stop(text, today)
    u, n = Understanding(sent_otp=bool(OTP_SENT.search(text))), Notes(IN_PEACE.sub(" ", text), written)
    _take_out_requests(u, n)
    u.yes = is_yes(n.said, question)
    _take_out_denials(n)
    _read_time(u, n, today)
    _note_signs(u, n)
    u.intent = _one_intent(n, _wishes(u, n, question))
    if u.intent == RTO:
        u.day = u.slot = None
    return u


def _read_stop(text: str, today: dt.date) -> Understanding:
    """"No messages, just bring it tomorrow": we fall silent, and the team sees the wish."""
    rest = NO_MESSAGES.sub(" ", IN_PEACE.sub(" ", CALL_TIMES.sub(" ", text)))
    when = read_when(rest, today)
    asks = when.wish or CALL_ME.search(rest) or WANTS_IT.search(rest) or JUST_BRING_IT.search(rest)
    return Understanding(intent=OPT_OUT, day=when.day, slot=when.slot, also_wants=bool(asks) and not NOT_WANTED.search(rest))


def _take_out_requests(u: Understanding, n: Notes) -> None:
    """"Yes, call me first" is a yes with a request for the rider. We note the request and read on without it."""
    text, written = n.said, n.written
    n.asks_otp = bool(OTP_TALK.search(text))
    for code, pattern in REQUESTS.items():
        if m := pattern.search(text):
            before, after = text[:m.start()], text[m.end():].strip()
            if _A_STORY.search(before):
                n.told, text = True, before + " " + _REFUSED_AFTER.sub(" ", after, count=1)
            elif _DO_NOT.search(before) or _REFUSED_INSIDE.search(m[0]) and not WITHOUT.match(m[0]) or _REFUSED_AFTER.match(after):
                u.refused.append(code)
                text = _DO_NOT.sub(" ", before) + " " + _REFUSED_AFTER.sub(" ", after, count=1)
            else:
                u.requests.append(code)
                text = before + " " + text[m.end():]
            written = pattern.sub(" ", written, count=1)
    if NO_CALLS.search(text):
        u.refused.append(CALL_FIRST)
    text = CALL_TIMES.sub(" ", text)
    n.said, n.written = (re.sub(r"\s+", " ", OTP_TALK.sub(" ", OTP_SENT.sub(" ", t))).strip() for t in (text, written))


def _take_out_denials(n: Notes) -> None:
    """"I never refused it, cancel it now": the first half denies a cancel, and only the second asks for one."""
    text = NOT_THE_PARCEL.sub(" ", n.said)
    m = NOT_CANCELLED.search(text)
    n.keeps = bool(m) and not STILL_OPEN.search(text) and not OTHERS.search(text[:m.start()]) or bool(WHO_CANCELLED.search(text))
    if (rest := OR_ELSE.sub(" ", text)).strip(" ,.!"):
        text = rest
    n.comes_home = bool(COMES_HOME.search(text))
    n.text = AGAIN.sub(" again ", COMES_HOME.sub(" ", WHO_CANCELLED.sub(" ", NOT_CANCELLED.sub(" ", text))))


def _read_time(u: Understanding, n: Notes, today: dt.date) -> None:
    """The day and the part of the day, and those that do not suit."""
    n.when = when = read_when(WHO_CANCELLED.sub(" ", NOT_CANCELLED.sub(" ", n.said)), today)
    u.day, u.slot, u.not_then, u.days, u.by_name = when.day, when.slot, when.refused, when.days, when.by_name
    u.any_time = bool(ANY_TIME.search(n.said))
    u.too_far = not u.day and bool(TOO_FAR.search(n.said))
    u.besides = without_times(n.said, today)
    u.another_time = when.unsettled or u.too_far or bool(ANOTHER_DAY.search(n.said))
    left = NOT_NOW.sub(" ", NOT_GOT.sub(" ", NOBODY_CAME.sub(" ", read_when(n.text, today).rest)))  # without the days they turned down: "not needed today"
    n.left = re.sub(r"\s+", " ", left)


def _note_signs(u: Understanding, n: Notes) -> None:
    """Small signs that change what we answer, whatever they want."""
    said = n.said
    u.nobody_came, u.somebody_there = bool(NOBODY_CAME.search(said)), bool(SOMEBODY_THERE.search(said))
    u.complains, u.asks_when = bool(COMPLAINS.search(said)), bool(ASKS_WHEN.search(said))
    u.not_ready = bool(NOT_READY.search(said) or DONT_KNOW.fullmatch(said))
    u.asks = [name for name, pattern in QUESTIONS.items() if pattern.search(said) and not (name == "exact_time" and u.any_time)]
    words = re.sub(r"[.,!?।]", " ", usual(n.written).lower()).split()
    u.greets = bool(words) and set(words) <= GREETING and bool(set(words) & SAYS_HELLO or "good" in words)

    n.away = not (u.day or u.slot) and bool(AWAY.search(said))
    u.away = n.away or n.when.back
    u.no = n.away or bool(n.when.refused) and not (u.day or u.slot) or bool(NEGATE.search(NOT_THE_PARCEL.sub(" ", NOT_GOT.sub(" ", NOBODY_CAME.sub(" ", said)))))
    u.refuses = bool(REFUSAL.search(n.left))

    n.who = bool(n.asks_otp or KEEPS_ADDRESS.search(said) or WHO_RX.search(said) and not u.nobody_came or WHICH_ORDER.search(said) or JUST_WHO.fullmatch(said))
    n.has_it = bool(RECEIVED_RX.search(said)) and not (NOT_YET.search(said) or n.who)
    n.person = n.has_it or any(sign.search(said) for sign in (AUTO_REPLIES, CALL_ME, HUMAN_RX, EXCHANGE, NO_MACHINE))


def _wishes(u: Understanding, n: Notes, question: str | None) -> set[str]:
    """Everything they may want. Mostly that is one thing. "Send it back, I want it" is two, and then we ask."""
    said, left, when, wants = n.said, n.left, n.when, set()
    asks_address = ASKS_ADDRESS.search(said)
    u.address = Address() if asks_address else parse_address(n.written)
    if ADDRESS_FINE.search(said) and not u.address:
        wants.add(REATTEMPT)
    elif not asks_address and ADDRESS_CUE.search(KEEPS_ADDRESS.sub(" ", KNOWS.sub(" ", said))) or (u.address.line1 and (u.address.pincode or u.address.landmark)):
        wants.add(ADDRESS)
    elif when.wish or when.limit or u.too_far or when.days > 1 or u.day and u.slot or (u.day or u.slot) and (when.refused or DELIVERY_CUE.search(said) or n.comes_home or when.other_words <= 1):
        wants.add(REATTEMPT)

    if NOT_ORDERED.search(said):
        wants.add(RTO)
        u.rto_reason = "customer says not ordered"
    elif NOT_WANTED.search(left):
        wants_it = WANTS_IT.search(NOT_WANTED.sub(" ", left))
        if not (wants_it and WEAK_NO.search(left)):  # "changed my mind, I want it"
            wants |= {RTO, REATTEMPT} if wants_it else {RTO}
            u.rto_reason = "customer does not want it"
    if REATTEMPT in wants and (u.nobody_came or when.wish and u.day and u.slot and not CANCELS.search(left)):
        wants.discard(RTO)  # "he cancelled it without coming, send it on Wednesday", "nahi chahiye... accha bhej do kal subah"
    if question == REATTEMPT and u.day and u.rto_reason == "customer does not want it" and not CANCELS.search(left):
        wants = {REATTEMPT}  # "vendam, day after tomorrow" to "tomorrow morning?": no to that day
    if RTO in wants and CANCELS.search(left) and not (when.wish or u.nobody_came or when.refused):
        wants.discard(REATTEMPT)  # "I thought Saturday, but now cancel it"

    if "amount" not in u.asks and (PAYS_CASH.search(said) or JUST_CASH.fullmatch(said) or NO_ONLINE.search(said) or AT_THE_DOOR.search(said)):  # "no UPI, I will give cash": another delivery
        wants = wants or {REATTEMPT}
    elif PREPAID_RX.search(n.text) or NO_CASH.search(said) and not (wants or n.keeps or when.refused):  # "no cash": offer to pay online
        wants.add(PREPAID)
    if not wants and (u.address.landmark or len(PLACE.findall(said)) > 1):  # "near the metro station", "village ..., post ..., district ..."
        wants.add(ADDRESS)
    if not wants and not (n.person or n.who) and _means_bring_it(u, n):
        wants.add(REATTEMPT)
    return wants


def _means_bring_it(u: Understanding, n: Notes) -> bool:
    """No clear wish, but "nobody came", "call me first" or "I never cancelled it" all mean: bring it."""
    signs = (n.away, n.keeps, n.comes_home, n.told, n.when.refused, u.requests, u.refused, u.nobody_came, u.any_time, u.asks_when, u.somebody_there)
    return bool(any(signs) or any(sign.search(n.said) for sign in (NOT_GOT, NOT_NOW, ANOTHER_DAY, AGAIN)) or WANTS_IT.search(n.left)
                or JUST_BRING_IT.search(n.left) and not NEGATE.search(n.left) or not u.no and WANT.search(n.said))


def _one_intent(n: Notes, wants: set[str]) -> str | None:
    """What we act on. None when nothing is clear, or when two things are."""
    if WRONG_PERSON.search(n.said) or n.has_it or ALREADY_PAID.search(n.said) and not NOT_PAID.search(n.said):
        return HUMAN  # a payment dispute, or somebody else's order, is not ours to settle
    if PRICE_RX.search(n.text) and ADDRESS not in wants:
        return PRICE
    if len(wants) == 1:
        return wants.pop()
    if ABUSE_RX.search(n.said):
        return ABUSE
    if n.person:
        return HUMAN
    return WHO if n.who and not wants else None


CAME, NOBODY, NOT_RECEIVED = "came", "nobody", "not_received"  # did the promised parcel come?
HAVE_IT = rx("(?:have|got|received) (?:it|them|the parcel|my parcel|the order|my order|the package)|received|delivered|(?:mil|aa) (?:gaya|gya|gayi|chuka)(?: hai| tha)?|(?:मिल|आ) (?:गया|गयी|गई|चुका)(?: है| था)?",
             "கிடைத்துவிட்டது|கிடைத்தது|கிடைச்சிடுச்சு|கிடைச்சது|வந்துடுச்சு|வந்துவிட்டது|வாங்கிட்டேன்|வாங்கிவிட்டேன்|kedachiduchu|kidaichiduchu|vandhuduchu")
# With these words around it, "I have it" is still a plain yes. Any other word, and a person reads it.
AROUND = YES_WORDS | YES_FILLER | set("i we my the a parcel package order it today yesterday already now just morning afternoon evening safely well time on in this so much very "
                                      "mera meri mujhe humko hume hamein maine humne ko aaj kal subah shaam dopahar parcel wala shukriya dhanyavaad dhanyavad dhanyawad ab abhi "
                                      "मुझे हमें मेरा मैंने पार्सल ऑर्डर आज कल सुबह शाम को शुक्रिया भाई எனக்கு பார்சல் ஆர்டர் இன்று நேற்று".split())


def has_it(raw: str) -> bool:
    """"I have it", "haan bhai mil gaya": says plainly that the parcel is there, and nothing else."""
    text = re.sub(r"[.,!।]", " ", FRIENDLY.sub(" ", usual(clean(raw)).lower()))
    return bool(HAVE_IT.search(text)) and all(word in AROUND for word in HAVE_IT.sub(" ", text).split())


def read_visit(raw: str, u: Understanding) -> str | None:
    """The answer to "Did you get it?". None when it is not clear: then a person looks at it."""
    text = usual(clean(raw))
    if NOT_GOT.search(text):
        return NOBODY if u.nobody_came and not HAVE_IT.search(text) else NOT_RECEIVED
    if u.nobody_came:
        return NOBODY
    if u.yes or has_it(raw):
        return CAME
    if HAVE_IT.search(text):  # "it shows delivered, I have nothing"
        return None
    return NOT_RECEIVED if u.no and len(text.split()) <= 3 or u.intent == REATTEMPT else None


# --- the second reader ---
REFUSAL = rx("not|no|never|stop|leave|remove|enough|cancel|return|back|cannot|nahi|mat|band|bas|wapas|rok\\w*|नहीं|मत|बंद|वापस|रद्द|कैंसल|बस", "vendam|illa|niruth|வேண்டாம்|இல்லை|நிறுத்|கேன்சல்|ரத்து|திருப்பி")


def is_twisted(text: str, u: Understanding) -> bool:
    """Very long, with a change of mind, or with several days. Rules find words; here their order matters, so the AI reads it too."""
    text = usual(clean(text))
    changes = any(text[:m.start()].strip(" .,!?") for m in CHANGES_MIND.finditer(text))  # "Sorry, I was out" at the start is no change of mind
    return len(text.split()) >= 12 or u.days > 1 or changes or bool(re.search(r"\binstead\b", text, re.I))


def with_second_opinion(u: Understanding, ai: Understanding | None, text: str = "", unclear: bool = False) -> Understanding:
    """The AI says what is wanted, the rules add dates and requests. A yes and money are never the AI's to decide, and a STOP only if they wrote a "no" or "enough".

    `unclear`: the rules found nothing, so a similar example of ours is welcome too when the AI gives no answer.
    """
    if ai is None or ai.by != "llm" and not unclear or u.yes or u.intent in (OPT_OUT, PRICE):
        return u
    if not u.refuses and (ai.intent == OPT_OUT or ai.intent == RTO and u.intent):
        return u  # silence and a return need a word from the customer that says so
    has_digits = re.search(r"\d", text)  # they are hidden from the AI, so it cannot know a date or "5 pm"
    digits, hour_hidden = u.day and has_digits, u.slot and has_digits
    same_weekday = u.day and ai.by_name and ai.day.weekday() == u.day.weekday()  # it cannot say which week either: "next Monday"
    day, slot = u.day if digits or same_weekday else ai.day or u.day, u.slot if hour_hidden else ai.slot or u.slot
    return replace(u, intent=ai.intent, rto_reason=ai.rto_reason, day=day, slot=slot, by=ai.by, by_name=(u if day == u.day else ai).by_name,
                   nobody_came=ai.nobody_came or u.nobody_came, too_far=u.too_far and not day, not_then=u.not_then - {day, slot},
                   yes=False, no=u.no and ai.intent == u.intent)  # only the customer's own words can be a yes


# --- language ---
_LOAN = set("yes please sorry today tomorrow correct wrong send deliver pay not on".split())  # every Indian language borrows these
_HINGLISH = rx("hai|haan|nahi|kal|parso|subah|shaam|dopahar|mein|kya|karo|kar|bhej|bhejo|bhaiya|ghar|mera|tha|ko|ho|chahiye|theek|sahi|aaj|batao|mujhe|tum|galat|ke|(?<!please )do(?! not)|toh|phir|mat|wapas|ji|abhi"
               "|hoon|baad|raha|rahi|aana|aao|jao|bhai|pe|kyu|kab|kaun|wala|dena|lena|kiya|gaya|aaya|liye|aur|yaar|matlab|samajh|kitna|kitne|kitni|kaise|pata|paise|paisa|dhanyavaad|shukriya"
               r"|(?:kar|d|l|de|le|a|aa|ja|rah|bhej|bol|bata|dekh|rakh|mil|ho|sak|chal|mangwa|puch|khol)(?:u|oo)ng[ai]|(?:kar|d|l|aay|jaay|rah|bhej|rakh|dekh)eng[ei]")  # karunga, denge
_TANGLISH = rx(r"aama|seri|illa|ippo|innaiku|ap+u?ram|evlo|ep+a?di|yaaru|yen|dhaan|en(?:dh|th)a|pan(?:n?ren|n?iten|nanum|ninga)|var(?:en|uven|um|ala|anum)|thar(?:en|uven|anum)|solren|iruk\w*|mudi(?:nj\w*|yala|yum)|\w+inga",
               "naalai|ka+lai|ma+lai|vendam|venum|vaanga|marunaal|pannu|anuppu|kudu(?!s)|irukk|eppo|enna|nandri")
_ENGLISH = rx("the|is|it|i|my|you|please|want|can|cannot|what|yes|today|tomorrow|correct|wrong|deliver|this|not|sorry|pay|will|am|are|at|on|come|send|after|before|when|which|any")


def detect_language(raw: str, current: str | None) -> str | None:
    """Language to reply in. Text with no clue ("STOP", "411021") keeps the current one."""
    text = clean(raw)
    if re.search(r"[\u0b80-\u0bff]", text):
        return "ta"
    if re.search(r"[\u0900-\u097f]", text):
        return "hi"
    text = usual(text)
    if _TANGLISH.search(text):
        return "ta"
    hinglish, english = len(_HINGLISH.findall(text)), [word.lower() for word in _ENGLISH.findall(text)]
    if hinglish > len(english) or hinglish and all(word in _LOAN for word in english):
        return "hinglish"
    if current not in (None, "en") and all(word in _LOAN for word in english):  # "sorry 600042" from a Tamil customer
        return current
    return "en" if english else current
