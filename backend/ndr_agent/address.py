"""Finds an address in a message, whole or in parts: house and street, a known place nearby, the pincode."""

import re
from dataclasses import dataclass

from .digipin import WRITTEN as DIGIPIN
from .spelling import LETTER, clean, rx, usual
from .when import names_a_time
from .yes import is_yes


@dataclass
class Address:
    line1: str | None = None
    landmark: str | None = None
    pincode: str | None = None
    bad_pincode: str | None = None  # digits that were clearly meant as a pincode but cannot be one
    digipin: str | None = None  # the exact place, when the customer shares it
    area: str | None = None  # an address line without a house number: many villages have none
    extra: str | None = None  # "4th floor", "gate no 2": belongs next to the line we already have

    same: bool = False  # "only the pincode is wrong": the house and street on the order are right
    kept: str | None = None  # that line, taken from the order. It is not read out, so a stranger learns nothing

    def __bool__(self):  # `area` alone does not make a message an address
        return any((self.line1, self.landmark, self.pincode, self.bad_pincode, self.digipin, self.extra))

    @property
    def landmark_line(self) -> str | None:
        """What the courier reads next to the street: a known place, the exact place, or both."""
        return ", ".join(filter(None, (self.landmark, self.digipin and f"DIGIPIN {self.digipin}"))) or None


_PIN_NAME = r"(?:pin ?code|pin|पिन ?कोड|पिन|பின்கோடு|பின்)"
_PIN_LABEL = rf"(?:{_PIN_NAME}(?:\s*(?:number|nambar|no\.?|is|hai|है|:|-))*|is|:|-)?\s*"
SPLIT_PIN = re.compile(rf"({_PIN_NAME}\D{{0,12}}\d{{4}}) (\d\d)(?!\d)", re.I)  # "pin code is 4110 45"
_PIN = re.compile(rf"{_PIN_LABEL}(?<![\d/-])(\d{{3}} \d{{3}}|\d{{4,7}})(?![\d/-])", re.I)
_LEAD = re.compile(
    r"^.*?(?:(?:full|correct|new|sahi|my|mera|right)? ?address(?: is)? ?:|(?:address|location) (?:has |is |was )?(?:changed|change|shifted|updated) (?:to|hokar)|(?:address|pata|पता|एड्रेस|முகவரி) ?(?:is|hai|है)? ?[:=]|(?:address|pata) is(?! (?:wrong|correct|right|incorrect|not|the same|same|ok|fine))|(?:correct|sahi|new|naya) (?:address|pata) (?:hai )?(?=\d|flat|house|h no|plot|makan)|(?:shifted|moved) to|(?:new )?address (?:should|would|will) be|new address(?: is)?|naya address(?: hai)?|नया पता(?: है)?|புதிய முகவரி|(?:new|correct) one ?:|the address is wrong\.?|wrong address\.?"
    r"|address galat hai\.?|(?:galat|galt|glt) (?:pata|pta|address|adress) (?:hai|h)\.?|(?:house no|number) (?:is )?missing(?: tha| hai)?\.?|ghar ka number missing tha\.?"
    r"|पता गलत है[।.]?|முகவரி தவறு\.?"
    r"|(?:(?:the|my|mera|en|ennoda) )?(?:address|adress|pata|pta|mugavari) (?:is |was )?(?:thapp[ua]|galat|galt|glt|wrong|incorrect|incomplete|adhoora|maari\w*)(?: (?:hai|h|tha|iruk\w*|anna|bro|bhaiya|sir))*(?=\W)[.,:!]?)\s*", re.I)
# More ways to start: "Correct one is ...", "Sahi address ye hai: ...". These words are talk, not part of the street.
OPENING = re.compile(r"^\W*(?:(?:correct|new) one(?: is)?|(?:it|this) should be|actually it is|update (?:it )?to|(?:please |pls )?(?:change|update) (?:my |the )?(?:delivery )?address to|i (?:live|stay) (?:at|in)|correct is|is address pe bhej\w*|sahi address (?:ye|yeh) hai|(?:(?:naya )?address )?likh (?:lo|lijiye)"
                     r"|(?:mera )?address badal gaya hai|address change ho gaya hai|ghar ka number (?:reh|rah) gaya tha|address galat likha hai|sahi (?:address|pata)(?: hai)?"
                     r"|(?:मेरा |कृपया )?(?:सही )?पता(?: (?:गलत (?:लिखा है|था|है)|बदल गया है|ठीक कर दीजिए|यह है|है))?|(?:சரியான|புதிய) முகவரி|முகவரி (?:தவறாக உள்ளது|தவறு|தப்பு))(?!\w)\s*[.।:,=-]*\s*", re.I)
_IT_IS = re.compile(r"^(?:it is|it's|its|which is|that is|that's|the rest is|rest is|yeh hai|address is|my address is|mera address)\s+", re.I)
NOT_THAT_ONE = re.compile(r"^\s*(?:no(?:[,!]\s*|\s+(?=it))|(?:nahi|nahin|nhi|नहीं|illa|இல்லை)[,.!]?\s+)", re.I)  # "No, 12 Gandhi Street". But "No. 12" is a number
_LANDMARK = [
    re.compile(r"^(?:(?:change )?(?:the |my |nearest |nearby )?(?:landmark(?! (?:residency|towers?|apartments?|heights|society|complex|plaza|enclave|villas?)\b)|लैंडमार्क|லேண்ட்மார்க்)(?: (?:is|hai|should be|will be|change(?:d)?(?: to)?|to|ko))*|near|opposite|opp\.?|behind|beside|next to)[: ]+(.+)$", re.I),
    re.compile(r"^(.+?) (?:ke|k) (?:paas|pass|pas|najdeek|saamne|samne|peeche|bagal)(?: mein| me)?(?: (?:wali|wala|waali|waala) (?:gali|galli|road|building|ghar|makan|jagah))?(?: (?:mera |hamara )?(?:ghar|makan|flat))?(?: hai)?$", re.I),
    re.compile(r"^(.+?) के (?:पास|सामने|पीछे)(?: (?:मेरा )?(?:घर|मकान))?(?: है)?$"),
    re.compile(r"^(.+?) (?:அருகில்|அருகே|எதிரில்|எதிர்ல|பக்கத்தில்|பக்கத்துல|கிட்ட|pakkathula|pakathula|ethirla|edhirla)(?: (?:iruk\w*|veedu|வீடு|இருக்கு?))*$", re.I),
]


_HOUSE_WORD = r"(?:flat|house|door|plot|shop|room|h|makan|makaan|फ्लैट|मकान|दुकान|பிளாட்|வீட்டு|கதவு)"
_NUMBER_WORD = r"(?:number|no\.?|nambar|नंबर|नं\.?|संख्या|எண்|#)"
# Talk around an address: "sir my house is 23 Laxmi Nagar", "... please deliver".
TALK_BEFORE = re.compile(rf"^(?:(?:ok|okay|yes|haan|ha|ji|sir|madam|mam|bhai|bhaiya|bro|anna|please|pls|likho|likhiye|deliver(?: it)? (?:to|at)|send(?: it)? (?:to|at)|(?:my|mera|the)? ?(?:house|home|ghar|address|pata) (?:is|hai)"
                         rf"|(?:my |the )?address|(?:मेरा )?(?:पता|एड्रेस|घर) (?:है)?|(?:என் )?(?:முகவரி|அட்ரஸ்)|हाँ|जी|भैया|ஆமா|சார்)[ ,:-]+)+(?=\d|#|{_HOUSE_WORD}\b|{_NUMBER_WORD})", re.I)
TALK_AFTER = re.compile(r"[ ,]+(?:(?:pe|par|me|mein|ko) )?(?:bhej (?:dena|do|dijiye)|bhejo|please(?: deliver| send)?|pls|thanks|thank you|deliver(?: karo| please)?|likho|likhna|likhiye)\W*$", re.I)
ALL_FINE = re.compile(r"(?:(?:is|are|hai) (?:correct|right|fine|ok|same)|sahi(?: hai)?|सही(?: है)?)$", re.I)  # "flat 302 is correct but ..."
IT_WAS_WRONG = re.compile(r"^(?:is |was )?(?:wrong|galat|galt|incorrect|not correct|गलत|thappu|தவறு)(?: (?:hai|h|है|tha))?$", re.I)
PLACE = rx("village|post|ward|thana|tehsil|taluk|district|dist|colony|nagar|gaon|gaanv|gram|tola|mohalla|muhalla|basti|bazaar|bazar|chowk|road|street|gali|lane|marg|vihar|puram|pur|theru|oor"
            "|गाँव|गांव|ग्राम|टोला|मोहल्ला|मुहल्ला|बस्ती|बाजार|चौक|रोड|गली|मार्ग|नगर|वार्ड|थाना|जिला|कॉलोनी", "தெரு|ஊர்(?!ல)|கிராம|நகர்|சாலை|காலனி|வார்டு")
HOME = rx("house|flat|door|plot|makan|block|tower|floor|apartments?|villa|building|residency|society|sector|phase|layout|enclave|cross|main|h no|फ्लैट|मकान", "பிளாட்|வீட்டு எண்")
QUESTION = rx("tell me|what|who|why|how|when|which|hello|hi|hey|kya|kaun|kyu|kyun|kaise|kab|namaste|क्या|कौन|क्यों|कैसे|कब|नमस्ते|हेलो", "என்ன|யார்|ஏன்|எப்படி|எப்போ|வணக்கம்|enna|epdi|yaaru|yen")
TALK = rx("i|i'm|i've|my|sorry|think|please|it|you|typed|wrong|oh|actually|hi|hello|the|main|maine|mera|galat|maaf|ho gaya|मैं|मैंने|मेरा|गलत|माफ", "நான்|என்|தவறு|மன்னி")
# Not the name of a place: "leave me", "baad mein batata hoon", "don't know". On usual spellings.
TALKING = rx("i|me|we|you|am|will|wait|later|leave|busy|know|idea|hoon|raha|rahi|rahe|batata|batati|bataunga|batao|baad|abhi|ruko|pata|nothing|none|मैं|हूँ|रहा|रही|बाद|अभी|रुको|पता|नहीं", "theriya|naan|apram|தெரிய|நான்|அப்புறம்")
SENTENCE = r"[,\n]| (?:but|lekin|magar|लेकिन|ஆனா|ஆனால்)(?: |$)|(?<=[^\W\d_]{3})[.!।] +(?=[^\W\d_])"  # not after "No." or "M.G."
HOUSE_IS = re.compile(r"^(?:the |my |mera |meri )?(?:house|flat|door|plot|makan|makaan|ghar ka) (?:number|no\.?|nambar) (?:is|hai) +(?=\S*\d)", re.I)
LEFTOVERS = {"not", "nahi", "it", "it is", "the", "my", "and", "is", "aur", "hai", "mera", "और", "है", "மற்றும்", "the area"}
# "12 rose road near sbi atm". Only after a number: "the rider was near my house" is no address.
IN_ONE_BREATH = re.compile(r"(\d|\d[^\n]*?[^,\n ]) +((?:near|opposite|opp\.?|behind|beside|next to|(?:nearest )?landmark(?! (?:residency|towers?|apartments?|heights|society|complex|plaza|enclave|villas?)\b)(?: is)?:?) )", re.I)
NO_NUMBER = rx(r"no (?:house|flat|door) (?:number|no)|(?:house|flat|door|ghar ka|makan ka|makaan)? ?(?:number|no|nambar) (?:nahi|nahin|nhi|illa)|(?:don't|dont|do not) have (?:a |any )?(?:house |flat |door )?number"
                "|नंबर नहीं|नम्बर नहीं", "எண் இல்லை|நம்பர் இல்லை")


_NTH = r"(?:\d{1,2}(?:st|nd|rd|th)?|ground|first|second|third|fourth|fifth|top|last|pehl[ai]|doosr[ai]|dusr[ai]|teesr[ai]|chauth[ai])"
EXTRA = re.compile(
    rf"(?<!{LETTER})(?:{_NTH} (?:floor|manzil|manjil|mala)|floor (?:no\.? ?|number )?\d{{1,2}}|(?:gate|block|wing|tower|lift) (?:no\.? ?|number )?(?:\d{{1,3}}[a-z]?|[a-z])(?!{LETTER})"
    rf"|(?:पहली|दूसरी|तीसरी|चौथी|पाँचवीं|ग्राउंड|\d{{1,2}}(?:वीं|वी)?) (?:मंजिल|फ्लोर)|गेट (?:नंबर )?\d+"
    rf"|(?:\d{{1,2}}(?:வது|ஆவது)?|முதல்|இரண்டாவது|மூன்றாவது|நான்காவது) (?:மாடி|தளம்)|\d{{1,2}}(?:vadhu|vathu|th)? maadi)", re.I)
FLAT_NUMBER = re.compile(rf"(?<!{LETTER})(?:flat|house|door|plot|makan|makaan|फ्लैट|मकान|பிளாட்|வீட்டு)(?: ?(?:number|no\.?|नंबर|எண்))? ?\d", re.I)
AREA_IS = re.compile(r"^(?:no,? |yes,? )?(?:the |my )?(?:area|locality|colony|society|city)(?: name)? (?:is|hai) ([^\d,.]{3,40})$", re.I)
LANDMARK_ENDS = re.compile(r",? (?:not|nahi|नहीं|illa|இல்லை) .*$|,? [^ ]+ (?:nahi|नहीं|illa|இல்லை)$| (?:hai|है)$", re.I)  # "hdfc bank hai", "hdfc bank not sbi"


HOUSE_NUMBER_NEXT = re.compile(rf"(?:(?<!{LETTER})(?:{_HOUSE_WORD}(?: ?{_NUMBER_WORD})?|{_NUMBER_WORD})|#)(?: is| hai| है)? ?[:-]? ?$", re.I)


def _is_house_number(text: str, m: re.Match, has_pincode: bool) -> bool:
    """"Apartment 1204, Tower 3": four digits with more address after them. A pincode comes last or has its name."""
    if not m[1].isdigit() or len(m[1]) != 4 or re.search(_PIN_NAME, text[max(0, m.start() - 14):m.end()], re.I):
        return False
    if OLD_BEFORE.search(text[:m.start(1)]) or OLD_AFTER.search(text[m.end(1):]):
        return False
    return has_pincode or bool(HOUSE_NUMBER_NEXT.search(text[:m.start(1)])) \
        or bool(re.match(r"[, ]+(?:\d+[a-z]{2}|[^\W\d_]{3})", text[m.end():])) and not _LANDMARK[0].match(text[m.end():].strip(" ,"))


# "pin 400001 sorry, pehle 411001 likh diya tha": a corrected mistake, not the pincode
OLD_BEFORE = re.compile(r"\b(?:pehle|pahle|earlier|old|purana|galat|wrong|not)(?: \w+){0,2}\W*$|(?:पहले|पुराना|गलत)\W*$", re.I)
OLD_AFTER = re.compile(r"^\W*(?:(?:was|is|galat|pehle|earlier|wrong|nahi|nhi|गलत|पहले|नहीं|not(?!\W*\d{6}))(?![\w\u0900-\u097f])(?! correct| right)|likh diya)", re.I)


# "Only the pincode is wrong", "the rest is the same". Not "only the pincode is correct".
_FINE = r"(?:same|correct|right|fine|ok|okay|sahi|theek|thik|wahi|wohi|सही|वही|ठीक|सेम|சரி|அதே)"
SAME = rx(
    rf"(?:only|just|sirf|bas|keval|सिर्फ|केवल|बस) (?:the |my |mera |मेरा )?{_PIN_NAME}(?! (?:is |hi |ही )?{_FINE})|{_PIN_NAME} (?:only|mattum|மட்டும்)(?! (?:is )?{_FINE})"
    rf"|(?:address|pata|rest|everything|everything else|baa?ki|baa?ki sab|baa?ki address|house|पता|एड्रेस|बाकी|बाकी सब|முகவரி|மற்ற(?:து|தெல்லாம்)?) (?:is |are |to |hi |तो |ही )*(?:the )?{_FINE}(?! (?:nahi|नहीं|illa|இல்லை))|same address(?! (?:nahi|illa))")


# The first digits of a pincode name the city, for the places we serve most and the towns right next to them.
CITY_OF = {"110": "Delhi", "1220": "Gurugram", "2010": "Ghaziabad", "2013": "Noida", "226": "Lucknow", "302": "Jaipur", "4000": "Mumbai", "4001": "Mumbai",
           "4006": "Thane", "4007": "Navi Mumbai", "411": "Pune", "500": "Hyderabad", "560": "Bengaluru", "600": "Chennai", "6410": "Coimbatore", "800": "Patna"}


def city_for(pincode: str, city: str, old_pincode: str = "") -> str:
    """"I moved to Delhi": the new pincode decides the city. The order's own city stays when the parcel stays in the same area
    ("New Delhi", "Secunderabad"), and when we do not know the pincode."""
    new, old = (CITY_OF.get((pin or "")[:3]) or CITY_OF.get((pin or "")[:4]) for pin in (pincode, old_pincode))
    return new if new and new != old and new.lower() != " ".join(city.split()).lower() else city


def parse_address(text: str) -> Address:
    a = _parts(text)
    if not a.line1 and SAME.search(usual(clean(text))):
        a.same, a.area = True, None
    return a


def _parts(text: str) -> Address:
    text, a = clean(text), Address()
    if m := DIGIPIN.search(text):
        a.digipin, text = m[1].replace("-", "").upper(), DIGIPIN.sub("", text)
    text = SPLIT_PIN.sub(r"\1\2", text)
    pins = list(_PIN.finditer(text))
    has_pincode = any(len(m[1].replace(" ", "")) == 6 for m in pins)
    pins = [m for m in pins if not _is_house_number(text, m, has_pincode)]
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
    rest = NOT_THAT_ONE.sub("", rest)
    rest = TALK_AFTER.sub("", rest.rstrip(" .,!।-"))
    while (shorter := OPENING.sub("", TALK_BEFORE.sub("", _LEAD.sub("", rest)))) != rest:  # "House no is missing. Full address: ..."
        rest = shorter
    rest = rest.lstrip(" :=-")  # "नया पता: मकान 22" leaves its colon behind
    rest = _IT_IS.sub("", re.sub(r"\bopp\. ?", "opposite ", rest, flags=re.I))
    line, landmark_next = [], False
    for part in (p.strip(" .।-!") for p in re.split(SENTENCE, IN_ONE_BREATH.sub(r"\1, \2", rest))):
        part = HOUSE_IS.sub("", _IT_IS.sub("", OPENING.sub("", part)))
        if part.lower() in LEFTOVERS or is_yes(part) or line and names_a_time(usual(part)) and not (PLACE.search(part) or HOME.search(part)):
            continue  # also "come tomorrow evening" after the street
        if ALL_FINE.search(part):
            continue
        landmark = next((m[1] for rx in _LANDMARK if (m := rx.match(part))), None) or landmark_next and not re.search(r"\d", part) and part
        landmark_next = bool(landmark and IT_WAS_WRONG.match(landmark))  # "landmark wrong hai, HDFC bank likho"
        if landmark_next:
            continue
        if landmark and not re.match(r"\d+[a-z]? \w", landmark):  # "23 laxmi nagar hanuman mandir ke paas" holds the house, too
            a.landmark = LANDMARK_ENDS.sub("", TALK_AFTER.sub("", landmark))
        elif part:
            line.append(part)
    # "Sorry, I typed it wrong. Flat 9, Rose Apartments": the words before the house number are talk, not address.
    first = next((i for i, part in enumerate(line) if re.search(r"\d", part)), 0)
    line = [part for i, part in enumerate(line) if i >= first or not TALK.search(part)]
    # A deliverable line needs a house number; without one this may be ordinary text, or a village.
    is_time = line and names_a_time(usual(line[0])) and not any(place.search(", ".join(line)) for place in (PLACE, HOME))  # "24th afternoon", "come tomorrow before 11"
    if line and (re.search(r"\d", line[0]) or FLAT_NUMBER.search(", ".join(line))) and not is_time:  # also "Rose Apartments, Flat 9"
        a.line1 = ", ".join(line)
    elif line and not NO_NUMBER.search(rest):
        a.area = ", ".join(line)
    said = ", ".join(line)
    if (m := EXTRA.search(said)) and not re.search(r"\d", EXTRA.sub(" ", said)):  # no other number, so no house number
        a.extra = m[0]
    elif m := AREA_IS.match(said):
        a.extra = m[1].strip()
    return a


MY_HOME = rx(r"(?:live|living|stay|staying|reside|residing) (?:in|at|near|opposite|behind)|(?:house|flat|door|plot) (?:number|no)|ke (?:peeche|saamne|samne)|(?:ghar|makan|flat) (?!pe|par|me|mein|nahi|aa)\w+(?: \w+){0,4} (?:hai|mein|ke paas)"
             "|के (?:पीछे|सामने|पास)|(?:रहता|रहती|रहते) (?:हूँ|हैं)|மாடி|வீட்டு எண்")


def holds_address(text: str) -> bool:
    """Such a text never goes to an outside AI. Names, numbers and places in other texts get masked."""
    a = parse_address(text)
    return bool(a.line1 or a.landmark or a.pincode or MY_HOME.search(usual(clean(text))))


_NUMBER = r"\d+[a-z]?(?:/\d+)?"
_HOME = r"flat|house|door|plot|makan|makaan|ghar|फ्लैट|फ़्लैट|मकान|घर|பிளாட்|வீட்டு"
HOME_NUMBER = re.compile(rf"(?:{_HOME})(?: ka| का)? ?(?:number|no\.?|nambar|नंबर|எண்)?(?: is| hai| है)? ({_NUMBER})", re.I)
NOT_NUMBER = re.compile(rf"\bnot (?:{_HOME})? ?{_NUMBER}|{_NUMBER} (?:nahi|nahin|nhi|illa|नहीं|இல்லை)", re.I)


_KINDS = ("gali|galli|gully|lane|गली", "street|theru|தெரு", "sector|सेक्टर|செக்டர்", "phase|फेज", "block|ब्लॉक", "tower|wing|टावर", "cross", "main", "ward|वार्ड")


def fix_part(line: str | None, text: str) -> str | None:
    """"No, gali number 4": only that number changes. "" if the saved line has no gali: then we ask for the street again."""
    for kind in _KINDS:
        number = rf"(?:(?:{kind})(?: ?{_NUMBER_WORD})? ?(\d+[a-z]?)|(\d+)(?:st|nd|rd|th)? (?:{kind}))(?!{LETTER})"
        said = re.sub(rf"\bnot (?:{number}|\d+)|(?:{number}|\d+) (?:nahi|nahin|नहीं|illa|இல்லை)", "", clean(text), flags=re.I)
        if (new := re.search(number, said, re.I)) and only_numbers(said.replace(new[0], " ")):
            old = list(re.finditer(number, line or "", re.I))
            return line.replace(old[0][0], old[0][0].replace(old[0][1] or old[0][2], new[1] or new[2])) if len(old) == 1 else ""
    return None


def fix_number(line: str | None, text: str) -> str | None:
    """"No, it's flat 18, not 8": the saved line with only that number changed. The customer is asked again."""
    said = NOT_NUMBER.sub("", clean(text))
    new, old = HOME_NUMBER.search(said), list(HOME_NUMBER.finditer(line or "")) or list(re.finditer(rf"({_NUMBER})", line or ""))
    if not new or len(re.findall(r"\d+", said)) != 1 or len(old) != 1 or not only_numbers(said):  # "flat 12, Green Park" is a new street, too
        return None
    if re.match("flat|फ्लैट|பிளாட்", new[0], re.I) and not HOME_NUMBER.search(line):  # "12 MG Road" keeps its 12
        return f"Flat {new[1]}, {line}"
    return line[:old[0].start(1)] + new[1] + line[old[0].end(1):]


ONLY_A_NUMBER = set("no not nahi nahin number wrong galat correct right sahi that that's meant i typed mistake flat house door plot makan ghar नहीं गलत सही இல்லை illa thappu yes yeah ok okay haan han ha ji but par lekin magar it is its it's the my mera only hai h bhai sir please sorry actually हाँ जी पर लेकिन है ஆம் ஆனா aama seri aana".split())


def only_numbers(text: str) -> bool:
    """No street and no building in it: "sorry, it is flat 4"."""
    return all(w in ONLY_A_NUMBER or re.match(r"\d", w) for w in re.sub(r"[.,!।]", " ", HOME_NUMBER.sub(" ", clean(text)).lower()).split())


def only_a_number(text: str) -> bool:
    """"Yes, but flat 4": nothing but the number, so the street we have stays."""
    return bool(HOME_NUMBER.search(clean(text))) and only_numbers(text)
