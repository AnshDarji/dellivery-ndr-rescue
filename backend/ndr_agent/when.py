"""Which day, and which part of the day?

Every day and time in a message gets a verdict from the words around it: wanted, refused or past.
English puts those words before the day ("come tomorrow", "not today"), Hindi and Tamil after it ("kal aana", "kal nahi").
One day left over is the answer. None, or several, and we ask.
"""

import datetime as dt
import re
from dataclasses import dataclass, field

from .spelling import LETTER, rx

SLOTS = {
    "morning": rx("(?:before|by) (?:noon|12)|12 (?:baje )?se pehle|before lunch|lunch (?:se|ke) pehle|लंच से पहले|mornings?|subah|savere|sawere|first half|सुबह|सवेरे", "காலை|ka+lai|kaathala"),
    "afternoon": rx("afternoons?|(?<!before )(?<!by )noon|after lunch|(?<!before )(?<!after )lunch(?! (?:se|ke) pehle)|लंच(?! से पहले)|second half|dopahar|दोपहर", "பிற்பகல்|மதிய|மத்திய|மத்யா|ma(?:dh|th|d)h?i?ya+n?[ao]?m"),
    "evening": rx("after (?:my )?(?:office|work|college|school|duty)|(?:office|duty|college) (?:ke|se) baad|(?:ऑफिस|दफ्तर) (?:के|से) बाद|evenings?|eve|tonight|night|shaam|raat|rat(?= ko)|शाम|रात", "(?:ஆபீஸ்|ஆபிஸ்|வேலை) முடி|office mudi|sa+[iy]+an(?:g|th|dh)\\w*|சாயங்கால|சாயந்தர|மாலை|இரவு|சாய[ங்ந]+[கத]|ராத்திரி|நைட்|ma+lai|sa+y[ao]?n?(?:gal|dh?[ai]r|th[ai]r)|ra+thiri"),
}
_NOW_IF = "bhej|bhejo|bhej do|bhejna|bhejiye|aao|aa jao|aaiye|le aao|de do|deliver"
RELATIVE_DAYS = [  # longest first: "day after tomorrow" contains "tomorrow"
    (2, rx("day after tomorrow|day after|parso|परसों", "நாளை மறுநாள்|naalai marunaal")),
    (1, rx("tomorrow|kal|कल", "நாளை|naalai")),
    (0, rx(rf"today|tonight|this(?= (?:morning|afternoon|evening))|right now|immediately|turant|(?<=send )now|(?<=come )now|(?<=deliver )now|(?<=bring )now|(?<=send it )now|(?<=deliver it )now|(?<=bring it )now|(?<=available )now|(?<=home )now|(?<=free )now"
           rf"|abhi(?= (?:{_NOW_IF}))|अभी(?= (?:भेज|आ|ले आ|दे))|aaj|आज|तुरंत|ippo(?:ve|ive)?(?= (?:vaanga|anu|kudu|kondu))", "இன்று|இப்பவே|innaiku")),
]
WEEKDAYS = [  # with the short and spoken forms; "sat baje" is seven o'clock, and "sun" alone is "listen"
    rx("monday|mon|som(?= ko)|som ?[vw]aa?r|सोम(?= को)|सोमवार|मंडे", "திங்க|thinga"),
    rx("tuesday|tue|mangal(?= ko)|mangal ?[vw]aa?r|मंगल(?= को)|मंगलवार|ट्यूजडे", "செவ்வா|[sc]h?ev+a+i"),
    rx("wednesday|wed|budh|budh ?[vwb]aa?r|बुध(?= को)|बुधवार|वेडनेसडे", "புத[ன்ங]|[bp]u(?:dh|th|d)h?an(?!am)"),
    rx("thursday|thu|(?:guru|veer|vir|brihaspati)(?= ko)|(?:guru|veer|vir|brihaspati) ?[vw]aa?r|(?:गुरु|गुरू|वीर|बृहस्पति)(?= को)|(?:गुरु|गुरू|वीर|बृहस्पति)वार|थर्सडे", "வியாழ|v[iy]+[ya]+(?:zh?|l)[ah]"),
    rx("friday|fri|shukra?(?= ko)|shuk[ar]+ ?[vw]aa?r|शुक्र(?= को)|शुक्रवार|फ्राइडे", "வெள்ளி|vel+i(?:k|\\b)"),
    rx("saturday|sat(?! ?(?:baje|bje|log|ghante))|shani(?= ko)|shani ?[vw]aa?r|शनि(?= को)|शनिवार|सैटरडे", "சனி|sani(?= ?(?:kk?i[zl]|ku|kku| vaanga|$))"),
    rx("sunday|sun(?= (?:morning|afternoon|evening|ko|subah|shaam|vaanga)|$)|ravi ?[vw]aa?r|[ie]t[vw]aa?r|रविवार|इतवार|संडे", "ஞாயி|[gn]+[iy]*aa?yi[rt]"),
]
NEXT_WEEKDAY = re.compile(r"(?:next|next week|coming|agle|agli|adutha|अगले|அடுத்த)(?: week)? $", re.I)  # on a Monday, "next Monday" is not today
_NEXT_WEEK = r"next week|(?:agle|agli) (?:hafte|haftey|week)|अगले (?:हफ्ते|सप्ताह)|adutha (?:va+ra?m?|week)|அடுத்த வார[^ ]*"  # these name the week, so "Wednesday" is not this one
IN_NEXT_WEEK = re.compile(rf"(?:{_NEXT_WEEK})(?: on| ke| ki| के| की| ka)? $", re.I)
_WEEKDAY = "|".join(f"(?:{day.pattern})" for day in WEEKDAYS)
WEEK_COMMA_DAY = re.compile(rf"([^,.;!?]*?(?:{_NEXT_WEEK})) *[,–—-]? *(?:on )?(?={_WEEKDAY})", re.I)  # "next week, on Wednesday" is one thing
DAY_COMMA_WEEK = re.compile(rf"((?:{_WEEKDAY}){LETTER}*(?: {LETTER}+)?) *, *(?=(?:{_NEXT_WEEK}) *(?:please|pls|ok)?(?:[,.;!?]|$))", re.I)
MONTHS = ["jan", "feb", "mar", "apr", "may", "jun", "jul", "aug", "sep", "oct", "nov", "dec"]
_NAMES = "(jan|feb|mar|apr|may|jun|jul|aug|sep|oct|nov|dec)(?:uary|ruary|ch|il|e|y|ust|t|tember|ober|ember)?"
_SPOKEN = {"दिसंबर": "dec", "जनवरी": "jan", "டிசம்பர்": "dec", "ஜனவரி": "jan", "disambar": "dec"}
_MONTH = f"(?:{_NAMES}|({'|'.join(_SPOKEN)}))"
_NOT_A_HOUSE = r"(?<!no )(?<!no\. )(?<!no\.)(?<!number )(?<!flat )(?<!house )(?<!plot )(?<!door )(?<!makan )(?<!sector )(?<!नंबर )(?<!मकान )(?<![\d/.-])"
_TIMES = "morning|afternoon|evening|night|subah|dopahar|shaam|kaalai|madhiyam|maalai|सुबह|दोपहर|शाम|காலை|மதிய|மாலை"
OF_NEXT_WEEK = re.compile(rf"{LETTER}*(?: (?:{_TIMES}))? (?:of )?(?:{_NEXT_WEEK})", re.I)  # "Wednesday morning next week"
DATE = re.compile(rf"(?<!\d)(\d{{1,2}})(?:st|nd|rd|th)? ?(?:of )?{_MONTH}(?!{LETTER})", re.I)  # "24 dec", "24th of december"
DATE_AFTER = re.compile(rf"(?<!{LETTER}){_MONTH} (\d{{1,2}})(?:st|nd|rd|th)?(?![\d:])", re.I)  # "dec 24"
SLASHED = re.compile(r"(?<![\d/-])(\d{1,2})[/-](\d{1,2})(?:[/-](?:20)?2\d)?(?![\d/-])")  # "23/12"; also a house number, so only a near date counts
ORDINAL = re.compile(  # "on 24th", "24th afternoon", but not "4th floor"
    rf"(?<!{LETTER})(\d{{1,2}})(?:st|nd|rd|th)(?!{LETTER})(?! ?(?:floor|cross|main|street|road|block|phase|stage|lane|sector|avenue|time|attempt|day|week|month|one|person|delivery|parcel|call|message|missed|std|class))", re.I)
# Only the number: "24 tarikh", "24 ko", "24ஆம் தேதி", "date 24", "24 morning". Counts when that date is near, and is no house number.
DAY_NUMBER = re.compile(
    rf"{_NOT_A_HOUSE}(\d{{1,2}})(?:th)?[ -]?(?:(?:ஆம்|ம்|ந்|aam|am|m) ?)?(?:taa?ri?e?e?kh?|date|तारीख|तारिख|ko|को|ku|kku|க்கு|தேதி|the?a?th?d?h[iy]|thedhi)(?!{LETTER})"
    rf"|(?<!{LETTER})(?:date|on|or) (\d{{1,2}})(?![\d:/-]| ?(?:am|pm|baje|o.?clock))"
    rf"|{_NOT_A_HOUSE}(1[3-9]|2\d|3[01]) (?=(?:{_TIMES})(?!{LETTER})(?! (?:street|road|nagar|colony))|(?:or|ya) [\d#])", re.I)
_COUNT = {"one": 1, "ek": 1, "oru": 1, "एक": 1, "ஒரு": 1, "two": 2, "a couple of": 2, "do": 2, "rendu": 2, "दो": 2, "ரெண்டு": 2, "இரண்டு": 2,
          "three": 3, "teen": 3, "moonu": 3, "तीन": 3, "மூணு": 3, "மூன்று": 3}
_N = rf"(\d|{'|'.join(_COUNT)})"
IN_DAYS = re.compile(  # "in 2 days", "do din baad"
    rf"(?<!{LETTER})(?:(?:in|after) {_N} days?|{_N} days? (?:later|after|from now)|{_N} (?:din|दिन) (?:ke |के )?(?:baad|बाद)|{_N} (?:naal|நாள்) (?:ka[zl]h?i|apram|apuram|aprom|pinnadi|கழி|அப்புறம்|பிறகு){LETTER}*)(?!{LETTER})", re.I)
# "Not tomorrow, the next day" counts from the day named before it.
NEXT_DAY = rx(r"(?:the )?next day|(?:the )?day after(?: that)?(?! tomorrow)|agle din|uske (?:agle din|baad (?:wale|vale) din)|(?:उसके )?अगले दिन|उसके बाद (?:वाले )?दिन",
              "(?:adhuku |athuku )?adutha na+l|(?<!naalai )marunaal|(?:அதுக்கு |அதற்கு )?அடுத்த நாள்|(?<!நாளை )மறுநாள்")
AFTER_THAT = re.compile(r"after that$|^uske|^उसके|^adhuku|^athuku|^அதுக்கு|^அதற்கு", re.I)  # can only mean one day, so the day before it is not a choice

# Hours. "5 baje" has no am or pm; deliveries happen by day, so 9 to 11 is morning and 4 to 8 evening.
CLOCK = re.compile(rf"(?<![\d/-])(\d{{1,2}})(?:[:.]\d\d)? ?(?:(am|pm|baje|bje|बजे|o'?clock)(?!{LETTER}|m? ?the?d?th?i|m? ?தேதி)|(மணி|mani(?:kku)?))", re.I)
AFTER_HOUR = re.compile(
    r"\b(?:after|around|post|by) (\d{1,2})(?!\d| ?(?:st|nd|rd|th|days?|hours?|hrs?|min|rupees|rs|jan|feb|mar|apr|may|jun|jul|aug|sep|oct|nov|dec|am|pm|%))"
    r"|\bat (\d{1,2})(?= ?(?:$|[,.]|tomorrow|today|sharp))|\bbetween (\d{1,2})(?!\d)|(?<![\d/-])(\d{1,2}) ?(?:to|-) ?\d{1,2}(?= ?(?:$|[,.?]|baje|kulla|ke beech|mani|o.?clock|in the|tomorrow|today))|(?<!\d)(\d{1,2}) (?:ke baad|के बाद|மணிக்கு மேல|(?:se|से) \d{1,2}(?!\d))", re.I)
BEFORE_HOUR = re.compile(r"\b(?:before) (9|10|11|12)(?!\d)|(?<!\d)(9|10|11|12) (?:baje )?(?:se pehle|tak(?= (?:bhej|aa|de|deliver|le aa)))", re.I)
THAN = rx(r"than (?:the )?\w+")  # "evening is better than morning"
THESE_DAYS = rx("aaj ?kal|आज ?कल")

# --- the words around a day ---
_NOT = r"not|never|cannot|neither|nor|without|except|avoid|skip|nobody|no|any(?:thing| ?day| ?time) (?:but|except)|other than|apart from"
_LITTLE = r"(?: (?:at|be|been|in|to|going|able|the|it|there|you|please|even|a|for|really|now|possible|need|have|want|me|my|parcel|order|is|will))*"
_BACK = (r"(?:be|am|are|is|reach|reaching|coming|come|get|getting) back(?: (?:from|in|to|at) (?:the |my )?\w+)?(?: only)?|return(?:ing)?(?: (?:from|to) (?:the |my )?\w+| home)?|reaching(?: home)?"
         r"|(?:wapas |ghar )?(?:aaunga|aaungi|aayenge|lautunga|lautungi|lautenge|pahunchunga|pahunchungi)|(?:वापस )?(?:आऊंगा|आऊँगा|आऊंगी|आएंगे|लौट[^ ]*|पहुंचूंगा)|(?:thirumbi )?(?:varuven|varuvom|vandhuduven)|வருவேன்|வருவோம்|வந்துடுவேன்")
_BUSY = (r"busy|away|out(?! for delivery)|on leave|at work|working|office|offices|travell?ing|leaving|flight|train|meeting|wedding|function|exam|hospital|doctor|appointment|jaa?na (?:hai|padega)|poganum|जाना (?:है|पड़ेगा)|डॉक्टर|அஸ்பத்திரி|closed|locked|till|until|varaikum|varai|வரைக்கும்|வரை"
         r"|bahar|kaam|shaadi|tala|gaon|sone|soti|sota|बाहर|काम|शादी|ताला|ऑफिस|व्यस्त|velai|velila|oorla|urla|kalyanam|mudi|pootti|moodi|வேலை|ஊர்ல|ஆபீஸ்|ஆபிஸ்|வெளிய|மூடி|பூட்டி|கல்யாண")
_AM_NOT = (r"nahi (?:hoon|hai|hoga|honge|rahunga|rahungi|rahenge|rahega|milunga|milungi)|नहीं (?:हूँ|है|होगा|होंगे|रहूंगा|रहूँगा|रहूंगी|रहूँगी|रहेंगे|रहेगा|मिलूंगा|मिलूँगा)|illa|இல்லை|maatten|மாட்ட[^ ]*")
_WAS = (r"(?:did|have|has|had|was|were) not|(?:was|were)(?: (?:at|in|the|home|there|free|available|waiting|full|whole|all|day)){0,5}|came|received|waited|called|said|told|tried|promised|had|missed|last time|yesterday"
        r"|tha|thi|aaya|aaye|aayi|gaya|gayi|gya|mila|mili|kiya(?! ja)|bola|boli|था|थी|आया|आए|गया|मिला|किया(?! जा)|vandhen|vandhanga|vandhaan|irundhen|irundhom|sonnenga|sonneenga|வந்தேன்|வந்தாங்க|வந்தான்|இருந்தேன்|இருந்தோம்|சொன்னீங்க")
_ASK = (r"come|coming|send|sending|deliver|delivered|delivery|redeliver|bring|drop|give|try|retry|book|schedule|reschedule|arrange|make it|want|need|prefer|collect|take|receive|reach|visit"
        r"|free|available|home|only|ok|okay|fine|good|better|instead|please|works?|chahiye")
_SUITS = (r"ok|okay|fine|good|works?|working|free|available|home|better|best|please|possible|suits?|only|time"
          r"|aana|aa ?jana|aao|aa ?jao|aaiye|aaiyega|aaye|aa sakte|bhej|bhejo|bhejna|bhejiye|bhejiyega|bhijwa|bhijwana|lana|laana|le aana|le aao|laiye|de ?do|de ?dena|dena|dijiye|dedo|dedena|kar do|deliver kar\w*|deliver kijiye|chalega|theek|thik|sahi|milunga|milungi|rahunga|rahungi|hoon|chahiye"
          r"|आना|आओ|आइए|आइएगा|आ जाना|आ जाओ|आ जाइए|भेज|भेजो|भेजना|भेजिए|भेजिएगा|भिजवा|लाना|ले आना|ले आओ|दे दो|दे देना|दे|दीजिए|ठीक|चलेगा|सही|हूँ|मिलूंगा|रहूंगा"
          r"|va+|வா|(?:va+nga|varalam|vandhu|anup|kudu|kodu|kondu|seri|sari|irupen|irukken|iruppom|venum|வாங்க|வாரு|வரலா|வரட்டு|வரவு|வந்து|அனுப்ப|குடு|கொடு|கொண்டு|சரி|ஓகே|இருப்பேன்|இருக்கேன்|வேண்டும்)[^ ]*")
_VERBS = (r"aana|aa ?jana|aao|aa ?jao|aaiye|aaiyega|bhej|bhejo|bhej do|bhejna|bhejiye|bhejiyega|lana|laana|le aana|le aao|de ?do|de ?dena|dijiye|dedo|dedena"
          r"|आना|आओ|आइए|आ जाना|आ जाओ|भेज|भेजो|भेजना|भेजिए|भेज दो|लाना|ले आना|ले आओ|दे दो|दे देना|दीजिए|(?:va+nga|anup|kudu|kodu|kondu|வாங்க|அனுப்ப|குடு|கொடு|கொண்டு)[^ ]*")
_NAHI = r"nahi|mat|नहीं|मत|vendam|வேண்டாம்|mudiya(?:dh?u|th?u|adh?u|ath?u|la)\w*|முடிய(?:ாது|ல|வில்லை)[^ ]*|thavira|தவிர|illama|chh?od\w*|छोड़[^ ]*|छोड[^ ]*|alawa|अलावा|band"
_DO = "aana|aao|aaiye|bhejna|bhejo|bhejiye|karna|karo|lana|laana|आना|आओ|भेजना|भेजो|करना|करो|लाना"
BEFORE = re.compile(rf"(?<!{LETTER})(?:(?P<past>{_WAS})|(?P<fact>{_BACK})|(?P<no>(?:{_NOT}){_LITTLE} (?:{_ASK})|{_NOT}|(?:mat|nahi|मत|नहीं) (?:{_DO}))|(?P<busy>{_BUSY}|{_AM_NOT})|(?P<wish>{_ASK}|{_VERBS}))(?!{LETTER})", re.I)
AFTER = re.compile(rf"(?<!{LETTER})(?:(?P<past>(?:(?:{_NAHI}|koi|कोई|yaarum|யாரும்|{_NOT})[^,.]*? )?(?:{_WAS}|varala|வரல)|(?:hona|honi|wala|wali|aana|aani|होना|होनी|वाला|आना) (?:tha|thi|था|थी))"
                   rf"|(?P<no>(?:{_SUITS}) (?:{_NAHI})|{_NOT}|{_NAHI}|{_AM_NOT})|(?P<busy>{_BUSY})|(?P<fact>{_BACK})|(?P<wish>{_SUITS}))(?!{LETTER})", re.I)
NOT_FOR_IT = re.compile(r"^ ?(?:is |will )?not (?:possible|ok|okay|good|fine|free|available|work|working)", re.I)  # "delivery tomorrow is not possible"
NOT_THE_NEXT = re.compile(r"(?:^| )(?:but |and )?(?:not|except)(?: on| in| the| at)*\s*$", re.I)  # "Wednesday, not Thursday"
REST_OF_IT = re.compile(rf"^(?: (?:chahiye|aana|aao|aaiye|bhejna|bhejo|ho|payega|paayega|paunga|sakta|sakti|hoon|hai|hoga|possible|ok|good|चाहिए|आना|भेजना|है|होगा|सकता)(?!{LETTER}))*", re.I)

PARTS = re.compile(
    r"([,;!?।\n]+|\.+(?!\d)| - |[—–]| (?:(?<!anything )(?<!any day )(?<!anyday )(?<!any time )(?<!anytime )but|because|since|coz|cause|bcoz|bcz|as|so|then|lekin|magar|kyunki|kyuki|kyonki|isliye|toh?(?= (?:kal|parso|aaj))|लेकिन|मगर|क्योंकि|इसलिए|aana(?= (?:naalai|innaiku))|ஆனா|ஆனால்|ஏன்னா|அதனால) )", re.I)
THEREFORE = re.compile(r" (?:so|isliye|इसलिए|அதனால) ", re.I)  # "the 25th is a holiday so the 24th"
CHOICE = re.compile(r"\s*(?:or|and|aur|ya|nor|to|se|&|/|-|allathu|illana|illati|या|और|से|அல்லது|இல்லனா)?\s*(?:on )?", re.I)  # both days get the same verdict
JOINED = re.compile(r"[\s-]*(?:(?:ko|me|mein|mai|ke|ki|ka|at|in|on|the|around|by|about|of|la|le|ah|itself|hi|sharp|को|में|के|की|ही)\s+)*", re.I)  # "kal ko subah"
IS = re.compile(r"\s*(?:is|to|toh|तो)?\s*", re.I)
BARE_NO = re.compile(r"\s*(?:no|nahi|not possible|not ok|illa|vendam|नहीं|இல்லை|வேண்டாம்)\s*", re.I)


@dataclass
class When:
    day: dt.date | None = None
    slot: str | None = None
    refused: set = field(default_factory=set)  # days and times that do not suit
    days: int = 0  # how many different days were named, except past ones
    other_words: int = 0  # "Friday please" has one
    wish: bool = False  # said with a word such as "come" or "ok"
    unsettled: bool = False  # "Tuesday or Wednesday", "morning or evening": named, but none chosen
    limit: bool = False  # "before Thursday": no day yet, but they do want it
    by_name: bool = False  # the day was said as a weekday
    back: bool = False  # "I am back on Sunday": not there before
    rest: str = ""  # the text without what was refused: "not needed today" says nothing about the parcel


@dataclass
class Named:
    """A day, a time, or both together: "kal subah"."""
    start: int
    end: int
    days: set = field(default_factory=set)
    slots: set = field(default_factory=set)
    only_a_fact: bool = False  # "kal Sunday hai", "I am back on Thursday"
    by_name: bool = False  # "Monday" alone; next to "28th" the date decides which Monday


def _one_thing(m: re.Match) -> str:
    """But not "I am busy next week, Wednesday is fine"."""
    return m[0] if any(said.lastgroup in ("no", "busy") for said in BEFORE.finditer(m[1])) else m[1] + " "


# "afternoon instead of morning", "subah ki jagah shaam": the time they are leaving behind is taken out.
LEFT_BEHIND = re.compile(r"\binstead of (?:the |in the )?(?:morning|afternoon|evening)\b|(?<!\w)(?:subah|dopahar|shaam|sham|morning|afternoon|evening|सुबह|दोपहर|शाम) (?:ki jagah|के बदले|की जगह|ke badle)(?!\w)", re.I)


def read_when(text: str, today: dt.date) -> When:
    text = LEFT_BEHIND.sub(" ", text)
    text = THESE_DAYS.sub(" ", THAN.sub(" ", WEEK_COMMA_DAY.sub(_one_thing, DAY_COMMA_WEEK.sub(r"\1 ", text))))
    when, wanted, named, facts, busy, rest = When(), [], [], [], set(), []
    all_days, all_slots, last = set(), set(), None
    pieces = PARTS.split(text)
    for joined_by, part in zip(["", *pieces[1::2]], pieces[::2], strict=True):
        if BARE_NO.fullmatch(part) and named and named[-1] is last:  # "Tomorrow? No."
            when.refused |= named.pop().days
        groups = _named(part, today, last)
        used, cut = 0, part
        for i, chain in enumerate(groups):
            until = groups[i + 1][0].start if i + 1 < len(groups) else len(part)
            before, after = part[used:chain[0].start], part[chain[-1].end:until]
            if until < len(part):
                after = NOT_THE_NEXT.sub("", after)
            verdict, first, end = _judge(before, after, until == len(part))
            used = chain[-1].end + end
            if not verdict and THEREFORE.fullmatch(joined_by):
                verdict = "wish"
            days, slots = set().union(*(g.days for g in chain)), set().union(*(g.slots for g in chain))
            if verdict == "past":
                continue
            all_days, all_slots = all_days | days, all_slots | slots
            when.limit |= not (days or slots)
            last = Named(chain[0].start, chain[-1].end, days, slots, by_name=any(g.by_name for g in chain))
            if verdict in ("no", "busy"):
                if slots:
                    named.append(Named(0, 0, days))  # "not tomorrow morning" leaves tomorrow open
                (busy if verdict == "busy" else when.refused).update(slots or days)
                start = chain[0].start - len(before) + first if first is not None else chain[0].start
                cut = cut.replace(part[start:used] + REST_OF_IT.match(part[used:])[0], " ", 1)
            else:
                (wanted if verdict == "wish" else facts if chain[0].only_a_fact or verdict == "fact" else named).append(last)
        rest.append(cut)
        when.other_words += len(part.split()) - sum(len(part[g.start:g.end].split()) for chain in groups for g in chain)
    when.days, when.wish, when.rest = len(all_days), bool(wanted), ", ".join(rest)
    busy -= set().union(*(g.days | g.slots for g in wanted))  # "busy tomorrow, but do come tomorrow evening"
    when.refused |= busy
    choices = (wanted, named) if wanted or named else (facts,)  # "I am back Saturday night, send it on Sunday"
    when.day, when.slot = (_the_one([[getattr(g, kind) for g in found] for found in choices], when.refused) for kind in ("days", "slots"))
    when.by_name = any(g.by_name and when.day in g.days for g in [*wanted, *named, *facts])
    when.back = any(day > today for g in facts for day in g.days)
    when.unsettled = bool(all_days and not when.day or all_slots and not when.slot)
    if when.slot and not when.day and all_days == all_days & busy and len(all_days) == 1:  # "office tomorrow, so come in the evening"
        when.day = all_days.pop()
        when.refused.discard(when.day)
    return when


def _the_one(found: list, refused: set):
    """Wanted ones count first, then those that were only named."""
    for sets in found:
        if left := set().union(*sets) - refused:
            return left.pop() if len(left) == 1 else None
    return None


def _judge(before: str, after: str, last: bool) -> tuple[str | None, int | None, int]:
    """The verdict, where in `before` it starts, and how far into `after` it goes."""
    if BARE_NO.fullmatch(before):  # "No, tomorrow" corrects what we said
        before = ""
    said, then = ([*BEFORE.finditer(before)] or [None])[-1], AFTER.search(after)
    kind = said.lastgroup if said else None
    if kind == "no" or kind == "wish" and not (last and NOT_FOR_IT.match(after)):
        return kind, said.start(), 0
    if then:  # "office me hu, kal aana": the words after it decide
        return then.lastgroup, None, then.end()
    return kind, said.start() if said else None, 0


def _named(part: str, today: dt.date, last: Named | None) -> list[list[Named]]:
    """The days and times in one part of a sentence. Those joined by "or" or "and" share one list."""
    chains = []
    for one in sorted(_days_in(part, today, last) + _slots_in(part), key=lambda g: (g.start, g.end)):
        before = chains[-1][-1] if chains else None
        gap = part[before.end:one.start] if before else ""
        if before and one.days and before.days and before.by_name != one.by_name and IS.fullmatch(gap) and {d.weekday() for d in one.days} == {d.weekday() for d in before.days} and not gap.strip():
            before.days = before.days if one.by_name else one.days  # "Monday 28th"
            before.end, before.by_name = max(before.end, one.end), False
        elif before and one.days and one.days == before.days and IS.fullmatch(gap):  # "kal Sunday hai"
            before.end, before.slots = max(before.end, one.end), before.slots | one.slots
            before.only_a_fact = bool(gap.strip()) or bool(re.match(rf" (?:hai|है|only)(?!{LETTER})", part[one.end:]))
        elif before and (not before.days or not one.days) and not (before.slots and one.slots) and JOINED.fullmatch(gap):  # "kal subah"
            before.end, before.days, before.slots = max(before.end, one.end), before.days | one.days, before.slots | one.slots
        elif before and (CHOICE.fullmatch(gap) or gap.strip() in ("illa", "இல்லை") and not part[one.end:].strip()):  # "today or tomorrow", "naalai illa marunaal"
            chains[-1].append(one)
        else:
            chains.append([one])
    return chains


def _days_in(text: str, today: dt.date, last: Named | None = None) -> list[Named]:
    found = []

    def note(m: re.Match, day: dt.date | None, by_name: bool = False) -> str:
        start, end = m.start(), _word_end(text, m.end())
        if day:
            if re.search(r"(?<!day )\bafter $", text[:start], re.I):  # "after Wednesday"
                start, day = start - 6, day + dt.timedelta(days=1)
            elif later := re.match(r" (?:ke baad|के बाद|ku apram|kku apram|க்கு அப்புறம்)", text[end:], re.I):
                end, day = end + later.end(), day + dt.timedelta(days=1)
            limit = re.search(r"\bbefore $", text[:start], re.I) or re.match(r" (?:se|ke|से|के) (?:pehle|पहले)", text[end:], re.I)
            found.append(Named(start, end, set() if limit else {day}, by_name=by_name))  # "before Thursday" names no day
        return "#" * len(m[0])  # read once: "day after tomorrow" also contains "tomorrow"

    def coming(m: re.Match, i: int) -> dt.date:
        if IN_NEXT_WEEK.search(text[:m.start()]) or OF_NEXT_WEEK.match(text[m.end():]):
            return today + dt.timedelta(days=7 - today.weekday() + i)
        ahead = (i - today.weekday()) % 7
        return today + dt.timedelta(days=7 if not ahead and NEXT_WEEKDAY.search(text[:m.start()]) else ahead)

    left = NEXT_DAY.sub(lambda m: "#" * len(m[0]), text)
    for offset, pattern in RELATIVE_DAYS:
        left = pattern.sub(lambda m, n=offset: note(m, today + dt.timedelta(days=n)), left)
    left = IN_DAYS.sub(lambda m: note(m, today + dt.timedelta(days=next(_COUNT.get(n.lower()) or int(n) for n in m.groups() if n))), left)
    for i, pattern in enumerate(WEEKDAYS):
        left = pattern.sub(lambda m, i=i: note(m, coming(m, i), by_name=True), left)
    left = DATE.sub(lambda m: note(m, _calendar_day(int(m[1]), m[2] or _SPOKEN[m[3].lower()], today)), left)
    left = DATE_AFTER.sub(lambda m: note(m, _calendar_day(int(m[3]), m[1] or _SPOKEN[m[2].lower()], today)), left)
    left = SLASHED.sub(lambda m: note(m, _near(int(m[1]), MONTHS[int(m[2]) - 1], today) if 1 <= int(m[2]) <= 12 else None), left)
    left = ORDINAL.sub(lambda m: note(m, _calendar_day(int(m[1]), None, today)), left)
    DAY_NUMBER.sub(lambda m: note(m, _near(int(m[1] or m[2] or m[3]), None, today)), left)
    if m := NEXT_DAY.search(text):  # "a wedding tomorrow, the day after that"
        earlier = [g for g in found if g.end <= m.start()] or ([last] if last else [])
        if earlier and len(earlier[-1].days) == 1:
            found.append(Named(*m.span(), {next(iter(earlier[-1].days)) + dt.timedelta(days=1)}))
            if AFTER_THAT.search(m[0]) and earlier[-1] in found:
                found.remove(earlier[-1])
    return found


def without_times(text: str, today: dt.date) -> str:
    named = _days_in(text, today) + _slots_in(text)
    return "".join(" " if any(one.start <= i < one.end for one in named) else letter for i, letter in enumerate(text))


def _word_end(text: str, end: int) -> int:
    """Tamil adds endings to a word: "kaalai", "kaalaila"."""
    return end + len(re.match(rf"{LETTER}*", text[end:])[0]) if re.match(LETTER, text[end - 1:end] or " ") else end


def _slots_in(text: str) -> list[Named]:
    found = [Named(m.start(), _word_end(text, m.end()), slots={name}) for name, pattern in SLOTS.items() for m in pattern.finditer(text)]
    for m in [] if found else BEFORE_HOUR.finditer(text):
        found.append(Named(*m.span(), slots={"morning"}))
    for pattern in (CLOCK, AFTER_HOUR) if not found else ():
        for m in [] if found else list(pattern.finditer(text))[:1]:  # "between 4 and 6": the first hour counts
            hour, unit = int(next(filter(None, m.groups()))), (m[2] or "").lower() if pattern is CLOCK else ""
            if (slot := slot_at(hour, unit)) and not re.search(r"\b(?:till|until|upto|up to) $", text[:m.start()], re.I) and not re.match(r" ?(?:tak|तक|varai)", text[m.end():]):
                found.append(Named(*m.span(), slots={slot}))
    return found


def slot_at(hour: int, unit: str = "") -> str | None:
    if unit == "am" and hour <= 12 or unit != "pm" and 9 <= hour <= 11:
        return "morning"
    if hour in (12, 1, 2, 3):
        return "afternoon"
    return "evening" if 4 <= hour <= 8 else None


def names_a_time(text: str) -> bool:
    """For an address line. "23/12" alone may be a house number, so it needs a time next to it."""
    dates = [IN_DAYS, DATE, DATE_AFTER, ORDINAL, DAY_NUMBER, *(pattern for _, pattern in RELATIVE_DAYS), *WEEKDAYS]
    return bool(_slots_in(text) or any(pattern.search(text) for pattern in dates))


def _near(day: int, month: str | None, today: dt.date) -> dt.date | None:
    """A bare number is only a date when that date is close."""
    found = _calendar_day(day, month, today)
    return found if found and (found - today).days <= 10 else None


def _calendar_day(day: int, month: str | None, today: dt.date) -> dt.date | None:
    """The next date with this day number (and month, if given)."""
    for ahead in range(366):
        d = today + dt.timedelta(days=ahead)
        if d.day == day and (month is None or MONTHS[d.month - 1] == month.lower()):
            return d
    return None
