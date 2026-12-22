import datetime as dt

import pytest

from ndr_agent.similar import Similar
from ndr_agent.understand import HUMAN, OPT_OUT, REATTEMPT, RTO, WHO

TODAY = dt.date(2026, 12, 21)


@pytest.fixture(scope="module")
def similar():
    return Similar()


@pytest.mark.parametrize("text, meaning", [
    ("i dnt know who orderd this", RTO), ("plz conect me to custmer care", HUMAN), ("is ths msg genuin", WHO),
    ("delivry wala aaya hi nhi", REATTEMPT), ("मुझे मैसेज मत किया करो", OPT_OUT)])
def test_reads_messages_with_typing_mistakes(similar, text, meaning):
    u, example = similar.read(text, TODAY)
    assert u.intent == meaning and u.by == "examples" and not u.yes and example


@pytest.mark.parametrize("text", ["what is the weather today", "asdf qwer", "", "🙂", "can my neighbour take it"])
def test_says_nothing_when_it_does_not_know(similar, text):
    assert similar.read(text, TODAY) == (None, None)


def test_days_come_from_the_rules_and_never_from_an_example(similar):
    u, _ = similar.read("i am back on saturday from delhi", TODAY)
    assert u.day == dt.date(2026, 12, 26)
