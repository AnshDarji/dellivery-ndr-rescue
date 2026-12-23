"""Found on 23 December with the test messages of an outside review."""

import datetime as dt

import pytest
from test_december_fixes import chat  # noqa: F401

from ndr_agent.privacy import mask
from ndr_agent.understand import understand

MONDAY = dt.date(2026, 12, 21)


@pytest.mark.parametrize("number", [
    "nine eight seven six five four three two one zero", "nine eight, double seven, six five four", "nau aath saat chhe paanch char teen",
    "नौ आठ सात छह पांच चार तीन दो एक शून्य", "ஒன்பது எட்டு ஏழு ஆறு ஐந்து", "ombodhu ettu ezhu aaru anju naalu", "98 seven six 5 four 32",
])
def test_a_number_in_words_never_reaches_an_ai(number):
    assert mask(f"call me on {number} please") == "call me on [NUM] please"


@pytest.mark.parametrize("text", ["one or two days later", "ek do din baad", "do teen baar call kiya", "one more try please"])
def test_ordinary_small_numbers_stay_readable(text):
    assert mask(text) == text


def test_a_new_address_is_not_forgotten_when_a_day_comes_first(chat, fake):  # noqa: F811
    c = chat("The address is wrong. 12 Gandhi Street, 411004", reason="ADDRESS_ISSUE")
    assert c.expecting == "landmark"
    say = chat.agent.on_message
    assert "shop, school or temple" in say(c, "tomorrow evening")[-1]  # the day waits until the address is right
    assert "12 Gandhi Street" in say(c, "near City Mall")[-1]
    assert "Tuesday, 22 Dec (tomorrow), in the evening" in say(c, "yes")[-1]
    say(c, "yes")
    assert fake.events("AWB1") == ["ADDRESS_UPDATED", "REATTEMPT_SCHEDULED"]


def test_somebody_who_says_the_address_is_fine_is_not_asked_again(chat):  # noqa: F811
    c = chat("12 Gandhi Street, 411004", reason="ADDRESS_ISSUE")
    assert "Tuesday, 22 Dec" in chat.agent.on_message(c, "the address is correct, come tomorrow evening")[-1]


@pytest.mark.parametrize("text", [
    "yaar kal toh shaadi hai ghar pe, uske agle din shaam theek", "tomorrow is my wedding, the day after that in the evening",
    "कल घर पर शादी है, उसके अगले दिन शाम को",
])
def test_the_day_after_that_needs_no_refusal(text):
    u = understand(text, MONDAY)
    assert (u.day, u.slot) == (dt.date(2026, 12, 23), "evening")
