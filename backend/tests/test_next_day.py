""""Not tomorrow, the next day": found on 23 December, when it was read as tomorrow."""

import datetime as dt

import pytest

from ndr_agent.understand import REATTEMPT, understand

MONDAY = dt.date(2026, 12, 21)
TUE, WED, THU, FRI = (MONDAY + dt.timedelta(days=n) for n in (1, 2, 3, 4))


@pytest.mark.parametrize("text, day, slot", [
    ("Not available tomorrow. Next day evening please", WED, "evening"),
    ("tomorrow I can't, try the day after", WED, None),
    ("not tomorrow, come the next day in the morning", WED, "morning"),
    ("Wednesday is not possible, deliver the next day", THU, None),
    ("kal nahi aa paunga, agle din shaam ko bhejo", WED, "evening"),
    ("kal main nahi hu, uske baad wale din bhejna", WED, None),
    ("कल नहीं, अगले दिन शाम को भेजना", WED, "evening"),
    ("Naan naalaikku vara mudiyadhu. Adutha naal evening try pannunga.", WED, "evening"),
    ("naalaikku illa, marunaal kaalai", WED, "morning"),
    ("நாளை முடியாது. அடுத்த நாள் மாலை வாங்க", WED, "evening"),
    ("நாளைக்கு வேண்டாம், மறுநாள் காலை", WED, "morning"),
])
def test_the_next_day_counts_from_the_day_that_does_not_suit(text, day, slot):
    u = understand(text, MONDAY)
    assert (u.day, u.slot, u.intent) == (day, slot, REATTEMPT)


@pytest.mark.parametrize("text, day", [
    ("naalaikku mudiyadhu, naalai marunaal evening", WED),
    ("naalaikku vendam. budhan evening vaanga", WED),
    ("நாளை வேண்டாம், நாளை மறுநாள் மாலை", WED),
    ("day after tomorrow morning", WED),
    ("come tomorrow, the next day I am out of town", TUE),
    ("kal bhejo, agle din nahi rahunga", TUE),
])
def test_other_days_stay_what_they_were(text, day):
    assert understand(text, MONDAY).day == day


@pytest.mark.parametrize("text", [
    "tomorrow or the next day", "kal ya agle din", "next day morning", "agle din subah", "adutha naal kaalai vaanga",
    "naalai illa marunaal", "kaalai illana maalai",
])
def test_it_asks_when_the_day_is_not_clear(text):
    assert understand(text, MONDAY).day is None
