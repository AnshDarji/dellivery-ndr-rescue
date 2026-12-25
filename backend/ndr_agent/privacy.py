"""Keeps personal data away from AI companies and logs."""

import hashlib
import hmac
import logging
import re
from pathlib import Path

from .spelling import LETTER, SPELLINGS

HERE = Path(__file__).parent
NAMES = {word for line in (HERE / "names.txt").read_text(encoding="utf-8").splitlines() if not line.startswith("#") for word in line.split()}
# Words we use ourselves. A capital letter inside a sentence on any other word looks like a name: "I am Priya", "at Prestige Whitefield".
KNOWN = set(re.findall(r"[a-z']+", " ".join([*SPELLINGS, *SPELLINGS.values(), (HERE / "examples.txt").read_text(encoding="utf-8").replace("_", " ")]).lower())) \
    | set("i yes no ok okay stop sir madam cod otp upi gpay paytm phonepe tv id pin sunday monday tuesday wednesday thursday friday saturday january february march april may june july august september october november december "
          "jan feb mar apr jun jul aug sep oct nov dec sun mon tue wed thu fri sat wife husband brother sister mother father son daughter mom dad office home".split())

WORD = re.compile(f"{LETTER}+")
PLACE_WORDS = (r"nagar|colony|road|street|marg|lane|gali|sector|block|phase|layout|apartments?|society|tower|villa|chowk"
               r"|vihar|puram|enclave|residency|heights|gardens?|cross|mohalla|estate|complex|plaza|arcade|palace|bh?avan|bhawan|niwas|nivas|sadan|kunj|bagh|ganj|village|नगर|कॉलोनी|रोड|मार्ग|गली|सेक्टर|நகர்|தெரு|சாலை")
# "nine eight, double seven" or "nine eight seven and six five": four number words in a row are a phone number or a code, not "one or two days".
_DIGIT = (r"(?:\d+|zero|oh|one|two|three|four|five|six|seven|eight|nine|double|triple|shunya|ek|do|teen|cha+r|pa+nch|chh?e|chhah|saa?t|aa?th|nau"
          r"|ten|eleven|twelve|\w+teen|twenty|thirty|fou?rty|fifty|sixty|seventy|eighty|ninety|hundred"
          r"|(?:bees|tees|das|pachaas|pachas|saath|sattar|assi|nabbe|\w+(?:rah|dah|lah|ees|tis|lis|van|pan|sath|ttar|aasi|asi|anve|nave|anbe))"  # Hindi 10 to 99, by their endings
          r"|दस|सौ|(?:[^\s\d]+(?:रह|दह|लह|ीस|ास|वन|पन|साठ|सठ|त्तर|स्सी|ासी|ब्बे|नवे))|साठ"
          r"|pathu|(?:iruva|muppa|narpa|aimba|aruva|arupa|elupa|enpa)th\w*|thonn\w+|பத்து|(?:இருப|முப்ப|நாற்ப|ஐம்ப|அறுப|எழுப|எண்ப|தொண்ணூ)[^ ]*"
          r"|शून्य|एक|दो|तीन|चार|पांच|पाँच|छह|छः|छे|सात|आठ|नौ|डबल|onnu|rendu|moonu|naalu|anju|aaru|ezhu|ettu|ombodhu|ombathu"
          r"|பூஜ்யம்|ஒன்று|ஒண்ணு|இரண்டு|ரெண்டு|மூன்று|மூணு|நான்கு|நாலு|ஐந்து|அஞ்சு|ஆறு|ஏழு|எட்டு|ஒன்பது)")
_MASKS = [
    (re.compile(rf"(?<!\w){_DIGIT}(?:[\s,.-]+(?:(?:and|aur|then|phir|और) )?{_DIGIT}){{3,}}(?!\w)", re.I), "[NUM]"),
    (re.compile(r"\S+@\S+|\S+(?: dot \S+)* at (?:the rate )?\S+ dot \S+", re.I), "[EMAIL]"),  # also "amit@okaxis", an account for payments
    (re.compile(r"https?://\S+"), "[LINK]"),
    (re.compile(r"digi ?pin\S*(?:\s+[\w-]+)?", re.I), "[PLACE]"),
    (re.compile(r"((?:my name is|name is|i am called|mera naam|मेरा नाम|என் பெயர்) )\S+(?: (?!hai\b|है)[A-Z]\w+)?", re.I), r"\1[NAME]"),
    (re.compile(rf"(?:\S+ )?\S+ (?:{PLACE_WORDS})(?!\w)", re.I), "[PLACE]"),
    (re.compile(r"(?:near|opposite|behind|beside) (?:the )?\S+(?: (?:temple|mandir|school|atm|mall|shop|hospital|church))?", re.I), "[PLACE]"),
    (re.compile(r"\S+(?: \S+)? (?:ke paas|ke saamne|के पास|के सामने|அருகில்)", re.I), "[PLACE]"),
    (re.compile(r"[A-Za-z]?[-/]?\d[\d\s,/-]*\d|\d", re.I), "[NUM]"),
]


def mask(text: str, private: list[str] = ()) -> str:
    """Hide names, numbers, places and links. `private`: this customer's name, then their address."""
    name, address = ([word for word in WORD.findall((phrase or "").lower()) if len(word) > 2] for phrase in [*private, "", ""][:2])

    def hide(m: re.Match) -> str:
        """Also with an ending, "Priyaji". But "Anu" is not in "anuppunga", and "main" is Hindi for "I", not a road."""
        word = m[0].lower()
        theirs = any(part in word if len(part) > 4 else word.startswith(part) for part in name + address)
        return "[PRIVATE]" if theirs and (word in name or word not in KNOWN) else m[0]
    text = WORD.sub(hide, text)
    for pattern, label in _MASKS:
        text = pattern.sub(label, text)
    return _hide_names(text)


def _hide_names(text: str) -> str:
    def look(m: re.Match) -> str:
        word = m[0].lower().removesuffix("'s")
        inside = m.start() > 0 and not re.search(r"[.!?\n]\s*$|\[$", text[:m.start()])
        return "[NAME]" if word in NAMES or inside and m[0][0].isupper() and word not in KNOWN else m[0]
    return re.sub(r"[^\W\d_](?:[^\W\d_]|[\u0900-\u0963\u0b80-\u0bff'])*(?!\])", look, text)


def fingerprint(secret: str, value: str) -> str:
    """Recognise the same phone number or key again without being able to read it."""
    return hmac.new(secret.encode(), value.encode(), hashlib.sha256).hexdigest()[:40]


class HideNumbers(logging.Filter):
    """Last line of defence: no run of six or more digits, and no key, reaches a log."""

    def filter(self, record: logging.LogRecord) -> bool:
        record.msg = _clean(record.msg)
        if record.exc_info and record.exc_info[0]:  # an error's own text can quote a customer: keep its kind and where it was
            kind, _, trace = record.exc_info
            record.exc_info = (kind, kind("details left out"), trace) if kind in (ValueError, TypeError, KeyError, RuntimeError) else None
            record.msg = f"{record.msg} [{kind.__name__}]"
        if isinstance(record.args, tuple):
            record.args = tuple(_clean(value) for value in record.args)
        return True


def _clean(value):
    if not isinstance(value, str):
        return value
    return re.sub(r"\d(?:[ -]?\d){5,}", "[NUM]", re.sub(r"(Bearer )\S+", r"\1[KEY]", value))
