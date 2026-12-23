"""Twisted messages get two readers: the AI for the meaning, our rules for dates and requests. Some things the AI never decides."""

import datetime as dt

import pytest

from ndr_agent.engine import Agent, Ndr
from ndr_agent.understand import OPT_OUT, PRICE, REATTEMPT, RTO, Understanding, is_opt_out, is_twisted, understand

MONDAY = dt.date(2026, 12, 21)


@pytest.fixture
def talk(tms, clock):
    def start(answer, *turns):
        asked = []

        def ai(text, today, guess):
            asked.append(text)
            return answer
        agent = Agent(tms, clock, reader=ai)
        c = agent.start(Ndr("N1", "AWB1", "CUSTOMER_NOT_REACHABLE", "Wakefit", "Pune", "en", cod_amount=399))
        replies = [agent.on_message(c, t) for t in turns]
        return c, asked, replies[-1]
    return start


def by_ai(intent, **more):
    return Understanding(intent=intent, by="llm", **more)


TWISTED = "return it... wait no, my brother ordered it, come on 23 dec evening and call before coming"


def test_the_ai_says_what_and_the_rules_say_when(talk):
    c, asked, reply = talk(by_ai(REATTEMPT, slot="evening"), TWISTED)
    assert asked and (c.pending, c.day, c.slot, c.requests) == (REATTEMPT, dt.date(2026, 12, 23), "evening", ["call_first"])


@pytest.mark.parametrize("text", ["tomorrow morning", "kal subah bhej do", "cancel it", "yes", "STOP"])
def test_simple_messages_cost_nothing(talk, text):
    assert not talk(by_ai(RTO), text)[1]


def test_without_an_answer_the_rules_decide_as_before(talk):
    c, asked, _ = talk(None, "please send it tomorrow in the evening because I am free then")
    assert asked and (c.pending, c.slot) == (REATTEMPT, "evening")


def test_a_guess_from_our_examples_never_beats_the_rules(talk):
    guess = Understanding(intent=RTO, by="example")
    assert talk(guess, "please send it tomorrow in the evening because I am free then")[0].pending == REATTEMPT


@pytest.mark.parametrize("text, intent", [
    ("please stop messaging me now, I will not answer any more of this", OPT_OUT),
    ("I will take it tomorrow evening but only if you give me 10% discount", PRICE),
])
def test_stop_and_money_are_never_decided_by_the_ai(talk, text, intent):
    c, _, reply = talk(by_ai(REATTEMPT, day=MONDAY, slot="evening"), text)
    assert c.pending is None and (c.state == "opted_out") == (intent == OPT_OUT)


def test_an_ai_cannot_turn_a_refused_day_into_the_old_one(talk):
    c, _, _ = talk(by_ai(REATTEMPT), "tomorrow morning", "sorry I will not be at home then, I am at the office all morning")
    assert c.slot is None and c.pending is None and c.expecting == "slot"  # another time on that day


def test_what_counts_as_twisted():
    assert all(is_twisted(text, understand(text, MONDAY)) for text in (TWISTED, "friday... no wait", "come tomorrow, I can't today", "kal nahi parso"))
    for text in ("kal shaam ko bhej do please", "Sorry I missed the call. Please come tomorrow evening."):  # the free plans allow few questions a day
        assert not is_twisted(text, understand(text, MONDAY))


@pytest.mark.parametrize("text", ["Roko", "Niruthu", "inimel oru message kooda anuppadhinga", "band karo"])
def test_short_words_for_stop(text):
    assert is_opt_out(text)


def test_no_more_robot_answers_is_a_wish_for_a_person():
    u = understand("connect me to a real agent, stop sending automatic replies", MONDAY)
    assert u.intent == "human"


@pytest.mark.parametrize("text, wanted", [
    ("kal subah, bina call kiye mat aana, guard ko pakda dena", ["call_first", "guard"]), ("tomorrow morning, neighbour kitta kudunga", ["neighbour"]),
    ("naalaiku kaalai, call panitu, security kitta kudunga", ["call_first", "guard"]), ("kal shaam, phone zaroor karna", ["call_first"]),
    ("tomorrow evening with a phone call", ["call_first"]),
])
def test_requests_in_more_forms(text, wanted):
    assert sorted(understand(text, MONDAY).requests) == wanted


@pytest.mark.parametrize("text, pincode", [
    ("Flat 14C, Lake Road, near City Mall, pin 400001 sorry pehle 411001 likh diya tha", "400001"),
    ("Flat 14C, Lake Road, near City Mall, 411001 is wrong, it is 400001", "400001"),
    ("old pincode 411001, new pincode 400001", "400001"), ("Flat 14C, Lake Road, near City Mall, 400001", "400001"),
])
def test_a_corrected_pincode_is_not_the_old_one(text, pincode):
    assert understand(text, MONDAY).address.pincode == pincode
