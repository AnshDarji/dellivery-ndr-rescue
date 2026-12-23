import json
import datetime as dt
from pathlib import Path

import pytest

from ndr_agent.address import fix_number
from ndr_agent.understand import (ABUSE, ADDRESS, HUMAN, OPT_OUT, PREPAID, PRICE, REATTEMPT, RTO,
                                  detect_language, understand)

MONDAY = dt.date(2026, 12, 21)


@pytest.mark.parametrize("text", [
    "STOP", "stop.", "Pls stop", "Stop messaging me", "don't message me", "मैसेज मत भेजो", "स्टॉप", "ஸ்டாப்",
    "STOP STOP STOP", "Stop sending these messages, deliver tomorrow or not I don't care", "message mat bhejo",
    "never message me again", "remove my number", "Leave me alone", "எனக்கு மெசேஜ் பண்ணாதீங்க", "message anuppadheenga"])
def test_opt_out(text):
    assert understand(text, MONDAY).intent == OPT_OUT


@pytest.mark.parametrize("text", ["near bus stop", "Sorry phone band tha", "don't stop delivery", "one stop shop ke paas"])
def test_not_opt_out(text):
    assert understand(text, MONDAY).intent != OPT_OUT


@pytest.mark.parametrize("text,yes", [
    ("Yes", True), ("yes, that's correct", True), ("haan ji", True), ("ok 👍", True), ("जी हाँ", True), ("ஆம், சரி", True),
    ("yes but evening", False), ("not correct", False), ("sahi nahi hai", False), ("ok wait", False), ("haan par kal", False),
    ("yes?? who is this", False), ("सही नहीं है", False), ("", False)])
def test_yes(text, yes):
    assert understand(text, MONDAY).yes is yes


@pytest.mark.parametrize("text,offset", [
    ("day after tomorrow morning", 2), ("not tomorrow, day after morning", 2), ("kal nahi parso subah", 2),
    ("tomorrow or wednesday morning", None), ("thursday evening", 3), ("sunday morning", 6), ("24 Dec evening", 3),
    ("24 tarikh shaam", 3), ("इन २४ तारीख शाम", 3), ("morning please", None)])
def test_day(text, offset):
    day = understand(text, MONDAY).day
    assert (day and (day - MONDAY).days) == offset


@pytest.mark.parametrize("text,intent", [
    ("Don't cancel, deliver tomorrow morning", REATTEMPT),
    ("cancel nahi karna, kal subah bhejo", REATTEMPT),
    ("I already paid online", HUMAN),
    ("Give refund and deliver tomorrow morning", PRICE),
    ("cancel it, or bring it tomorrow morning", None),
    ("Aaj match kaun jeeta?", None),
    ("You useless people", ABUSE),
    ("Flat 3, Shyam Nagar, near Shiv Mandir, 411001", ADDRESS),
    ("return my money", PRICE), ("cancel", RTO), ("upi", PREPAID)])
def test_intent(text, intent):
    assert understand(text, MONDAY).intent == intent


@pytest.mark.parametrize("text,line1,landmark,pincode,bad", [
    ("House no is missing. Full address: B-17, Green Park, landmark SBI ATM, 400021", "B-17, Green Park", "SBI ATM", "400021", None),
    ("Flat 2, Rose Villa, near City Mall, pin 40002", "Flat 2, Rose Villa", "City Mall", None, "40002"),
    ("Flat 2, Rose Villa, call 9876543210", "Flat 2, Rose Villa, call 9876543210", None, None, None),
    ("400 021", None, None, "400021", None), ("4000211", None, None, None, "4000211"), ("012345", None, None, None, "012345")])
def test_address(text, line1, landmark, pincode, bad):
    a = understand(text, MONDAY).address
    assert (a.line1, a.landmark, a.pincode, a.bad_pincode) == (line1, landmark, pincode, bad)


@pytest.mark.parametrize("text,lang", [
    ("STOP", "ta"), ("411021", "ta"), ("kal subah bhej do", "hinglish"), ("कल सुबह", "hi"), ("நாளை", "ta"), ("please deliver it", "en")])
def test_language(text, lang):
    assert detect_language(text, "ta") == lang


@pytest.mark.parametrize("text", ["I will not be home tomorrow", "kal ghar pe nahi rahunga", "कल घर पर नहीं रहूँगा"])
def test_a_day_that_does_not_suit_is_not_booked(text):
    u = understand(text, MONDAY)
    assert (u.intent, u.day) == (REATTEMPT, None)


@pytest.mark.parametrize("text,offset,slot", [
    ("pls deliver tmrw b4 noon", 1, "morning"), ("can u come on 24th evening", 3, "evening"),
    ("out of town till wednesday, thursday morning is ok", 3, "morning"),
    ("I'm at work in the morning, come in the evening tomorrow", 1, "evening"),
    ("kal 5 baje ke baad aana", 1, "evening"), ("tomorrow 11 am please", 1, "morning"), ("tomorrow noon", 1, "afternoon"),
    ("naalaiku saayangalam vaanga", 1, "evening")])
def test_day_and_time_in_real_messages(text, offset, slot):
    u = understand(text, MONDAY)
    assert (u.intent, (u.day - MONDAY).days, u.slot) == (REATTEMPT, offset, slot)


@pytest.mark.parametrize("text", ["Flat 2 Mayur Vihar", "House 5 Marg Road", "4th floor, Rose Villa"])
def test_addresses_are_not_dates(text):
    assert understand(text, MONDAY).day is None


ANSWERS = json.loads((Path(__file__).parents[2] / "eval/data/yes_and_not_yes.json").read_text(encoding="utf-8"))


@pytest.mark.parametrize("text", ANSWERS["yes"])
def test_every_clear_yes_counts(text):
    assert understand(text, MONDAY).yes


@pytest.mark.parametrize("text", ANSWERS["not_yes"])
def test_nothing_else_counts_as_a_yes(text):
    assert not understand(text, MONDAY).yes


@pytest.mark.parametrize("text", ["STOP. I do not want this.", "Please stop, I have had enough of these", "bhai STOP kar do ye sab",
                                  "I don't want any more messages from you", "मुझे मैसेज नहीं चाहिए।"])
def test_stop_is_heard_inside_a_longer_message(text):
    assert understand(text, MONDAY).intent == OPT_OUT


@pytest.mark.parametrize("text", ["12 Lake Road, near metro stop, 411021", "bus stop ke paas", "please don't stop the delivery", "non stop calls aa rahe hain"])
def test_a_bus_stop_is_not_a_stop(text):
    assert understand(text, MONDAY).intent != OPT_OUT


def test_the_hindi_full_stop_is_not_part_of_the_word():
    u = understand("कल नहीं, परसों सुबह।", MONDAY)
    assert (u.day, u.slot) == (dt.date(2026, 12, 23), "morning")


def test_a_four_digit_flat_is_not_a_pincode():
    a = understand("Apartment 1204, Tower 3, Prestige Heights", MONDAY).address
    assert a.line1 == "Apartment 1204, Tower 3, Prestige Heights" and not a.bad_pincode
    assert understand("pincode number 4110, near temple", MONDAY).address.bad_pincode == "4110"


def test_busy_until_an_hour_leaves_the_rest_of_that_day():
    u = understand("I'll be in a meeting till 3 tomorrow, so come after 4.", MONDAY)
    assert (u.day, u.slot) == (dt.date(2026, 12, 22), "evening")


@pytest.mark.parametrize(("line", "text", "new"), [
    ("Flat 8, Green Park", "No, it's Flat 18, not 8.", "Flat 18, Green Park"),
    ("Flat 8, Tower 3, Green Park", "nahi, flat 18 hai", "Flat 18, Tower 3, Green Park"),
    ("8, Green Park", "no the house number is 18", "18, Green Park"),
    ("8, Tower 3", "no, flat 18", None),  # which of the two? ask for the whole line
    ("Flat 8, Green Park", "no, evening", None),
    ("Flat 8, Green Park", "no, flat 18 at 5 pm", None)])
def test_only_the_house_number_is_corrected(line, text, new):
    assert fix_number(line, text) == new
