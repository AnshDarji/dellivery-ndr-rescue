"""Short messages are read by our rules alone, so nobody corrects a mistake there. Found by reading our own rules again on 23 December."""

import datetime as dt

import pytest

from ndr_agent.understand import HUMAN, OPT_OUT, REATTEMPT, is_opt_out, is_twisted, understand

MONDAY = dt.date(2026, 12, 21)


def day_of(text, today=MONDAY):
    found = understand(text, today).day
    return found and (found - today).days


@pytest.mark.parametrize("text, offset", [
    ("come tomorrow, I can't today", 1), ("tomorrow please, not possible today", 1), ("send it tomorrow because today I am busy", 1), ("can't today, come tomorrow", 1),
    ("come tomorrow can't today", 1), ("today not possible, wednesday ok", 2), ("tomorrow busy wednesday free", 2), ("no one home today, tomorrow is fine", 1),
    ("kal bhejna, aaj koi nahi hai", 1), ("aaj nahi hoon kal aana", 1), ("mat aana kal, parso aana", 2), ("கல் வேண்டாம், நாளை வாங்க", 1), ("இன்னைக்கு முடியாது, நாளைக்கு வாங்க", 1),
    ("wednesday not thursday", 2), ("not wednesday, thursday", 3), ("tomorrow, today I'm out", 1),
])
def test_the_no_belongs_to_the_right_day(text, offset):
    assert day_of(text) == offset


@pytest.mark.parametrize("text", ["today or tomorrow", "not today not tomorrow", "aaj ya kal", "neither tomorrow nor wednesday"])
def test_no_day_is_guessed(text):
    assert day_of(text) is None


@pytest.mark.parametrize("text", ["come tomorrow, I can't today", "kal nahi parso", "today not possible, wednesday ok"])
def test_two_days_in_one_message_get_a_second_reader(text):
    assert is_twisted(text, understand(text, MONDAY))


@pytest.mark.parametrize("text, offset, slot", [
    ("25 ko bhej do subah", 4, "morning"), ("24 ko shaam ko aana", 3, "evening"), ("23 morning", 2, "morning"), ("24th evening", 3, "evening"), ("date 24, morning", 3, "morning"),
    ("२४ को सुबह", 3, "morning"), ("24 தேதி காலை வாங்க", 3, "morning"), ("24ம் தேதி மாலை", 3, "evening"), ("24ஆம் தேதி மாலை", 3, "evening"), ("24 thethi kaalai", 3, "morning"),
    ("24aam thethi maalai vaanga", 3, "evening"), ("24 tareekh ko subah", 3, "morning"), ("dec 24 evening", 3, "evening"), ("24/12 morning", 3, "morning"),
    ("sat morning ok", 5, "morning"), ("tue evening", 1, "evening"), ("tues morning pls", 1, "morning"), ("mon evening", 0, "evening"), ("wed mrng", 2, "morning"),
])
def test_dates_as_people_write_them(text, offset, slot):
    u = understand(text, MONDAY)
    assert (day_of(text), u.slot, u.address.line1) == (offset, slot, None)


@pytest.mark.parametrize("text", ["flat 25, lake road", "house no 24 ko bhejo", "24 lake view", "5 baje ke baad", "sat baje aana", "25 evening street"])
def test_a_house_number_is_not_a_date(text):
    assert day_of(text) is None


@pytest.mark.parametrize("text", [
    "stop these automated messages", "stop your auto messages", "message band karein", "kripya message mat bhejein", "please message mat kijiye", "mujhe message na karein",
    "msg bhejna band kijiye", "कृपया मैसेज न भेजें", "मैसेज करना बंद करें", "मुझे मैसेज मत कीजिए", "stop calling me", "do not contact me again", "don't call or message me",
])
def test_a_polite_stop_is_a_stop(text):
    assert is_opt_out(text) and understand(text, MONDAY).intent == OPT_OUT


@pytest.mark.parametrize("text, intent", [
    ("don't call me, just come tomorrow morning", REATTEMPT), ("do not call me, leave it with the guard tomorrow evening", REATTEMPT),
    ("stop calling and just deliver it tomorrow morning", REATTEMPT), ("no need to call me, come tomorrow evening", REATTEMPT),
    ("stop sending automatic replies, I want to talk to a person", HUMAN),
])
def test_no_calls_is_not_no_messages(text, intent):
    assert not is_opt_out(text) and understand(text, MONDAY).intent == intent


def test_a_new_address_in_hinglish_is_not_a_no():
    u = understand("nai address hai mera", MONDAY)
    assert u.intent == "address_update" and not u.no
