import logging

import pytest

from ndr_agent.privacy import HideNumbers, mask


@pytest.mark.parametrize("text,hidden", [
    ("call me on +91 98765 43210", ["98765", "43210"]), ("mera naam Rahul hai", ["Rahul"]), ("my name is Priya Sharma", ["Priya"]),
    ("I stay at B-17 Green Park Extension near SBI ATM", ["17", "SBI"]), ("Gandhi Nagar mein rehta hu", ["Gandhi"]),
    ("காந்தி நகர் அருகில்", ["காந்தி"]), ("mail a.b@c.com", ["a.b@c.com"]), ("Tell Anita to take it", ["Anita"])])
def test_private_details_are_hidden(text, hidden):
    masked = mask(text, ["Anita Rao", "Green Park Extension"])
    assert not [h for h in hidden if h in masked]


def test_meaning_survives_masking():
    assert mask("kal shaam ko office ke baad bhej dena") == "kal shaam ko office ke baad bhej dena"


def test_logs_hide_numbers_and_keys_and_still_format(caplog):
    record = logging.LogRecord("x", 20, "", 0, '%s - "%s" %d', ("127.0.0.1:1", "GET /pin/411021 Bearer abc.def", 200), None)
    HideNumbers().filter(record)
    assert record.getMessage() == '127.0.0.1:1 - "GET /pin/[NUM] Bearer [KEY]" 200'
