"""Plays whole chats and compares what the courier system holds at the end, and nothing else.

    .venv/bin/python eval/whole_chats.py chats_outside --show      print the chats that end wrong, with every reply
"""

import datetime as dt
import json
import sys
import tempfile
from collections import Counter
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "backend"))

from ndr_agent.clock import IST, FakeClock  # noqa: E402
from ndr_agent.config import Settings  # noqa: E402
from ndr_agent.fake_tms import FakeTms  # noqa: E402
from ndr_agent.service import Service  # noqa: E402

NAMES = {"REATTEMPT_SCHEDULED": "book", "RTO_CONFIRMED": "rto", "PAYMENT_LINK_SENT": "prepaid", "CUSTOMER_OPTED_OUT": "stop"}


def load(name: str) -> list[dict]:
    return [json.loads(line) for line in (ROOT / f"eval/data/{name}.jsonl").read_text(encoding="utf-8").splitlines()]


def result(fake: FakeTms) -> list[str]:
    shipment, events = fake.shipments["A1"], fake.events("A1")
    when = list((shipment["next_attempt"] or {}).values())
    if events == ["ADDRESS_UPDATED", "REATTEMPT_SCHEDULED"]:
        return ["addr+book", shipment["address"]["pincode"], *when]
    return [NAMES.get(event, event) for event in events] + when


def play(chat: dict) -> tuple[list[str], list[tuple[str, list[str]]]]:
    """The full service without the AI, on a Monday at 10. Returns what was saved, and every message with our replies."""
    with tempfile.TemporaryDirectory() as folder:
        clock = FakeClock(dt.datetime(2026, 12, 21, 10, tzinfo=IST))
        fake = FakeTms(clock)
        fake.add_ndr("A1", chat["reason_code"], chat["language"])
        service = Service(Settings(database_url=f"sqlite:///{folder}/t.db"), clock=clock, transport=fake.transport)
        conversation, _ = service.start_by_awb(service.home_tenant, "A1", "web")
        talk = [(turn, service.receive(conversation, turn)) for turn in chat["customer_turns"]]
        return result(fake), talk


def main() -> None:
    name, scores = next((a for a in sys.argv[1:] if not a.startswith("-")), "chats_outside"), Counter()
    for chat in load(name):
        got, talk = play(chat)
        scores[got == chat["tms"]] += 1
        if got != chat["tms"] and "--show" in sys.argv:
            print(f"\nexpected {chat['tms']}, got {got}")
            for turn, replies in talk:
                print(f"  customer: {turn}\n  agent:    {' | '.join(replies) or '(silent)'}")
    print(f"{name}: {scores[True]} of {sum(scores.values())} end right")


if __name__ == "__main__":
    main()
