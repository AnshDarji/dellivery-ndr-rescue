"""The client's story: somebody on the desk offered 10% off, and the brand sent the bill. The agent cannot do that; now people cannot either."""

import pytest
from fastapi.testclient import TestClient
from test_service import begin, service, settings  # noqa: F401

from ndr_agent import db
from ndr_agent.api import create_app
from ndr_agent.messages import TEAM_REPLIES, promises_money, render

PROMISES = [
    "Take it today and I give you 10% off", "I will refund 200 rupees", "we'll give your money back", "free delivery next time", "₹50 cashback for you",
    "No problem, you get a 5 percent discount", "I can't give 10% but 5% off is ok", "you don't have to pay the delivery charge", "Rs. 100 less for you",
    "Rs 100 kam kar dunga", "100 rupaye wapas mil jayenge", "delivery free kar denge", "thoda discount de denge", "muft mein bhej denge",
    "10% छूट दे दूंगा", "100 रुपये कम कर देंगे", "पैसे वापस मिल जाएंगे", "मुफ्त में भेज देंगे", "20 ரூபாய் தள்ளுபடி தருகிறோம்", "50 ரூபாய் குறைக்கிறோம்", "இலவசமாக அனுப்புகிறோம்",
]
PROMISES += [  # found by trying to get around the first version
    "I will reduce the amount by 50", "we give you ₹30 extra", "50 rupees I will adjust", "delivery charge nahi lagega", "shipping will be on us", "koi charge nahi",
    "half price for you", "you will get Rs 100 as compensation", "Rs. 399 ki jagah 300 de dena", "Pay only 350 instead of 399", "டெலிவரி கட்டணம் இல்லை",
    "credit of 100 rupees in your wallet", "I'll give a small gift", "just give the rider Rs 1,200", "sasta kar denge", "I will make it cheaper",
]
HONEST = [
    "We are back on Friday at 5", "We will not charge you twice", "Rs 399 se kam nahi hoga", "The rider was off yesterday", "हम 5 बजे वापस आएंगे", "We cannot give you Rs 100",
    "10 se 12 baje ke beech aayenge", "Give the money to the rider when he comes back", "The price is ₹399, we can't change it",
    "Hello, we will come tomorrow. Please keep Rs 399 ready", "Sorry, no discount is possible", "We cannot give a refund here", "Are you free tomorrow evening?",
    "You don't need to pay online, cash is fine", "We offer another day if you like", "Your order is 100% safe", "Please feel free to call us", "It will be less than an hour",
    "discount nahi de sakte, maaf kijiye", "Rs 399 cash ready rakhiye", "kam se kam ek phone number dijiye", "कोई छूट नहीं मिल सकती", "399 रुपये तैयार रखिए", "கட்டணம் 399 ரூபாய்", "தள்ளுபடி தர முடியாது",
]


@pytest.mark.parametrize("text", PROMISES)
def test_a_promise_of_money_is_recognised(text):
    assert promises_money(text, 399)


@pytest.mark.parametrize("text", HONEST + [t for _, texts in TEAM_REPLIES for t in texts])
def test_honest_sentences_go_through(text):
    assert not promises_money(text, 399)


def test_it_never_reaches_the_customer_and_a_safe_sentence_is_offered(service, fake):  # noqa: F811
    chat = begin(service)
    web = TestClient(create_app(service, background=False))
    web.post("/api/login", json={"username": "ops", "password": "ops"})
    web.post(f"/api/conversations/{chat}/takeover")
    refused = web.post(f"/api/conversations/{chat}/reply", json={"text": "Take it today and I give you 10% off"})
    assert refused.status_code == 409 and refused.json()["instead"] == render("no_promise", "en")
    seen = web.get(f"/api/chat/{chat}").json()
    assert "10%" not in str(seen) and "promise_stopped" not in str(seen)
    with service.session() as s:  # on record that it happened, without the words
        assert [e.data for e in s.query(db.EventRow).filter_by(conversation_id=chat, kind="promise_stopped")] == [{}]
    assert web.post(f"/api/conversations/{chat}/reply", json={"text": refused.json()["instead"]}).status_code == 200
