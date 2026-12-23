"""Found by two reviewers who tried to break the code of 23 December. Each test failed before its fix."""

import datetime as dt

import pytest
from test_api import app, desk, web  # noqa: F401
from test_december_fixes import chat  # noqa: F401
from test_overview import add, overview
from test_service import begin, row, service, settings  # noqa: F401
from test_visit import booked, later, said

from ndr_agent.engine import DONE, HANDED_OFF
from ndr_agent.service import NotAllowed
from ndr_agent.understand import CAME, NOBODY, NOT_RECEIVED, REATTEMPT, RTO, read_visit, understand

TODAY = dt.date(2026, 12, 21)


@pytest.mark.parametrize("first, second", [("cancel it", "yes, call me first"), ("cancel it", "ok leave it with the guard"), ("pay online", "ok give it to the guard")])
def test_a_yes_with_a_request_never_returns_a_parcel_or_changes_the_payment(chat, fake, first, second):  # noqa: F811
    c = chat(first, second)
    assert fake.events("AWB1") == [] and c.state == HANDED_OFF


def test_a_waiting_booking_is_dropped_when_another_chat_says_stop(service, clock, fake):  # noqa: F811
    a, b = begin(service), begin(service)
    service.receive(a, "tomorrow morning")
    fake.script = ["500"] * 30
    service.receive(a, "yes")
    service.receive(b, "STOP")
    fake.script = []
    before = said(service, a)
    clock.advance(121)
    service.work_on(a)
    assert said(service, a) == before and "REATTEMPT_SCHEDULED" not in fake.events("AWB9")


def test_the_team_cannot_write_or_rebook_after_stop_in_another_chat(service, fake):  # noqa: F811
    a, b = booked(service), begin(service)
    service.receive(b, "STOP")
    with pytest.raises(NotAllowed):
        service.correct_booking(a, dt.date(2026, 12, 23), "evening", "customer asked")
    service.set_mode(a, "human")
    with pytest.raises(NotAllowed):
        service.desk_reply(a, "hello")
    assert fake.events("AWB9").count("REATTEMPT_SCHEDULED") == 1


@pytest.mark.parametrize("text", [
    "I never refused it, cancel it now", "I haven't cancelled but I don't want it", "कैंसल नहीं हुआ, कैंसल करो", "இன்னும் ரத்து செய்யவில்லை, ரத்து செய்யுங்கள்",
    "cancel nahi hua abhi tak, cancel karo", "maine mana nahi kiya tha par ab cancel kar do", "I didn't refuse but please return it"])
def test_a_cancel_next_to_a_denial_is_still_a_cancel(text):
    assert understand(text, TODAY).intent == RTO


@pytest.mark.parametrize("text", ["you have not cancelled my order", "you didn't cancel it yet"])
def test_a_missing_cancel_is_not_a_wish_for_delivery(text):
    assert understand(text, TODAY).intent != REATTEMPT


@pytest.mark.parametrize("text", [
    "yes, but don't leave it with the guard", "do not give it to my neighbour", "pehle call nahi kiya, kal subah bhejo", "padosi ko de diya kisi ne?",
    "guard ko de diya tha usne", "guard ko mat dena", "गार्ड को मत देना", "he left it with the guard", "aane se pehle call mat karna"])
def test_the_opposite_of_a_request_is_not_a_request(text):
    assert understand(text, TODAY).requests == []


def test_a_request_can_be_taken_back(chat, fake):  # noqa: F811
    c = chat("tomorrow morning, give it to my neighbour", "no, not to the neighbour", "tomorrow morning")
    assert "neighbour" not in c.messages[-1][1]
    chat.agent.on_message(c, "yes")
    assert "neighbour" not in fake.last_note


@pytest.mark.parametrize("text, answer", [
    ("I don't have it", NOT_RECEIVED), ("I dont have it", NOT_RECEIVED), ("nobody got it", NOT_RECEIVED), ("it shows delivered, I have nothing", None), ("app says delivered", None),
    ("I will have it tomorrow", None), ("I have it, box was torn", None), ("kisi aur ko mil gaya", None), ("किसी और को मिल गया", None), ("பார்சல் வாங்கிக்கல", None),
    ("नहीं, मिल गया", None), ("I have it", CAME), ("yes I got it yesterday, thank you", CAME), ("haan bhai mil gaya", CAME), ("हाँ मिल गया", CAME), ("கிடைத்துவிட்டது நன்றி", CAME),
    ("got the parcel", CAME), ("received", CAME), ("parcel mil gaya hai", CAME), ("no one came", NOBODY), ("no", NOT_RECEIVED), ("abhi tak nahi aaya", NOT_RECEIVED)])
def test_only_a_plain_answer_counts_as_received(text, answer):
    assert read_visit(text, understand(text, TODAY)) == answer


@pytest.mark.parametrize("text", ["Flat 302, Rose Villa, near SBI ATM 411021 OTP nahi mila", "411021 otp nahi aaya", "no otp. 411021", "Flat 9, Lake View, 411021. what is otp?"])
def test_a_pincode_next_to_the_word_otp_is_kept(text):
    u = understand(text, TODAY)
    assert u.address.pincode == "411021" and not u.sent_otp and "otp" not in f"{u.address.landmark} {u.address.line1}".lower()


def test_the_question_never_goes_out_at_night(service, clock):  # noqa: F811
    cid = booked(service)
    service.set_mode(cid, "human")
    clock.advance(37 * 3600)  # Tuesday, eleven at night
    service.set_mode(cid, "agent")
    before = said(service, cid)
    service.run_due()
    assert said(service, cid) == before
    later(service, clock, 10)
    assert "Did you get it?" in said(service, cid)[-1]


def test_a_case_the_team_closed_is_not_asked_about(service, clock):  # noqa: F811
    cid = booked(service)
    service.receive(cid, "actually make it wednesday evening")
    service.finish(cid)
    before = said(service, cid)
    later(service, clock, 60)
    assert said(service, cid) == before


def test_who_says_it_came_before_we_ask_is_not_asked_again(service, clock):  # noqa: F811
    cid = booked(service)
    clock.advance(24 * 3600)
    service.receive(cid, "mil gaya, thanks")
    r = row(service, cid)
    assert (r.data["visit"], r.state, r.desk_reason) == ("came", DONE, None)


def test_a_city_counts_everybody_who_needs_the_team(service, clock):  # noqa: F811
    cid = booked(service)
    later(service, clock)
    service.receive(cid, "the box was wet and the seal looked strange")
    assert overview(service)["cities"][0]["need"] == 1


def test_the_river_counts_each_order_once(service, clock):  # noqa: F811
    cid = booked(service)
    later(service, clock)
    service.receive(cid, "nobody came")
    service.correct_booking(cid, dt.date(2026, 12, 23), "morning", "nobody came")
    later(service, clock, 24)
    service.receive(cid, "I have it")
    o = overview(service)
    assert o["booked"] == {"came": 1, "missed": 0, "open": 0} and o["visits"]["nobody"] == 1


def test_one_city_in_several_spellings_is_one_city(desk):  # noqa: F811
    s = desk.app.state.service
    for i, name in enumerate(["New  Delhi", "NEW DELHI", " new delhi ", ""]):
        add(s, s.fake or desk_fake(s), f"C{i}", name, "110001")
        s.start_by_awb(s.home_tenant, f"C{i}", "web")
    assert [(c["name"], c["orders"]) for c in desk.get("/api/find", params={"q": "new"}).json()["cities"]] == [("New Delhi", 3)]
    assert len(desk.get("/api/conversations", params={"city": "New Delhi"}).json()) == 3
    names = {c["name"]: c["orders"] for c in desk.get("/api/overview").json()["cities"]}
    assert names["New Delhi"] == 3 and names["City not given"] == 1
    assert len(desk.get("/api/conversations", params={"city": "City not given"}).json()) == 1


def desk_fake(s):
    return s._transport.handler.__self__


def test_find_opens_the_newest_chat(desk, clock):  # noqa: F811
    s = desk.app.state.service
    for _ in range(5):
        newest = s.start_by_awb(s.home_tenant, "AWB9", "web")[0]
        clock.advance(60)
    assert desk.get("/api/find", params={"q": "AWB9"}).json()["orders"][0]["id"] == newest


@pytest.mark.parametrize("text, requests, day", [
    ("kal aane se pehle ek call kar dena", ["call_first"], 22), ("pehle call karna kal subah", ["call_first"], 22), ("padosi ko dedo kal subah", ["neighbour"], 22),
    ("aane se pehle call kal subah", ["call_first"], 22), ("कल सुबह, पहले फोन कर लेना", ["call_first"], 22), ("no need to call me before coming, kal subah", [], 22),
    ("guard ko mat dena, kal shaam ko aana", [], 22), ("yes call before coming", ["call_first"], None)])
def test_a_request_never_swallows_the_day(text, requests, day):
    u = understand(text, TODAY)
    assert u.requests == requests and (u.day.day if u.day else None) == day


@pytest.mark.parametrize("text, answer", [("haan aa gaya", CAME), ("parcel aa gaya", CAME), ("पार्सल आ गया है", CAME), ("han mil gya tha kal", CAME), ("half the items are missing", None),
                                          ("yes but wrong item", None), ("it was delivered to my neighbour", None), ("they said they will come tomorrow", NOT_RECEIVED), ("வரவில்லை", NOT_RECEIVED)])
def test_everyday_answers(text, answer):
    assert read_visit(text, understand(text, TODAY)) == answer


def test_no_return_is_not_a_return():
    assert understand("replacement chahiye return nahi", TODAY).intent != RTO
