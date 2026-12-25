"""Connects the engine to the database and the TMS.

How a message survives crashes and duplicates:
1. It is saved first, marked "not handled".
2. One worker takes a lease on the conversation, so two never work on it together.
3. The engine runs, then the new state and "handled" are saved in one transaction.
If the server dies in between, the worker runs the message again. That is safe, because every
TMS write has a fixed idempotency key: repeating it cannot book twice.
"""

import base64
import datetime as dt
import hashlib
import itertools
import json
import logging
import secrets
import threading
import time
from dataclasses import asdict
from functools import lru_cache

from cryptography.fernet import Fernet
from sqlalchemy import delete, func, or_, select, update
from sqlalchemy.exc import IntegrityError

from . import db
from .clock import SystemClock
from .config import Settings, brand_rules
from .engine import ACTIVE, DONE, HANDED_OFF, OPTED_OUT, REMINDER_HOURS, SILENCE, UNKNOWN, Address, Agent, Conversation, Ndr
from .fake_tms import FakeTms
from .messages import courier_note, promises_money, render
from .privacy import fingerprint
from .reader import Reader
from .similar import Similar
from .tms import RateLimiter, TmsClient, TmsConflict, TmsError
from .address import holds_address
from .understand import REATTEMPT, RTO, is_opt_out

log = logging.getLogger("ndr_agent.service")
known_examples = lru_cache(Similar)  # read from disk once

LEASE_SECONDS = 300  # longer than the slowest message, which may wait for the TMS several times
MAX_SETTLE_TRIES = 5
PUBLIC_PAUSE = dt.timedelta(minutes=15)
POLLING_RESERVE = 10  # TMS calls per minute that polling leaves for customers


class NotFound(Exception):
    pass


class NotAllowed(Exception):
    pass


class PromiseStopped(NotAllowed):
    """A promise of money was not sent. `instead` is a sentence in the customer's language that may be sent."""

    def __init__(self, instead: str):
        super().__init__("Not sent: this promises money, or names an amount other than this order's.")
        self.instead = instead


def asks_after(channel: str) -> bool:
    """Do we ask afterwards whether the parcel came? Not in the judges' chats, which end with the booking."""
    return channel != "eval"


def to_json(c: Conversation) -> dict:
    data = asdict(c)
    del data["messages"]  # they have their own table
    return json.loads(json.dumps(data, default=lambda value: value.isoformat()))


def from_json(data: dict) -> Conversation:
    c = Conversation(**{**data, "ndr": Ndr(**data["ndr"]), "address": Address(**data["address"])})
    c.day = dt.date.fromisoformat(c.day) if c.day else None
    c.last_sent_at = dt.datetime.fromisoformat(c.last_sent_at) if c.last_sent_at else None
    return c


class Service:
    def __init__(self, settings: Settings, *, clock=None, transport=None, reader: Reader | None = None):
        self.settings, self.clock = settings, clock or SystemClock()
        self.session = db.connect(settings.database_url)
        self.fake = None
        if settings.tms_base_url == "fake" and transport is None:
            self.fake = FakeTms(self.clock)
            transport = self.fake.transport
        self._transport = transport
        self.reader = reader or Reader(settings)
        self.similar = known_examples()
        self._vault = Fernet(base64.urlsafe_b64encode(hashlib.sha256(settings.secret_key.encode()).digest()))
        self._clients: dict[str, TmsClient] = {}
        self._clients_lock = threading.Lock()
        self._open: set[int] = set()  # messages whose own request is still running
        self.home_tenant = self.tenant_for(settings.tms_api_key)

    def now(self) -> dt.datetime:
        return self.clock.now()

    # --- the pause switch ---
    def pause(self, on: bool) -> None:
        """Stop the agent for our own orders: no messages, no calls, no writes. STOP still works, and people can go on.

        A step that is already running ends first: breaking off a write would leave us not knowing if it was saved.
        On the public test site a pause ends by itself, so one visitor cannot switch the agent off for the next.
        """
        with self.session() as s:
            until = self.now() + PUBLIC_PAUSE if self.settings.eval_hooks else None
            if on:
                s.merge(db.PauseRow(tenant_id=self.home_tenant, until=until))
            else:
                s.execute(delete(db.PauseRow).where(db.PauseRow.tenant_id == self.home_tenant))
            s.commit()

    def paused(self, tenant_id: str, channel: str = "") -> db.PauseRow | None:
        """The judges' own test chats are never paused."""
        with self.session() as s:
            row = s.get(db.PauseRow, tenant_id)
        return row if row and channel != "eval" and (row.until is None or row.until > self.now()) else None

    # --- TMS access ---
    def tenant_for(self, api_key: str) -> str:
        tenant_id = fingerprint(self.settings.secret_key, api_key)
        with self.session() as s:
            if not s.get(db.Tenant, tenant_id):
                s.add(db.Tenant(id=tenant_id, key=self._vault.encrypt(api_key.encode()).decode()))
                try:
                    s.commit()
                except IntegrityError:
                    pass  # another request added it at the same moment
        return tenant_id

    def tms(self, tenant_id: str) -> TmsClient:
        """One client per key, so every caller shares that key's rate limit."""
        if tenant_id not in self._clients:
            with self.session() as s:
                key = self._vault.decrypt(s.get(db.Tenant, tenant_id).key.encode()).decode()
            url = "https://fake" if self.settings.tms_base_url == "fake" else self.settings.tms_base_url
            with self._clients_lock:  # two requests at once: the first one's client counts
                self._clients.setdefault(tenant_id, TmsClient(url, key, tenant_id, clock=self.clock, transport=self._transport,
                                                              limiter=RateLimiter(self.clock)))
        return self._clients[tenant_id]

    def save_ndr(self, tenant_id: str, item: dict, group: str) -> tuple[db.NdrRow, bool]:
        """Store an NDR once. Returns the row and whether it is new."""
        with self.session() as s:
            row = s.get(db.NdrRow, (tenant_id, item["ndr_id"]))
            customer, address = item.get("customer") or {}, item.get("address") or {}
            city, pincode = " ".join((address.get("city") or "").split()), str(address.get("pincode") or "")
            pincode = pincode if len(pincode) == 6 and pincode.isdigit() else None
            if row:
                if pincode and not row.pincode:  # saved before we kept pincodes
                    row.pincode = pincode
                    s.commit()
                return row, False
            phone = customer.get("phone") or ""
            by_phone = self.settings.optout_scope == "phone" and phone
            row = db.NdrRow(
                tenant_id=tenant_id, ndr_id=item["ndr_id"], awb=item["awb"], brand=item["brand"],
                reason_code=item["reason_code"], city=city, pincode=pincode, language=customer.get("preferred_language"),
                attempt_no=item.get("attempt_no") or 1, cod_amount=item.get("cod_amount") or 0,
                attempted_at=dt.datetime.fromisoformat(item["attempted_at"].replace("Z", "+00:00")),
                contact=fingerprint(self.settings.secret_key, phone if by_phone else tenant_id + item["awb"]),
                phone_end=phone[-2:], group=group,
                private=self._vault.encrypt(json.dumps([customer.get("name"), address.get("line1")]).encode()).decode())
            s.add(row)
            try:
                s.commit()
            except IntegrityError:
                s.rollback()
                return s.get(db.NdrRow, (tenant_id, item["ndr_id"])), False
            return row, True

    # --- conversations ---
    def start_by_awb(self, tenant_id: str, awb: str, channel: str) -> tuple[str, list[str]]:
        item = self.tms(tenant_id).ndr(awb)
        if item is None:
            raise NotFound("No failed delivery with this AWB")
        row, _ = self.save_ndr(tenant_id, item, "agent")
        return self.start(row, channel)

    def start(self, row: db.NdrRow, channel: str, answers_get_lost: bool = False) -> tuple[str, list[str]]:
        if self.paused(row.tenant_id, channel):
            raise NotAllowed("The team has paused the agent. Please try again in a few minutes.")
        conversation_id, trace = secrets.token_hex(16), []
        agent = self._agent(row, self._opted_out(row), conversation_id, trace, channel)
        c = agent.start(Ndr(row.ndr_id, row.awb, row.reason_code, row.brand, row.city, row.language, row.contact, row.cod_amount, row.pincode or ""))
        c.answers_get_lost = answers_get_lost
        with self.session() as s:
            now = self.now()
            conversation = db.ConversationRow(id=conversation_id, tenant_id=row.tenant_id, ndr_id=row.ndr_id,
                                              channel=channel, created_at=now)
            trace.insert(0, ("delivery_failed", {"reason": row.reason_code, "attempt": row.attempt_no}))
            self._store(s, conversation, c, trace)
            s.add(conversation)
            s.flush()
            for _, text in c.messages:
                s.add(db.MessageRow(conversation_id=conversation_id, sender="agent", text=text, at=now))
            s.commit()
        return conversation_id, [text for _, text in c.messages]

    def receive(self, conversation_id: str, text: str, client_id: str | None = None) -> list[str]:
        """Save one customer message, act on it, and return the replies once everything is done."""
        with self.session() as s:
            if not s.get(db.ConversationRow, conversation_id):
                raise NotFound("No such conversation")
            message = db.MessageRow(conversation_id=conversation_id, sender="customer", text=text[:2000], at=self.now(),
                                    handled=False, client_id=client_id)
            s.add(message)
            try:
                s.flush()
                others = set(self._open)
                self._open.add(message.id)
                s.commit()
            except IntegrityError:
                return []  # the browser sent the same message twice
            message_id = message.id
        try:
            self.work_on(conversation_id)
        finally:
            self._open.discard(message_id)
        with self.session() as s:
            # Replies to this message, and to earlier ones that a crash had left unanswered until now.
            # An earlier one that came at the same moment (`others`) gets its answer in its own request.
            return list(s.scalars(select(db.MessageRow.text).where(
                db.MessageRow.conversation_id == conversation_id, db.MessageRow.id > message_id,
                db.MessageRow.reply_to <= message_id, db.MessageRow.reply_to.not_in(others)).order_by(db.MessageRow.id)))

    def work_on(self, conversation_id: str, wait: bool = True) -> None:
        """Handle every waiting message of one conversation, then anything that is due."""
        lease = self._take_lease(conversation_id, wait)
        if not lease:
            return
        try:
            while True:
                with self.session() as s:
                    row = s.get(db.ConversationRow, conversation_id)
                    waiting = s.scalars(select(db.MessageRow).where(
                        db.MessageRow.conversation_id == conversation_id, ~db.MessageRow.handled).order_by(db.MessageRow.id)).all()
                paused, question = row.mode == "agent" and self.paused(row.tenant_id, row.channel), row.data.get("pending")
                if paused:  # only a STOP is heard; the rest waits for the end of the pause or for a person
                    waiting = [m for m in waiting if is_opt_out(m.text, question)]
                message = next(iter(waiting), None)
                if message is None:
                    break
                instead = self._read_instead(message) if question else None
                try:
                    saved = self._run(conversation_id, lease, lambda agent, c, m=message, i=instead: agent.on_message(c, m.text, i), message.id,
                                      stop=is_opt_out(message.text, question))
                except (ArithmeticError, AttributeError, LookupError, TypeError, ValueError, AssertionError) as e:  # a mistake in our own code
                    log.error("Our code failed on a message, a person takes over: %s", type(e).__name__)
                    saved = self._run(conversation_id, lease, lambda agent, c, m=message: agent.after_our_mistake(c, m.text), message.id, stop=True)
                if not saved:
                    return  # we took too long and somebody else has this chat now
            if not paused or row.desk_reason == "opt_out_not_saved":
                self._run(conversation_id, lease, self._due_work)
        finally:
            self._free(lease)

    def _read_instead(self, message: db.MessageRow) -> str | None:
        """A yes counts only for a question they could read when they wrote it. None: our open question was the last thing they were asked."""
        with self.session() as s:
            ours = s.scalars(select(db.MessageRow).where(db.MessageRow.conversation_id == message.conversation_id, db.MessageRow.sender != "customer")
                             .order_by(db.MessageRow.id.desc())).all()
        asked = [m for m in ours if m.sender == "ops" or "?" in m.text]  # newest first. Our "take your time" asks nothing
        question = next((m for m in asked if m.sender == "agent"), None)
        read = next((m for m in asked if m.id < message.id), None)
        if question is None or read is question or read and read.sender == "agent" and (question.text in read.text or read.text in question.text):
            return None  # the very same question, perhaps sent again with a reminder
        return "later" if question.id > message.id else "person"

    @staticmethod
    def _due_work(agent: Agent, c: Conversation) -> list[str]:
        return agent.settle(c) if c.settle_tries < MAX_SETTLE_TRIES and c.desk_reason in UNKNOWN \
            and c.last_sent_at + dt.timedelta(minutes=1) <= agent.clock.now() else agent.tick(c)

    def _take_lease(self, conversation_id: str, wait: bool) -> str | None:
        lease, give_up = secrets.token_hex(8), time.monotonic() + LEASE_SECONDS
        while True:
            now = self.now()
            with self.session() as s:
                taken = s.execute(update(db.ConversationRow).where(
                    db.ConversationRow.id == conversation_id,
                    or_(db.ConversationRow.lease_until.is_(None), db.ConversationRow.lease_until < now))
                    .values(lease=lease, lease_until=now + dt.timedelta(seconds=LEASE_SECONDS))).rowcount
                s.commit()
            if taken:
                return lease
            if not wait or time.monotonic() > give_up:
                return None
            time.sleep(0.1)

    def _run(self, conversation_id: str, lease: str, step, message_id: int | None = None, stop: bool = False) -> bool:
        """Load the conversation, let the engine take one step, and save everything together. False: it was no longer our turn."""
        trace = []
        with self.session() as s:
            conversation = s.get(db.ConversationRow, conversation_id)
            row = s.get(db.NdrRow, (conversation.tenant_id, conversation.ndr_id))
        # From here no connection is held. A request that keeps one while it asks for another can freeze the site.
        agent = self._agent(row, self._opted_out(row), conversation_id, trace, conversation.channel)
        c, before = from_json(conversation.data), set(agent.opted_out)
        if c.answers_get_lost:
            agent.tms = agent.tms.losing_answers()
        # A person has the chat: stay silent. But STOP still counts, and a write that our dead server had begun is finished.
        if conversation.mode == "agent" or stop or self._was_writing(conversation_id):
            replies = step(agent, c)
        else:
            replies = []
        with self.session() as s:
            current = s.get(db.ConversationRow, conversation_id)
            if current.lease != lease:
                log.warning("Lost the lease on a conversation; whoever has it now repeats the work")
                return False
            self._store(s, current, c, trace)
            for contact in agent.opted_out - before:
                s.merge(db.OptOutRow(contact=contact, at=self.now()))
            for text in replies:
                s.add(db.MessageRow(conversation_id=conversation_id, sender="agent", text=text, at=self.now(), reply_to=message_id))
            if message_id:
                s.get(db.MessageRow, message_id).handled = True
            s.commit()
        return True

    def _was_writing(self, conversation_id: str) -> bool:
        with self.session() as s:
            return s.scalar(select(db.WriteRow.key).where(
                db.WriteRow.conversation_id == conversation_id, db.WriteRow.status.in_(("sending", "asked again"))).limit(1)) is not None

    def _opted_out(self, row: db.NdrRow) -> set[str]:
        with self.session() as s:
            return {row.contact} if s.get(db.OptOutRow, row.contact) else set()

    def _agent(self, row: db.NdrRow, opted_out: set[str], conversation_id: str, trace: list, channel: str) -> Agent:
        rules = brand_rules(row.brand)
        private = json.loads(self._vault.decrypt(row.private.encode()))

        def read(text: str, today: dt.date, guess: bool = True):
            """Ask the AI. Without an answer, and only for a guess, look for a similar example of ours."""
            meaning, call = None, None
            if self.reader.ready and not holds_address(text) and self._llm_calls_today() < self.settings.llm_daily_limit:
                meaning, call = self.reader.read(text, today, private)
            if call:
                trace.append(("asked_ai", {"model": call.model, "saw": call.masked, "answer": call.answer, "ms": call.ms}))
                with self.session() as own:
                    own.add(db.LlmCallRow(conversation_id=conversation_id, model=call.model, tokens_in=call.tokens_in,
                                          tokens_out=call.tokens_out, rupees=call.rupees, ms=call.ms, at=self.now()))
                    own.commit()
            if call and call.answer:  # it answered, even if only "not sure"
                return meaning
            if not guess:
                return None
            meaning, example = self.similar.read(text, today)
            if example:
                trace.append(("looks_like", {"example": example}))
            return meaning

        return Agent(self.tms(row.tenant_id).with_log(lambda **w: self._log_write(conversation_id, trace, **w)), self.clock,
                     remind_after_minutes=self.settings.remind_after, handoff_after_minutes=self.settings.handoff_after,
                     opted_out=opted_out, reader=read,
                     trace=lambda kind, **data: trace.append((kind, data)),
                     allowed_actions=rules["actions"], languages=rules["languages"], tone=rules["tone"],
                     calls=rules["calls"], ask_after=asks_after(channel))

    def _llm_calls_today(self) -> int:
        with self.session() as s:
            since = self.now() - dt.timedelta(days=1)
            return s.scalar(select(func.count()).select_from(db.LlmCallRow).where(db.LlmCallRow.at > since))

    def _log_write(self, conversation_id: str, trace: list, key: str, action: str, status: str, code: str | None = None) -> None:
        """Saved at once, in its own transaction: this record must survive a crash."""
        with self.session() as s:
            row = s.get(db.WriteRow, key)
            if row is None:
                row = db.WriteRow(key=key, conversation_id=conversation_id, action=action, tries=0, status=status, at=self.now())
                s.add(row)
            row.status, row.tries = status, row.tries + (status in ("sending", "asked again"))
            s.commit()
        trace.append(("tms_write", {"action": action, "status": status, "key": key[:12], "code": code}))

    def _store(self, s, row: db.ConversationRow, c: Conversation, trace: list) -> None:
        now = self.now()
        row.data, row.state, row.outcome = to_json(c), c.state, c.outcome
        row.desk_reason, row.language, row.updated_at = c.desk_reason, c.language, now
        if row.resolved_at is None and (c.state in (DONE, OPTED_OUT) or c.address_saved):
            row.resolved_at = now
        row.next_check = self._next_check(c, row.channel)
        for kind, data in trace:
            data = {k: v.isoformat() if isinstance(v, dt.date) else v for k, v in data.items() if v is not None}
            s.add(db.EventRow(conversation_id=row.id, kind=kind, data=data, at=now))

    def _next_check(self, c: Conversation, channel: str) -> dt.datetime | None:
        if c.state == ACTIVE and c.last_sent_at:
            minutes = self.settings.handoff_after if c.reminded else self.settings.remind_after
            # Overdue at night: look again every few minutes until morning.
            return max(c.last_sent_at + dt.timedelta(minutes=minutes), self.now() + dt.timedelta(seconds=30))
        if c.desk_reason == "opt_out_not_saved":  # after 2 minutes, then 4, 8, and at most every hour
            return self.now() + dt.timedelta(minutes=min(60, 2 ** c.settle_tries))
        if c.desk_reason in UNKNOWN and c.settle_tries < MAX_SETTLE_TRIES:
            return self.now() + dt.timedelta(minutes=2)
        return Agent(None, self.clock, ask_after=asks_after(channel)).visit_due(c)

    # --- background work ---
    def after_restart(self) -> None:
        """There is one server process, so a lease found at startup belongs to a dead one. Free it, or its customer waits."""
        with self.session() as s:
            s.execute(update(db.ConversationRow).where(db.ConversationRow.lease.is_not(None)).values(lease=None, lease_until=None))
            s.commit()

    def run_due(self) -> int:
        """Reminders, handovers, unfinished messages and unknown writes."""
        now = self.now()
        with self.session() as s:
            due = set(s.scalars(select(db.ConversationRow.id).where(
                db.ConversationRow.next_check <= now, db.ConversationRow.mode == "agent")))
            due |= set(s.scalars(select(db.MessageRow.conversation_id).where(
                ~db.MessageRow.handled, db.MessageRow.at < now - dt.timedelta(minutes=1))))
        for conversation_id in due:
            try:
                self.work_on(conversation_id, wait=False)
            except Exception as e:  # one broken conversation must not hold up the others
                log.error("Conversation %s failed: %s", conversation_id[:8], type(e).__name__)
                with self.session() as s:
                    s.execute(update(db.ConversationRow).where(db.ConversationRow.id == conversation_id)
                              .values(next_check=now + dt.timedelta(minutes=10)))
                    s.commit()
        return len(due)

    def poll(self) -> int:
        """Read every open NDR and contact the new ones. Returns how many were contacted.

        Rows move between pages while we read, so every sweep reads everything and our own tables decide what is new.
        """
        if self.paused(self.home_tenant):
            return 0  # what failed meanwhile is still new to us afterwards
        client = self.tms(self.home_tenant).with_log(lambda **w: None)
        client.reserve = POLLING_RESERVE
        client.max_wait, client.MAX_ATTEMPTS = 900, 20  # nobody is waiting; giving up would mean starting over
        contacted = 0
        for item in client.list_ndrs():
            try:
                contacted += self.intake(item)
            except Exception as e:  # one odd order in the feed must not stop all the others
                log.error("Order %s from the feed failed: %s", str(item.get("ndr_id"))[:12], type(e).__name__)
        return contacted

    def intake(self, item: dict) -> bool:
        """Store one NDR and message the customer if it is new and recent.

        Every fifth one stays with the desk (the holdout), so the agent can be compared fairly.
        """
        age = self.now() - dt.datetime.fromisoformat(item["attempted_at"].replace("Z", "+00:00"))
        backlog = age > dt.timedelta(hours=self.settings.auto_contact_hours)
        holdout = int(hashlib.sha256(item["ndr_id"].encode()).hexdigest(), 16) % 5 == 0
        row, new = self.save_ndr(self.home_tenant, item, "backlog" if backlog else "holdout" if holdout else "agent")
        if row.group != "agent" or backlog or not new and self._has_chat(row) or self.paused(self.home_tenant):
            return False
        self.start(row, "auto")
        return True

    def _has_chat(self, row: db.NdrRow) -> bool:
        """An order without one was saved just before a pause or a crash, and nobody has written to the customer yet."""
        with self.session() as s:
            return s.scalar(select(db.ConversationRow.id).where(
                db.ConversationRow.tenant_id == row.tenant_id, db.ConversationRow.ndr_id == row.ndr_id).limit(1)) is not None

    def skip_the_wait(self, conversation_id: str) -> None:
        """Demo orders only: do now what would happen after a silent wait. First the reminder, then the call."""
        with self.session() as s:
            row = s.get(db.ConversationRow, conversation_id)
            if not row or row.channel != "web":
                raise NotFound("No such demo chat")
        if self.paused(row.tenant_id, row.channel):
            raise NotAllowed("The team has paused the agent.")
        lease = self._my_turn(conversation_id)
        try:
            self._run(conversation_id, lease, lambda agent, c: agent.tick(c, waited=True))
        finally:
            self._free(lease)

    def choose_language(self, conversation_id: str, language: str) -> None:
        """From the list in the chat. A person who has the chat, or a pause, keeps the agent silent, so then there is nothing to choose."""
        with self.session() as s:
            row = s.get(db.ConversationRow, conversation_id)
            if not row:
                raise NotFound("No such chat")
        if row.mode != "agent" or self.paused(row.tenant_id, row.channel):
            raise NotAllowed("Our team answers you here, so the language cannot be changed now.")
        lease = self._my_turn(conversation_id)
        try:
            self._run(conversation_id, lease, lambda agent, c: agent.speak(c, language))
        finally:
            self._free(lease)

    def answer_call(self, conversation_id: str, answered: bool) -> None:
        def step(row, c, s):
            if not c.called:
                raise NotAllowed("Nobody is calling.")
            return ("call_answered" if answered else "call_declined"), {}
        self._desk_step(conversation_id, step)

    # --- the desk ---
    def call_customer(self, conversation_id: str) -> None:
        """The team asks the agent to phone someone who did not reply. Once per order, by day, never after STOP."""
        def step(row, c, s):
            if self.now().hour not in REMINDER_HOURS:
                raise NotAllowed("We only call between 9 in the morning and 8 in the evening.")
            if c.state != HANDED_OFF or c.desk_reason not in SILENCE or c.called:
                raise NotAllowed("This customer cannot be called. Only one call per order, and only without a reply.")
            c.called = True
            return "phoned", {}
        self._desk_step(conversation_id, step, speaks=True)

    def set_mode(self, conversation_id: str, mode: str) -> None:
        def step(row, c, s):
            row.mode = mode
            if mode == "agent" and c.desk_reason in UNKNOWN:
                c.settle_tries = 0  # first find out if the courier saved it, then talk
            elif mode == "agent" and c.state == HANDED_OFF:
                c.desk_reason, c.misses, c.last_sent_at = None, 0, self.now()
                if c.outcome in (REATTEMPT, RTO):  # settled already, so we must not ask "do you still want it?"
                    c.state = DONE
                else:
                    c.state, c.expecting = ACTIVE, c.expecting or "want"
            return ("taken_over" if mode == "human" else "handed_back"), {}
        self._desk_step(conversation_id, step)
        if mode == "agent":
            self._answer_what_is_waiting(conversation_id)

    def _answer_what_is_waiting(self, conversation_id: str) -> None:
        """While a person had the chat, the agent only saved what the customer wrote. What nobody answered gets an answer now, in order."""
        with self.session() as s:
            newest = s.scalars(select(db.MessageRow).where(db.MessageRow.conversation_id == conversation_id).order_by(db.MessageRow.id.desc()).limit(20))
            # Do we still have to find out if their wish was saved? Then a "no wait" counts even if a person has answered it.
            unknown = s.get(db.ConversationRow, conversation_id).desk_reason in UNKNOWN
            for message in itertools.takewhile(lambda m: m.sender == "customer" or unknown and m.sender == "ops", newest):
                message.handled = message.sender != "customer"
            s.commit()
        self.work_on(conversation_id)

    def finish(self, conversation_id: str) -> None:
        """The team is done with this order. If the customer writes again, it comes back to the team."""
        def step(row, c, s):
            if not (row.mode == "human" or c.state == HANDED_OFF or c.state == DONE and c.desk_reason or c.desk_reason == "wish_after_stop"):
                raise NotAllowed("The agent is still working on this order.")
            if row.mode != "human" and c.desk_reason in UNKNOWN and c.settle_tries < MAX_SETTLE_TRIES:
                raise NotAllowed("We are still checking if the courier system saved this. Please wait a few minutes.")
            if c.desk_reason in UNKNOWN:
                s.commit()  # gives the connection back while we ask the courier system
                client = self.tms(row.tenant_id).with_log(lambda **w: self._log_write(row.id, [], **w))
                if Agent(client, self.clock).was_saved(c):
                    c.outcome = c.written  # so our record says what the courier system holds
            row.mode = "agent"
            c.visit, c.expecting = c.visit or "closed", None  # they are done with it, so we do not ask either
            if c.state != OPTED_OUT:  # a STOP stays a STOP
                c.state, c.outcome, c.desk_reason, c.pending = DONE, c.outcome or "by_team", None, None
            elif c.desk_reason == "wish_after_stop":
                c.desk_reason = None
            return "finished_by_team", {}
        self._desk_step(conversation_id, step)

    def desk_reply(self, conversation_id: str, text: str) -> None:
        """A person writes to the customer. Nobody may promise money, people included."""
        instead = []

        def step(row, c, s):
            if c.state == OPTED_OUT:
                raise NotAllowed("This customer said STOP. No more messages.")
            if row.mode != "human":
                raise NotAllowed("Take over the chat first.")
            if promises_money(text, c.ndr.cod_amount):
                instead.append(render("no_promise", c.language))
                return "promise_stopped", {}  # on record, but without the words
            s.add(db.MessageRow(conversation_id=row.id, sender="ops", text=text[:2000], at=self.now()))
            return "desk_replied", {}
        self._desk_step(conversation_id, step, speaks=True)
        if instead:
            raise PromiseStopped(instead[0])

    def correct_booking(self, conversation_id: str, date: dt.date, slot: str, reason: str) -> None:
        """Replace a wrong booking on purpose. The only second booking that can ever happen."""
        def step(row, c, s):
            # Finished, or handed over because the customer wants to change this very booking.
            if c.outcome != REATTEMPT or not (c.state == DONE or c.state == HANDED_OFF and c.desk_reason in ("change_after_done", "promise_broken")) or c.visit == "came":
                raise NotAllowed("There is no booking to correct.")
            this_order = (db.ConversationRow.tenant_id == row.tenant_id, db.ConversationRow.ndr_id == row.ndr_id)  # in any chat about it
            done = s.scalar(select(func.count()).select_from(db.EventRow).join(db.ConversationRow).where(*this_order, db.EventRow.kind == "booking_corrected"))
            tried = s.scalar(select(func.count()).select_from(db.WriteRow).join(db.ConversationRow, db.ConversationRow.id == db.WriteRow.conversation_id).where(
                *this_order, db.WriteRow.action.startswith("reattempt#ops-")))
            order = s.get(db.NdrRow, (row.tenant_id, row.ndr_id))
            s.commit()  # gives the connection back while we wait for the courier system
            trace = []
            client = self.tms(row.tenant_id).with_log(lambda **w: self._log_write(row.id, trace, **w))
            old = {"old_day": c.day.isoformat(), "old_slot": c.slot}
            for n in range(done + 1, max(done, tried) + 2):
                error = None
                try:
                    client.reattempt(c.ndr.ndr_id, c.ndr.awb, date.isoformat(), slot, correction=n,
                                     note=courier_note(c.requests, c.nobody_came))
                except TmsError as e:
                    error = e
                if not isinstance(error, TmsConflict):  # a conflict: our server died after this number was used, so take the next one
                    break
            if error:
                raise NotAllowed(f"The TMS did not confirm this ({error.code}). The old booking may still stand.") from error
            c.day, c.slot, c.state, c.desk_reason = date, slot, DONE, None
            c.visit = c.expecting = None  # a new promise, so we ask again after it
            if not self._opted_out(order):  # a STOP may have come while we waited for the courier system
                s.add(db.MessageRow(conversation_id=row.id, sender="agent", at=self.now(),
                                    text=render("done_reattempt", c.language, day=date, slot=slot)))
            return "booking_corrected", {**old, "day": date.isoformat(), "slot": slot, "why": reason[:200]}
        self._desk_step(conversation_id, step, speaks=True)

    def _desk_step(self, conversation_id: str, step, speaks: bool = False) -> None:
        """`speaks`: this step writes to the customer, so a STOP in any chat about the order forbids it."""
        with self.session() as s:
            row = s.get(db.ConversationRow, conversation_id)
            if not row:
                raise NotFound("No such conversation")
            order = s.get(db.NdrRow, (row.tenant_id, row.ndr_id))
        lease = self._my_turn(conversation_id)
        try:
            if speaks and self._opted_out(order):  # asked last, because the STOP may come while we wait for our turn
                raise NotAllowed("This customer said STOP. No more messages.")
            with self.session() as s:
                row = s.get(db.ConversationRow, conversation_id)
                c = from_json(row.data)
                event = step(row, c, s)
                self._store(s, row, c, [event])
                s.commit()
        finally:
            self._free(lease)

    def _my_turn(self, conversation_id: str) -> str:
        """Like `_take_lease`, for a person who presses a button: they are told when it takes too long."""
        lease = self._take_lease(conversation_id, wait=True)
        if not lease:
            raise NotAllowed("The agent is still working on this order. Please try again in a minute.")
        return lease

    def _free(self, lease: str) -> None:
        with self.session() as s:
            s.execute(update(db.ConversationRow).where(db.ConversationRow.lease == lease).values(lease=None, lease_until=None))
            s.commit()
