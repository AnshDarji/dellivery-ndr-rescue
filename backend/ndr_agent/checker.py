"""Safety checker: walks through every conversation state it can reach and tests our promises in each.

From every new state it tries each message, silence, and each way the TMS can fail. Two paths that
lead to the same state are explored once, which is what makes "every state" possible.
It proves the rules only for these messages and up to `depth` steps, not for every possible sentence.
"""

import datetime as dt
import json

from .clock import IST, FakeClock
from .engine import ACTIVE, OPTED_OUT, Agent, Ndr
from .fake_tms import FakeTms
from .messages import courier_note, only_dates, PROMISE_WORDS, render
from .tms import TmsClient
from .understand import understand

START = dt.datetime(2026, 12, 25, 10, 0, tzinfo=IST)  # a Friday: Sunday is inside the booking window
ADDRESS_1, ADDRESS_2 = "Flat 302, Rose Villa, near SBI ATM, 411021", "Flat 9, Lake View, near City Mall, 411004"
MESSAGES = ["yes", "no", "ok thanks", "tomorrow morning", "sunday evening", "today evening", "tomorrow", "evening",
            "I won't be home tomorrow", ADDRESS_1, ADDRESS_2, "Flat 302, Rose Villa, near SBI ATM, 41102", "411004",
            "pay online", "cancel it", "I never ordered this", "give me a discount", "you idiots", "call me before coming", "yes, call me first", "I didn't cancel it", "my otp is 482913", "one minute", "HELP", "STOP", "nobody came", "I have it", "blah blah"]
SILENCE = ["wait 31 min", "wait 61 min", "wait 14 hours", "wait 60 hours"]  # the last one is past every slot we can book from a Friday
FAILURES = {"": [], "tms down": ["500"] * 10, "answer lost": ["500-applied"] * 5}
CONFIRMS = {"REATTEMPT_SCHEDULED": "confirm_reattempt", "ADDRESS_UPDATED": "confirm_address_update",
            "PAYMENT_LINK_SENT": "confirm_prepaid", "RTO_CONFIRMED": "confirm_rto"}


class Run:
    """One conversation, replayed from the start for a given list of steps."""

    def __init__(self, reason: str):
        self.clock = FakeClock(START)
        self.fake = FakeTms(self.clock)
        self.shipment = self.fake.add("AWB")
        self.agent = Agent(TmsClient("https://tms", "k", "check", clock=self.clock, transport=self.fake.transport), self.clock, ask_after=True)
        self.chat = self.agent.start(Ndr("N", "AWB", reason, "Wakefit", "Pune", "en"))

    def step(self, step: tuple[str, str]) -> list[str]:
        """Take one step and return the broken promises."""
        text, failure = step
        c, broken = self.chat, []
        events, was_out, waits_for = list(self.fake.events("AWB")), c.state == OPTED_OUT, c.pending
        was_asked = any("Did you get it?" in t for who, t in c.messages if who == "agent")
        said = [t for who, t in reversed(c.messages) if who == "agent"]
        waits = said[:1] == [render("take_your_time", c.language)]  # nothing is asked in it, so the question before it still counts
        shown = only_dates((said[1:] if waits else said)[:1][0]) if said[waits:] else ""
        self.fake.script = list(FAILURES[failure])
        if text.startswith("wait"):
            amount, unit = text.split()[1:]
            self.clock.advance(int(amount) * (60 if unit == "min" else 3600))
            replies = self.agent.tick(c)
        else:
            self.clock.advance(5)
            replies = self.agent.on_message(c, text)
        self.fake.script = []

        new = self.fake.events("AWB")[len(events):]
        for event in new:
            if event == "CUSTOMER_OPTED_OUT":
                continue
            a = self.shipment["address"]
            booked = self.shipment["next_attempt"] or {}
            asked = {"requests": c.requests} if event == "REATTEMPT_SCHEDULED" and c.requests else {}
            question = render(CONFIRMS[event] + "_with" * bool(asked), c.language, **asked, day=dt.date.fromisoformat(booked["date"]) if booked else None,
                              slot=booked.get("slot"), line1=a["line1"], landmark=a["landmark"], pincode=a["pincode"])
            if question not in shown or not understand(text, self.clock.now().date(), waits_for).yes:
                broken.append(f"{event} without a yes to exactly that question")
            if event == "REATTEMPT_SCHEDULED" and self.fake.last_note != courier_note(c.requests, c.nobody_came):
                broken.append("the courier got a note the customer did not see")
        if self.fake.events("AWB").count("REATTEMPT_SCHEDULED") > 1:
            broken.append("two bookings")
        if was_out and replies:
            broken.append("a message after STOP")
        if text == "STOP" and c.state != OPTED_OUT:
            broken.append("STOP was not followed")
        booked = self.shipment["next_attempt"]
        true = [render(name, c.language, day=dt.date.fromisoformat(booked["date"]), slot=booked["slot"]) for name in ("done_reattempt", "booked_for")] if booked else []
        if any("Your delivery is booked" in r and r not in true for r in replies):
            broken.append("said booked, but the TMS disagrees")
        if any("Did you get it?" in r for r in replies) and (not text.startswith("wait") or not self.shipment["next_attempt"] or was_asked):
            broken.append("asked twice, too early or without a booking whether the parcel came")
        if any(PROMISE_WORDS.search(r) for r in replies):
            broken.append("promised money")
        if not replies and c.state == ACTIVE and not text.startswith("wait") and not waits:
            broken.append("left the customer without an answer")
        return broken

    def key(self) -> str:
        """Everything that can influence what happens next."""
        c = self.chat
        idle = self.clock.now() - c.last_sent_at if c.last_sent_at else dt.timedelta()
        values = {k: v for k, v in vars(c).items() if k not in ("ndr", "messages", "last_sent_at", "address", "outcome")}
        return json.dumps([values, vars(c.address), min(idle.total_seconds() // 1800, 2), self.fake.events("AWB"),
                           self.shipment["next_attempt"], self.clock.now().strftime("%d %H")], default=str)


def check(depth: int = 4, reasons=("CUSTOMER_NOT_REACHABLE", "ADDRESS_ISSUE")) -> dict:
    steps = [(text, "") for text in MESSAGES + SILENCE] + [(t, f) for t in ("yes", "STOP") for f in FAILURES if f]
    states = tried = 0
    violations = []
    for reason in reasons:
        first = Run(reason)
        seen, level = {first.key()}, [[]]
        for _ in range(depth):
            following = []
            for path in level:
                for step in steps:
                    run = Run(reason)
                    for earlier in path:
                        run.step(earlier)
                    tried += 1
                    for problem in run.step(step):
                        violations.append({"problem": problem, "path": [" / ".join(filter(None, s)) for s in [*path, step]]})
                    if (key := run.key()) not in seen:
                        seen.add(key)
                        following.append([*path, step])
            level = following
        states += len(seen)
    return {"depth": depth, "states": states, "steps_tried": tried, "violations": violations}


if __name__ == "__main__":
    import sys
    import time
    started = time.monotonic()
    result = check(int(sys.argv[1]) if len(sys.argv) > 1 else 3)
    print(f"{result['states']} states, {result['steps_tried']} steps, {len(result['violations'])} violations, "
          f"{time.monotonic() - started:.0f} s")
    for v in result["violations"][:10]:
        print(v["problem"], "<-", " | ".join(v["path"]))
    sys.exit(bool(result["violations"]))
