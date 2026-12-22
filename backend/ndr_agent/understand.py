"""Rules that turn one customer message into structured meaning, in English, Hinglish, Hindi and Tamil.

This only reads the message; engine.py decides what to do. Conflicting meanings return no intent,
so the customer is asked instead of guessed at. `Understanding` is also the contract for the LLM
that will handle messages these rules do not understand.
"""

import datetime as dt
import re
import unicodedata
from dataclasses import dataclass, field

REATTEMPT, ADDRESS, PREPAID, RTO = "reattempt", "address_update", "prepaid", "rto"
OPT_OUT, ABUSE, PRICE, HUMAN = "opt_out", "abuse", "price", "human"

# \b is unreliable here: Hindi and Tamil vowel signs do not count as word characters.
_L = r"[\w\u0900-\u097f\u0b80-\u0bff]"


def clean(text: str) -> str:
    """Normalise look-alike spellings but keep the case, since addresses are sent on as typed."""
    text = unicodedata.normalize("NFC", text).replace("\u093c", "")  # nukta: फ़ोन = फोन
    text = re.sub(r"[\u200b-\u200d\ufeff]", "", text).replace("’", "'")
    text = "".join(str(unicodedata.digit(c)) if c.isdigit() and not c.isascii() else c for c in text)
    return re.sub(r"\s+", " ", text).strip()


def _rx(words: str = "", stems: str = ""):
    """`words` match whole; `stems` match a word's beginning (Tamil adds suffixes)."""
    options = [rf"(?:{words})(?!{_L})"] if words else []
    options += [f"(?:{stems})"] if stems else []
    return re.compile(rf"(?<!{_L})(?:{'|'.join(options)})", re.I)


SLOTS = {
    "morning": _rx("(?:before|b4|by) noon|morning|subah|subha|savere|sawere|सुबह|सवेरे", "காலை|kaalai|kalaila"),
    "afternoon": _rx("afternoon|(?<!before )(?<!b4 )(?<!by )noon|after lunch|dopahar|dopeher|दोपहर", "மதிய|madhiyam|mathiyam"),
    "evening": _rx("evening|eve|shaam|sham|shyam|शाम", "மாலை|சாயங்கால|maalai|saa?yangal"),
}
RELATIVE_DAYS = [  # longest first: "day after tomorrow" contains "tomorrow"
    (2, _rx("day after tomorrow|day after|parso|parson|परसों|परसो", r"நாளை ?மறுநாள்|நாளன்னைக்கு|நாளை மறு|naalai marunaal")),
    (1, _rx("tomorrow|tmrw|tmr|tomo|kal|कल", "நாளை|naalai|nalaiku")),
    (0, _rx("today|aaj|आज", "இன்று|இன்னைக்கு|innaiku")),
]
WEEKDAYS = [
    _rx("monday|somwar|somvar|सोमवार", "திங்கள்"),
    _rx("tuesday|mangalwar|mangalvar|मंगलवार", "செவ்வாய்"),
    _rx("wednesday|budhwar|budhvar|बुधवार", "புதன்"),
    _rx("thursday|guruwar|guruvar|veervar|गुरुवार", "வியாழ"),
    _rx("friday|shukrawar|shukravar|शुक्रवार", "வெள்ளிக்கிழமை|வெள்ளி"),
    _rx("saturday|shaniwar|shanivar|शनिवार", "சனிக்கிழமை|சனி"),
    _rx("sunday|raviwar|ravivar|itwar|रविवार|इतवार", "ஞாயிறு|ஞாயிற்று"),
]
MONTHS = ["jan", "feb", "mar", "apr", "may", "jun", "jul", "aug", "sep", "oct", "nov", "dec"]
CALENDAR = re.compile(rf"(?<!\d)(\d{{1,2}})(?:st|nd|rd|th)? ?(?:(jan|feb|mar|apr|may|jun|jul|aug|sep|oct|nov|dec)(?:uary|ruary|ch|il|e|y|ust|t|tember|ober|ember)?|tarikh|तारीख|தேதி)(?!{_L})", re.I)
ORDINAL = re.compile(rf"(?<!{_L})on (?:the )?(\d{{1,2}})(?:st|nd|rd|th)(?!{_L})", re.I)  # "on 24th", but not "4th floor"
CLOCK = re.compile(rf"(?<!\d)(\d{{1,2}})(?::\d\d)? ?(am|pm|baje|बजे|மணி)(?!{_L})", re.I)
BUSY_BEFORE = re.compile(r"\b(?:at work|busy|away|out|not free|office)\b[^,.]*$", re.I)
NOT_BEFORE = re.compile(r"(?:\bnot|\btill|\buntil|\bdon't come|\bexcept) (?:on )?$", re.I)
NOT_AFTER = re.compile(r"^ ?(?:ko |को )?(?:nahi|nahin|nhi|mat|नहीं|मत|வேண்டாம்)", re.I)

DELIVERY_CUE = _rx(
    "deliver|delivery|redeliver|come|send|bring|want|home|available|works|fine|ok|okay|please|pls|free"
    "|bhej|bhejo|bhejna|bhej dena|bhijwa|bhijwana|aana|aao|aa jao|aa jana|aa sakte|chahiye|theek|thik|ghar|le aao|kar do"
    "|भेज|भेजो|भेजना|भिजवा|आना|आओ|आइए|आ जाइए|चाहिए|ठीक|घर|ले आओ",
    "வேண்டும்|வாருங்கள்|வாங்க|அனுப்பு|கொண்டு|வரலாம்|vaanga|venum|anuppu")

OPT_OUT_RX = _rx(
    r"never (?:message|text|contact|call) me|(?:remove|delete) my (?:number|contact)|leave me alone|unsubscribe|opt ?out|stop (?:messag|text|send|contact|call|whatsapp)\w*|do ?n[o']?t (?:message|text|contact|call) me"
    r"|(?:bhejna|message|messages|msg|sms) (?:karna |bhejna )?band (?:karo|kar do|kro|kijiye)"
    r"|(?:message|messages|msg|sms) (?:mat|nahi|na) (?:karo|kro|bhejo|bhejna|karna|kijiye)"
    r"|(?:मैसेज|मेसेज|संदेश) (?:भेजना |करना )?(?:बंद|मत)|भेजना बंद",
    "ஸ்டாப்|நிறுத்து|(?:மெசேஜ்|செய்தி|குறுஞ்செய்தி)[^ ]* (?:அனுப்பாதீ|அனுப்ப வேண்டாம்|பண்ணாதீ|பண்ண வேண்டாம்)|(?:message|msg) (?:anuppa|anupa|panna)(?:dh|th|d)")
STOP_WORD = _rx("stop|स्टॉप")
NOT_A_STOP = _rx("bus stop|stop delivery|stop the delivery|don't stop|dont stop|do not stop")

ABUSE_RX = _rx(
    "idiot|idiots|useless|stupid|fool|fools|go to hell|worst|shut up|bastard|bastards|fuck|fucking|bullshit"
    "|bekaar|bekar|pagal|bewakoof|bewkoof|dimaag mat khao|dimag mat|chutiya|kamine|saale"
    "|बेकार|पागल|बेवकूफ|परेशान मत|दिमाग मत",
    "பயனற்ற|தொல்லை|முட்டாள்|வேஸ்ட்")
PRICE_RX = _rx(
    r"(?:return|give back|give) my money|discount|refund|cashback|coupon|offer|less price|reduce the price|price kam|kam karo|kam kar do|free delivery|\d+ ?% off"
    "|छूट|डिस्काउंट|रिफंड|कम करो|कम कर दो", "தள்ளுபடி|டிஸ்கவுண்ட்|ரீஃபண்ட்|விலை குறை")
HUMAN_RX = _rx("help|human|agent|representative|customer care|talk to (?:someone|a person)|kisi se baat|insaan se baat"
               "|मदद|किसी से बात|हेल्प", "உதவி|ஹெல்ப்")
ALREADY_PAID = _rx("already paid|paid already|have paid|pay kar diya|payment kar diya|payment ho gaya|पेमेंट कर दिया|भुगतान कर दिया")
PREPAID_RX = _rx(
    "pay online|online pay|online payment|pay now|upi|gpay|google pay|phonepe|paytm|payment link|pay by card|link bhej|link bhejo"
    "|prepaid|ऑनलाइन|यूपीआई|पेटीएम|फोनपे|गूगल पे|लिंक भेज|लिंक भेजो", "ஆன்லை|யுபிஐ|லிங்க்")
NOT_ORDERED = _rx(
    r"(?:never|not|didn't|didnt|did not) (?:order|ordered|place|placed)|wasn't me|not my order|fake order"
    r"|order (?:hi )?(?:nahi|nahin|nhi) kiya|(?:ऑर्डर|आर्डर) (?:ही )?नहीं किया",
    "ஆர்டர் செய்யவில்லை|ஆர்டர் பண்ணல")
NOT_WANTED = _rx(
    r"cancel|return|don't want|dont want|do not want|not interested|no longer want|(?:nahi|nahin|nhi) (?:chahiye|lena)"
    r"|wapas (?:le|bhej|kar)\w*|vapas (?:le|bhej|kar)\w*|रद्द|कैंसल|वापस|नहीं (?:चाहिए|लेना)",
    "வேண்டாம்|திருப்பி|ரத்து|கேன்சல்|vendam|vendaam")
KEEP_ORDER = _rx(
    r"(?:don't|dont|do not|not|never) (?:cancel|return)|(?:cancel|return|wapas|vapas) (?:mat|nahi|na) \w+|(?:रद्द|कैंसल|वापस) मत"
    "|cod nahi chahiye|cash on delivery nahi chahiye", "ரத்து செய்ய வேண்டாம்|திருப்பி அனுப்ப வேண்டாம்|கேன்சல் வேண்டாம்")

AWAY_RX = _rx(  # future only: "ghar pe nahi tha" (was not home) is just an apology
    r"(?:won't|wont|will not|not going to|can't|cannot) be (?:at |in )?(?:home|available|there|around)"
    r"|not (?:at )?(?:home|available)|(?:nahi|nahin|nhi) (?:hounga|hoonga|hungi|hoongi|rahunga|rahungi|milunga|milungi)"
    "|नहीं (?:रहूंगा|रहूँगा|रहूंगी|रहूँगी|मिलूंगा|मिलूँगा|होऊंगा|होऊँगा)", "இருக்க மாட்டே")

ADDRESS_CUE = _rx(
    "address|pincode|pin code|pin|landmark|house no|flat no|makan|pata galat|ghar ka number|पता|पिनकोड|पिन|मकान", "முகவரி|பின்கோடு")
WANT_RX = _rx("want it|want this|want this order|still want|i want|chahiye|venum|चाहिए", "வேண்டும்")
NEGATE_RX = _rx("no|nope|not|wrong|incorrect|change|nahi|nahin|nhi|galat|mat|badlo|नहीं|गलत|मत|बदलो", "இல்லை|தவறு|வேண்டாம்|மாற்று|illa")
YES_WORDS = set("yes yeah yep y correct confirm confirmed right ok okay sure haan han haa ha ji sahi theek thik bilkul "
                "हाँ हां हा जी सही ठीक बिल्कुल ஆம் ஆமாம் ஆமா சரி aam aama aamaam sari seri 👍 👌 ✅".split())
YES_FILLER = set("it's its it is that that's this all good please pls thanks thank you hai h kar do karo kijiye go ahead "
                 "है कर दो कीजिए धन्यवाद நன்றி bhai bhaiya sir".split())


@dataclass
class Address:
    line1: str | None = None
    landmark: str | None = None
    pincode: str | None = None
    bad_pincode: str | None = None  # digits that were clearly meant as a pincode but cannot be one

    def __bool__(self):
        return any((self.line1, self.landmark, self.pincode, self.bad_pincode))


@dataclass
class Understanding:
    intent: str | None = None
    day: dt.date | None = None
    slot: str | None = None
    address: Address = field(default_factory=Address)
    rto_reason: str | None = None
    yes: bool = False
    no: bool = False


def understand(raw: str, today: dt.date) -> Understanding:
    text = clean(raw)
    u = Understanding(yes=is_yes(text), no=bool(NEGATE_RX.search(text)))
    u.day, u.slot = find_day(text, today), find_slot(text)
    if is_opt_out(text):
        u.intent = OPT_OUT
        return u
    away = bool(AWAY_RX.search(text))
    if away:  # the day named is the one that does not work, so ask for another
        u.day, u.slot, u.no = None, None, True

    u.address = parse_address(text)
    cue, words = bool(DELIVERY_CUE.search(text)), len(text.split())
    wants = set()
    if ADDRESS_CUE.search(text) or (u.address.line1 and (u.address.pincode or u.address.landmark)):
        wants.add(ADDRESS)
    elif u.day and u.slot or ((u.day or u.slot) and (cue or words <= 2)):
        wants.add(REATTEMPT)
    keep = KEEP_ORDER.search(text)
    if not keep and NOT_ORDERED.search(text):
        wants.add(RTO)
        u.rto_reason = "customer says not ordered"
    elif not keep and NOT_WANTED.search(text):
        wants.add(RTO)
        u.rto_reason = "customer does not want it"
    if PREPAID_RX.search(text):
        wants.add(PREPAID)
    if not wants and (away or not u.no and WANT_RX.search(text)):
        wants.add(REATTEMPT)

    if ALREADY_PAID.search(text):
        u.intent = HUMAN  # a payment dispute is not ours to settle
    elif PRICE_RX.search(text) and ADDRESS not in wants:
        u.intent = PRICE
    elif len(wants) == 1:
        u.intent = wants.pop()
    elif ABUSE_RX.search(text):
        u.intent = ABUSE
    elif not wants and HUMAN_RX.search(text):
        u.intent = HUMAN
    return u


def is_opt_out(text: str) -> bool:
    if OPT_OUT_RX.search(text):
        return True
    return bool(STOP_WORD.search(text)) and len(text.split()) <= 3 and not NOT_A_STOP.search(text)


def is_yes(text: str) -> bool:
    """Every word must be a yes-word or filler, so "yes but evening" never counts as a yes."""
    words = re.sub(r"[.,!?।\-]", " ", text.lower()).split()
    return any(w in YES_WORDS for w in words) and all(w in YES_WORDS or w in YES_FILLER for w in words)


def _kept(rx, text: str) -> tuple[bool, str]:
    """Whether rx matches without being negated, plus the text with every match blanked out."""
    found = False
    for m in rx.finditer(text):
        before = text[:m.start()]
        if not (NOT_BEFORE.search(before) or BUSY_BEFORE.search(before) or NOT_AFTER.search(text[m.end():])):
            found = True
    return found, rx.sub(lambda m: "#" * len(m.group()), text)


def find_slot(text: str) -> str | None:
    found = [name for name, rx in SLOTS.items() if _kept(rx, text)[0]]
    if not found and (m := CLOCK.search(text)):
        return _slot_at(int(m[1]), m[2].lower())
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
    days = set()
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
    for m in CALENDAR.finditer(text):
        day = _calendar_day(int(m[1]), m[2], today)
        if day:
            days.add(day)
    return days.pop() if len(days) == 1 else None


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
    r"^.*?(?:(?:full|correct|new|sahi|my|mera|right)? ?address(?: is)? ?:|the address is wrong\.?|wrong address\.?"
    r"|address galat hai\.?|(?:house no|number) (?:is )?missing(?: tha| hai)?\.?|ghar ka number missing tha\.?"
    r"|पता गलत है[।.]?|முகவரி தவறு\.?)\s*", re.I)
_IT_IS = re.compile(r"^(?:it is|it's|address is|my address is|mera address)\s+", re.I)
_LANDMARK = [
    re.compile(r"^(?:landmark(?: is)?|near|opposite|opp\.?|behind|beside|next to)[: ]+(.+)$", re.I),
    re.compile(r"^(.+?) (?:ke|k) (?:paas|pass|saamne|samne|peeche|bagal)(?: mein)?$", re.I),
    re.compile(r"^(.+?) के (?:पास|सामने|पीछे)$"),
    re.compile(r"^(.+?) (?:அருகில்|எதிரில்|பக்கத்தில்)$"),
]


def parse_address(text: str) -> Address:
    text, a = clean(text), Address()
    for m in _PIN.finditer(text):
        digits = m[1].replace(" ", "")
        if len(digits) == 6 and digits[0] != "0":
            a.pincode, a.bad_pincode = digits, None
        elif not a.pincode:
            a.bad_pincode = digits
    rest = _PIN.sub("", text)
    while (shorter := _LEAD.sub("", rest)) != rest:  # "House no is missing. Full address: ..."
        rest = shorter
    rest = _IT_IS.sub("", rest)
    line = []
    for part in (p.strip(" .।-") for p in re.split(r"[,\n]", rest)):
        landmark = next((m[1] for rx in _LANDMARK if (m := rx.match(part))), None)
        if landmark:
            a.landmark = landmark
        elif part:
            line.append(part)
    # A deliverable line needs a house number; without one this is ordinary text.
    if line and re.search(r"\d", line[0]):
        a.line1 = ", ".join(line)
    return a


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
