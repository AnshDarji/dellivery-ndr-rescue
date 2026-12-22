"""Conversation logic. Decides what to say and when the TMS may be written to.

Rules that must always hold:
- no write without a "yes" to a message that spelled out exactly what will be written
- at most one write per NDR (opt-out is the only extra)
- after STOP: one confirmation, then silence
"""

import datetime as dt
from dataclasses import dataclass, field

from .messages import render
from .tms import TmsClient, TmsError, TmsOptedOut, TmsRejected, TmsUnavailable
from .understand import (ABUSE, ADDRESS, HUMAN, OPT_OUT, PREPAID, PRICE, REATTEMPT, RTO, YES_FILLER,
                         Address, Understanding, clean, detect_language, understand)

ACTIVE, DONE, HANDED_OFF, CLOSED, OPTED_OUT = "active", "done", "handed_off", "closed", "opted_out"

MAX_MISSES = 3  # messages in a row we could not use before a person takes over
MAX_PINCODE_FAILURES = 2
WINDOW_DAYS = 3  # the TMS accepts today up to today + 3
# Our own rule, not the TMS's: stop taking a slot for today after this hour (IST).
SAME_DAY_CUTOFF = {"morning": 8, "afternoon": 11, "evening": 15}


@dataclass
class Ndr:
    ndr_id: str
    awb: str
    reason_code: str
    brand: str
    city: str
    preferred_language: str | None = None


@dataclass
class Conversation:
    ndr: Ndr
    language: str = "en"
    state: str = ACTIVE
    expecting: str | None = None  # want, day, slot, line1, landmark, pincode
    pending: str | None = None  # action waiting for a yes
    day: dt.date | None = None
    slot: str | None = None
    address: Address = field(default_factory=Address)
    rto_reason: str = ""
    misses: int = 0
    pincode_failures: int = 0
    written: str | None = None  # the one TMS action done, or possibly done, for this NDR
    outcome: str | None = None
    desk_reason: str | None = None  # why a person has to look at this
    reminded: bool = False
    last_sent_at: dt.datetime | None = None
    messages: list[tuple[str, str]] = field(default_factory=list)  # ("agent" | "customer", text)


class Agent:
    def __init__(self, tms: TmsClient, clock, *, remind_after_minutes: int = 30, handoff_after_minutes: int = 60):
        self.tms, self.clock = tms, clock
        self.remind_after = dt.timedelta(minutes=remind_after_minutes)
        self.handoff_after = dt.timedelta(minutes=handoff_after_minutes)

    # --- entry points; each returns the messages to send ---
    def start(self, ndr: Ndr) -> Conversation:
        c = Conversation(ndr, language=ndr.preferred_language or "en")
        c.expecting = {"ADDRESS_ISSUE": "line1", "FUTURE_DELIVERY_REQUESTED": "day",
                       "COD_NOT_READY": None}.get(ndr.reason_code, "want")
        self._say(c, f"open_{ndr.reason_code}")
        return c

    def on_message(self, c: Conversation, text: str) -> list[str]:
        sent_before = len(c.messages) + 1
        c.messages.append(("customer", text))
        if c.state != OPTED_OUT:
            c.language = detect_language(text, c.language)
            self._handle(c, text, understand(text, self._today()))
        return [text for _, text in c.messages[sent_before:]]

    def tick(self, c: Conversation) -> list[str]:
        """Call regularly: one reminder, then hand over silently."""
        if c.state != ACTIVE:
            return []
        idle = self.clock.now() - c.last_sent_at
        if not c.reminded and idle >= self.remind_after:
            c.reminded = True
            self._say(c, "reminder")
            return [c.messages[-1][1]]
        if c.reminded and idle >= self.handoff_after:
            c.state, c.desk_reason, c.outcome = HANDED_OFF, "no_reply", "no_reply"
        return []

    # --- routing ---
    def _handle(self, c: Conversation, text: str, u: Understanding) -> None:
        if u.intent == OPT_OUT:
            return self._opt_out(c)
        if c.state == HANDED_OFF:
            return None
        if c.state == DONE:
            words = clean(text).lower().strip(" .!").split()
            if u.yes or all(w in YES_FILLER for w in words):
                return None
            return self._hand_off(c, "change_after_done")

        intent = self._intent_in_context(c, text, u)
        if c.state == CLOSED:
            if intent in (None, ABUSE, PRICE):
                return None
            c.state = ACTIVE

        if c.pending and u.yes:
            return self._commit(c)
        if intent is None and u.yes and c.expecting == "want":
            intent = REATTEMPT
        if intent is None and u.no and c.expecting == "want" and len(text.split()) <= 3:
            intent, u.rto_reason = RTO, "customer does not want it"

        if intent == REATTEMPT:
            if u.no and not (u.day or u.slot):  # "I won't be home then" rules out what was proposed
                c.day = c.slot = None
            c.day, c.slot = u.day or c.day, u.slot or c.slot
            return self._continue_reattempt(c)
        if intent == ADDRESS:
            return self._continue_address(c, u.address)
        if intent == PREPAID:
            return self._ask_confirmation(c, PREPAID)
        if intent == RTO:
            c.rto_reason = u.rto_reason or "customer does not want it"
            return self._ask_confirmation(c, RTO)
        if intent == HUMAN:
            return self._hand_off(c, "customer_asked")
        if intent == ABUSE:
            c.state, c.outcome, c.pending = CLOSED, "close_politely", None
            return self._say(c, "close_politely")
        if intent == PRICE:
            c.outcome, c.pending = "no_promise", None
            return self._miss(c, "no_promise")
        if c.pending and u.no:
            c.pending = c.day = c.slot = c.expecting = None
            c.address = Address()
            return self._miss(c, "ask_change")
        c.outcome = "redirect"
        return self._miss(c, "redirect", repeat_question=True)

    def _intent_in_context(self, c: Conversation, text: str, u: Understanding) -> str | None:
        """A bare "evening" or "SBI ATM" only means something next to the question just asked."""
        in_address = c.expecting in ("line1", "landmark", "pincode") or c.pending == ADDRESS
        if in_address and u.intent in (None, ADDRESS, REATTEMPT) and u.address:
            return ADDRESS
        if c.expecting == "landmark" and u.intent is None and not (u.yes or u.no) and len(text.split()) <= 8:
            u.address.landmark = clean(text).strip(" .।")
            return ADDRESS
        if u.intent is None and (u.day or u.slot) and (c.pending == REATTEMPT or c.expecting in ("day", "slot")):
            return REATTEMPT
        return u.intent

    # --- re-attempt ---
    def _today(self) -> dt.date:
        return self.clock.now().date()

    def _is_bookable(self, day: dt.date, slot: str | None) -> bool:
        today = self._today()
        if not today <= day <= today + dt.timedelta(days=WINDOW_DAYS) or day.weekday() == 6:
            return False
        latest = SAME_DAY_CUTOFF[slot or "evening"]
        return day != today or self.clock.now().hour < latest

    def _continue_reattempt(self, c: Conversation) -> None:
        c.pending = None
        if c.day and c.day.weekday() == 6 and self._today() <= c.day <= self._today() + dt.timedelta(days=WINDOW_DAYS):
            near = (c.day + dt.timedelta(days=1), c.day - dt.timedelta(days=1))
            c.day = next((d for d in near if self._is_bookable(d, c.slot)), None)
            if c.day:
                self._say(c, "sunday", day=c.day)
        if c.day and not self._is_bookable(c.day, c.slot):
            c.day = None
            self._say(c, "day_unavailable")
        if c.day and c.slot:
            return self._ask_confirmation(c, REATTEMPT)
        c.misses, c.expecting = 0, "slot" if c.day else "day"
        self._ask(c)

    # --- address ---
    def _continue_address(self, c: Conversation, new: Address) -> None:
        c.pending = None
        c.address.line1 = new.line1 or c.address.line1
        c.address.landmark = new.landmark or c.address.landmark
        if new.bad_pincode:
            return self._pincode_failed(c, "bad_pincode", new.bad_pincode)
        if new.pincode:
            try:
                serviceable = self.tms.pincode_ok(new.pincode)
            except TmsUnavailable:
                serviceable = True  # the address write checks the pincode again
            if not serviceable:
                return self._pincode_failed(c, "not_serviceable", new.pincode)
            c.address.pincode = new.pincode
        missing = next((f for f in ("line1", "landmark", "pincode") if not getattr(c.address, f)), None)
        if missing is None:
            return self._ask_confirmation(c, ADDRESS)
        # Asking for the same thing twice running is not progress.
        c.misses = c.misses + 1 if missing == c.expecting else 0
        if c.misses >= MAX_MISSES:
            return self._hand_off(c, "not_understood")
        c.expecting = missing
        self._ask(c)

    def _pincode_failed(self, c: Conversation, message: str, pincode: str) -> None:
        c.address.pincode, c.expecting = None, "pincode"
        c.pincode_failures += 1
        if c.pincode_failures >= MAX_PINCODE_FAILURES:
            return self._hand_off(c, "pincode")
        self._say(c, message, pincode=pincode)

    # --- confirm and write ---
    def _ask_confirmation(self, c: Conversation, action: str) -> None:
        # Repeating the same question means the last answer did not get through.
        c.misses = c.misses + 1 if c.pending == action else 0
        if c.misses >= MAX_MISSES:
            return self._hand_off(c, "not_understood")
        c.pending, c.expecting = action, None
        self._ask(c)

    def _commit(self, c: Conversation) -> None:
        action = c.pending
        if action == REATTEMPT and not self._is_bookable(c.day, c.slot):
            return self._continue_reattempt(c)  # the yes came too late for that slot
        ndr = c.ndr
        c.pending, c.written = None, action
        try:
            if action == REATTEMPT:
                result = self.tms.reattempt(ndr.ndr_id, ndr.awb, c.day.isoformat(), c.slot)
            elif action == ADDRESS:
                a = c.address
                result = self.tms.update_address(ndr.ndr_id, ndr.awb, {
                    "line1": a.line1, "landmark": a.landmark, "city": ndr.city, "pincode": a.pincode})
            elif action == PREPAID:
                result = self.tms.switch_to_prepaid(ndr.ndr_id, ndr.awb)
            else:
                result = self.tms.return_to_origin(ndr.ndr_id, ndr.awb, c.rto_reason)
        except TmsOptedOut:
            c.written, c.state, c.outcome = None, OPTED_OUT, OPT_OUT
            return None
        except TmsRejected as e:
            c.written = None
            if e.code in ("BAD_PINCODE", "NOT_SERVICEABLE"):
                message = "bad_pincode" if e.code == "BAD_PINCODE" else "not_serviceable"
                return self._pincode_failed(c, message, c.address.pincode)
            return self._hand_off(c, f"tms_rejected:{e.code}", "outcome_unclear")
        except TmsError:
            return self._hand_off(c, "write_outcome_unknown", "outcome_unclear")
        if action == PREPAID and not result.get("payment_link"):
            return self._hand_off(c, "no_payment_link", "outcome_unclear")

        c.state, c.outcome = DONE, action
        if action in (ADDRESS, PREPAID):
            c.desk_reason = "book_delivery"  # neither of these books a delivery in the TMS
        self._say(c, f"done_{action}", day=c.day, slot=c.slot, link=result.get("payment_link"))

    def _opt_out(self, c: Conversation) -> None:
        c.state, c.outcome, c.pending = OPTED_OUT, OPT_OUT, None
        try:
            self.tms.opt_out(c.ndr.ndr_id, c.ndr.awb)
        except TmsOptedOut:
            pass
        except TmsError:
            c.desk_reason = "opt_out_not_saved"  # we stay silent either way
        self._say(c, "opt_out")

    # --- talking ---
    def _ask(self, c: Conversation) -> None:
        if c.pending:
            a = c.address
            self._say(c, f"confirm_{c.pending}", day=c.day, slot=c.slot,
                      line1=a.line1, landmark=a.landmark, pincode=a.pincode)
        elif c.expecting == "slot":
            self._say(c, "ask_slot", day=c.day)
        elif c.expecting == "day":
            days = [self._today() + dt.timedelta(days=i) for i in range(WINDOW_DAYS + 1)]
            self._say(c, "ask_day", last=[d for d in days if d.weekday() != 6][-1])
        elif c.expecting in ("line1", "landmark", "pincode"):
            self._say(c, f"ask_{c.expecting}")

    def _miss(self, c: Conversation, message: str, repeat_question: bool = False) -> None:
        c.misses += 1
        if c.misses >= MAX_MISSES:
            return self._hand_off(c, "not_understood")
        self._say(c, message)
        if repeat_question:
            self._ask(c)

    def _hand_off(self, c: Conversation, reason: str, message: str = "handoff") -> None:
        c.state, c.desk_reason, c.pending = HANDED_OFF, reason, None
        self._say(c, message)

    def _say(self, c: Conversation, name: str, **values) -> None:
        c.messages.append(("agent", render(name, c.language, brand=c.ndr.brand, **values)))
        c.last_sent_at = self.clock.now()
