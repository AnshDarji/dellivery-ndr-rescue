"""Two AI companies: when one refuses, the other is asked. Groq's free plan refused 34 of 46 quick calls on 23 December."""

import datetime as dt
import json

import httpx
import pytest

from ndr_agent.config import Settings
from ndr_agent.reader import Reader
from ndr_agent.understand import RTO

TODAY = dt.date(2026, 12, 21)
ANSWER = {"meaning": "does_not_want_it", "day": "not_said", "time": "not_said", "says_nobody_came": False, "sure": True}


def reader(refuses: str, asked: list, **keys):
    def company(request: httpx.Request) -> httpx.Response:
        asked.append("groq" if "groq" in request.url.host else "gemini")
        if asked[-1] in refuses:
            return httpx.Response(429)
        return httpx.Response(200, json={"choices": [{"message": {"content": json.dumps(ANSWER)}}], "usage": {}})
    return Reader(Settings(**(keys or {"groq_api_key": "a", "gemini_api_key": "b"})), httpx.MockTransport(company))


@pytest.mark.parametrize("text, refuses, order", [
    ("ab iska koi kaam nahi", "", ["groq"]),
    ("ab iska koi kaam nahi", "groq", ["groq", "gemini"]),
    ("இனி இதனால் பயன் இல்ல", "", ["gemini"]),
    ("இனி இதனால் பயன் இல்ல", "gemini", ["gemini", "groq"]),
])
def test_the_other_company_is_asked_when_one_refuses(text, refuses, order):
    asked = []
    meaning, call = reader(refuses, asked).read(text, TODAY)
    assert asked == order and meaning.intent == RTO and call.answer == ANSWER


def test_when_both_refuse_nothing_is_guessed():
    asked = []
    meaning, call = reader("groq gemini", asked).read("ab iska koi kaam nahi", TODAY)
    assert asked == ["groq", "gemini"] and meaning is None and call.answer is None


def test_one_key_is_enough():
    asked = []
    assert reader("", asked, gemini_api_key="b").read("ab iska koi kaam nahi", TODAY)[0].intent == RTO and asked == ["gemini"]


def test_a_doubt_is_an_answer_and_nobody_else_is_asked():
    asked = []
    company = httpx.MockTransport(lambda r: asked.append(1) or httpx.Response(
        200, json={"choices": [{"message": {"content": json.dumps({**ANSWER, "sure": False})}}]}))
    meaning, call = Reader(Settings(groq_api_key="a", gemini_api_key="b"), company).read("hmm", TODAY)
    assert meaning is None and call.answer and len(asked) == 1
