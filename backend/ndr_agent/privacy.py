"""Keeps personal data away from AI companies and logs."""

import hashlib
import hmac
import logging
import re

PLACE_WORDS = (r"nagar|colony|road|street|marg|lane|gali|sector|block|phase|layout|apartments?|society|tower|villa|chowk"
               r"|vihar|puram|नगर|कॉलोनी|रोड|मार्ग|गली|सेक्टर|நகர்|தெரு|சாலை")
# "nine eight, double seven": four number words in a row are a phone number or a code, not "one or two days".
_DIGIT = (r"(?:\d+|zero|oh|one|two|three|four|five|six|seven|eight|nine|double|triple|shunya|ek|do|teen|cha+r|pa+nch|chh?e|chhah|saa?t|aa?th|nau"
          r"|शून्य|एक|दो|तीन|चार|पांच|पाँच|छह|छः|छे|सात|आठ|नौ|डबल|onnu|rendu|moonu|naalu|anju|aaru|ezhu|ettu|ombodhu|ombathu"
          r"|பூஜ்யம்|ஒன்று|ஒண்ணு|இரண்டு|ரெண்டு|மூன்று|மூணு|நான்கு|நாலு|ஐந்து|அஞ்சு|ஆறு|ஏழு|எட்டு|ஒன்பது)")
_MASKS = [
    (re.compile(rf"(?<!\w){_DIGIT}(?:[\s,.-]+{_DIGIT}){{3,}}(?!\w)", re.I), "[NUM]"),
    (re.compile(r"\S+@\S+\.\S+"), "[EMAIL]"),
    (re.compile(r"https?://\S+"), "[LINK]"),
    (re.compile(r"digi ?pin\S*(?:\s+[\w-]+)?", re.I), "[PLACE]"),
    (re.compile(r"((?:my name is|i am called|mera naam|मेरा नाम|என் பெயர்) )\S+(?: (?!hai\b|है)[A-Z]\w+)?", re.I), r"\1[NAME]"),
    (re.compile(rf"(?:\S+ )?\S+ (?:{PLACE_WORDS})(?!\w)", re.I), "[PLACE]"),
    (re.compile(r"(?:near|opposite|behind|beside) (?:the )?\S+(?: (?:temple|mandir|school|atm|mall|shop|hospital|church))?", re.I), "[PLACE]"),
    (re.compile(r"\S+(?: \S+)? (?:ke paas|ke saamne|के पास|के सामने|அருகில்)", re.I), "[PLACE]"),
    (re.compile(r"[A-Za-z]?[-/]?\d[\d\s,/-]*\d|\d", re.I), "[NUM]"),
]


def mask(text: str, private: list[str] = ()) -> str:
    """Hide names, numbers, places and links. `private` holds what we know about this customer."""
    for phrase in private:
        for word in re.findall(r"[^\s,]{3,}", phrase or ""):
            text = re.sub(re.escape(word), "[PRIVATE]", text, flags=re.I)
    for pattern, label in _MASKS:
        text = pattern.sub(label, text)
    return text


def fingerprint(secret: str, value: str) -> str:
    """Recognise the same phone number or key again without being able to read it."""
    return hmac.new(secret.encode(), value.encode(), hashlib.sha256).hexdigest()[:40]


class HideNumbers(logging.Filter):
    """Last line of defence: no run of six or more digits, and no key, reaches a log."""

    def filter(self, record: logging.LogRecord) -> bool:
        record.msg = _clean(record.msg)
        if isinstance(record.args, tuple):
            record.args = tuple(_clean(value) for value in record.args)
        return True


def _clean(value):
    if not isinstance(value, str):
        return value
    return re.sub(r"\d(?:[ -]?\d){5,}", "[NUM]", re.sub(r"(Bearer )\S+", r"\1[KEY]", value))
