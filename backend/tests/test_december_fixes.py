"""Bugs found on 23 December. Each test failed before its fix."""

import datetime as dt

import pytest
from test_service import begin, row, service, settings  # noqa: F401

from ndr_agent.engine import DONE, HANDED_OFF, OPTED_OUT, Agent, Ndr
from ndr_agent.messages import courier_note
from ndr_agent.service import from_json
from ndr_agent.tms import TmsConflict, TmsUnavailable
from ndr_agent.understand import HUMAN, REATTEMPT, RTO, WHO, understand

TODAY = dt.date(2026, 12, 21)  # a Monday


@pytest.fixture
def chat(tms, clock):
    agent = Agent(tms, clock)

    def start(*turns, reason="CUSTOMER_NOT_REACHABLE", language="en"):
        c = agent.start(Ndr("N1", "AWB1", reason, "Wakefit", "Pune", language, cod_amount=999))
        for turn in turns:
            agent.on_message(c, turn)
        return c
    start.agent = agent
    return start


# --- a reply that says "ok" without showing the booking ---
WRITES = [("reattempt", ("N1", "AWB1", "2026-12-22", "morning")), ("switch_to_prepaid", ("N1", "AWB1")),
          ("return_to_origin", ("N1", "AWB1", "x")), ("opt_out", ("N1", "AWB1")),
          ("update_address", ("N1", "AWB1", {"line1": "Flat 9", "landmark": "City Mall", "city": "Pune", "pincode": "411001"}))]


@pytest.mark.parametrize("name, args", WRITES)
def test_an_empty_ok_is_not_a_proof(tms, fake, name, args):
    fake.script = ["empty"]
    with pytest.raises(TmsUnavailable):
        getattr(tms, name)(*args)
    assert fake.events("AWB1") == []


@pytest.mark.parametrize("name, args", WRITES)
def test_an_empty_ok_is_checked_by_rereading(tms, fake, name, args):
    fake.script = ["empty-applied"]
    result = getattr(tms, name)(*args)
    assert result["awb"] == "AWB1" and len(fake.events("AWB1")) == 1


def test_an_empty_ok_over_somebody_elses_booking_is_a_conflict(tms, fake):
    fake.shipments["AWB1"].update(status="REATTEMPT_SCHEDULED", next_attempt={"date": "2026-12-24", "slot": "evening"})
    fake.script = ["empty"]
    with pytest.raises(TmsConflict):
        tms.reattempt("N1", "AWB1", "2026-12-22", "morning")


def test_the_customer_is_not_told_booked_after_an_empty_ok(chat, fake):
    c = chat("tomorrow morning")
    fake.script = ["ok", "empty"]
    replies = chat.agent.on_message(c, "yes")
    assert "isn't confirmed" in replies[-1] and "booked" not in " ".join(replies)
    assert (c.state, c.desk_reason) == (HANDED_OFF, "write_outcome_unknown")


def test_an_unknown_write_stops_blocking_the_desk_once_its_slot_is_over(service, clock, fake):  # noqa: F811
    cid = begin(service)
    service.receive(cid, "today morning")
    fake.script = ["500"] * 10
    service.receive(cid, "yes")
    fake.script = []
    clock.advance(3 * 3600)  # one in the afternoon
    for _ in range(6):
        clock.advance(180)
        service.run_due()
    service.finish(cid)
    assert row(service, cid).state == DONE


def test_a_person_who_took_over_may_finish_an_unknown_write(service, fake):  # noqa: F811
    cid = begin(service)
    service.receive(cid, "tomorrow morning")
    fake.script = ["500"] * 10
    service.receive(cid, "yes")
    service.set_mode(cid, "human")
    service.finish(cid)
    assert row(service, cid).state == DONE


# --- "I didn't cancel" ---
@pytest.mark.parametrize("text", [
    "I didn't cancel the order", "I did not cancel", "I never cancelled it", "I never refused it", "I did not refuse the parcel",
    "I haven't cancelled anything", "I don't want to cancel, just change the date to wednesday", "maine cancel nahi kiya", "maine mana nahi kiya tha", "cancel nahi kiya maine", "maine refuse nahi kiya",
    "मैंने कैंसल नहीं किया", "मैंने मना नहीं किया", "நான் கேன்சல் பண்ணல", "நான் ரத்து செய்யவில்லை", "naan cancel pannala"])
def test_who_denies_a_cancel_still_wants_the_order(text):
    u = understand(text, TODAY)
    assert u.intent == REATTEMPT and not u.nobody_came


@pytest.mark.parametrize("text", ["I didn't cancel the order", "I did not cancel", "maine cancel nahi kiya", "நான் கேன்சல் பண்ணல"])
def test_a_denied_cancel_can_never_return_the_parcel(service, fake, text):  # noqa: F811
    cid = begin(service)
    service.receive(cid, text)
    service.receive(cid, "yes")
    assert fake.events("AWB9") == []


@pytest.mark.parametrize("text", ["cancel it", "I want to cancel", "please cancel the order", "cancel kar do", "I refused it, take it back"])
def test_a_real_cancel_still_counts(text):
    assert understand(text, TODAY).intent == RTO


# --- one-time passwords ---
@pytest.mark.parametrize("text", ["my otp is 482913", "OTP 482913", "482913 is the otp", "otp hai 4829", "मेरा ओटीपी 482913 है"])
def test_an_otp_is_never_read_as_an_address(text):
    u = understand(text, TODAY)
    assert u.sent_otp and not u.address


def test_who_sends_an_otp_is_warned_and_it_goes_nowhere(chat, fake):
    c = chat("Flat 302, Rose Villa, near SBI ATM", "my otp is 482913", "yes", reason="ADDRESS_ISSUE")
    said = " ".join(text for who, text in c.messages if who == "agent")
    assert "don't share" in said and "482913" not in said and c.address.pincode is None and fake.events("AWB1") == []


# --- is this real? ---
@pytest.mark.parametrize("text", [
    "How do I know this is really from Wakefit?", "is this a genuine message", "how can I trust this", "why should I trust you",
    "do I have to give an OTP?", "kaise maanu ki ye asli hai", "yeh asli message hai kya", "क्या यह असली मैसेज है", "இது உண்மையான மெசேஜா?"])
def test_a_doubt_gets_an_answer(text):
    assert understand(text, TODAY).intent == WHO


def test_the_answer_names_something_the_customer_can_check(chat):
    c = chat("How do I know this is really from Wakefit?")
    reply = " ".join(text for who, text in c.messages[2:])
    assert "Wakefit" in reply and "₹999" in reply and "OTP" in reply


# --- what the rider should know ---
@pytest.mark.parametrize("text, code", [
    ("tomorrow morning, call me before coming", "call_first"), ("call me first", "call_first"), ("please call when you reach", "call_first"),
    ("kal subah, aane se pehle call karna", "call_first"), ("आने से पहले फोन करना", "call_first"), ("வருவதற்கு முன் கால் பண்ணுங்க", "call_first"),
    ("leave it with my neighbour", "neighbour"), ("padosi ko de dena", "neighbour"), ("पड़ोसी को दे देना", "neighbour"),
    ("give it to the security guard", "guard"), ("guard ko de dena kal shaam", "guard"), ("गार्ड को दे दीजिए", "guard")])
def test_a_request_for_the_rider_is_heard(text, code):
    u = understand(text, TODAY)
    assert u.requests == [code] and u.intent != HUMAN


@pytest.mark.parametrize("text", ["call me", "please call me", "I want to talk to someone", "near the guard house, flat 4", "my neighbour is loud"])
def test_other_messages_are_not_requests(text):
    assert understand(text, TODAY).requests == []


def test_the_request_is_read_back_and_reaches_the_rider(chat, fake):
    c = chat("tomorrow morning, call me before coming")
    assert "call before coming" in c.messages[-1][1] and "Reply YES" in c.messages[-1][1]
    chat.agent.on_message(c, "yes")
    assert fake.events("AWB1") == ["REATTEMPT_SCHEDULED"] and "call before coming" in fake.last_note


def test_a_yes_with_a_new_request_is_asked_again_before_booking(chat, fake):
    c = chat("tomorrow morning", "yes, call me first")
    assert fake.events("AWB1") == [] and "call before coming" in c.messages[-1][1]
    chat.agent.on_message(c, "yes")
    assert "call before coming" in fake.last_note and c.state == DONE


def test_the_note_holds_our_words_only(chat, fake):
    chat("tomorrow morning, call 9876543210 before coming and leave it with my neighbour Ramesh", "yes")
    assert "9876543210" not in fake.last_note and "Ramesh" not in fake.last_note and "neighbour" in fake.last_note


@pytest.mark.parametrize("language", ["en", "hinglish", "hi", "ta"])
def test_every_request_is_read_back_in_every_language(chat, language):
    c = chat(language=language)
    c.requests = ["call_first", "neighbour", "guard"]
    chat.agent.on_message(c, {"en": "tomorrow morning", "hinglish": "kal subah bhej do", "hi": "कल सुबह भेज दो", "ta": "நாளை காலை வாங்க"}[language])
    assert c.pending == REATTEMPT and "{" not in c.messages[-1][1] and len(c.messages[-1][1]) > 90


def test_a_corrected_booking_keeps_the_request(service, fake):  # noqa: F811
    cid = begin(service)
    service.receive(cid, "tomorrow morning, call me before coming")
    service.receive(cid, "yes")
    service.correct_booking(cid, dt.date(2026, 12, 23), "evening", "customer asked")
    assert "call before coming" in fake.last_note


def test_courier_note():
    assert courier_note([], False) == "customer chat"
    assert courier_note(["call_first"], True) == "customer says nobody came last time. Customer asks: call before coming"


# --- STOP in one chat counts in every chat ---
def test_stop_silences_every_chat_about_the_order(service, clock):  # noqa: F811
    first, second = begin(service), begin(service)
    service.receive(first, "STOP")
    clock.advance(35 * 60)
    service.run_due()
    assert service.receive(second, "hello") == []
    with service.session() as s:
        from sqlalchemy import select

        from ndr_agent import db
        said = s.scalars(select(db.MessageRow.text).where(db.MessageRow.conversation_id == second, db.MessageRow.sender == "agent")).all()
    assert len(said) == 1 and row(service, second).state == OPTED_OUT


# --- the pincode, for the pictures of the towns ---
def test_the_pincode_is_kept(service, fake):  # noqa: F811
    from ndr_agent import db
    item = fake.shipments["AWB9"]["ndr"]
    saved, _ = service.save_ndr(service.home_tenant, item, "agent")
    assert saved.pincode == "411001"
    with service.session() as s:  # an order from before we kept it
        s.get(db.NdrRow, (service.home_tenant, item["ndr_id"])).pincode = None
        s.commit()
    assert service.save_ndr(service.home_tenant, item, "agent")[0].pincode == "411001"


def test_an_old_database_gets_the_new_column(tmp_path):
    from sqlalchemy import create_engine, inspect, text

    from ndr_agent import db
    url = f"sqlite:///{tmp_path}/old.db"
    db.connect(url)
    with create_engine(url).begin() as c:
        c.execute(text("alter table ndrs drop column pincode"))
    db.connect(url)
    assert "pincode" in {column["name"] for column in inspect(create_engine(url)).get_columns("ndrs")}


def test_a_chat_saved_before_these_changes_still_loads(service):  # noqa: F811
    data = dict(row(service, begin(service)).data)
    del data["requests"], data["ndr"]["cod_amount"]
    assert from_json(data).requests == []
