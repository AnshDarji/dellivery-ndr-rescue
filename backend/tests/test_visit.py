"""After the promised time we ask once whether the parcel came."""

import datetime as dt

import pytest
from sqlalchemy import select
from test_service import begin, row, service, settings  # noqa: F401

from ndr_agent import db, metrics
from ndr_agent.engine import DONE, HANDED_OFF, OPTED_OUT
from ndr_agent.messages import CHOICES
from ndr_agent.service import NotAllowed


def booked(service, channel="web"):  # noqa: F811
    cid = service.start_by_awb(service.home_tenant, "AWB9", channel)[0]
    service.receive(cid, "tomorrow morning")
    service.receive(cid, "yes")
    return cid


def later(service, clock, hours=27):  # noqa: F811
    clock.advance(hours * 3600)  # from Monday 10:00 to Tuesday 13:00: the morning is over
    service.run_due()


def said(service, cid):  # noqa: F811
    with service.session() as s:
        return list(s.scalars(select(db.MessageRow.text).where(
            db.MessageRow.conversation_id == cid, db.MessageRow.sender == "agent").order_by(db.MessageRow.id)))


def test_it_asks_once_and_only_after_the_promised_time(service, clock):  # noqa: F811
    cid = booked(service)
    before = len(said(service, cid))
    later(service, clock, 25)  # 11 in the morning: still running
    assert len(said(service, cid)) == before
    later(service, clock, 2)
    assert "Did you get it?" in said(service, cid)[-1] and len(said(service, cid)) == before + 1
    for _ in range(3):
        later(service, clock)
    assert len(said(service, cid)) == before + 1 and row(service, cid).data["visit"] == "asked"


def test_an_evening_delivery_is_asked_about_the_next_morning(service, clock):  # noqa: F811
    cid = begin(service)
    service.receive(cid, "today evening")
    service.receive(cid, "yes")
    later(service, clock, 12)  # ten at night
    assert "Did you get it?" not in said(service, cid)[-1]
    later(service, clock, 11)  # nine in the morning
    assert "Did you get it?" in said(service, cid)[-1]


def test_the_judges_chats_are_never_asked(service, clock):  # noqa: F811
    cid = booked(service, "eval")
    before = said(service, cid)
    later(service, clock, 60)
    assert said(service, cid) == before and row(service, cid).next_check is None


def test_a_real_customer_is_asked_too(service, clock):  # noqa: F811
    cid = booked(service, "auto")
    later(service, clock)
    assert "Did you get it?" in said(service, cid)[-1]


def test_nobody_is_asked_after_stop(service, clock):  # noqa: F811
    cid = booked(service)
    service.receive(cid, "STOP")
    before = said(service, cid)
    later(service, clock, 60)
    assert said(service, cid) == before and row(service, cid).state == OPTED_OUT


def test_nobody_is_asked_about_a_return(service, clock):  # noqa: F811
    cid = begin(service)
    service.receive(cid, "cancel it")
    service.receive(cid, "yes")
    before = said(service, cid)
    later(service, clock, 60)
    assert said(service, cid) == before


@pytest.mark.parametrize("answer, visit", [
    ("I have it", "came"), ("yes", "came"), ("got it, thanks", "came"), ("haan mil gaya", "came"), ("கிடைத்துவிட்டது", "came"),
    ("Nobody came", "nobody"), ("koi nahi aaya", "nobody"), ("कोई नहीं आया", "nobody"), ("யாரும் வரவில்லை", "nobody"),
    ("They came, but I did not get it", "not_received"), ("no", "not_received"), ("nahi mila", "not_received"), ("not yet", "not_received"),
    ("please send it tomorrow evening", "not_received")])
def test_answers(service, clock, answer, visit):  # noqa: F811
    cid = booked(service)
    later(service, clock)
    service.receive(cid, answer)
    r = row(service, cid)
    assert r.data["visit"] == visit
    assert (r.state, r.desk_reason) == ((DONE, None) if visit == "came" else (HANDED_OFF, "promise_broken"))


@pytest.mark.parametrize("language", ["en", "hinglish", "hi", "ta"])
def test_every_button_is_understood(service, clock, language):  # noqa: F811
    for text, visit in zip(CHOICES[language]["visit"], ("came", "not_received", "nobody"), strict=True):
        cid = booked(service)
        with service.session() as s:
            r = s.get(db.ConversationRow, cid)
            r.data = {**r.data, "language": language}
            s.commit()
        service.skip_the_wait(cid)
        service.receive(cid, text)
        assert row(service, cid).data["visit"] == visit, text


@pytest.mark.parametrize("text", ["the box was wet and the seal looked strange", "I have it but the box is damaged", "got it?", "mil gaya par galat saman hai"])
def test_an_unclear_answer_goes_to_a_person_and_is_never_a_yes(service, clock, text):  # noqa: F811
    cid = booked(service)
    later(service, clock)
    service.receive(cid, text)
    r = row(service, cid)
    assert (r.data["visit"], r.state, r.desk_reason) == ("unclear", HANDED_OFF, "visit_unclear")


def test_an_answer_never_books_anything(service, clock, fake):  # noqa: F811
    cid = booked(service)
    later(service, clock)
    service.receive(cid, "nobody came")
    service.receive(cid, "yes")
    assert fake.events("AWB9") == ["REATTEMPT_SCHEDULED"]


def test_a_new_booking_by_the_team_is_asked_about_again(service, clock, fake):  # noqa: F811
    cid = booked(service)
    later(service, clock)
    service.receive(cid, "nobody came")
    service.correct_booking(cid, dt.date(2026, 12, 23), "morning", "nobody came")
    assert row(service, cid).data["visit"] is None
    later(service, clock, 24)
    assert "23 Dec" in said(service, cid)[-1] and "Did you get it?" in said(service, cid)[-1]
    service.receive(cid, "I have it")
    m = metrics.compute(service.session, service.now())["visits"]
    assert m == {"came": 1, "nobody": 1, "not_received": 0, "unclear": 0, "no_answer": 0}  # the first promise stays broken


def test_a_broken_promise_is_not_a_rescue(service, clock):  # noqa: F811
    cid = booked(service)
    assert metrics.compute(service.session, service.now())["rescued"] == 1
    later(service, clock)
    service.receive(cid, "nobody came")
    m = metrics.compute(service.session, service.now())
    assert m["rescued"] == 0 and m["where"]["desk"] == 1


def test_a_demo_can_jump_ahead_but_a_real_chat_cannot(service):  # noqa: F811
    cid = booked(service)
    service.skip_the_wait(cid)
    assert "Did you get it?" in said(service, cid)[-1]
    with pytest.raises(Exception, match="No such demo"):
        service.skip_the_wait(booked(service, "auto"))


def test_a_restart_does_not_ask_twice(service, settings, clock, fake):  # noqa: F811
    from ndr_agent.service import Service
    cid = booked(service)
    later(service, clock)
    again = Service(settings, clock=clock, transport=fake.transport)
    again.after_restart()
    again.run_due()
    assert sum("Did you get it?" in t for t in said(again, cid)) == 1


def test_an_unconfirmed_booking_is_not_asked_about(service, clock, fake):  # noqa: F811
    cid = begin(service)
    service.receive(cid, "tomorrow morning")
    fake.script = ["500"] * 10
    service.receive(cid, "yes")
    fake.script = ["500"] * 500
    later(service, clock)
    fake.script = []
    assert not any("Did you get it?" in t for t in said(service, cid))


def test_the_team_cannot_change_a_delivered_order(service, clock):  # noqa: F811
    cid = booked(service)
    later(service, clock)
    service.receive(cid, "I have it")
    with pytest.raises(NotAllowed):
        service.correct_booking(cid, dt.date(2026, 12, 23), "morning", "mistake")
