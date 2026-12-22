"""One test for each problem found in the 22 December review (docs/PLAN.md)."""

import datetime as dt
import logging

import pytest

from ndr_agent.clock import IST
from ndr_agent.engine import ACTIVE, DONE, HANDED_OFF, OPTED_OUT, Agent, Ndr
from ndr_agent.tms import RateLimiter, TmsClient, TmsConflict

ADDRESS = "Flat 302, Shanti Apartments, near SBI ATM, pincode 411021"


@pytest.fixture
def agent(tms, clock):
    return Agent(tms, clock)


def talk(agent, *turns, reason="CUSTOMER_NOT_REACHABLE", ndr_id="N1"):
    c = agent.start(Ndr(ndr_id, "AWB1", reason, "Wakefit", "Pune", "en"))
    for turn in turns:
        agent.on_message(c, turn)
    return c


def test_reminder_repeats_the_open_question_in_one_message(agent, clock):
    c = talk(agent, "cancel it")
    clock.advance(31 * 60)
    sent = agent.tick(c)
    assert len(sent) == 1 and "send this order back" in sent[0] and "deliver it" not in sent[0]


def test_late_reply_after_silence_is_answered(agent, clock, fake):
    c = talk(agent)
    for _ in range(3):
        clock.advance(61 * 60)
        agent.tick(c)
    assert c.state == HANDED_OFF
    agent.on_message(c, "deliver tomorrow evening")
    agent.on_message(c, "yes")
    assert fake.events("AWB1") == ["REATTEMPT_SCHEDULED"] and c.state == DONE and c.desk_reason is None


def test_stop_survives_a_tms_outage_and_a_new_ndr(agent, fake):
    c = talk(agent)
    fake.script = ["500"] * 10
    agent.on_message(c, "STOP")
    fake.script = []
    again = talk(agent, ndr_id="N2")
    assert again.state == OPTED_OUT and again.messages == []
    assert agent.tick(c) == [] and fake.shipments["AWB1"]["opted_out"] and c.desk_reason is None


def test_reminders_wait_for_daytime(agent, clock):
    clock.advance((dt.datetime(2026, 12, 21, 23, 0, tzinfo=IST) - clock.now()).total_seconds())
    c = talk(agent)
    clock.advance(3600)
    assert agent.tick(c) == []
    clock.advance(9.5 * 3600)
    assert len(agent.tick(c)) == 1


def test_polling_leaves_room_for_customers(clock):
    limiter = RateLimiter(clock)
    polled = 0
    while not limiter.try_acquire(reserve=10):
        polled += 1
    assert polled == limiter.limit - 10 and limiter.try_acquire() == 0


def test_urls_with_pincodes_are_not_logged(tms, caplog):
    caplog.set_level(logging.INFO)
    tms.pincode_ok("411021")
    assert "411021" not in caplog.text


def test_replayed_old_booking_is_not_confirmed_as_the_new_one(agent, tms, fake):
    talk(agent, "tomorrow morning", "yes")
    c = talk(agent, "wednesday evening", "yes")
    assert (c.state, c.desk_reason) == (HANDED_OFF, "already_done_differently")
    assert fake.events("AWB1") == ["REATTEMPT_SCHEDULED"]
    with pytest.raises(TmsConflict):
        tms.reattempt("N1", "AWB1", "2026-12-23", "evening")


@pytest.mark.parametrize("hour,text,ok", [
    (18, "today evening", True), (16, "today afternoon", True), (11, "today morning", True),
    (21, "today evening", False), (17, "today afternoon", False), (12, "today morning", False)])
def test_today_is_allowed_until_the_slot_is_over(agent, clock, hour, text, ok):
    clock.advance((hour - 10) * 3600)
    assert (talk(agent, text).pending is not None) == ok


def test_address_fix_then_booking(agent, fake):
    c = talk(agent, ADDRESS, "yes", reason="ADDRESS_ISSUE")
    assert (c.state, c.expecting, c.desk_reason) == (ACTIVE, "day", "book_delivery")
    assert "updated" in c.messages[-2][1] and "Which day" in c.messages[-1][1]
    for turn in ("thanks", "tomorrow", "morning", "yes"):
        agent.on_message(c, turn)
    assert fake.events("AWB1") == ["ADDRESS_UPDATED", "REATTEMPT_SCHEDULED"]
    assert (c.state, c.desk_reason) == (DONE, None)


def test_silence_after_an_address_fix_goes_to_the_desk(agent, clock):
    c = talk(agent, ADDRESS, "yes", reason="ADDRESS_ISSUE")
    for _ in range(3):
        clock.advance(61 * 60)
        agent.tick(c)
    assert (c.state, c.desk_reason, c.outcome) == (HANDED_OFF, "book_delivery", "address_update")


def test_second_address_change_goes_to_the_desk(agent, fake):
    c = talk(agent, ADDRESS, "yes", "sorry, address is Flat 9, Rose Villa, near City Mall, 411004", reason="ADDRESS_ISSUE")
    assert (c.state, c.desk_reason) == (HANDED_OFF, "change_after_done")
    assert fake.shipments["AWB1"]["address"]["pincode"] == "411021"


def test_failed_address_write_does_not_book(agent, fake):
    c = talk(agent, ADDRESS, reason="ADDRESS_ISSUE")
    fake.script = ["500"] * 5
    agent.on_message(c, "yes")
    agent.on_message(c, "tomorrow morning")
    assert c.state == HANDED_OFF and fake.events("AWB1") == []


def test_client_keeps_two_calls_of_headroom(clock, fake):
    assert TmsClient("https://t", "k", "t", clock=clock, transport=fake.transport).limiter.limit == 28
