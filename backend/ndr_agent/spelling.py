"""People type as they speak: "tmrw evng plz", "kl ghr pe nhi hu", "நாளக்கி வராதீங்க".

One table and a few patterns turn that into the usual words, so every other rule needs to know a word only once.
This is for reading only: an address goes to the courier exactly as the customer typed it.
"""

import re
import unicodedata

# \b is unreliable here: Hindi and Tamil vowel signs do not count as word characters.
LETTER = r"[\w\u0900-\u0963\u0966-\u097f\u0b80-\u0bff]"  # without the Hindi full stop: "सुबह।" ends in सुबह


def rx(words: str = "", stems: str = "") -> re.Pattern:
    """`words` match whole; `stems` match a word's beginning (Tamil adds suffixes)."""
    options = [rf"(?:{words})(?!{LETTER})"] if words else []
    options += [f"(?:{stems})"] if stems else []
    return re.compile(rf"(?<!{LETTER})(?:{'|'.join(options)})", re.I)


def clean(text: str) -> str:
    """Normalise look-alike characters but keep the case, since addresses are sent on as typed."""
    text = unicodedata.normalize("NFC", text).replace("\u093c", "")  # nukta: फ़ोन = फोन
    text = re.sub(r"[\u200b-\u200d\ufeff]", "", text).replace("’", "'")
    text = "".join(str(unicodedata.digit(c)) if c.isdigit() and not c.isascii() else c for c in text)
    return re.sub(r"\s+", " ", text).strip()


# The usual word: how people also type it. An underscore stands for a space.
SPELLINGS = {
    # days and times
    "tomorrow": "tmrw tmr tmw tmrow tmrrw tomo tomm tom tomoro tomorow tommorow tommorrow tomarrow tommrow tomorro 2moro 2morrow 2mrw two_morrow",
    "today": "2day to_day tody", "tonight": "2nite 2night tonite", "night": "nite nyt",
    "morning": "mrng mrning mornin morn mng mourning mornng", "evening": "evng evenin eve evg evning evenning",
    "afternoon": "aftrnoon afternun aftn aftr_noon after_noon", "monday": "mondy", "tuesday": "tues tuseday tuesdy",
    "wednesday": "weds wensday wednsday wedensday wednesdy wendesday when's_day wens_day", "thursday": "thur thurs thrusday thursdy",
    "friday": "firday fridy fried_day", "saturday": "satur satrday saterday satday", "o'clock": "o_clock oclock",
    # English
    "you": "u", "your": "ur", "are": "r", "of course": "ofcourse offcourse ofc", "please": "pls plz plss plzz pleas plis pl", "before": "b4 bfr befor bee_four be_four", "after": "aftr", "but": "bt",
    "message": "msg msgs messages mesage messge mssg massage massages sms text texts", "stop": "stopp stoppp sttop stpo stp", "messaging": "msging msgng mesaging", "received": "recieved recived recvd", "nobody": "no_one no1 noone no_body",
    "no": "nope nah noo", "not": "nt", "call": "cal", "parcel": "parcl percel parsel", "order": "ordr oder", "delivery": "delivry delivary dilivery delevery",
    "cancel": "cancle cancal cansel cancell", "return": "retrun retun", "address": "adress adres addrs addres adrs", "want to": "wanna", "going to": "gonna",
    "do not": "don't dont donot dnt don;t", "cannot": "can't cant can_not cnt", "will not": "won't wont", "did not": "didn't didnt",
    "have not": "haven't havent", "has not": "hasn't hasnt", "is not": "isn't isnt", "was not": "wasn't wasnt", "does not": "doesn't doesnt",
    "are not": "aren't arent", "would not": "wouldn't wouldnt", "could not": "couldn't couldnt",
    "i am": "i'm im", "i will": "i'll", "we will": "we'll", "it is": "it's its", "that is": "that's thats",
    # Hinglish
    "nahi": "nhi nahin nahii nhin naahi", "mat": "mt", "band": "bnd bandh", "kal": "kl", "parso": "prso parson parsoo", "aaj": "aj",
    "kar": "kr", "karo": "kro", "kar do": "krdo kardo", "karna": "krna", "karke": "krke", "karu": "kru", "karwao": "krwao", "ghar": "ghr",
    "pehle": "phle pahle pehele pahele", "phone": "phn fon", "galat": "glt galt", "pata": "pta", "aaya": "aya", "mangwaya": "mgwaya mangvaya",
    "chahiye": "chaiye chahie chaie chahye chayie chahiyee", "shayad": "shyd", "hai": "h", "hoon": "hu hun hoo", "haan": "haa hn", "wapas": "vapas wapis vapis waapas",
    "zarurat": "jarurat zaroorat jaroorat", "zaroor": "jarur jaroor zarur jrur", "abhi": "abi", "subah": "subha subh sbh subeh", "shaam": "sham shyam saam sanjh", "dopahar": "dopeher dophar dupahar dopahr",
    # Hindi
    "नहीं": "नही नहि", "चाहिए": "चाहिये चाहीए", "बंद": "बन्द", "मैसेज": "मेसेज मैसज मेसज एसएमएस", "सुबह": "मॉर्निंग", "दोपहर": "आफ्टरनून", "शाम": "ईवनिंग",
    "कैंसल": "केंसेल केंसल कैंसेल कैंसिल", "ऑर्डर": "ऑडर आर्डर", "हूँ": "हु हूं", "परसों": "परसो", "दिसंबर": "दिसम्बर",
    # Tamil and Tanglish
    "kitta": "kita kitte", "yaarume": "yarume", "yaaru": "yaru", "yaarum": "orutharum oruthanum yarum", "pannunga": "panunga panungo pannungo", "venum": "vendum venu", "munnadi": "munnaadi munadi munaadi",
    "யாரும்": "யாருமே ஒருத்தரும்", "காலை": "மார்னிங் காத்தால", "மாலை": "ஈவினிங் ஈவ்னிங்", "வேண்டும்": "வேணும் வேணுங்க", "மெசேஜ்": "மெஸேஜ் எஸ்எம்எஸ்",
    "முகவரி": "அட்ரஸ்",
}
_USUAL = {typed.replace("_", " "): usual for usual, typed_as in SPELLINGS.items() for typed in typed_as.split()}
_TYPED = re.compile(rf"(?<!{LETTER})(?:{'|'.join(sorted(map(re.escape, _USUAL), key=len, reverse=True))})(?!{LETTER})", re.I)

_VERB = {"var": "vara", "anu": "anuppa", "pan": "panna", "kud": "kudukka", "kod": "kudukka", "sol": "solla", "sey": "seiya", "sei": "seiya", "nir": "nirutha"}
# Words with many endings. Tamil also puts "don't" and "didn't" inside the verb: varadheenga. We write it apart: "vara vendam".
PATTERNS = [
    (rx(r"nai(?= (?:delivery|date|jagah|location|building|address|sadak|dilli|delhi))"), "new"),  # "nai jagah" is a new place, "nai chahiye" is a no
    (rx("nai"), "nahi"),
    (rx("don(?= (?:want|need|call|send|come|deliver|message))"), "do not"),
    (rx(r"na(?= (?:kare|karen|karein|karna|karo|kariye|kijiye|bheje|bhejen|bhejein|bhejo|bhejna|bhejiye|aaye|aana|aao|aaiye))"), "mat"),  # but "bhej do na" is a please
    (rx(r"(?:न|ना)(?= (?:कर|भेज|आए|आना|आओ|आइए|दे|दें))"), "मत"),
    (rx("k(?= (?:baad|pehle|paas|pass|saamne|samne|peeche|bagal))"), "ke"),
    (rx("(?:sam|saam)(?= (?:ko|me|mein))"), "shaam"),
    (rx("na+l+[ai]{1,3}(?:k+[iue]+)? ?maru ?na+l+[a-z]*|nalla ?maru ?na+l+[a-z]*|na+la+n+[ai]*k+[iu]+"), "naalai marunaal"),
    (rx("na+l+[ai]{1,3}k+[iue]+|na+l+a+i"), "naalai"),
    (rx("maru ?na+l+(?:e|u|ai)?"), "marunaal"),
    (rx("in+[ai]+k+[iue]+|ind(?:h?r)(?:u|ai(?:k+u)?)|indhaik+u"), "innaiku"),
    (rx("v[ae]+n+d*a+m+(?:nga|ga|nu|nnu)?|venda+(?:nga)?"), "vendam"),
    (rx("il+a+[iy]?(?:nga|ng)?"), "illa"),
    (rx("a+ma+(?:m|nga|anga)?"), "aama"),
    (rx("va+ng(?:a|ka|o)"), "vaanga"),
    (rx("", "anup(?!p)"), "anupp"),
    (rx("k[ou]+da?(?:th|dh)u"), "vendam"),  # "vara koodathu": must not come
    (rx(r"(var|anup+|pan+|kudu?k+|kodu?k+|sol+|sei?y+|niru(?:th|dh)+)aa?(?:dh|th|d)[aei]*(?:nga|nge|ng|nka)?"), lambda m: _VERB[m[1][:3].lower()] + " vendam"),
    (rx("(var|pan|panna|vara|anup|sol)[aeln]*?(?:ala+i?|ale|avil+a+i?|ave(?: il+a+i?)?)"), lambda m: {"v": "varala", "p": "pannala", "a": "anuppala", "s": "sollala"}[m[1][0].lower()]),
    (rx("ma(?:a+t+|t{2})(?:en|e|om|anga|aanga)"), "maatten"),
    (rx("", rf"நாளா?ன்ன[ைி]க்க{LETTER}*|நாளை(?:க்கு)? ?மறு ?நா{LETTER}*"), "நாளை மறுநாள்"),
    (rx("", rf"நாளைக்க{LETTER}*|நா[ளல]க்க[ுி]"), "நாளை"),
    (rx("", rf"இன்ன[ைி]க்க{LETTER}*|இன்றைக்க{LETTER}*"), "இன்று"),
    (rx("வேணாம்|வேணாங்க|வேண்டாங்க|வேண்டா"), "வேண்டாம்"),
    (rx("இல்ல[ேை]?(?:ங்க)?"), "இல்லை"),
    (rx(rf"(வர|அனுப்ப|பண்ண|கொடுக்க|குடுக்க|சொல்ல|செய்ய|எடுக்க|நிறுத்த)(?:ாத(?:[ீிே])?(?:ர்கள்|ங்கள்|ங்க)?|(?:க் ?)?கூடாது{LETTER}*)"), r"\1 வேண்டாம்"),
    (rx("(வர|அனுப்ப|பண்ண|கொடுக்க|குடுக்க|சொல்ல|செய்ய|போட|வாங்க)(?:வே இல்லை|வில்லை|லை|லே|ல)"), r"\1ல"),
    (rx("", "எவ்ளோ|எவ்ளவு|எவ்வளோ"), "எவ்வளவு"),
    (rx("வேணாம்(?=னு)|வேணாம்(?=ன்னு)"), "வேண்டாம்"),
    # "irupathi moonam thethi": the twenties, as they are spoken
    (rx("", rf"(?:இருபத்தி|இருபத்து|irupath?t?h?[iu]) ?(?:(ஒ|on)|(ரெ|இர|re|ira)|(மூ|moo|mu)|(நா|naa|na)|(அஞ்|ஐ|anj|ain)|(ஆ|aa)){LETTER}* (?:தேதி|the?a?t?h?d?h?[iy])"),
     lambda m: f"{21 + next(i for i, g in enumerate(m.groups()) if g)} தேதி"),
    # "not before 6" is after 6, and a weekend begins on Saturday
    (rx(r"not (?:come |deliver |send )?before (\d{1,2})"), r"after \1"),
    (rx(r"(\d{1,2}) (?:baje )?(?:se |ke )?pehle (?:nahi|mat)"), r"\1 baje ke baad"),
    (rx(r"(\d{1,2}) (?:बजे )?(?:से |के )?पहले (?:नहीं|मत)"), r"\1 बजे के बाद"),
    (rx(r"(\d{1,2}) (?:மணிக்கு |மணி )?முன்[^ ]* (?:வர )?வேண்டாம்"), r"\1 மணிக்கு மேல்"),
    (rx(r"(\d{1,2}) (?:manikku |mani )?(?:munnadi|mun) (?:vara )?vendam"), r"\1 manikku mela"),
    (rx("week ?ends?|वीकेंड", "வார இறுதி[^ ]*"), "saturday"),
]


def usual(text: str) -> str:
    text = _TYPED.sub(lambda m: _USUAL[m.group().lower()], text)
    for pattern, word in PATTERNS:
        text = pattern.sub(word, text)
    return text
