"""Promises to the customer that the sample chats alone would not notice being broken."""

import logging

import pytest

from ndr_agent.engine import DONE, HANDED_OFF, OPTED_OUT, Agent, Ndr

ADDRESS = "Flat 302, Shanti Apartments, near SBI ATM, pincode 411021"


@pytest.fixture
def agent(tms, clock):
    return Agent(tms, clock)


def talk(agent, *turns, language="en", reason="CUSTOMER_NOT_REACHABLE"):
    c = agent.start(Ndr("N1", "AWB1", reason, "Wakefit", "Pune", language))
    for turn in turns:
        agent.on_message(c, turn)
    return c


@pytest.mark.parametrize("ask,shown,event", [
    ("tomorrow evening", ["Tuesday, 22 Dec", "evening"], "REATTEMPT_SCHEDULED"),
    ("pay online", ["online payment"], "PAYMENT_LINK_SENT"),
    ("cancel it", ["send this order back"], "RTO_CONFIRMED"),
    (ADDRESS, ["Flat 302, Shanti Apartments", "SBI ATM", "411021"], "ADDRESS_UPDATED")])
def test_the_question_names_exactly_what_a_yes_will_do(agent, fake, ask, shown, event):
    c = talk(agent, ask)
    assert all(part in c.messages[-1][1] for part in shown)
    agent.on_message(c, "yes")
    assert fake.events("AWB1") == [event]


def test_the_booked_slot_is_the_one_shown(agent, fake):
    talk(agent, "tomorrow evening", "yes")
    assert fake.shipments["AWB1"]["next_attempt"] == {"date": "2026-12-22", "slot": "evening"}


@pytest.mark.parametrize("language,text,word", [
    ("hinglish", "kal subah bhej do", "Mangalwar"), ("hi", "कल सुबह भेज दो", "मंगलवार"), ("ta", "நாளை காலை வாருங்கள்", "செவ்வாய்")])
def test_replies_are_in_the_customers_language(agent, language, text, word):
    assert word in talk(agent, text, language=language).messages[-1][1]


def test_opener_names_the_right_brand(agent):
    assert "Wakefit" in talk(agent).messages[0][1]


def test_payment_link_reaches_the_customer(agent):
    assert "https://pay.example/AWB1" in talk(agent, "pay online", "yes").messages[-1][1]


@pytest.mark.parametrize("before", [("tomorrow morning", "yes"), ("HELP",)])
def test_stop_works_after_a_booking_and_after_handover(agent, before):
    c = talk(agent, *before)
    assert len(agent.on_message(c, "STOP")) == 1 and c.state == OPTED_OUT


def test_no_to_a_question_never_writes_later(agent, fake):
    talk(agent, "tomorrow morning", "no", "yes")
    assert fake.events("AWB1") == []


def test_help_reaches_a_person(agent):
    c = talk(agent, "HELP")
    assert (c.state, c.desk_reason) == (HANDED_OFF, "customer_asked")


def test_no_reminder_after_a_booking_or_before_30_minutes(agent, clock):
    waiting, booked = talk(agent), talk(agent, "tomorrow morning", "yes")
    clock.advance(29 * 60)
    assert agent.tick(waiting) == []
    clock.advance(86400)
    assert agent.tick(booked) == [] and booked.state == DONE


def test_city_and_return_reason_reach_the_tms(agent, fake, tms, monkeypatch):
    talk(agent, ADDRESS, "yes", reason="ADDRESS_ISSUE")
    assert fake.shipments["AWB1"]["address"]["city"] == "Pune"
    seen = []
    monkeypatch.setattr(tms, "return_to_origin", lambda ndr, awb, reason: seen.append(reason) or {})
    talk(agent, "I never ordered this", "yes")
    assert seen == ["customer says not ordered"]


def test_address_never_reaches_output_or_our_logs(agent, caplog, capsys):
    caplog.set_level(logging.DEBUG, logger="ndr_agent")
    talk(agent, ADDRESS, "yes", reason="ADDRESS_ISSUE")
    ours = "".join(r.getMessage() for r in caplog.records if r.name.startswith("ndr_agent"))
    assert "Shanti" not in ours + "".join(capsys.readouterr())
