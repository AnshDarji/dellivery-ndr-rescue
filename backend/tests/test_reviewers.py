"""What four independent reviewers found on 23 December, by attacking a frozen copy. They wrote their messages before they saw our rules."""

import datetime as dt

import pytest

from ndr_agent.address import holds_address
from ndr_agent.clock import IST, FakeClock
from ndr_agent.engine import ACTIVE, DONE, HANDED_OFF, OPTED_OUT, Agent, Ndr
from ndr_agent.fake_tms import FakeTms
from ndr_agent.messages import promises_money
from ndr_agent.privacy import mask
from ndr_agent.reader import to_understanding
from ndr_agent.tms import TmsClient

MORNING = dt.datetime(2026, 12, 21, 10, tzinfo=IST)


def chat(*turns, language="en", reason="CUSTOMER_NOT_REACHABLE", ai=None):
    clock = FakeClock(MORNING)
    fake = FakeTms(clock, error_rate=0)
    fake.add("AWB1", "Wakefit", "Mumbai")
    read = ai and (lambda text, today, guess: to_understanding({"meaning": ai[0], "day": ai[1], "time": ai[2], "says_nobody_came": False, "sure": True}, today))
    agent = Agent(TmsClient("https://tms.test", "key", "t", clock=clock, transport=fake.transport), clock, reader=read)
    c = agent.start(Ndr("N1", "AWB1", reason, "Wakefit", "Mumbai", language, cod_amount=399))
    for turn in turns:
        agent.on_message(c, turn)
    return c, fake.events("AWB1")


@pytest.mark.parametrize("text", [
    "not received", "not today", "no body came", "not true", "no send it", "kal mat aana", "nahi mila", "samajh nahi aaya", "bell mat bajao", "rider nahi aaya", "வீட்ல யாரும் இல்ல", "veetla yaarum illa", "ippo illa", "not now", "no change",
    "dont send it back", "no need to cancel", "why did you cancel??", "who said cancel", "cancel mat karo", "order cancel kyu hua", "rider ne cancel kar diya", "वापस क्यों ले गए", "cancel pannadheenga", "பார்சல் வேணும், திருப்பி அனுப்பாதீங்க",
    "நான் வேண்டாம்னு சொல்லல", "naan venamnu sollave illa", "no need to call, just come", "refund nahi chahiye parcel chahiye", "aaj nahi chahiye", "நாளைக்கு வர வேண்டாம்", "இன்னைக்கு வேண்டாம்", "delay nahi chahiye", "changed my mind i want it",
    "i return on wednesday", "will return from office at 6", "मेरा पार्सल नहीं आया", "rider ne order nahi diya", "திருப்பி கொண்டு வாங்க", "is my order cancelled", "paise le jao aur parcel de do", "refund vendam parcel venum",
])
def test_a_no_about_something_else_never_offers_a_return(text):
    c, events = chat(text)
    assert c.pending != "rto" and c.state == ACTIVE and events == []


@pytest.mark.parametrize("text", ["no", "nahi bhai", "nahi chahiye", "cancel it", "send it back", "vendam", "எனக்கு வேணாம்", "ऑर्डर कैंसिल कर दो", "return kar do", "stop the order", "ஆர்டர நிறுத்துங்க", "delivery stop pannunga", "how do i return this"])
def test_a_real_no_still_asks_before_sending_back(text):
    c, events = chat(text)
    assert c.pending == "rto" and events == []


@pytest.mark.parametrize("answer", ["haan bhejo", "yes please send", "हाँ भेज दो", "ok abhi bhejo", "address is correct", "yes dont send back", "perfect 😡", "ha ha ha", "yeah right 😂", "right now"])
def test_only_a_plain_yes_sends_an_order_back(answer):
    assert chat("cancel it", answer)[1] == []


@pytest.mark.parametrize("answer", ["yes", "haan wapas bhej do", "yes please cancel it", "haan nahi chahiye", "ok send it back", "हाँ वापस भेज दो", "ஆமா"])
def test_a_plain_yes_does(answer):
    assert chat("cancel it", answer)[1] == ["RTO_CONFIRMED"]


@pytest.mark.parametrize("answer", ["right now", "send it right now please", "ok send now", "ok abhi bhejo", "good morning", "ha ha ha", "yeah right 😂", "perfect 😡", "address is correct?", "roko", "no problem", "tomorrow not possible", "not in morning", "naalaiku varadheenga"])
def test_not_a_yes_to_a_booking(answer):
    c, events = chat("tomorrow morning", answer)
    assert events == [] and c.state == ACTIVE


@pytest.mark.parametrize("answer", ["yes please deliver", "i confirm", "yea", "haan le aana", "haan cash dunga", "ama", "ஆமா வாங்க", "seri vaanga", "சரி பா", "ஓகேங்க", "ok pannidunga", "yes, don't call me"])
def test_ordinary_ways_to_say_yes(answer):
    assert chat("tomorrow morning", answer)[1] == ["REATTEMPT_SCHEDULED"]


@pytest.mark.parametrize("turns, day, slot", [
    (("tomorrow morning", "tomorrow not possible"), None, "morning"), (("tomorrow", "not in morning"), 22, None), (("tomorrow morning", "not in the morning"), 22, None), (("tomorrow morning", "come this evening"), 21, "evening"),
    (("try again", "24"), 24, None), (("tomorrow", "5"), 22, "evening"), (("tomorrow", "any time"), 22, "morning"), (("try again", "any day"), 22, "morning"), (("tomorrow", "before 11"), 22, "morning"),
    (("nalaiku evening vaanga", "illa 23am thethi"), 23, "evening"), (("good evening", "tomorrow"), 22, None), (("next monday",), None, None),
])
def test_what_is_proposed_next(turns, day, slot):
    c, _ = chat(*turns)
    assert (c.day and c.day.day, c.slot) == (day, slot)


@pytest.mark.parametrize("text", ["stop the return", "stop lying, i was home", "stop sending back my parcel", "roko, main neeche aa raha hu", "stop here tomorrow", "Please STOP at security gate tomorrow", "மெசேஜ் பண்ணுங்க", "stop mat karo",
                                  "மைசேஜ் வந்துச்சு", "मैसेज बंद मत करना", "வண்டிய கேட் முன்னாடி நிறுத்துங்க", "do not call me at night", "yes dont call me", "call mat karna message karna", "dont stop messaging me", "no message received"])
def test_not_a_stop(text):
    assert chat(text)[0].state != OPTED_OUT


@pytest.mark.parametrize("place", ["opp college stop", "last stop", "बस स्टॉप", "பஸ் ஸ்டாப் பக்கத்துல"])
def test_a_place_named_stop_is_a_landmark(place):
    c, _ = chat("flat 4 mg road", place, reason="ADDRESS_ISSUE")
    assert c.expecting == "pincode" and c.address.landmark


@pytest.mark.parametrize("text", ["come tomorrow before 11", "tomorrow before 11 please", "tomorrow morning"])
def test_a_wrong_address_is_fixed_before_a_day_is_booked(text):
    c, events = chat(text, "flat 4 mg road", "sbi atm", "411021", "yes", reason="ADDRESS_ISSUE")
    assert events == ["ADDRESS_UPDATED"] and (c.pending, c.day.day, c.slot) == ("reattempt", 22, "morning") and "flat 4 mg road" == c.address.line1


def test_but_it_does_not_insist_on_an_address_for_ever():
    assert chat("come tomorrow morning", "just come tomorrow morning", reason="ADDRESS_ISSUE")[0].pending == "reattempt"


@pytest.mark.parametrize("talk", ["leave it", "dont know", "wait", "abhi busy hu", "baad me batata hu", "எனக்கு தெரியாது"])
def test_talk_is_not_a_landmark(talk):
    c, _ = chat("flat 4 mg road", talk, reason="ADDRESS_ISSUE")
    assert not c.address.landmark


@pytest.mark.parametrize("text", ["pls dont msg again", "stop this nonsense msgs", "dont contact again", "stopp", "no messages please", "mera number hata do", "contact mat karna", "pareshan mat karo", "मुझे मैसेज नहीं चाहिये", "मैसेज भेजना बन्द करो",
                                  "msg vendam", "மெசேஜ் அனுப்பாத", "இனிமே தொந்தரவு பண்ணாதீங்க", "message niruthunga", "thollai panna venam", "got my parcel, now stop these messages", "band karo ye sab", "remove me from your list"])
def test_a_wish_for_silence_is_heard(text):
    c, events = chat(text, "hello?")
    assert c.state == OPTED_OUT and events == ["CUSTOMER_OPTED_OUT"] and c.messages[-1][0] == "customer"


@pytest.mark.parametrize("text", ["msg mat karo, kal aa jao", "msg mat karo call karo", "dont text me call me", "msg mat bhejo bas parcel bhej do", "मैसेज नहीं चाहिए पार्सल चाहिए"])
def test_no_messages_but_a_wish_goes_to_the_team(text):
    c, _ = chat(text)
    assert c.state == OPTED_OUT and c.desk_reason == "wish_after_stop"


def test_a_plain_stop_needs_nobody():
    assert all(chat(text)[0].desk_reason is None for text in ("STOP", "stop messaging me", "STOP. I do not want this order"))


@pytest.mark.parametrize("text", ["this is not my parcel, wrong number", "wrong number, cancel it", "i paid by gpay", "its prepaid order", "paid online", "payment to pehle hi kar diya h", "பணம் கட்டிட்டேன்"])
def test_wrong_people_and_paid_orders_go_to_a_person(text):
    c, _ = chat(text, "yes")
    assert c.state == HANDED_OFF and c.pending is None


@pytest.mark.parametrize("text", ["nandri", "ok nandri", "நன்றிங்க", "romba thanks anna", "thank you so much"])
def test_thanks_after_a_booking_is_no_change(text):
    assert chat("nalaiku evening vaanga", "aama", text)[0].state == DONE


def test_a_wrong_ai_cannot_silence_or_return_by_itself():
    assert chat("please deliver it tomorrow evening i will be at home", ai=("stop_messaging_me", "not_said", "not_said"))[0].pending == "reattempt"
    assert chat("i did not cancel it, please send it tomorrow evening to me", ai=("does_not_want_it", "not_said", "not_said"))[0].pending == "reattempt"


def test_a_date_in_digits_is_ours_to_read():
    c, _ = chat("please deliver on 23rd december in the evening, i am home then", ai=("wants_delivery", "tomorrow", "evening"))
    assert c.day.day == 23


@pytest.mark.parametrize("text, secret", [
    ("I am Priya Nair and I will be home tomorrow", "Priya Nair"), ("mai Suresh Yadav bol raha hu parcel kal bhej dena bhai", "Suresh Yadav"), ("give it to my brother Amit Verma he is home tomorrow", "Amit Verma"),
    ("give it to my brother amit verma he is home tomorrow", "amit verma"), ("मेरा नाम सुनीता शर्मा है कल शाम को पार्सल भेज दीजिए प्लीज", "सुनीता शर्मा"), ("naan Karthik pesuren", "Karthik"), ("நான் கார்த்திக் பேசுறேன்", "கார்த்திக்"),
    ("deliver at Prestige Shantiniketan Whitefield tomorrow evening before six please", "Prestige Shantiniketan Whitefield"), ("number ninety eight seventy six fifty four thirty two ten please call tomorrow evening", "ninety eight seventy six fifty four thirty two ten"),
    ("अट्ठानवे छिहत्तर चौवन बत्तीस दस पर फोन कर लेना कल शाम को भाई", "अट्ठानवे छिहत्तर चौवन बत्तीस दस"), ("my upi is amit@okaxis send link there please i will pay now ok", "amit@okaxis"), ("my email amit dot verma at gmail dot com send the bill there please", "amit dot verma at gmail dot com"),
])
def test_names_places_and_spoken_numbers_stay_with_us(text, secret):
    seen = mask(text)
    assert not any(word in seen.split() for word in secret.split() if word not in ("dot", "at"))


@pytest.mark.parametrize("text", ["house number twelve green park extension please deliver there tomorrow evening ok", "i live in Koregaon Park behind the German Bakery, come tomorrow evening", "मेरा घर हनुमान मंदिर के पीछे है कल शाम को आ जाना भाई", "hanuman mandir ke peeche ghar hai"])
def test_a_home_is_never_sent_out(text):
    assert holds_address(text)


@pytest.mark.parametrize("text", ["Please come tomorrow evening, I am in office till five", "Wednesday nahi Thursday ko bhej do, Monday se bahar hoon", "I ordered on Sunday and nobody came on Tuesday, so my wife was angry", "One or two days later is fine", "கல் வேண்டாம், நாளை மாலை வாங்க"])
def test_ordinary_words_are_not_hidden(text):
    assert "[" not in mask(text)


@pytest.mark.parametrize("text", ["We will return your money.", "no worries I will give 10% off", "Koi baat nahi 50 rupaye kam kar denge", "aapka paisa lauta denge", "Just pay 300 to the rider.", "we will waive the delivery fee", "don't worry, we will reimburse you"])
def test_the_team_cannot_promise_money_politely_either(text):
    assert promises_money(text, 399)


@pytest.mark.parametrize("text", ["For a refund please contact Wakefit customer care.", "You don't need to pay again.", "Don't pay anyone on phone.", "koi extra charge nahi lagega", "The parcel is a gift from your friend Amit.", "Please pay 399 to the rider", "Pay the rider after 5 minutes"])
def test_honest_words_of_the_team_pass(text):
    assert not promises_money(text, 399)


@pytest.mark.parametrize("text, intent, day, slot", [
    ("Make it Thursday morning—sorry no, won't be around, shift to Friday 25 Dec evening", "reattempt", 25, "evening"), ("24th morning vanga... ila ila wait friday eve dhan free, 25 dec evening podunga", "reattempt", 25, "evening"),
    ("tomorrow morning... no wait, evening", "reattempt", 22, "evening"), ("cancel it... no wait, send it tomorrow evening", "reattempt", 22, "evening"), ("tomorrow evening, wait no cancel it", "rto", None, None),
    ("nahi chahiye... accha rehne do bhej do kal subah", "reattempt", 22, "morning"), ("kal bhej do, nahi to cancel kar dena", "reattempt", 22, None), ("send it tomorrow morning otherwise cancel it", "reattempt", 22, "morning"),
    ("I don't want it... it's too late", "rto", None, None), ("Sorry, I was out. Come tomorrow evening", "reattempt", 22, "evening"), ("i can wait till wednesday", "reattempt", None, None), ("found it cheaper elsewhere, don't need it now", "rto", None, None),
])
def test_what_comes_last_counts(text, intent, day, slot):
    from ndr_agent.understand import understand
    u = understand(text, MORNING.date())
    assert (u.intent, u.day and u.day.day, u.slot) == (intent, day, slot)
