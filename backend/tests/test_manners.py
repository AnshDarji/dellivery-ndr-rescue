"""Correct is not enough: the moments where the agent sounded like a machine, found by reading its chats as a customer (23 December)."""

import datetime as dt

import pytest
from test_reviewers import chat

from ndr_agent.engine import ACTIVE, DONE, HANDED_OFF
from ndr_agent.messages import format_day, only_dates, render


def answers(c) -> list[str]:
    """What we said after the customer's last message."""
    last = max(i for i, (who, _) in enumerate(c.messages) if who == "customer")
    return [text for _, text in c.messages[last + 1:]]


@pytest.mark.parametrize("text, language", [("hello", "en"), ("Hi!", "en"), ("good morning sir", "en"), ("namaste ji", "hinglish"), ("नमस्ते", "hi"), ("வணக்கம்", "ta")])
def test_a_greeting_is_greeted_and_the_question_comes_again(text, language):
    c, _ = chat(text, language=language)
    assert answers(c) == [render("hello", language, brand="Wakefit"), render("ask_want", language)]


def test_a_greeting_in_the_middle_repeats_what_we_asked():
    assert answers(chat("tomorrow", "hello")[0])[-1].startswith("On Tuesday, 22 Dec (tomorrow), what time")


@pytest.mark.parametrize("text", ["how much do I have to pay?", "what is the amount", "kitna dena hai", "kitne paise dene honge", "bill kitna hai", "कितने पैसे देने हैं?", "எவ்வளவு பணம் கொடுக்கணும்?", "evlo kudukanum"])
def test_the_amount_is_answered_and_the_question_comes_again(text):
    c, _ = chat(text)
    assert "399" in answers(c)[0] and len(answers(c)) == 2 and c.state == ACTIVE and c.pending is None


def test_a_wish_next_to_the_amount_question_is_not_lost():
    c, _ = chat("how much is it? come tomorrow evening")
    assert "399" in answers(c)[0] and c.pending == "reattempt"


@pytest.mark.parametrize("text", ["how much time will it take", "how many days", "kitna kam karoge", "kitne baje aaoge", "why so expensive", "ஏன் இவ்வளவு விலை"])
def test_other_questions_with_how_much_are_not_about_the_amount(text):
    assert not any("₹399" in answer for answer in answers(chat(text)[0]))


@pytest.mark.parametrize("text", ["next week", "1 January", "agle hafte", "महीने की पहली को", "end of the month please", "adutha vaaram vaanga", "அடுத்த வாரம் வாங்க", "after one month", "salary ke baad"])
def test_too_far_ahead_is_said_plainly(text):
    c, _ = chat("yes", text)
    assert [a[:22] for a in answers(c)] in ([render("day_unavailable", language)[:22], render("ask_day", language, last=dt.date(2026, 12, 24))[:22]] for language in ("en", "hinglish", "hi", "ta"))
    assert c.misses == 0


def test_but_a_day_that_works_wins():
    assert chat("not next week, come tomorrow evening")[0].pending == "reattempt"


@pytest.mark.parametrize("text", ["where is my parcel now?", "when will it come", "kab aayega", "hello", "எப்போ வரும்"])
def test_after_a_booking_it_says_what_is_booked(text):
    c, events = chat("tomorrow evening", "yes", text)
    assert c.state == DONE and events == ["REATTEMPT_SCHEDULED"] and len(answers(c)) == 1 and "22" in answers(c)[0]


@pytest.mark.parametrize("text", ["where is my parcel, nobody came", "can you make it evening", "actually wednesday"])
def test_but_trouble_and_changes_still_go_to_a_person(text):
    assert chat("tomorrow morning", "yes", text)[0].state == HANDED_OFF


def test_address_parts_count_even_after_the_address_is_right():
    c, _ = chat("address sahi hai", "mandir ke samne wali gali", "411021", "flat 12 mg road", "haan", language="hinglish", reason="ADDRESS_ISSUE")
    assert c.address_saved and (c.address.line1, c.address.pincode) == ("flat 12 mg road", "411021")


@pytest.mark.parametrize("text", ["I want a different colour", "can you exchange it for a bigger size", "the box was torn so I refused", "wrong product aaya tha", "it is damaged", "टूटा हुआ था"])
def test_an_exchange_or_a_damaged_parcel_is_for_a_person(text):
    c, events = chat(text, reason="CUSTOMER_REFUSED")
    assert c.state == HANDED_OFF and events == []


@pytest.mark.parametrize("text", ["my mother will receive it", "someone will be at home", "papa le lenge", "wife ghar pe hai wo le legi"])
def test_somebody_else_at_home_is_good_news(text):
    c, _ = chat(text)
    assert answers(c)[0] == render("thats_fine", c.language) and answers(c)[1].startswith(("Which day", "Kis din")) and len(answers(c)) == 2


def test_the_same_sentence_never_comes_twice_in_a_row():
    c, _ = chat("yes", "blah blah", "blub blub")
    first, second = [[t for w, t in part if w == "agent"] for part in (c.messages[4:6], c.messages[7:])]
    assert "I can only help" in first[0] and not any("I can only help" in t for t in second) and second == [first[-1]] or len(first) == 1


@pytest.mark.parametrize("day, word", [("today", "(today)"), ("tomorrow", "(tomorrow)"), ("parso", "(parso)"), ("naalai", "(நாளை)")])
def test_the_question_says_today_or_tomorrow_next_to_the_date(day, word):
    c, _ = chat(f"{day} evening")
    assert c.pending == "reattempt" and word in answers(c)[-1]


@pytest.mark.parametrize("language, words", [("en", ["today", "tomorrow", None]), ("hinglish", ["aaj", "kal", "parso"]), ("hi", ["आज", "कल", "परसों"]), ("ta", ["இன்று", "நாளை", "நாளை மறுநாள்"])])
def test_the_word_next_to_the_date_is_the_right_one(language, words):
    today = dt.date(2026, 12, 31)  # over New Year, too
    for ahead in range(-1, 5):
        text, word = format_day(today + dt.timedelta(days=ahead), language, today), words[ahead] if 0 <= ahead < 3 else None
        assert text == format_day(today + dt.timedelta(days=ahead), language) + (f" ({word})" if word else "") and only_dates(text) == format_day(today + dt.timedelta(days=ahead), language)


def test_a_booking_that_can_be_read_later_says_only_the_date():
    assert "tomorrow" not in answers(chat("tomorrow evening", "yes")[0])[0]
