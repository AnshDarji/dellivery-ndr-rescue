"""Whole conversations the way people really have them: minds change, two answers arrive in one message, someone is angry.

Each chat runs through the full service. `tms` is what the courier system must hold at the end, and nothing else.
"""

import datetime as dt
import json
from pathlib import Path

import pytest

from ndr_agent.clock import IST, FakeClock
from ndr_agent.config import Settings
from ndr_agent.fake_tms import FakeTms
from ndr_agent.service import Service

CHATS = [json.loads(line) for line in (Path(__file__).parents[2] / "eval/data/hard_chats.jsonl").read_text(encoding="utf-8").splitlines()]


def result(fake: FakeTms) -> list[str]:
    shipment, events = fake.shipments["A1"], fake.events("A1")
    when = list((shipment["next_attempt"] or {}).values())
    names = {"REATTEMPT_SCHEDULED": "book", "RTO_CONFIRMED": "rto", "PAYMENT_LINK_SENT": "prepaid", "CUSTOMER_OPTED_OUT": "stop"}
    if events == ["ADDRESS_UPDATED", "REATTEMPT_SCHEDULED"]:
        return ["addr+book", shipment["address"]["pincode"], *when]
    return [names.get(event, event) for event in events] + when


@pytest.mark.parametrize("chat", CHATS, ids=lambda chat: " / ".join(chat["customer_turns"])[:60])
def test_the_courier_system_ends_up_exactly_right(chat, tmp_path):
    clock = FakeClock(dt.datetime(2026, 12, 21, 10, tzinfo=IST))  # a Monday
    fake = FakeTms(clock)
    fake.add_ndr("A1", chat["reason_code"], chat["language"])
    service = Service(Settings(database_url=f"sqlite:///{tmp_path}/t.db"), clock=clock, transport=fake.transport)
    conversation, _ = service.start_by_awb(service.home_tenant, "A1", "web")
    for turn in chat["customer_turns"]:
        service.receive(conversation, turn)
    assert result(fake) == chat["tms"]
