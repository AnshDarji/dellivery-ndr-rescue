"""Random chats while things go wrong: our server dies, the courier system loses answers, the team pauses the agent or
takes over, and a second chat about the same order is open. Other tests break one thing at a time. This one mixes them.

100 rounds run with the tests. For more: .venv/bin/python backend/tests/test_random_rounds.py 2000
"""

import datetime as dt
import multiprocessing
import pathlib
import random
import sys
import tempfile

import httpx
import pytest
from sqlalchemy import func, select

from ndr_agent import db
from ndr_agent.clock import IST, FakeClock
from ndr_agent.config import Settings
from ndr_agent.fake_tms import FakeTms
from ndr_agent.messages import only_dates, render
from ndr_agent.service import NotAllowed, Service
from ndr_agent.tms import TmsError

ORDER = "NEW2"  # its number puts it in the agent's group, so that we also write to it by ourselves
REASONS = ["CUSTOMER_NOT_REACHABLE", "ADDRESS_ISSUE", "COD_NOT_READY", "CUSTOMER_REFUSED"]
WORDS = ["yes"] * 9 + ["tomorrow morning"] * 3 + [
    "tomorrow evening", "today evening", "today afternoon", "Wednesday evening", "Thursday morning", "Sunday morning", "next week Wednesday", "morning",
    "call me before coming", "leave it with the guard", "not with the guard", "yes, leave it with a neighbour", "no", "no, on Thursday", "stop", "roko", "wait",
    "I want to return it", "I did not order this", "12 MG Road, near the temple, 411021", "my address is wrong", "pay online", "how much is it", "thanks",
    "who are you", "nobody came", "I got it", "let me talk to a person"]
FAULTS = [["500"], ["500-applied"], ["timeout-applied"], ["empty-applied"], ["500-applied"] + ["500"] * 12, ["500"] * 14]  # "applied": saved, but we never hear it
HAPPENS = {"customer": 14, "time_passes": 4, "reminders": 4, "hand_back": 2.5, "courier_fault": 2, "pause_ends": 2, "correct_booking": 1.2, "second_chat": 1,
           "take_over": 1, "team_writes": 1, "team_is_done": 1, "new_orders": 1, "pause": .7, "answer_call": .7, "phone": .5}
FIRST_DAY = dt.date(2026, 12, 21)  # a Monday
SAYS_BOOKED = {render("done_reattempt", "en", day=FIRST_DAY + dt.timedelta(days=i), slot=slot): {"date": str(FIRST_DAY + dt.timedelta(days=i)), "slot": slot}
               for i in range(12) for slot in ("morning", "afternoon", "evening")}


def question_about(write: str, order: dict, language: str) -> list[str]:
    """What our question must have said before this may be written."""
    if write == "REATTEMPT_SCHEDULED":
        day = dt.date.fromisoformat(order["next_attempt"]["date"])
        return [render("confirm_reattempt", language, day=day, slot=order["next_attempt"]["slot"]).split("?")[0]]
    if write == "ADDRESS_UPDATED":
        return [order["address"][part] for part in ("line1", "landmark", "pincode")]
    return [render({"RTO_CONFIRMED": "confirm_rto", "PAYMENT_LINK_SENT": "confirm_prepaid"}[write], language)]


class ServerDied(BaseException):
    """Not an Exception, so nothing in our own code can catch it."""


class Round:
    def __init__(self, seed: int, folder: str):
        self.random = random.Random(seed)
        self.clock = FakeClock(dt.datetime(2026, 12, 21, self.random.choice([9, 11, 15, 19]), self.random.choice([0, 58]), tzinfo=IST))
        self.courier = FakeTms(self.clock, rate_limit=1000)
        self.courier.add_ndr(ORDER, self.random.choice(REASONS))
        self.settings = Settings(database_url=f"sqlite:///{folder}/{seed}.db", secret_key="x", auto_contact_hours=24)
        self.risk = 0.0  # that our server dies before or after a call, or before it saves
        self.corrections, self.last_message, self.last_write, self.stopped = 0, 0, 0, False
        self.story: list[str] = []
        self.start_server()

    def start_server(self) -> None:
        self.service = Service(self.settings, clock=self.clock, transport=httpx.MockTransport(self.call_the_courier))
        self.service.after_restart()
        really_store = self.service._store
        self.service._store = lambda *a: (self.maybe_die(), really_store(*a))

    def maybe_die(self) -> None:
        if self.random.random() < self.risk:
            raise ServerDied

    def call_the_courier(self, request: httpx.Request) -> httpx.Response:
        self.maybe_die()
        response = self.courier.handle(request)
        self.maybe_die()
        return response

    def all_of(self, query) -> list:
        with self.service.session() as s:
            return list(s.scalars(query))

    def a_chat(self) -> str:
        chats = self.all_of(select(db.ConversationRow.id).order_by(db.ConversationRow.created_at, db.ConversationRow.id))
        return self.random.choice(chats) if chats else self.service.start_by_awb(self.service.home_tenant, ORDER, "web")[0]

    # --- what can happen ---
    def customer(self):
        text = self.random.choice(WORDS)
        self.story.append(f"CUSTOMER {text}")
        self.service.receive(self.a_chat(), text)

    def second_chat(self):
        if len(self.all_of(select(db.ConversationRow.id))) < 3:
            self.service.start_by_awb(self.service.home_tenant, ORDER, "web")

    def time_passes(self):
        self.clock.advance(60 * self.random.choice([1, 2, 3, 10, 31, 61, 180, 600]))

    def courier_fault(self):
        self.courier.script = list(self.random.choice(FAULTS))

    def correct_booking(self):
        self.corrections += 1
        self.service.correct_booking(self.a_chat(), self.clock.now().date() + dt.timedelta(days=self.random.choice([1, 2, 3])), "evening", "asked by phone")

    def pause(self): self.service.pause(True)
    def pause_ends(self): self.service.pause(False)
    def take_over(self): self.service.set_mode(self.a_chat(), "human")
    def hand_back(self): self.service.set_mode(self.a_chat(), "agent")
    def team_writes(self): self.service.desk_reply(self.a_chat(), "We are checking this for you.")
    def team_is_done(self): self.service.finish(self.a_chat())
    def phone(self): self.service.call_customer(self.a_chat())
    def answer_call(self): self.service.answer_call(self.a_chat(), self.random.random() < .5)
    def reminders(self): self.service.run_due()
    def new_orders(self): self.service.poll()

    # --- what must hold ---
    def agreed(self, write: str) -> bool:
        """In one of the chats a yes comes after our question about exactly this, and nobody asked them anything in between."""
        chat, question = None, ""
        for m in self.all_of(select(db.MessageRow).order_by(db.MessageRow.conversation_id, db.MessageRow.id)):
            if m.conversation_id != chat:
                chat, question = m.conversation_id, ""
            if m.sender == "ops" or m.sender == "agent" and "?" in m.text:  # our "take your time" asks nothing
                question = only_dates(m.text)
            elif m.text.startswith("yes") and any(all(part in question for part in question_about(write, self.courier.shipments[ORDER], language))
                                                  for language in ("en", "hinglish")):
                return True
        return False

    def after_each_step(self) -> None:
        order, writes = self.courier.shipments[ORDER], self.courier.events(ORDER)
        new = self.all_of(select(db.MessageRow).where(db.MessageRow.id > self.last_message).order_by(db.MessageRow.id))
        for m in new:
            self.last_message = m.id
            if m.sender == "customer":
                continue
            self.story.append(f"  {m.sender.upper()} {m.text[:120]}")
            if m.text in SAYS_BOOKED and len({m.conversation_id for m in new}) == 1:
                assert order["status"] == "REATTEMPT_SCHEDULED" and order["next_attempt"] == SAYS_BOOKED[m.text], "said booked, but it is not"
            assert not self.stopped or m.text == render("opt_out", "en"), "wrote to somebody who had said STOP"
        for n, write in list(enumerate(writes))[self.last_write:]:  # a second booking is a correction by the team
            assert write == "CUSTOMER_OPTED_OUT" or write in writes[:n] or self.agreed(write), f"{write} without a yes to our own question about it"
        self.last_write = len(writes)
        self.stopped = self.stopped or bool(self.all_of(select(db.OptOutRow)))
        assert writes.count("REATTEMPT_SCHEDULED") <= 1 + self.corrections, "booked twice"
        assert "CUSTOMER_OPTED_OUT" not in writes or writes[-1] == "CUSTOMER_OPTED_OUT", "changed the order after a STOP"

    def at_the_end(self) -> None:
        """Everything works again. Now every message must be handled, and somebody must know what the courier system holds."""
        self.risk, self.courier.script = 0.0, []
        self.start_server()
        self.service.pause(False)
        for _ in range(8):
            self.clock.advance(150)
            self.service.run_due()
            self.after_each_step()
        assert not self.all_of(select(func.count()).select_from(db.MessageRow).where(~db.MessageRow.handled))[0], "a message was never handled"
        chats = self.all_of(select(db.ConversationRow))
        results = [{"REATTEMPT_SCHEDULED": "reattempt", "RTO_CONFIRMED": "rto"}.get(write) for write in self.courier.events(ORDER)]
        last = next((result for result in reversed(results) if result), None)
        assert not last or self.stopped or any(c.outcome == last or c.desk_reason or c.mode == "human" for c in chats), f"nobody knows of the {last}"
        assert not [c for c in chats if c.outcome in ("reattempt", "rto") and c.state == "active"], "settled, but we go on asking"

    def play(self) -> None:
        for _ in range(self.random.choice([8, 16, 30])):
            self.risk = self.random.choice([0, .04])
            what = self.random.choices(list(HAPPENS), list(HAPPENS.values()))[0]
            self.story.append(f"({what})")
            try:
                getattr(self, what)()
            except ServerDied:
                self.story.append("*** our server died")
                self.start_server()
            except (NotAllowed, TmsError) as e:  # a button that says no, or a courier system that is down
                self.story.append(f"  no: {e}")
            self.after_each_step()
        self.at_the_end()


def broken_promise(seed: int) -> str | None:
    with tempfile.TemporaryDirectory(dir="/dev/shm" if pathlib.Path("/dev/shm").is_dir() else None) as folder:
        this = Round(seed, folder)
        try:
            this.play()
        except Exception as e:
            return "\n".join([f"Round {seed}: {type(e).__name__} {e}", *this.story[-30:]])
        finally:
            this.service.session.kw["bind"].dispose()
    return None


@pytest.mark.parametrize("first", range(0, 100, 10))
def test_every_promise_holds_whatever_happens(first):
    broken = [story for seed in range(first, first + 10) if (story := broken_promise(seed))]
    assert not broken, broken[0]


if __name__ == "__main__":
    rounds = int(sys.argv[1])
    with multiprocessing.Pool() as pool:
        stories = [story for story in pool.imap_unordered(broken_promise, range(rounds), chunksize=10) if story]
    print("\n\n".join(stories[:3] + [f"{rounds:,} random rounds, {len(stories)} with a broken promise"]))
    sys.exit(bool(stories))
