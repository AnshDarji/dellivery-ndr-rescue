"""Nobody is left without an answer: not by a strange message, and not by a mistake in our own code."""

import datetime as dt
import json
import os
import random
import re
from pathlib import Path

import pytest
from test_service import begin, row, service, settings  # noqa: F401

from ndr_agent import engine
from ndr_agent.clock import IST, FakeClock
from ndr_agent.engine import HANDED_OFF, OPTED_OUT, Agent, Ndr
from ndr_agent.fake_tms import FakeTms
from ndr_agent.messages import render
from ndr_agent.spelling import usual
from ndr_agent.tms import TmsClient
from ndr_agent.understand import understand
from ndr_agent.yes import YES_PHRASES, YES_WORDS

DATA = Path(__file__).resolve().parents[2] / "eval/data"
WORDS = [word for file in sorted(DATA.glob("messages*.jsonl")) for line in file.open(encoding="utf-8") for word in json.loads(line)["text"].split()]
WORDS += ["23/12", "31/2", "0/0", "99th", "32nd", "24", "5pm", "12:75", "१२", "௫", "😡", "👍", "?", "...", "—", "stop", "STOP", "yes", "no", "haan", "kal", "now"]


@pytest.mark.parametrize("text", ["dont kalaila", "not சாயங்காலம்", "except saayangalam", "no thingakizhamai", "mat aana kaalaila", "31/2", "0/0 morning", "after 99", "?", "", "    ", "😡"])
def test_word_endings_and_odd_dates_do_not_crash(text):
    understand(text, dt.date(2026, 12, 21))


# "Do it" to our question also counts. Written down here a second time, on purpose apart from the rules in yes.py.
DO_IT = {"rto": re.compile("cancel|return|take .*back|le ja|रद्द|कैंसल|रिटर्न|ले जा|கேன்சல்|ரிட்டர்ன்|ரத்து|எடுத்துட்டு போ"), "prepaid": re.compile("link|लिंक|லிங்க்"),
         "reattempt": re.compile("send|deliver|bring|book|come|bhej|aa ja|aao|aaiye|le aa|भेज|आ जा|आओ|आइए|ले आ|vaanga|va+ng[ao]|anup|வாங்க|வாருங்கள்|அனுப்புங்க")}
NO = re.compile(r"\b(?:not|no|never|nahi|mat|vendam|illa)\b|नहीं|मत|வேண்டாம்|இல்லை|[?]")


@pytest.mark.parametrize("seed", range(8))
def test_random_words_never_crash_and_never_save_without_a_yes(seed):
    pick = random.Random(seed)
    for _ in range(int(os.environ.get("RANDOM_CHATS", 250))):  # 8 times this many chats
        clock = FakeClock(dt.datetime(2026, 12, pick.randint(20, 31), pick.randint(0, 23), tzinfo=IST))
        fake = FakeTms(clock, error_rate=0)
        fake.add("A", "Wakefit", "Mumbai")
        agent = Agent(TmsClient("https://tms.test", "k", "t", clock=clock, transport=fake.transport), clock)
        c = agent.start(Ndr("N", "A", pick.choice(["CUSTOMER_NOT_REACHABLE", "ADDRESS_ISSUE", "CUSTOMER_REFUSED", "COD_NOT_READY"]), "Wakefit", "Mumbai", pick.choice(["en", "hinglish", "hi", "ta"]), cod_amount=399))
        for _ in range(pick.randint(1, 5)):
            text, before, asked = " ".join(pick.choice(WORDS) for _ in range(pick.randint(1, 6))), fake.events("A"), c.pending
            clock.advance(30)
            agent.on_message(c, text)
            written = [event for event in fake.events("A")[len(before):] if event != "CUSTOMER_OPTED_OUT"]
            says_yes = YES_PHRASES.search(usual(text).lower()) or set(usual(text).lower().translate(str.maketrans(".,!", "   ")).split()) & YES_WORDS
            does_it = DO_IT.get(asked) and DO_IT[asked].search(usual(text).lower()) and not NO.search(usual(text).lower())
            assert not written or asked and (says_yes or does_it), text


def test_a_mistake_in_our_code_brings_a_person(service, monkeypatch):  # noqa: F811
    chat = begin(service)
    monkeypatch.setattr(engine, "understand", lambda *_: 1 / 0)
    assert service.receive(chat, "kal shaam ko bhej do") == [render("handoff", "en")]
    assert (row(service, chat).state, row(service, chat).desk_reason) == (HANDED_OFF, "our_mistake")
    assert service.receive(chat, "hello?") == []  # silent from here on, and not stuck


def test_stop_counts_even_then(service, fake, monkeypatch):  # noqa: F811
    chat = begin(service)
    monkeypatch.setattr(engine, "understand", lambda *_: 1 / 0)
    assert service.receive(chat, "STOP") == [render("opt_out", "en")]
    assert row(service, chat).state == OPTED_OUT and service.receive(chat, "hello?") == []
