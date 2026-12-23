"""How people really type. Found with 120 messages from an outside reviewer; the sentences here are others of the same kind."""

import datetime as dt

import pytest

from ndr_agent.understand import (
    ADDRESS, HUMAN, OPT_OUT, REATTEMPT, RTO, clean, is_opt_out, understand)

MONDAY = dt.date(2026, 12, 21)


@pytest.mark.parametrize("text, offset, slot", [
    ("kal main ghar par nahi hoon parso subah bhej dena", 2, "morning"), ("aaj ghr pe koi nhi h, kl shaam ko aana", 1, "evening"),
    ("i am out tomorrow, wednesday morning is good", 2, "morning"), ("tmrw busy, day aftr tmrw afternoon ok", 2, "afternoon"),
    ("कल घर पर कोई नहीं है परसों सुबह आना", 2, "morning"), ("आज बाहर हूं, कल दोपहर को लाना", 1, "afternoon"),
    ("நாளைக்கு வீட்டுல இல்ல, நாளன்னைக்கு காலை வாங்க", 2, "morning"), ("inaiku oorla illa, naalaiku maalai vaanga", 1, "evening"),
    ("tomorrow evening is good, wednesday i am not home", 1, "evening"), ("kal shaam ko aana, parso nahi hu", 1, "evening"),
    ("come tomorrow evening not wednesday", 1, "evening"), ("monday busy, tuesday office, wednesday morning free", 2, "morning"),
])
def test_the_day_that_suits_wins_over_the_day_that_does_not(text, offset, slot):
    u = understand(text, MONDAY)
    assert (u.day, u.slot, u.intent) == (MONDAY + dt.timedelta(days=offset), slot, REATTEMPT)


@pytest.mark.parametrize("text", ["tomorrow or wednesday evening", "kal ya parso shaam", "kal ghar pe nahi hu", "नाल", "not tomorrow and not wednesday"])
def test_it_still_asks_when_no_day_is_left(text):
    assert understand(text, MONDAY).day is None


@pytest.mark.parametrize("text", [
    "kal subah aana, phone karke aana", "tmrw evng ok, call bfr coming", "kal shaam ko phn krke aana", "कल शाम को फोन करके लाना", "कल सुबह, बिना फोन किए मत आना",
    "naalaikku kaalai, phone pannitu vaanga", "நாளை மாலை, கால் பண்ணிட்டு வாங்க", "naalaiku maalai varathuku munnadi phone pannunga",
])
def test_call_first_is_heard_in_every_form(text):
    u = understand(text, MONDAY)
    assert u.requests == ["call_first"] and u.day == MONDAY + dt.timedelta(days=1) and not u.nobody_came


@pytest.mark.parametrize("text", ["ab msg mt krna", "msg bnd kro yaar", "dobara message mat karna", "inimel message panadhinga", "disturb mat karo, msg mat bhejo", "no more msgs"])
def test_a_wish_for_silence_is_heard(text):
    assert is_opt_out(clean(text)) and understand(text, MONDAY).intent == OPT_OUT


@pytest.mark.parametrize("text", ["delivery band mat karna", "rider ko mat bhejna kal", "phone mt krna, seedha aa jana", "band ghar ke saamne", "call mat karna, parcel bhej do"])
def test_other_wishes_are_not_silence(text):
    assert not is_opt_out(clean(text))


@pytest.mark.parametrize("text, intent", [
    ("machine se nahi, insaan se baat karao", HUMAN), ("computer vendam, aal kitta pesanum", HUMAN), ("ரோபோ வேண்டாம், ஆளிடம் பேசணும்", HUMAN),
    ("vendam, thirupi edunga", RTO), ("कैंसेल कर दो अब नही चाहिए", RTO), ("mera ordr nhi h ye", RTO), ("idhu naan podala", RTO),
    ("yaarume varala, poi solreenga", REATTEMPT), ("कोई डिलीवरी बॉय नहीं आया", REATTEMPT), ("koi delivery wala nahi aaya", REATTEMPT),
    ("पता गलत है", ADDRESS), ("glt adress h", ADDRESS),
])
def test_what_they_want(text, intent):
    assert understand(text, MONDAY).intent == intent


def test_pata_nahi_means_i_do_not_know():
    assert understand("पता नहीं", MONDAY).intent != ADDRESS and understand("pta nhi yaar", MONDAY).intent != ADDRESS


def test_an_address_is_kept_as_typed():
    a = understand("glt pta h. Flat 4, Mt Kr Road, near Bnd Temple, 560038", MONDAY).address
    assert a.line1 == "Flat 4, Mt Kr Road" and a.landmark == "Bnd Temple" and a.pincode == "560038"
