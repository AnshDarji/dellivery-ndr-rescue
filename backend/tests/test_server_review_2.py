"""The same outside AI looked a second time and named twelve more. Each one is played here."""

import datetime as dt

import pytest
from sqlalchemy import select
from test_answers import play
from test_server_review import ServerDied
from test_service import begin, row, service, settings  # noqa: F401

from ndr_agent import db, engine, metrics
from ndr_agent.address import fix_number, parse_address
from ndr_agent.clock import IST, FakeClock
from ndr_agent.engine import Agent, Ndr
from ndr_agent.fake_tms import FakeTms
from ndr_agent.messages import render
from ndr_agent.reader import to_understanding
from ndr_agent.service import NotAllowed
from ndr_agent.tms import TmsClient
from ndr_agent.understand import ADDRESS, OPT_OUT, REATTEMPT, Understanding, understand, with_second_opinion

MONDAY = dt.date(2026, 12, 21)


def chat(now=dt.datetime(2026, 12, 21, 10, tzinfo=IST), reason="CUSTOMER_NOT_REACHABLE", **options):
    clock = FakeClock(now)
    fake = FakeTms(clock)
    fake.add_ndr("A1", reason)
    agent = Agent(TmsClient("https://tms", "k", "t", clock=clock, transport=fake.transport), clock, **options)
    return clock, fake, agent, agent.start(Ndr("N1", "A1", reason, "Wakefit", "Pune", "en"))


# The question was: tomorrow (Tuesday), in the evening?
@pytest.mark.parametrize("way, text", [
    ("en", "Yes, next week"), ("en", "Yes, Tuesday or Wednesday"), ("en", "yes, next month"), ("en", "yes tomorrow, morning or evening"), ("en", "yes, not tomorrow"),
    ("en", "yes, in a few days"), ("en", "yes any day except tomorrow"), ("en", "yes, after two weeks"), ("en", "yes evening or morning"), ("en", "yes, morning and evening"), ("en", "yes let me ask my wife"),
    ("en", "yes where is my parcel"), ("en", "yes, some other day"), ("en", "yes, another day please"), ("en", "yes after Christmas"), ("en", "yes, not in the evening"),
    ("en", "yes don't come"), ("en", "yes send it to my office"), ("en", "yes I have not received it"), ("en", "yes nobody came yesterday"), ("en", "yes at the back gate"),
    ("hinglish", "haan mujhe nahi mila"), ("hinglish", "haan jaldi bhejo"), ("hinglish", "haan naye address pe"), ("hinglish", "haan mat aana"),
    ("hinglish", "Haan, agle hafte"), ("hinglish", "haan mangalwar ya budhwar"), ("hinglish", "haan kisi aur din"), ("hinglish", "haan subah ya shaam"), ("hinglish", "haan, ek hafte baad"),
    ("hi", "हाँ, अगले हफ्ते"), ("hi", "हाँ, किसी और दिन"), ("tanglish", "aama, adutha vaaram"), ("ta", "ஆமா, அடுத்த வாரம்"), ("ta", "ஆமா, வேற நாள்")])
def test_1_a_yes_to_another_time_books_nothing(way, text):
    says, fake = play("book", way, text)
    assert fake.events("A1") == [], says


@pytest.mark.parametrize("way, text", [("en", "Yes, tomorrow evening"), ("en", "yes please, any time in the evening"), ("en", "yes, Tuesday evening is fine"), ("hinglish", "haan kal shaam ko bhej do"), ("hi", "हाँ, कल शाम")])
def test_1b_a_yes_that_repeats_the_question_still_books(way, text):
    assert play("book", way, text)[1].events("A1") == ["REATTEMPT_SCHEDULED"]


def test_3a_a_correction_whose_record_was_lost_does_not_lock_the_team_out(service, fake, monkeypatch):  # noqa: F811
    cid = begin(service)
    for text in ("tomorrow morning", "yes"):
        service.receive(cid, text)
    monkeypatch.setattr(service, "_store", lambda *a: (_ for _ in ()).throw(ServerDied()))
    with pytest.raises(ServerDied):
        service.correct_booking(cid, dt.date(2026, 12, 23), "evening", "asked by phone")
    monkeypatch.undo()
    service.after_restart()
    service.correct_booking(cid, dt.date(2026, 12, 23), "evening", "asked by phone")  # the same again is no second booking
    assert fake.events("AWB9") == ["REATTEMPT_SCHEDULED"] * 2
    monkeypatch.setattr(service, "_store", lambda *a: (_ for _ in ()).throw(ServerDied()))
    with pytest.raises(ServerDied):
        service.correct_booking(cid, dt.date(2026, 12, 22), "evening", "asked by phone")
    monkeypatch.undo()
    service.after_restart()
    service.correct_booking(cid, dt.date(2026, 12, 24), "morning", "changed again")
    assert fake.shipments["AWB9"]["next_attempt"] == {"date": "2026-12-24", "slot": "morning"} and row(service, cid).data["day"] == "2026-12-24"


def test_3b_no_message_after_a_stop_that_came_during_a_slow_correction(service, fake, monkeypatch):  # noqa: F811
    cid, other = begin(service), begin(service)
    for text in ("tomorrow morning", "yes"):
        service.receive(cid, text)
    really = TmsClient.reattempt

    def slow(*a, **k):
        service.receive(other, "STOP")
        return really(*a, **k)
    fake.shipments["AWB9"]["opted_out"] = False
    monkeypatch.setattr(TmsClient, "reattempt", slow)
    try:
        service.correct_booking(cid, dt.date(2026, 12, 23), "evening", "asked by phone")
    except NotAllowed:
        pass
    with service.session() as s:
        said = s.scalars(select(db.MessageRow.text).where(db.MessageRow.conversation_id == cid).order_by(db.MessageRow.id)).all()
    assert "Wednesday" not in said[-1]


def test_4_take_your_time_is_said_once_on_the_real_server(service):  # noqa: F811
    cid = begin(service)
    service.receive(cid, "tomorrow morning")
    assert service.receive(cid, "wait a minute") == [render("take_your_time", "en")]
    assert service.receive(cid, "wait") == []


@pytest.mark.parametrize("text, line, pincode", [
    ("House No. 1402, MG Road, near Metro Station, 560034", "House No. 1402, MG Road", "560034"), ("Flat No 1204, Rose Tower, near City Mall, 411021", "Flat No 1204, Rose Tower", "411021"),
    ("House No. 1402, MG Road", "House No. 1402, MG Road", None), ("flat no. 1204 near city mall", "flat no. 1204", None), ("12 MG Road, pin no. 411021", "12 MG Road", "411021"),
    ("12 MG Road, pincode is 411021", "12 MG Road", "411021"), ("12 MG Road - 411021", "12 MG Road", "411021"), ("Apartment 1204, Tower 3, 411021", "Apartment 1204, Tower 3", "411021")])
def test_5_a_house_number_is_no_pincode(text, line, pincode):
    a = parse_address(text)
    assert (a.line1, a.pincode, a.bad_pincode) == (line, pincode, None)


def test_5b_a_short_pincode_is_still_noticed():
    assert parse_address("pin no. 4110").bad_pincode == "4110" and parse_address("pincode 4110").bad_pincode == "4110"


@pytest.mark.parametrize("text, line", [("No, Flat 12, Green Park", "Flat 12, Green Park"), ("No, 12 Gandhi Street", "12 Gandhi Street"), ("nahi, 14 Shivaji Road", "14 Shivaji Road"), ("No it's 12 Gandhi Street", "12 Gandhi Street"), ("No. 12, Gandhi Street", "No. 12, Gandhi Street"), ("No, it's flat 12", "Flat 12, Rose Villa"), ("no, flat 12 not 302", "Flat 12, Rose Villa")])
def test_6_a_new_street_replaces_the_old_one(text, line):
    _, fake, agent, c = chat(reason="ADDRESS_ISSUE")
    agent.on_message(c, "Flat 302, Rose Villa, near SBI ATM, 411021")
    assert c.pending == ADDRESS
    agent.on_message(c, text)
    assert c.pending == ADDRESS and c.address.line1 == line and fake.events("A1") == []


def test_6b_only_the_number_changes_when_only_a_number_is_said():
    assert fix_number("Flat 302, Rose Villa", "No, Flat 12, Green Park") is None and fix_number("Flat 302, Rose Villa", "sorry it is flat 12") == "Flat 12, Rose Villa"


@pytest.mark.parametrize("text", ["next week, Wednesday", "Wednesday, next week", "agle hafte, budhwar", "budhwar, agle hafte", "अगले हफ्ते, बुधवार", "adutha vaaram, budhan", "Wednesday morning, next week"])
def test_7_a_comma_does_not_make_it_this_week(text):
    assert understand(text, MONDAY).day == dt.date(2026, 12, 30)


@pytest.mark.parametrize("text, said, day", [
    ("Please deliver my parcel on next Monday morning because I will be travelling", "monday", 28), ("I am travelling right now so please deliver my parcel next week Wednesday morning", "wednesday", 30)])
def test_8_the_ai_does_not_know_which_week(text, said, day):
    u = understand(text, MONDAY)
    ai = to_understanding({"meaning": "wants_delivery", "day": said, "time": "morning", "sure": True}, MONDAY)
    assert u.day == with_second_opinion(u, ai, text).day == dt.date(2026, 12, day)


def test_8b_the_ai_cannot_see_an_hour():
    text = "he called when I was in a meeting and had already left. pls try once more tmrw around 5 pm"
    ai = to_understanding({"meaning": "wants_delivery", "day": "tomorrow", "time": "afternoon", "sure": True}, MONDAY)  # it saw "around [NUM] pm"
    assert with_second_opinion(understand(text, MONDAY), ai, text).slot == "evening"


@pytest.mark.parametrize("hour, minute, wish, wait", [(19, 45, "today evening", 14 * 60), (11, 45, "today morning", 31)])
def test_9_a_reminder_never_asks_for_a_time_that_is_over(hour, minute, wish, wait):
    clock, fake, agent, c = chat(dt.datetime(2026, 12, 21, hour, minute, tzinfo=IST))
    agent.on_message(c, wish)
    assert c.pending == REATTEMPT
    clock.advance(wait * 60)
    text = agent.tick(c)[0]
    assert "21 Dec" not in text and "Which day" in text and c.pending is None
    agent.on_message(c, "yes")
    assert fake.events("A1") == []


def test_10_the_ai_alone_cannot_silence_a_customer():
    stop = Understanding(intent=OPT_OUT, by="llm")
    assert with_second_opinion(understand("ok the weather is nice", MONDAY), stop, "x", True).intent is None
    assert with_second_opinion(understand("I have had enough of this", MONDAY), stop, "x", True).intent == OPT_OUT  # their own word says it


def test_11_silence_after_a_saved_address_can_still_be_phoned(service, clock, fake):  # noqa: F811
    fake.shipments.clear()
    fake.add_ndr("AWB9", "ADDRESS_ISSUE")
    cid = begin(service)
    for text in ("Flat 302, Rose Villa, near SBI ATM, 411021", "yes"):
        service.receive(cid, text)
    with service.session() as s:
        s.get(db.ConversationRow, cid).data = {**row(service, cid).data, "reminded": True, "called": True}  # the night had no call
        s.commit()
    clock.advance(3700)
    service.run_due()
    assert row(service, cid).desk_reason == "book_delivery" and row(service, cid).state == "handed_off"
    with service.session() as s:
        s.get(db.ConversationRow, cid).data = {**row(service, cid).data, "called": False}
        s.commit()
    service.call_customer(cid)
    assert row(service, cid).data["called"] is True


def test_12_our_numbers_leave_out_the_judges_chats(service, fake):  # noqa: F811
    before = metrics.compute(service.session, service.now())
    cid = service.start_by_awb(service.home_tenant, "AWB9", "eval")[0]
    for text in ("tomorrow morning", "yes"):
        service.receive(cid, text)
    with service.session() as s:
        s.add(db.LlmCallRow(conversation_id=cid, model="m", tokens_in=1, tokens_out=1, rupees=1.0, ms=1, at=service.now()))
        s.commit()
    after = metrics.compute(service.session, service.now())
    assert {k: after[k] for k in ("llm_calls", "llm_rupees", "writes", "groups")} == {k: before[k] for k in ("llm_calls", "llm_rupees", "writes", "groups")}


def test_12b_a_rescued_order_is_also_a_resolved_one(service, fake):  # noqa: F811
    fake.shipments.clear()
    fake.add_ndr("AWB9", "ADDRESS_ISSUE")
    cid = begin(service)
    for text in ("Flat 302, Rose Villa, near SBI ATM, 411021", "yes"):
        service.receive(cid, text)
    n = metrics.compute(service.session, service.now())
    assert n["rescued"] == n["resolved"] == 1


def test_2_a_chat_that_was_settled_stays_settled_when_nobody_writes(service, clock):  # noqa: F811
    cid = begin(service)
    for text in ("tomorrow morning", "yes", "make it evening"):
        service.receive(cid, text)
    service.set_mode(cid, "human")
    service.set_mode(cid, "agent")
    for _ in range(4):
        clock.advance(3600)
        service.run_due()
    assert (row(service, cid).state, row(service, cid).outcome) == (engine.DONE, "reattempt")


# --- three testers then attacked the new rules ---
@pytest.mark.parametrize("question, way, text", [
    ("book", "tanglish", "seri aana"), ("address", "tanglish", "seri, aana."), ("book", "tanglish", "seri naalaikku maalai, aana"), ("prepaid", "en", "yes I will pay cash"),
    ("prepaid", "hinglish", "haan cash dunga"), ("prepaid", "en", "ok bring cash"), ("address", "en", "ok send me the pincode"), ("address", "hinglish", "haan number do"),
    ("address", "hinglish", "haan address bhejo"), ("book", "en", "ok 🙃"), ("rto", "en", "sure 🙃"), ("book", "hinglish", "haan ho sakta"), ("rto", "en", "ya right")])
def test_21_these_are_no_yes_either(question, way, text):
    says, fake = play(question, way, text)
    assert fake.events("A1") == [], says


@pytest.mark.parametrize("way, text", [
    ("ta", "கண்டிப்பா"), ("tanglish", "kandippa"), ("tanglish", "seringa"), ("ta", "ஆமா கரெக்ட்"), ("ta", "ஓகே சார்"), ("hi", "ठीक है भैया"), ("hi", "ठीक रहेगा"), ("en", "alright"), ("en", "ok cool"),
    ("hinglish", "chalo theek hai"), ("tanglish", "aama naalaikku saayangaalam ok"), ("hinglish", "haan kal shaam theek rahegi"), ("hinglish", "kal shaam theek hai"),
    ("ta", "நாளை மாலை ஓகே"), ("en", "ok tomorrow evening then"), ("en", "tomorrow evening is fine")])
def test_22_and_these_are(way, text):
    assert play("book", way, text)[1].events("A1") == ["REATTEMPT_SCHEDULED"]


@pytest.mark.parametrize("text, day", [
    ("I am busy next week, Wednesday is fine", 23), ("not next week, Wednesday", 23), ("can't do next week, Thursday please", 24), ("come Wednesday evening, next week I am away", 23),
    ("next week, on Wednesday", 30), ("next week - Wednesday", 30), ("please deliver next week, Wednesday", 30)])
def test_23_next_week_belongs_to_the_day_only_if_it_says_so(text, day):
    assert understand(text, MONDAY).day == dt.date(2026, 12, day)


@pytest.mark.parametrize("text, line, landmark, pincode", [
    ("No 1456, 2nd Main, near Ganesh temple, 560085", "No 1456, 2nd Main", "Ganesh temple", "560085"), ("1456, 2nd Main, near Ganesh temple, 560085", "1456, 2nd Main", "Ganesh temple", "560085"),
    ("# 1456, 2nd Main, 560085", "# 1456, 2nd Main", None, "560085"), ("Sector 4, 1234, near market, 122001", "Sector 4, 1234", "market", "122001"), ("house number is 1456", "1456", None, None),
    ("मकान नं 1204, सेक्टर 4, 122001", "मकान नं 1204, सेक्टर 4", None, "122001"), ("flat 302 is correct but pincode is 411045", None, None, "411045"), ("pin code is 4110 45", None, None, "411045"),
    ("पिनकोड 411045 है, 411021 नहीं", None, None, "411045"), ("landmark wrong hai, HDFC bank likho", None, "HDFC bank", None), ("landmark change to HDFC bank", None, "HDFC bank", None),
    ("landmark should be HDFC bank", None, "HDFC bank", None), ("change the landmark to HDFC bank", None, "HDFC bank", None), ("yes but landmark is HDFC bank", None, "HDFC bank", None), ("लैंडमार्क HDFC बैंक है", None, "HDFC बैंक", None),
    ("sir my house is 23 laxmi nagar near hanuman mandir 440022 please deliver", "23 laxmi nagar", "hanuman mandir", "440022"), ("mera address hai 45 lajpat nagar, landmark central market, pincode 110024", "45 lajpat nagar", "central market", "110024"),
    ("address 45 lajpat nagar, 110024", "45 lajpat nagar", None, "110024"), ("My Address - 45 lajpat nagar, 110024", "45 lajpat nagar", None, "110024"), ("ok 45 lajpat nagar", "45 lajpat nagar", None, None),
    ("Deliver to 23 Laxmi Nagar, 440022 thanks", "23 Laxmi Nagar", None, "440022"), ("45 lajpat nagar, pin code number 110024", "45 lajpat nagar", None, "110024"), ("45 lajpat nagar pincode hai 110024", "45 lajpat nagar", None, "110024"),
    ("bhaiya 23 laxmi nagar hanuman mandir ke paas 440022 pe bhej dena", "23 laxmi nagar hanuman mandir ke paas", None, "440022"), ("मेरा पता है 45 लाजपत नगर, 110024", "45 लाजपत नगर", None, "110024")])
def test_24_the_address_and_nothing_but_the_address(text, line, landmark, pincode):
    a = parse_address(text)
    assert (a.line1, a.landmark, a.pincode, a.bad_pincode) == (line, landmark, pincode, None)


@pytest.mark.parametrize("text, line", [
    ("nahi, gali number 4", "Flat 302, Gali 4, Rose Apartments"), ("it is Gali 4 not Gali 2", "Flat 302, Gali 4, Rose Apartments"), ("नहीं, गली नंबर 4", "Flat 302, Gali 4, Rose Apartments"),
    ("no, sector 4", None), ("no, street is MG Road", None), ("no, building name is Lotus Apartments", None), ("flat number wrong hai", None), ("no, it's 1204", None), ("no, flat 1204", "Flat 1204, Gali 2, Rose Apartments")])
def test_25_one_wrong_part_does_not_throw_the_rest_away(text, line):
    """Either only that part changes, or we ask for the street again. The landmark and the pincode stay."""
    _, _, agent, c = chat(reason="ADDRESS_ISSUE")
    agent.on_message(c, "Flat 302, Gali 2, Rose Apartments, near SBI ATM, 411021")
    agent.on_message(c, text)
    assert (c.address.line1, c.address.landmark, c.address.pincode) == (line, "SBI ATM", "411021") and (c.pending, c.expecting) == ((ADDRESS, c.expecting) if line else (None, "line1"))


def test_26_a_bare_number_answers_the_question_for_the_house():
    _, _, agent, c = chat(reason="ADDRESS_ISSUE")
    agent.on_message(c, "1456")
    assert "1456" in c.address.line1 and c.expecting == "landmark"
