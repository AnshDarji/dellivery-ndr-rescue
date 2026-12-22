"""Reliability lab: the same customers and the same failing TMS, with a simple agent and with ours."""

import datetime as dt

import httpx

from .clock import IST, FakeClock
from .engine import DONE, Agent, Ndr
from .fake_tms import FakeTms
from .tms import TmsClient

MONDAY = dt.datetime(2026, 12, 21, 10, 0, tzinfo=IST)
ASKS = ["tomorrow morning", "kal shaam ko bhej do", "परसों सुबह भेज दीजिए", "நாளை மாலை வாருங்கள்"]


def run(chats: int = 100, failure_rate: float = 0.3) -> dict:
    """The only difference is what each agent does when the TMS fails."""
    ours = {"booked_once": 0, "booked_twice": 0, "not_booked": 0, "wrongly_confirmed": 0, "sent_to_desk": 0, "tms_calls": 0}
    simple = {"booked_once": 0, "booked_twice": 0, "not_booked": 0, "wrongly_confirmed": 0, "sent_to_desk": 0, "tms_calls": 0}
    for i in range(chats):
        clock = FakeClock(MONDAY)
        fake = _failing_tms(clock, failure_rate, seed=i)
        agent = Agent(TmsClient("https://tms", "k", "lab", clock=clock, transport=fake.transport), clock)
        chat = agent.start(Ndr("N", "AWB", "CUSTOMER_NOT_REACHABLE", "Wakefit", "Pune", "en"))
        for text in (ASKS[i % len(ASKS)], "yes", "yes"):
            agent.on_message(chat, text)
        _count(ours, fake, said_done=chat.state == DONE, desk=chat.state != DONE)

        clock = FakeClock(MONDAY)
        fake = _failing_tms(clock, failure_rate, seed=i)
        _count(simple, fake, said_done=_simple_booking(fake), desk=False)  # it does remember the first yes
    return {"chats": chats, "failure_rate": failure_rate, "ours": ours, "simple": simple}


def _failing_tms(clock, failure_rate: float, seed: int) -> FakeTms:
    fake = FakeTms(clock, error_rate=failure_rate, seed=seed)
    fake.add("AWB")
    return fake


def _simple_booking(fake: FakeTms) -> bool:
    """What a first version usually does: retry on errors, no idempotency key."""
    with httpx.Client(base_url="https://tms", transport=fake.transport) as http:
        for _ in range(3):
            body = {"date": "2026-12-22", "slot": "morning", "note": ""}
            if http.post("/v1/shipments/AWB/reattempt", json=body).status_code == 200:
                return True
    return False


def _count(totals: dict, fake: FakeTms, said_done: bool, desk: bool) -> None:
    bookings = fake.events("AWB").count("REATTEMPT_SCHEDULED")
    totals[("not_booked", "booked_once")[bookings] if bookings < 2 else "booked_twice"] += 1
    totals["wrongly_confirmed"] += said_done and bookings == 0
    totals["sent_to_desk"] += desk
    totals["tms_calls"] += len(fake.requests)
