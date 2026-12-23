"""Everyday answers to each of our questions, in five ways of writing, and what we must say next.

They run without the AI: when its free limit is used up, plain answers to our own questions must still work.
"""

import datetime as dt
import json
import re
from pathlib import Path

import pytest

from ndr_agent.clock import IST, FakeClock
from ndr_agent.engine import Agent, Ndr
from ndr_agent.fake_tms import FakeTms
from ndr_agent.messages import _T
from ndr_agent.similar import Similar
from ndr_agent.tms import TmsClient

ROWS = [json.loads(line) for line in (Path(__file__).parents[2] / "eval/data/answers.jsonl").read_text(encoding="utf-8").splitlines()]
WRITTEN = {"en": "en", "hinglish": "hinglish", "hi": "hi", "ta": "ta", "tanglish": "ta"}  # Tamil in English letters is answered in Tamil
FLAT = "Flat 302, Rose Apartments"
ADDRESS = {way: [f"{FLAT}, near SBI ATM, 411021"] for way in WRITTEN}
RETURN = {"en": ["i dont want it"], "hinglish": ["nahi chahiye"], "hi": ["नहीं चाहिए"], "ta": ["வேண்டாம், திருப்பி அனுப்புங்கள்"], "tanglish": ["enaku vendam, return pannunga"]}
EVENING = {"en": ["tomorrow evening"], "hinglish": ["kal shaam"], "hi": ["कल शाम"], "ta": ["நாளை மாலை"], "tanglish": ["naalai maalai"]}
YES = {"en": "yes", "hinglish": "haan", "hi": "हाँ", "ta": "ஆம்", "tanglish": "aama"}
NO = {"en": "no", "hinglish": "nahi", "hi": "नहीं", "ta": "இல்லை", "tanglish": "illa"}
# How the chat gets to each question: the reason of the failed delivery, and what the customer wrote before.
BEFORE = {
    "want": ("CUSTOMER_NOT_REACHABLE", {}), "pay": ("COD_NOT_READY", {}), "day": ("FUTURE_DELIVERY_REQUESTED", {}), "line1": ("ADDRESS_ISSUE", {}),
    "slot": ("CUSTOMER_NOT_REACHABLE", {"en": ["tomorrow"], "hinglish": ["kal"], "hi": ["कल"], "ta": ["நாளை"], "tanglish": ["naalai"]}),
    "landmark": ("ADDRESS_ISSUE", {way: [FLAT] for way in WRITTEN}),
    "pincode": ("ADDRESS_ISSUE", {way: [f"{FLAT}, near SBI ATM"] for way in WRITTEN}), "address": ("ADDRESS_ISSUE", ADDRESS),
    "book": ("CUSTOMER_NOT_REACHABLE", EVENING), "booked": ("CUSTOMER_NOT_REACHABLE", {way: [*EVENING[way], YES[way]] for way in WRITTEN}),
    "prepaid": ("COD_NOT_READY", {"en": ["pay online"], "hinglish": ["online pay karunga"], "hi": ["ऑनलाइन पेमेंट करूँगा"], "ta": ["ஆன்லைன் பேமெண்ட் பண்றேன்"], "tanglish": ["online la pay panren"]}),
    "rto": ("CUSTOMER_REFUSED", RETURN), "change": ("CUSTOMER_REFUSED", {way: [*RETURN[way], NO[way]] for way in WRITTEN}),
    "price": ("CUSTOMER_REFUSED", {"en": ["give me a discount"], "hinglish": ["discount do"], "hi": ["छूट दो"], "ta": ["தள்ளுபடி கொடுங்க"], "tanglish": ["discount kudunga"]}),
}
SENTENCES = [(name, language, re.compile(re.sub(r"\\\{\w+\\\}", ".+?", re.escape(text)), re.S))
             for name, texts in _T.items() for language, text in zip(("en", "hinglish", "hi", "ta"), texts, strict=True)]


def names(replies: list[str], language: str) -> list[str]:
    """Which of our sentences these are. One in another language is marked, so the test fails on it."""
    found = [next(((n, lang) for n, lang, pattern in SENTENCES if pattern.fullmatch(reply)), (reply, language)) for reply in replies]
    return [name if lang == language else f"{name} in {lang}" for name, lang in found]


EXAMPLES = Similar()  # what reads an unclear message when there is no AI


def play(after: str, way: str, *texts: str) -> tuple[list[str], FakeTms]:
    clock = FakeClock(dt.datetime(2026, 12, 21, 10, tzinfo=IST))  # a Monday
    fake, (reason, before) = FakeTms(clock), BEFORE[after]
    fake.add_ndr("A1", reason, WRITTEN[way])
    agent = Agent(TmsClient("https://tms", "k", "t", clock=clock, transport=fake.transport), clock, ask_after=True,
                  reader=lambda text, today, unclear: EXAMPLES.read(text, today)[0] if unclear else None)
    chat, replies = agent.start(Ndr("N1", "A1", reason, "Wakefit", "Pune", WRITTEN[way], cod_amount=999)), []
    for text in [*before.get(way, []), *texts]:
        replies = agent.on_message(chat, text)
    return names(replies, WRITTEN[way]), fake


@pytest.mark.parametrize("way", WRITTEN)
@pytest.mark.parametrize("row", ROWS, ids=lambda row: f"{row['after']}: {row['en'][:40]}")
def test_we_say_the_right_thing_next(row, way):
    assert play(row["after"], way, row[way])[0] == row["says"], row[way]


@pytest.mark.parametrize("way, text, line", [
    ("en", "its 4th floor also", f"{FLAT}, 4th floor"), ("hinglish", "haan bas gate no 2 likh do", f"{FLAT}, gate no 2"),
    ("hi", "चौथी मंज़िल है", f"{FLAT}, चौथी मंजिल"), ("en", "the area is Baner", f"{FLAT}, Baner")])
def test_a_floor_is_added_and_does_not_replace_the_flat(way, text, line):
    replies, fake = play("address", way, text)
    assert replies == ["confirm_address_update"] and fake.events("A1") == []
    assert play("address", way, text, YES[way])[1].shipments["A1"]["address"]["line1"] == line


@pytest.mark.parametrize("way, text", [("en", "yes and come tomorrow evening"), ("hinglish", "haan aur kal shaam ko aana"), ("hi", "हाँ और कल शाम को आना")])
def test_yes_and_a_day_saves_the_address_too(way, text):
    assert play("address", way, text)[1].events("A1") == ["ADDRESS_UPDATED"]
    assert play("address", way, text, YES[way])[1].events("A1") == ["ADDRESS_UPDATED", "REATTEMPT_SCHEDULED"]


WANTS_THE_PARCEL = """yes i will take it|yes i accept it|yes the parcel please|ok i will accept the parcel|yes give it to me|yes deliver it|yes bring it|yes come|yes i need it|yes i want it|yes still want it|yes that would be nice|ok give me my order
yes take it|ok i accept|yes my order please|sure i will keep it|yes for me|yes the order|ok sir i want the order|yes come tomorrow|yes, send it to me|haan le lunga|haan mujhe chahiye|haan order chahiye|haan bhej do|haan de do|haan le aao|haan aa jao|haan ji aaiye|theek hai le lunga|haan rakh lunga
haan parcel do|ji haan parcel chahiye|हाँ ले लूँगा|हाँ दे दो|हाँ मुझे चाहिए|हाँ भेज दो|हाँ आ जाओ|हाँ पार्सल दे दो|ठीक है ले लूँगा|ஆம் வேண்டும்|ஆமா கொடுங்க|ஆம் வாங்கிக்கிறேன்|ஆம் அனுப்புங்க|ஆம் கொண்டு வாங்க|சரி எடுத்துக்கிறேன்|aama venum|aama kudunga|aama eduthukiren|seri vaangikiren|aama kondu vaanga|aama anuppunga|ok vaanga""".replace("\n", "|").split("|")


@pytest.mark.parametrize("text", WANTS_THE_PARCEL)
def test_a_yes_that_wants_the_parcel_never_sends_it_back(text):
    replies, fake = play("rto", "en", text)  # "Should we cancel the delivery and send this order back?"
    assert fake.events("A1") == [] and not any("done" in reply for reply in replies), replies


@pytest.mark.parametrize("after, texts, event", [
    ("rto", "yes|yes please|ok|yes cancel it|cancel it|cancel|yes send it back|return it|yes take it back|haan|haan ji|theek hai|cancel kar do|haan cancel kar do|wapas le jao|haan wapas le jao|हाँ|हाँ जी|रद्द कर दो|वापस ले जाओ|हाँ वापस ले जाइए|ஆம்|சரி|கேன்சல் பண்ணுங்க|ஆம் திருப்பி அனுப்புங்க|aama|seri|cancel pannunga|return pannunga", "RTO_CONFIRMED"),
    ("book", "yes|ok|send it|deliver it|come|yes come|bhej do|bhejo|aa jao|haan bhej do|le aao|भेज दो|आ जाओ|हाँ भेज दीजिए|வாங்க|அனுப்புங்க|கொண்டு வாங்க|vaanga|anuppunga|kondu vaanga|seri vaanga", "REATTEMPT_SCHEDULED"),
    ("prepaid", "yes|send the link|yes send the link|link bhej do|haan link bhejo|लिंक भेज दो|லிங்க் அனுப்புங்க|link anuppunga", "PAYMENT_LINK_SENT")])
def test_saying_do_it_to_our_question_is_a_yes(after, texts, event):
    for text in texts.split("|"):
        assert play(after, "en", text)[1].events("A1") == [event], text


@pytest.mark.parametrize("after, texts", [
    ("rto", "go back|back|no cancel|dont cancel|cancel?|cancel nahi|cancel mat karo|why cancel|who cancelled it|return nahi karna|cancel or send|रद्द मत करो|வேண்டாம் வேண்டாம்|cancel panna vendam|send it|send it back|wapas bhej do|take it|bhej do|le lo|give it|எடுத்துட்டு|எடுத்துட்டு வாங்க|eduthutu vaanga|cancel or not|return policy|cancel the return"),
    ("book", "mat bhejo|dont send it|send it?|who will come|come later|send it back|bhejo mat|मत भेजो|வர வேண்டாம்|vara vendam|come after christmas|send someone else|will you come|why send it"),
    ("prepaid", "dont send the link|link mat bhejo|link?|which link|send the parcel|लिंक मत भेजो|link vendam")])
def test_and_these_are_not(after, texts):
    for text in texts.split("|"):
        assert play(after, "en", text)[1].events("A1") == [], text


@pytest.mark.parametrize("after, text, says", [
    ("want", "I will take legal action", ["handoff"]), ("want", "I will take it to consumer court", ["handoff"]), ("want", "I will call the police", ["handoff"]), ("landmark", "near police station", ["ask_pincode"]),
    ("want", "I have been waiting since morning", ["ask_day"]), ("want", "I only have 500 in cash", ["confirm_prepaid"]), ("want", "i dont have cash", ["confirm_prepaid"]), ("pay", "cash not ready", ["confirm_prepaid"]),
    ("want", "don't bring it", ["confirm_rto"]), ("want", "do not deliver", ["confirm_rto"]), ("want", "i will not accept it", ["confirm_rto"]), ("want", "i will never take it", ["confirm_rto"]),
    ("want", "what is this?", ["who_we_are_amount", "ask_want"]), ("want", "do not deliver today", ["ask_day"]), ("want", "gate will be open the whole day", ["ask_day"]),
    ("address", "no its wrong, come tomorrow", ["ask_line1"]), ("address", "no, the old address is fine, come tomorrow", ["ask_slot"])])
def test_what_must_not_be_misread(after, text, says):
    assert play(after, "en", text)[0] == says


def test_an_otp_after_the_booking_still_gets_the_warning():
    assert play("booked", "en", "my otp is 482913")[0] == ["no_otp", "booked_for"]


@pytest.mark.parametrize("way, note, change", [
    ("en", "call before coming", "no, make it morning"), ("hinglish", "aane se pehle call karna", "shaam nahi, subah"), ("tanglish", "varathuku munnadi call pannunga", "aama ok but evening vendam kaalai podunga")])
def test_the_note_for_the_rider_survives_a_new_time(way, note, change):
    assert play("book", way, note, change)[0] == ["confirm_reattempt_with"]
    assert play("book", way, note, NO[way])[0] == ["ask_change"]


def test_a_plain_no_takes_the_note_back():  # they may not want that note, and could not get rid of it otherwise
    assert play("book", "en", "call before coming", "no", "tomorrow evening")[0] == ["confirm_reattempt"]


def test_wait_keeps_our_question_open_and_is_answered_once():
    assert play("book", "en", "wait")[0] == ["take_your_time"]
    assert play("book", "en", "wait", "one minute")[0] == []  # saying it twice would only disturb them
    assert play("book", "en", "wait", "yes")[0] == ["done_reattempt"]
    assert play("rto", "hinglish", "ruko", "haan")[1].events("A1") == ["RTO_CONFIRMED"]


@pytest.mark.parametrize("way, texts", [
    ("en", ("I am out of town", "I will be back on Sunday", "Monday morning")), ("tanglish", ("naan oorla illa", "sunday thaan varuven", "monday kaalai")),
    ("hinglish", ("main bahar hoon", "sunday ko wapas aaunga", "somwar subah"))])
def test_monday_is_not_today_for_somebody_who_is_away(way, texts):  # it is Monday, and they come back on Sunday
    assert play("want", way, *texts)[0] == ["day_unavailable", "ask_day"]
    assert play("want", way, "Monday morning")[0] == ["confirm_reattempt"]  # without that, Monday means today


def test_after_three_days_that_do_not_work_a_person_looks_for_one():
    assert play("day", "en", "next week", "1 January")[0] == ["day_unavailable", "ask_day"]
    assert play("day", "en", "next week", "1 January", "next month")[0] == ["handoff"]
    assert play("day", "en", "next week", "1 January", "ok tomorrow morning")[0] == ["confirm_reattempt"]


def test_an_accepted_day_after_one_that_does_not_work():
    assert play("day", "en", "Friday", "ok Thursday 4 pm")[0] == ["confirm_reattempt"]


def test_parts_of_an_address_in_any_order_are_progress():
    assert play("line1", "hinglish", "mandir ke samne wali gali", "411021", "haan")[0] == ["still_line1"]
    assert play("line1", "hinglish", "mandir ke samne wali gali", "411021", "haan", "house no 12, gandhi nagar")[0] == ["confirm_address_update"]
    assert play("line1", "en", "ok", "ok", "ok")[0] == ["handoff"]  # three times nothing is something else


STREET = "12 MG Road, Indiranagar, near SBI Bank, 560038"


@pytest.mark.parametrize("texts, line", [
    ((STREET, "yes but flat 4"), "Flat 4, 12 MG Road, Indiranagar"), ((STREET, "no, it's flat 4"), "Flat 4, 12 MG Road, Indiranagar"),
    ((STREET, "haan par flat 4 hai"), "Flat 4, 12 MG Road, Indiranagar"), (("Flat 8, 12 MG Road, near SBI Bank, 560038", "no, flat 4"), "Flat 4, 12 MG Road"),
    ((STREET + ". come tomorrow evening",), "12 MG Road, Indiranagar"), ((STREET + ", kal shaam ko aana",), "12 MG Road, Indiranagar")])
def test_a_flat_or_a_day_does_not_spoil_the_street(texts, line):
    assert play("line1", "en", *texts, "yes")[1].shipments["A1"]["address"]["line1"] == line


@pytest.mark.parametrize("text", ["yes, go ahead and book it", "yes, please book it for me", "yes, sure, please go ahead and book", "sure why not", "sure, please do"])
def test_more_ways_to_say_yes(text):
    assert play("book", "en", text)[0] == ["done_reattempt"]


def test_ji_alone_may_only_mean_i_am_listening():
    for way, text in (("hinglish", "ji"), ("hi", "जी")):
        assert play("rto", way, text)[1].events("A1") == [] and play("book", way, text)[1].events("A1") == ["REATTEMPT_SCHEDULED"]


@pytest.mark.parametrize("texts, says", [
    (("yaar sonnadhu vendam nu? naalaiku vaanga",), ["ask_slot"]), (("naan refuse pannave illa",), ["ask_day"]), (("வேண்டாம்னு யார் சொன்னா? எனக்கு வேணும்",), ["ask_day"]),
    (("நான் வேணாம்னு சொல்லவே இல்ல",), ["ask_day"]), (("naan vendam nu sollave illa",), ["ask_day"]), (("vendam illa venum",), ["ask_day"]),
    (("naalaiku kaalaila vaanga", "vendaam pa, naalanaiku"), ["confirm_reattempt"]), (("naalanniku maalai vaanga",), ["confirm_reattempt"]),
    (("கொஞ்சம் பொறுங்க",), ["take_your_time"]), (("கொஞ்சம் இருங்க",), ["take_your_time"]), (("konjam irunga",), ["take_your_time"]),
    (("எவ்ளோ காசு?",), ["amount", "ask_want"]), (("இருபத்தி ரெண்டாம் தேதி",), ["ask_slot"]), (("irupathi moonam thethi saayangalam",), ["confirm_reattempt"]),
    (("naalaiku kaalaila vaanga", "aamaa, aana 11 manikku mela"), ["confirm_reattempt"]), (("vendam",), ["confirm_rto"]), (("vendam, naalaiku varadheenga",), ["confirm_rto"])])
def test_tamil_as_it_is_spoken(texts, says):
    assert play("want", "tanglish", *texts)[0] == says
