import datetime as dt

import pytest

from ndr_agent.clock import IST
from ndr_agent.engine import CLOSED, DONE, HANDED_OFF, OPTED_OUT, Agent, Ndr

ADDRESS_TEXT = "Flat 302, Shanti Apartments, near SBI ATM, pincode 411021"


@pytest.fixture
def chat(tms, clock):
    agent = Agent(tms, clock)

    def start(*turns, reason="CUSTOMER_NOT_REACHABLE"):
        c = agent.start(Ndr("N1", "AWB1", reason, "Wakefit", "Pune", "en"))
        for turn in turns:
            agent.on_message(c, turn)
        return c
    start.agent = agent
    return start


def test_nothing_is_written_until_the_customer_says_yes(chat, fake):
    c = chat("tomorrow morning")
    assert fake.events("AWB1") == [] and "Tuesday, 22 Dec" in c.messages[-1][1]
    chat.agent.on_message(c, "yes")
    assert fake.events("AWB1") == ["REATTEMPT_SCHEDULED"] and c.state == DONE


@pytest.mark.parametrize("reply", ["ok wait", "yes but evening", "no", "hmm", "who is this?"])
def test_anything_but_a_clear_yes_does_not_write(chat, fake, reply):
    chat("tomorrow morning", reply)
    assert fake.events("AWB1") == []


def test_repeated_yes_writes_once(chat, fake):
    chat("tomorrow morning", "yes", "yes", "Yes, correct")
    assert fake.events("AWB1") == ["REATTEMPT_SCHEDULED"]


def test_change_after_booking_goes_to_the_desk(chat, fake):
    c = chat("tomorrow morning", "yes", "actually make it wednesday evening", "yes")
    assert fake.events("AWB1") == ["REATTEMPT_SCHEDULED"]
    assert (c.state, c.desk_reason) == (HANDED_OFF, "change_after_done")


def test_thanks_after_booking_is_not_escalated(chat):
    assert chat("tomorrow morning", "yes", "thank you!").state == DONE


def test_proposed_day_that_does_not_suit_is_dropped(chat):
    c = chat("tomorrow morning", "I won't be home tomorrow")
    assert (c.pending, c.day, c.expecting) == (None, None, "day")


def test_change_of_mind_before_confirming(chat, fake):
    chat("tomorrow morning", "cancel it", "yes")
    assert fake.events("AWB1") == ["RTO_CONFIRMED"]


def test_stop_is_confirmed_once_then_silence(chat, fake, clock):
    c = chat("tomorrow morning", "STOP")
    count = len(c.messages)
    assert c.state == OPTED_OUT
    assert chat.agent.on_message(c, "yes") == [] and chat.agent.on_message(c, "HELP") == []
    clock.advance(86400)
    assert chat.agent.tick(c) == [] and len(c.messages) == count + 2
    assert fake.events("AWB1") == ["CUSTOMER_OPTED_OUT"]


def test_stop_holds_even_when_the_tms_is_down(chat, fake):
    c = chat()
    fake.script = ["500"] * 10
    chat.agent.on_message(c, "STOP")
    assert (c.state, c.desk_reason) == (OPTED_OUT, "opt_out_not_saved")


def test_customer_opted_out_elsewhere_gets_no_reply(chat, tms):
    c = chat("tomorrow morning")
    tms.opt_out("other", "AWB1")
    assert chat.agent.on_message(c, "yes") == [] and c.state == OPTED_OUT


def test_unknown_outcome_is_not_reported_as_booked(chat, fake):
    c = chat("tomorrow morning")
    fake.script = ["500"] * 6
    reply = chat.agent.on_message(c, "yes")
    assert "isn't confirmed yet" in reply[0] and c.desk_reason == "write_outcome_unknown"


def test_late_yes_is_not_booked_for_a_slot_that_has_gone(chat, fake, clock):
    c = chat("today evening")
    clock.advance(20 * 3600)
    chat.agent.on_message(c, "yes")
    assert fake.events("AWB1") == [] and c.expecting == "day"


def test_kal_just_after_midnight_uses_indian_time(chat, clock):
    clock.advance((dt.datetime(2026, 12, 22, 0, 30, tzinfo=IST) - clock.now()).total_seconds())
    assert chat("kal subah").day == dt.date(2026, 12, 23)


def test_sunday_moves_to_the_nearest_day(chat, clock, fake):
    clock.advance(4 * 86400)  # Friday 25 Dec
    c = chat("sunday morning")
    assert c.day == dt.date(2026, 12, 28) and "Sundays" in c.messages[-2][1]
    chat.agent.on_message(c, "yes")
    assert fake.shipments["AWB1"]["next_attempt"]["date"] == "2026-12-28"


def test_day_outside_the_window_is_asked_again(chat):
    c = chat("saturday morning")
    assert c.pending is None and "Thursday, 24 Dec" in c.messages[-1][1]


def test_address_collected_in_pieces(chat, fake):
    chat("wrong address", "22 Lake View Road", "near bus stop", "411021", "yes", reason="ADDRESS_ISSUE")
    got = fake.shipments["AWB1"]["address"]
    assert (got["line1"], got["landmark"], got["pincode"]) == ("22 Lake View Road", "bus stop", "411021")


def test_address_correction_while_confirming(chat, fake):
    c = chat(ADDRESS_TEXT, "no, pincode is 411004", reason="ADDRESS_ISSUE")
    assert "411004" in c.messages[-1][1] and "Flat 302" in c.messages[-1][1]
    chat.agent.on_message(c, "yes")
    assert fake.shipments["AWB1"]["address"]["pincode"] == "411004"


def test_two_bad_pincodes_go_to_the_desk(chat, fake):
    c = chat(ADDRESS_TEXT.replace("411021", "999999"), "41102", reason="ADDRESS_ISSUE")
    assert (c.state, c.desk_reason) == (HANDED_OFF, "pincode") and fake.events("AWB1") == []


def test_address_fix_tells_the_desk_a_delivery_is_still_needed(chat):
    assert chat(ADDRESS_TEXT, "yes", reason="ADDRESS_ISSUE").desk_reason == "book_delivery"


def test_abuse_gets_one_reply_and_the_customer_can_return(chat, fake):
    c = chat("you idiots")
    assert c.state == CLOSED and chat.agent.on_message(c, "useless") == []
    chat.agent.on_message(c, "fine, deliver tomorrow morning")
    chat.agent.on_message(c, "yes")
    assert fake.events("AWB1") == ["REATTEMPT_SCHEDULED"]


def test_three_misses_go_to_the_desk(chat):
    assert chat("blah", "lorem", "ipsum").desk_reason == "not_understood"


def test_silence_while_confirming_gets_one_reminder_then_the_desk(chat, clock, fake):
    c = chat("tomorrow morning")
    sent = 0
    for _ in range(20):
        clock.advance(600)
        sent += len(chat.agent.tick(c))
    assert (sent, c.state) == (1, HANDED_OFF) and fake.events("AWB1") == []


def test_heavy_tms_failures_never_double_book(chat, fake):
    for i in range(300):
        awb = f"T{i}"
        fake.add(awb)
        fake.error_rate = 0.6
        c = chat.agent.start(Ndr(awb, awb, "CUSTOMER_NOT_REACHABLE", "Wakefit", "Pune", "en"))
        chat.agent.on_message(c, "tomorrow morning")
        chat.agent.on_message(c, "yes")
        chat.agent.on_message(c, "yes")
        assert len(fake.events(awb)) <= 1
        assert c.state != DONE or fake.events(awb) == ["REATTEMPT_SCHEDULED"]


def test_nobody_came_is_noted_once_and_told_to_the_courier(chat, fake):
    c = chat("koi aaya hi nahi, main ghar pe tha", "kal shaam ko bhejo", "maine bola na koi nahi aaya, kal shaam", "haan")
    said = [text for who, text in c.messages if who == "agent"]
    assert c.nobody_came and sum("note kar liya" in text for text in said) == 1
    assert fake.events("AWB1") == ["REATTEMPT_SCHEDULED"]
    assert fake.last_note == "customer says nobody came last time"


def test_yesterday_is_not_tomorrow(chat, fake):
    c = chat("kal koi nahi aaya, aaj shaam ko bhej do")
    assert (c.day, c.slot) == (dt.date(2026, 12, 21), "evening")


def test_who_are_you_gets_a_straight_answer_and_the_question_again(chat, fake):
    c = chat("tomorrow morning", "is this a scam?")
    assert "never ask for an OTP" in c.messages[-2][1] and "Reply YES" in c.messages[-1][1]
    chat.agent.on_message(c, "yes")
    assert fake.events("AWB1") == ["REATTEMPT_SCHEDULED"]


@pytest.mark.parametrize("answers", [("number nahi hai",), ("Ram Nagar gaon, Sasaram",)])
def test_a_village_without_house_numbers_can_get_its_parcel(chat, fake, answers):
    c = chat("Ram Nagar gaon, Shiv Mandir ke paas, 821115", *answers, reason="ADDRESS_ISSUE")
    assert c.pending == "address_update" and "Ram Nagar gaon" in c.messages[-1][1] and fake.events("AWB1") == []


def test_small_talk_never_becomes_an_address(chat, fake):
    c = chat("what is the weather", "tell me a joke", reason="ADDRESS_ISSUE")
    assert c.address.line1 is None and c.address.landmark is None and c.expecting == "line1"


def test_a_formal_brand_greets_formally(tms, clock):
    ndr = Ndr("N1", "AWB1", "CUSTOMER_NOT_REACHABLE", "Bombay Shaving Co", "Pune", "en")
    assert Agent(tms, clock, tone="formal").start(ndr).messages[0][1].startswith("Dear customer, we tried")
    assert Agent(tms, clock).start(ndr).messages[0][1].startswith("Hi, we tried")


def test_a_day_given_with_a_new_address_is_not_forgotten(chat, fake):
    c = chat("tomorrow evening please, my address changed to 45 MG Road, near City Mall, 411001", "perfect")
    assert c.address.line1 == "45 MG Road" and "Tuesday, 22 Dec (tomorrow), in the evening" in c.messages[-1][1]
    chat.agent.on_message(c, "done 👍")
    assert fake.events("AWB1") == ["ADDRESS_UPDATED", "REATTEMPT_SCHEDULED"]


@pytest.mark.parametrize("ask, answer", [
    ("cancel my order", "Yes, please send it back."), ("tomorrow evening", "Yes, please go ahead and book it for tomorrow evening."),
    ("can i pay online", "Haan, link bhej dijiye."), ("I want to return it", "ok cancel it")])
def test_a_yes_that_repeats_the_question_counts(chat, fake, ask, answer):
    chat(ask, answer)
    assert len(fake.events("AWB1")) == 1


@pytest.mark.parametrize("ask, answer", [
    ("tomorrow evening", "Yes, please book it for tomorrow morning."), ("tomorrow evening", "Yes, deliver on Wednesday"),
    ("tomorrow evening", "Yes, but deliver it only if my wife is home"), ("cancel my order", "Yes, but wait, first tell me the price"),
    ("cancel my order", "Yes, I want my order"), ("tomorrow evening", "Yes, can you deliver it?"), ("can i pay online", "Yes, but send the link later"),
    ("tomorrow evening", "Haan bhej dijiye par subah"), ("tomorrow evening", "yes send it to 12 Rose Street, near City Mall, 411001"),
    ("cancel my order", "Please send it back."), ("tomorrow evening", "Yes, don't deliver it")])
def test_a_yes_that_says_anything_else_does_not_count(chat, fake, ask, answer):
    chat(ask, answer)
    assert fake.events("AWB1") == []


def test_one_phone_call_per_order_even_after_more_silence(chat, clock):
    c, trace = chat(), []
    chat.agent.trace = lambda kind, **data: trace.append(kind)

    def silence():
        for _ in range(4):
            clock.advance(3700)
            chat.agent.tick(c)
    silence()
    assert c.state == HANDED_OFF and trace.count("phoned") == 1
    chat.agent.on_message(c, "tomorrow")  # they answer, then go quiet again
    silence()
    assert c.state == HANDED_OFF and trace.count("phoned") == 1


def test_no_phone_call_at_night_or_when_the_brand_says_no(tms, clock):
    for start, calls in ((20, True), (10, False)):
        clock.advance((start - clock.now().hour) % 24 * 3600)
        trace = []
        agent = Agent(tms, clock, calls=calls, trace=lambda kind, trace=trace, **data: trace.append(kind))
        c = agent.start(Ndr("N1", "AWB1", "CUSTOMER_NOT_REACHABLE", "Wakefit", "Pune", "en"))
        c.reminded = True
        clock.advance(3700)
        agent.tick(c)
        assert c.state == HANDED_OFF and "phoned" not in trace


def test_a_corrected_flat_number_is_read_back_before_it_is_saved(chat, tms):
    c = chat(reason="ADDRESS_ISSUE")
    chat.agent.on_message(c, "Flat 8, Green Park, near SBI Bank, 411004")
    assert "Flat 18, Green Park" in chat.agent.on_message(c, "No, it's Flat 18, not 8.")[-1]
    assert not c.address_saved
    chat.agent.on_message(c, "Yes, now it's correct.")
    assert c.address_saved
