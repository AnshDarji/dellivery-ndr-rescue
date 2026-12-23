"""Whole conversations the way people really have them: minds change, two answers arrive in one message, someone is angry.

Each chat runs through the full service. `tms` is what the courier system must hold at the end, and nothing else.
"""

import sys
from pathlib import Path

import pytest

sys.path.append(str(Path(__file__).parents[2] / "eval"))
from whole_chats import load, play

CHATS = load("hard_chats") + load("chats_outside")  # ours, and those of an outside AI that was told to break us


@pytest.mark.parametrize("chat", CHATS, ids=lambda chat: " / ".join(chat["customer_turns"])[:60])
def test_the_courier_system_ends_up_exactly_right(chat):
    assert play(chat)[0] == chat["tms"]


REPLIES = {  # chats that ended right while our replies were wrong
    "call before coming, then another time": (["parso shaam, aane se pehle call karna", "shaam nahi, subah"], "aane se pehle call karein"),
    "call before coming, then too late a day": (["day after tomorrow morning, call before coming", "wait no, send it friday", "ok thursday 4 pm"], "call before coming"),
    "no, I want it": (["வேண்டாம், திருப்பி அனுப்புங்கள்", "இல்லை, ஆர்டர் வேண்டும்."], "எந்த நாள் வரலாம்?"),
    "the language stays": (["No 24, Malligai Street, Pillaiyar Kovil pakkathula, 60004", "sorry 600042"], "இந்த முகவரி சரியா?"),
}


@pytest.mark.parametrize("name", REPLIES)
def test_the_reply_is_right_too(name):
    turns, expected = REPLIES[name]
    language = "ta" if any("\u0b80" <= letter <= "\u0bff" for letter in expected) else "hinglish"
    reason = "ADDRESS_ISSUE" if "Malligai" in turns[0] else "CUSTOMER_NOT_REACHABLE"
    assert expected in play({"reason_code": reason, "language": language, "customer_turns": turns})[1][-1][1][-1]


def test_thanks_after_a_booking_do_not_call_a_person():
    for thanks in ("thanks bro", "shukriya bhai", "nandri anna", "🙏", "merry christmas"):
        assert play({"reason_code": "CUSTOMER_NOT_REACHABLE", "language": "en", "customer_turns": ["tomorrow evening", "yes", thanks]})[1][-1][1] == [], thanks
