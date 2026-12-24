"""The house and street are right and only the pincode is wrong: the courier's most usual address problem."""

import pytest

from ndr_agent.address import parse_address
from ndr_agent.engine import ACTIVE, Agent, Ndr
from ndr_agent.tms import TmsUnavailable

LINE = "House 12, MG Road"


@pytest.fixture
def chat(fake, tms, clock):
    fake.shipments["AWB1"]["address"] |= {"line1": LINE, "pincode": "211004"}
    agent = Agent(tms, clock)

    def say(*turns, reason="ADDRESS_ISSUE"):
        c = agent.start(Ndr("N1", "AWB1", reason, "Wakefit", "Prayagraj", "en"))
        for turn in turns:
            agent.on_message(c, turn)
        return c
    return say


def last(c):
    return c.messages[-1][1]


@pytest.mark.parametrize("text", [
    "address is the same, only pincode is wrong, it is 211003", "Only the pincode is wrong. It should be 211003", "pincode is 211003, rest is same",
    "sirf pincode galat hai, 211003 hai", "address wahi hai, pincode 211003", "pincode 211003 hai baaki sab sahi hai",
    "सिर्फ पिनकोड गलत है, 211003 है", "पिनकोड 211003 है, बाकी सब सही है", "பின்கோடு மட்டும் தவறு, 211003", "pincode mattum thappu, 211003",
])
def test_the_house_stays_and_only_a_landmark_is_asked(chat, fake, text):
    c = chat(text)
    assert c.expecting == "landmark" and c.address.pincode == "211003"
    c = chat(text, "near SBI ATM")
    assert c.pending == "address_update" and "211003" in last(c) and "SBI ATM" in last(c)
    assert LINE not in last(c)  # we never read a stored address out
    assert fake.events("AWB1") == []


def test_a_yes_saves_the_old_house_with_the_new_pincode_on_the_same_order(chat, fake):
    chat("only the pincode is wrong, it is 211003", "near SBI ATM", "yes")
    saved = fake.shipments["AWB1"]["address"]
    assert (saved["line1"], saved["landmark"], saved["pincode"]) == (LINE, "SBI ATM", "211003")


def test_what_changes_is_always_read_out(chat, fake):
    c = chat("only the pincode is wrong, it is 211003", "near SBI ATM", "no, pincode is 211002")
    assert c.pending and "211002" in last(c)
    c = chat("only the pincode is wrong, it is 211003", "near SBI ATM", "4th floor")
    assert "4th floor" in last(c) or not c.pending
    c = chat("only the pincode is wrong, it is 211003", "near SBI ATM", "Flat 9, Rose Apartments")
    assert "Flat 9, Rose Apartments" in last(c)
    c = chat("only the pincode is wrong, it is 211003", "near SBI ATM", "no, the house is wrong")
    assert not c.pending and c.expecting == "line1" and c.address.line1 is None
    assert fake.events("AWB1") == []


def test_we_ask_for_the_house_when_the_order_has_none_or_the_system_is_down(chat, fake, tms, monkeypatch):
    fake.shipments["AWB1"]["address"]["line1"] = "MG Road"
    assert chat("only the pincode is wrong, it is 211003").expecting == "line1"
    fake.shipments["AWB1"]["address"]["line1"] = LINE

    def no_answer(awb):
        raise TmsUnavailable("no answer")
    monkeypatch.setattr(tms, "shipment", no_answer)
    c = chat("only the pincode is wrong, it is 211003")
    assert c.state == ACTIVE and c.expecting == "line1"


@pytest.mark.parametrize("text", ["only the pincode is correct, 211003", "sirf pincode sahi hai 211003", "address is not the same, pincode 211003", "pincode is 211003"])
def test_these_do_not_say_that_the_house_is_right(text):
    assert not parse_address(text).same
