"""Conversation logic. Decides what to say and when the TMS may be written to.

Rules that must always hold:
- no write without a "yes" to a message that spelled out exactly what will be written
- at most one booking per NDR; an address fix may come before it, opt-out may come at any time
- after STOP: one confirmation, then silence
"""

import copy
import datetime as dt
import re
from dataclasses import dataclass, field

from .address import HOME, NO_NUMBER, PLACE, QUESTION, TALKING, Address, city_for, fix_number, fix_part, only_a_number, only_numbers
from .messages import LANGUAGES, courier_note, has_template, house_line, render
from .spelling import clean, rx, usual
from .tms import TmsClient, TmsConflict, TmsError, TmsOptedOut, TmsRejected, TmsUnavailable
from .understand import (ABUSE, ADDRESS, ADDRESS_FINE, ASKS_STATUS, CAME, CHANGED_MIND, HUMAN, ONLINE, OPT_OUT, PREPAID, PRICE, REATTEMPT, RTO, SOON, WHO,
                         Understanding, detect_language, has_it, is_twisted, read_visit, understand, with_second_opinion)
from .yes import FRIENDLY, YES_FILLER, YES_WORDS, agrees, begins_with_yes, is_no

ACTIVE, DONE, HANDED_OFF, CLOSED, OPTED_OUT = "active", "done", "handed_off", "closed", "opted_out"

MAX_MISSES = 3  # messages in a row we could not use before a person takes over
MAX_PINCODE_FAILURES = 2
WINDOW_DAYS = 3  # the TMS accepts today up to today + 3
# The TMS does not define slot hours. We refuse a slot for today only once it is clearly over (IST).
SLOT_OVER = {"morning": 12, "afternoon": 17, "evening": 21}
REMINDER_HOURS = range(9, 20)  # IST
SILENCE = ("no_reply", "book_delivery")  # handed over only because the customer went silent, so an answer wakes the agent up
UNKNOWN = ("write_outcome_unknown", "changed_while_unknown")  # we still have to find out if the courier system saved it
FOUR_DIGITS = re.compile(r"\W*\d{4,5}[a-z]?\W*", re.I)
NAMES_PIN = re.compile("pin|पिन|பின்", re.I)
NAMES_A_PART = re.compile(rf"{HOME.pattern}|{PLACE.pattern}", re.I)
SAYS_STOP = re.compile(r"\bstop\b|unsubscribe|band kar|बंद कर|रोक|நிறுத்", re.I)  # plain on purpose: used only when the reader itself has failed
BARE_NUMBER = re.compile(r"\W*(\d{1,2})\W*(?:ok|okay|pls|please|only)?\W*", re.I)


@dataclass
class Ndr:
    ndr_id: str
    awb: str
    reason_code: str
    brand: str
    city: str
    preferred_language: str | None = None
    contact: str = ""  # who an opt-out covers: this shipment, or the customer's hashed phone
    cod_amount: float = 0  # something the customer can check when they doubt that we are real
    pincode: str = ""  # of the order. A new one in another area brings its own city


@dataclass
class Conversation:
    ndr: Ndr
    language: str = "en"
    state: str = ACTIVE
    expecting: str | None = None  # want, pay, change, day, slot, line1, landmark, pincode, or visit after the promised time
    pending: str | None = None  # action waiting for a yes
    day: dt.date | None = None
    slot: str | None = None
    address: Address = field(default_factory=Address)
    rto_reason: str = ""
    misses: int = 0
    settle_tries: int = 0
    bad_days: int = 0  # days they wanted that cannot be booked
    away: bool = False  # they told us that they are not there now
    pincode_failures: int = 0
    written: str | None = None  # the one TMS action done, or possibly done, for this NDR
    address_saved: bool = False
    wish_after_stop: bool = False  # "no messages, just bring it tomorrow": we are silent, the team sees it
    outcome: str | None = None
    desk_reason: str | None = None  # why a person has to look at this
    reminded: bool = False
    called: bool = False  # the one phone call to a customer who did not reply
    answers_get_lost: bool = False  # demo switch: the courier system saves, but its first answers are lost
    nobody_came: bool = False  # the customer says there was no delivery attempt
    requests: list[str] = field(default_factory=list)  # what the rider should know: read back in the question, sent as the note
    visit: str | None = None  # did the promised parcel come? asked, came, nobody, not_received or unclear
    last_sent_at: dt.datetime | None = None
    language_chosen: bool = False  # from the list in the chat. It stays, whatever language they type in
    last_said: str | None = None  # the name of our last sentence
    messages: list[tuple[str, str]] = field(default_factory=list)  # ("agent" | "customer", text)


class Agent:
    def __init__(self, tms: TmsClient, clock, *, remind_after_minutes: int = 30, handoff_after_minutes: int = 60,
                 opted_out: set | None = None,
                 reader=None, trace=None, allowed_actions=None, languages=None, tone: str = "warm",
                 calls: bool = True, ask_after: bool = False):
        self.tms, self.clock = tms, clock
        self.opted_out = set() if opted_out is None else opted_out  # ours, so it holds when the TMS is down
        self.reader = reader  # reader(text, today, guess) -> Understanding, or None if it cannot tell
        self.trace = trace or (lambda kind, **data: None)
        self.allowed_actions = allowed_actions or (REATTEMPT, ADDRESS, PREPAID, RTO)
        self.languages = languages or LANGUAGES
        self.ask_after = ask_after  # ask once, after the promised time, whether the parcel came
        self.calls = calls  # may we phone a customer who does not reply?
        self.tone = tone  # of the first message: "warm" or "formal"
        self.remind_after = dt.timedelta(minutes=remind_after_minutes)
        self.handoff_after = dt.timedelta(minutes=handoff_after_minutes)

    # --- entry points; each returns the messages to send ---
    def start(self, ndr: Ndr) -> Conversation:
        language = ndr.preferred_language if ndr.preferred_language in self.languages else self.languages[0]
        c = Conversation(ndr, language=language)
        if (ndr.contact or ndr.awb) in self.opted_out:
            c.state, c.outcome = OPTED_OUT, OPT_OUT
            return c
        c.expecting = {"ADDRESS_ISSUE": "line1", "FUTURE_DELIVERY_REQUESTED": "day",
                       "COD_NOT_READY": "pay"}.get(ndr.reason_code, "want")
        self._say(c, f"open_{ndr.reason_code}" if has_template(f"open_{ndr.reason_code}") else "open_CUSTOMER_NOT_REACHABLE")
        return c

    def on_message(self, c: Conversation, text: str, instead: str | None = None) -> list[str]:
        """`instead`: our open question was not what they had in front of them when they wrote this, so a yes does not count for it.
        "person": somebody of the team had written after it. "later": we sent it only after their message.
        """
        sent_before = len(c.messages) + 1
        c.messages.append(("customer", text))
        if not self._silenced(c):
            if not c.language_chosen:
                c.language = detect_language(text, c.language)
            if c.language not in self.languages:
                c.language = self.languages[0]
            u = understand(self._next_to_the_question(c, text), self._today(), c.pending)
            u.yes = u.yes or c.pending is not None and agrees(text, u, c.pending, c.day, c.slot)
            if self.reader and self._may_ask(c, text, u):
                unclear = self._is_unclear(c, text, u)
                if unclear or is_twisted(text, u):
                    guess = self.reader(text, self._today(), unclear)
                    if guess and u.no and guess.intent == c.pending and not (guess.day or guess.slot):
                        guess = None  # a "no" to our question cannot be a yes to it
                    u = with_second_opinion(u, guess, text, unclear)
            self.trace("understood", by=u.by, intent=u.intent, day=u.day, slot=u.slot, yes=u.yes, no=u.no,
                       gave=[part for part, value in vars(u.address).items() if value],  # which parts, never the text
                       nobody_came=u.nobody_came or None, requests=u.requests or None, language=c.language)
            self._handle(c, text, u, instead)
        return [text for _, text in c.messages[sent_before:]]

    def after_our_mistake(self, c: Conversation, text: str) -> list[str]:
        """Our own code failed on this message. The customer gets a person, not silence, and a STOP still counts."""
        sent_before = len(c.messages) + 1
        c.messages.append(("customer", text))
        if not self._silenced(c):
            if SAYS_STOP.search(text):
                self._opt_out(c)
            elif c.state != HANDED_OFF:
                self._hand_off(c, "our_mistake")
        return [text for _, text in c.messages[sent_before:]]

    def tick(self, c: Conversation, waited: bool = False) -> list[str]:
        """Call regularly: one reminder, then one phone call and the team. `waited` skips the clock in a demo."""
        if c.state == OPTED_OUT and c.desk_reason == "opt_out_not_saved":
            self._save_opt_out(c)
        if self._silenced(c):
            return []
        due = self.visit_due(c)
        if due and (waited or due <= self.clock.now()):
            c.visit, c.expecting = "asked", "visit"
            self._say(c, "visit_question", day=c.day, slot=c.slot)
            return [c.messages[-1][1]]
        if c.state != ACTIVE:
            return []
        idle = self.clock.now() - c.last_sent_at
        if not c.reminded and (waited or idle >= self.remind_after and self.clock.now().hour in REMINDER_HOURS):
            c.reminded, before = True, len(c.messages)
            self._forget_a_past_time(c)
            self._say(c, "reminder")
            self._ask(c)  # a "yes" must answer the question the customer can see
            text = "\n".join(text for _, text in c.messages[before:])
            c.messages[before:] = [("agent", text)]
            return [text]
        if c.reminded and (waited or idle >= self.handoff_after):
            c.state, c.desk_reason = HANDED_OFF, "book_delivery" if c.address_saved else "no_reply"
            self._set_outcome(c, "no_reply")
            if self.calls and (waited or self.clock.now().hour in REMINDER_HOURS):
                self.call(c)
        return []

    def _forget_a_past_time(self, c: Conversation) -> None:
        """Before a question comes again: is the time in it over by now? Then we ask for a new one."""
        if c.day and not self._is_bookable(c.day, c.slot):
            if c.pending == REATTEMPT or c.expecting == "slot":
                c.pending, c.expecting = None, "day"
            c.day = c.slot = None

    def speak(self, c: Conversation, language: str) -> list[str]:
        """The customer picked a language from the list. Our open question comes again in it, so a yes still answers what they can read."""
        if self._silenced(c) or language not in self.languages:
            return []
        c.language_chosen, sent = True, len(c.messages)
        if language == c.language:
            return []
        c.language = language
        self.trace("language_chosen", language=language)
        if c.expecting == "visit":
            self._say(c, "visit_question", day=c.day, slot=c.slot)
        elif c.state == ACTIVE:
            self._forget_a_past_time(c)
            self._ask(c)
        return [text for _, text in c.messages[sent:]]

    def call(self, c: Conversation) -> bool:
        """Phone the customer, once per order. An answer simply continues the conversation."""
        if c.called or c.state not in (ACTIVE, HANDED_OFF):
            return False
        c.called = True
        self.trace("phoned")
        return True

    def visit_due(self, c: Conversation) -> dt.datetime | None:
        """When to ask whether the parcel came: once the booked time is over, but never at night. None: do not ask."""
        if not self.ask_after or c.visit or c.state != DONE or c.outcome != REATTEMPT or c.desk_reason:
            return None
        over = dt.datetime.combine(c.day, dt.time(SLOT_OVER[c.slot]), self.clock.now().tzinfo)
        when = max(over, self.clock.now())  # we may be late, after an outage or when a person had the chat
        if when.hour in REMINDER_HOURS:
            return when
        morning = when.replace(hour=REMINDER_HOURS.start, minute=0, second=0, microsecond=0)
        return morning if when.hour < REMINDER_HOURS.start else morning + dt.timedelta(days=1)

    def _visit_answer(self, c: Conversation, text: str, u: Understanding) -> None:
        c.expecting, c.visit = None, read_visit(text, u) or "unclear"
        self.trace("visit", answer=c.visit, day=c.day, slot=c.slot)
        if c.visit == CAME:
            return self._say(c, "visit_came")
        if c.visit == "unclear":
            return self._hand_off(c, "visit_unclear")
        return self._hand_off(c, "promise_broken", "visit_missed")

    def _silenced(self, c: Conversation) -> bool:
        """After STOP, in this chat or in another one about the same order, nothing more is said."""
        if c.state != OPTED_OUT and (c.ndr.contact or c.ndr.awb) in self.opted_out:
            c.state, c.outcome, c.pending, c.desk_reason = OPTED_OUT, OPT_OUT, None, None
        return c.state == OPTED_OUT

    # --- routing ---
    def _handle(self, c: Conversation, text: str, u: Understanding, instead: str | None = None) -> None:
        """In this order: a STOP, an order that is already settled, a fair question, a yes, and then the wish itself."""
        if u.intent == OPT_OUT:
            c.wish_after_stop = u.also_wants
            return self._opt_out(c)
        if c.state == HANDED_OFF:
            if c.desk_reason == "write_outcome_unknown" and self._takes_it_back(c, u):
                c.settle_tries = 0
                return self._hand_off(c, "changed_while_unknown", "outcome_unclear")  # from now on settle() only looks
            if c.desk_reason not in SILENCE:
                return None
            c.state, c.desk_reason = ACTIVE, "book_delivery" if c.address_saved else None  # only silence got us here
        if c.state == DONE:
            return self._after_the_booking(c, text, u)

        intent = self._intent_in_context(c, text, u)
        if c.state == CLOSED:
            if intent in (None, ABUSE, PRICE):
                return None
            c.state = ACTIVE

        if u.sent_otp:
            self._say(c, "no_otp")
        if self._answer_questions(c, u, intent) and intent is None and not (u.yes or u.no):  # a fair question is no miss
            return self._ask(c)
        if u.requests and c.pending in (PREPAID, RTO):  # "yes, call me first" to a return: they want to talk before that
            return self._hand_off(c, "customer_asked")
        if self._requests_change_the_question(c, u, intent):
            c.pending = None
            return self._ask_confirmation(c, REATTEMPT)
        if c.pending and u.yes and instead:  # "later": our question already stands below their yes and waits for the next one
            return self._ask_once_more(c) if instead == "person" else None
        if c.pending and u.yes:
            if c.pending == ADDRESS:  # "yes, and come tomorrow evening"
                c.day, c.slot = u.day or c.day, u.slot or c.slot
            return self._commit(c)
        if intent is None and u.not_ready:  # our question stays open. Asking it again at once would push them
            return None if c.last_said == "take_your_time" else self._say(c, "take_your_time")
        if intent is None and u.yes and c.expecting in ("want", "pay"):
            intent = REATTEMPT if c.expecting == "want" else PREPAID
        if intent is None and c.expecting == "want" and is_no(text):
            intent, u.rto_reason = RTO, "customer does not want it"

        if u.nobody_came and not c.nobody_came:
            c.nobody_came = True
            self._say(c, "nobody_came")
        only_the_rest = c.address.kept and (u.address.pincode or u.address.landmark)  # "no, pincode is 211003"
        if c.pending == ADDRESS and (u.no or only_a_number(text)) and intent in (None, ADDRESS, REATTEMPT) and not only_the_rest:
            fixed = "" if c.address.kept else fix_part(c.address.line1, text)  # we do not repair a line they cannot see: we ask for it
            if line := fixed if fixed is not None else fix_number(c.address.line1, text):
                c.address.line1 = line
                return self._ask_confirmation(c, ADDRESS)
            unclear = u.address.bad_pincode and not NAMES_PIN.search(text)  # "no, it's 1204"
            if fixed == "" or unclear or not u.address and NAMES_A_PART.search(usual(clean(text))):  # one part is wrong, and we cannot tell what it should be
                c.address.line1 = c.address.area = c.address.kept = c.pending = None
                c.expecting = "line1"
                return self._miss(c, None, repeat_question=True)
        c.away = c.away or u.away
        return self._act_on(c, text, u, intent)

    @staticmethod
    def _takes_it_back(c: Conversation, u: Understanding) -> bool:
        """We do not know yet if their wish was saved, and now they write "no wait, I want it". Then their yes no longer stands."""
        if u.no or c.written in (ADDRESS, PREPAID) and u.intent == REATTEMPT:  # "and come tomorrow" only adds to a new address
            return u.no
        return u.intent in (REATTEMPT, ADDRESS, PREPAID, RTO) and (u.intent != c.written or u.day not in (None, c.day) or u.slot not in (None, c.slot))

    def _requests_change_the_question(self, c: Conversation, u: Understanding, intent: str | None) -> bool:
        """"Call me first", "not with the guard": what the rider is told is part of what they say yes to."""
        asked = c.requests
        c.requests = [code for code in asked if code not in u.refused] + [code for code in u.requests if code not in asked]
        if c.pending == REATTEMPT and (c.requests != asked or u.refused and u.no):
            u.yes = False  # the question has changed, so their yes does not cover it yet
            if intent in (None, REATTEMPT) and not (u.no and not u.refused or u.day or u.slot):
                return True
        if u.no and c.pending == REATTEMPT and intent is None:
            c.requests = []  # a plain "no" to a question that names them takes them back; "no, on Thursday" is about the day
        return False

    def _act_on(self, c: Conversation, text: str, u: Understanding, intent: str | None) -> None:
        """The next step for the one thing they want."""
        if intent == REATTEMPT:
            return self._deliver_again(c, text, u)
        if intent == ADDRESS:
            return self._new_address(c, text, u)
        if intent == PREPAID:
            return self._ask_confirmation(c, PREPAID)
        if intent == RTO:
            c.rto_reason = u.rto_reason or "customer does not want it"
            return self._ask_confirmation(c, RTO)
        if intent == HUMAN:
            return self._hand_off(c, "customer_asked")
        if intent == WHO:
            return self._miss(c, None if u.sent_otp else self._who(c), repeat_question=True)
        if intent == ABUSE:
            c.state, c.pending = CLOSED, None
            self._set_outcome(c, "close_politely")
            return self._say(c, "close_politely")
        if intent == PRICE:
            c.pending = None
            self._set_outcome(c, "no_promise")
            return self._miss(c, "no_promise")
        return self._nothing_clear(c, text, u)

    def _deliver_again(self, c: Conversation, text: str, u: Understanding) -> None:
        """Put together the day and the time from what we knew and what they say now. Then the address, if it is not settled."""
        address_fine = ADDRESS_FINE.search(usual(clean(text)))
        if u.somebody_there and not (u.day or u.slot or u.requests or u.nobody_came):
            self._say(c, "thats_fine")
        if c.away and u.by_name and u.day == self._today():  # "back on Sunday", "Monday then" is not today
            u.day += dt.timedelta(days=7)
        if u.not_then:  # "not tomorrow", "not in the morning"
            c.day, c.slot = (None if one in u.not_then else one for one in (c.day, c.slot))
        elif u.no and not (u.day or u.slot or u.nobody_came):  # "I won't be home then" rules out what was proposed
            c.day = c.slot = None
        c.day, c.slot = u.day or c.day, u.slot or c.slot
        if c.pending == ADDRESS and u.no and not address_fine:  # "no, it's wrong, come tomorrow"
            c.address, c.pending, c.expecting = Address(), None, "line1"
            return self._miss(c, None, repeat_question=True)
        if u.too_far and self._cannot_come(c):
            return None
        if u.any_time and not (c.day and c.slot):
            self._first_free(c, u.not_then)
        if not address_fine and (c.pending == ADDRESS and not u.no
                or c.expecting in ("landmark", "pincode") and c.address or c.expecting == "line1" and not c.misses):
            known = c.day and self._is_bookable(c.day, c.slot)  # first the address, or the parcel goes to the old one. The day is remembered
            return self._miss(c, "first_address" if known else None, repeat_question=True)
        return self._continue_reattempt(c)

    def _new_address(self, c: Conversation, text: str, u: Understanding) -> None:
        if c.address_saved:  # it is in the courier system already, and we write it only once
            return self._hand_off(c, "change_after_done")
        if u.day:  # "tomorrow evening, and my address is now ...": remember it for the booking that follows
            c.day, c.slot = u.day, u.slot or c.slot
        if c.pending == ADDRESS and u.no and u.address.line1 and only_numbers(u.address.line1):
            u.address.line1 = c.address.line1 = None  # "no, the flat is 5" is not a whole address line: ask for it
        return self._continue_address(c, u.address)

    def _nothing_clear(self, c: Conversation, text: str, u: Understanding) -> None:
        """A plain "no", a hello, thanks, or something we do not understand. Our open question comes again."""
        if (c.pending or c.expecting == "pay") and u.no:
            c.pending = c.day = c.slot = None
            c.expecting = "change"
            c.address = c.address if c.address_saved else Address()
            return self._miss(c, "ask_change")
        if u.greets or u.complains:
            return self._miss(c, "hello" if u.greets else "sorry", repeat_question=True)
        if c.expecting and _is_thanks(text, u):  # "ok", while we wait for an answer
            return self._miss(c, None, repeat_question=True)
        self._set_outcome(c, "redirect")
        said_it_already = c.misses > 0 and (c.pending or c.expecting)  # the same sentence twice in a row sounds like a wall
        return self._miss(c, None if said_it_already else "redirect", repeat_question=True)

    def _after_the_booking(self, c: Conversation, text: str, u: Understanding) -> None:
        """Thanks need no answer and a question gets one. Every change goes to a person."""
        if c.expecting == "visit" or self.ask_after and c.outcome == REATTEMPT and has_it(text):
            return self._visit_answer(c, text, u)
        if _is_thanks(text, u):
            return None
        asks = u.asks or u.asks_when or u.greets or u.intent == WHO or ASKS_STATUS.search(usual(clean(text)))
        if c.outcome == REATTEMPT and asks and self._is_bookable(c.day, c.slot) and not (u.nobody_came or u.no or u.day or u.slot):
            if u.sent_otp or u.intent == WHO:
                self._say(c, "no_otp" if u.sent_otp else self._who(c))
            self._answer_questions(c, u, u.intent)
            return self._say(c, "booked_for", day=c.day, slot=c.slot)  # only before the promised time is over
        return self._hand_off(c, "change_after_done")

    def _answer_questions(self, c: Conversation, u: Understanding, intent: str | None) -> bool:
        """How much, what time, may I open it first: each has one honest sentence."""
        names = [name for name in u.asks if name != "amount" or c.ndr.cod_amount and intent != PRICE]
        for name in names:
            self._say(c, name)
        return bool(names)

    def _who(self, c: Conversation) -> str:
        return "who_we_are_amount" if c.ndr.cod_amount else "who_we_are"

    def _intent_in_context(self, c: Conversation, text: str, u: Understanding) -> str | None:
        """A bare "evening" or "SBI ATM" only means something next to the question just asked."""
        if c.expecting == "pay" and ONLINE.fullmatch(usual(clean(text))):
            return PREPAID
        if c.pending == RTO and u.intent == RTO and CHANGED_MIND.search(usual(clean(text))):  # they no longer want to send it back
            return None
        in_address = c.expecting in ("line1", "landmark", "pincode") or c.pending == ADDRESS
        if in_address and u.intent in (None, ADDRESS, REATTEMPT) and u.address:
            return ADDRESS
        if c.expecting == "line1" and (NO_NUMBER.search(clean(text)) or _is_village(text, u)):
            return ADDRESS
        if c.expecting == "landmark" and u.intent is None and not begins_with_yes(text) and not (u.yes or u.no or QUESTION.search(clean(text)) or TALKING.search(usual(clean(text)))) and len(text.split()) <= 8:
            u.address.landmark = clean(text).strip(" .।")
            return ADDRESS
        if u.intent is None and u.address.pincode and not c.address_saved:  # nobody sends a pincode for another reason
            return ADDRESS
        if c.address_saved and u.intent == ADDRESS and not u.address:  # "same address, tomorrow morning"
            return REATTEMPT if u.day or u.slot else None
        if u.intent is None and (u.day or u.slot) and (c.pending == REATTEMPT or c.expecting in ("day", "slot")):
            return REATTEMPT
        return u.intent

    def _may_ask(self, c: Conversation, text: str, u: Understanding) -> bool:
        """Never while an address is being given, and never about a yes."""
        if c.state not in (ACTIVE, HANDED_OFF) or c.expecting in ("line1", "landmark", "pincode"):
            return False
        if u.address.landmark or u.address.pincode:
            return False
        return not (c.pending and begins_with_yes(text)) and not u.yes  # "yes, thanks a lot": ask again rather than change the subject

    def _is_unclear(self, c: Conversation, text: str, u: Understanding) -> bool:
        """Worth a second look?"""
        if not self._may_ask(c, text, u):
            return False
        if u.greets or _is_thanks(text, u) or is_no(text) and (c.pending or c.expecting in ("want", "pay")):
            return False
        if c.pending and u.no and len(text.split()) <= 2:  # "wrong", "galat hai"
            return False
        if (u.asks or u.not_ready) and len(text.split()) <= 8:  # a short question or "wait" is clear enough
            return False
        return self._intent_in_context(c, text, u) is None

    def _next_to_the_question(self, c: Conversation, text: str) -> str:
        """"24" means a date when we asked for the day, and an hour when we asked for the time. "Early" takes the first free one."""
        if c.expecting in ("day", "slot") and (m := BARE_NUMBER.fullmatch(text)):
            return f"{m[1]} {'ko' if c.expecting == 'day' else 'baje'}"
        if c.expecting in ("day", "slot") and SOON.fullmatch(usual(clean(text))):
            return "any time"
        if c.expecting == "line1" and FOUR_DIGITS.fullmatch(text):  # to "your house number?" this is no pincode
            return f"house no {text}"
        return text

    # --- re-attempt ---
    def _today(self) -> dt.date:
        return self.clock.now().date()

    def _is_bookable(self, day: dt.date, slot: str | None) -> bool:
        today = self._today()
        if not today <= day <= today + dt.timedelta(days=WINDOW_DAYS) or day.weekday() == 6:
            return False
        latest = SLOT_OVER[slot or "evening"]
        return day != today or self.clock.now().hour < latest

    def _first_free(self, c: Conversation, not_then: set) -> None:
        """"Any time is fine": propose the first part of the day that is free. They still have to say yes."""
        if not c.day and c.expecting == "day":
            days = (self._today() + dt.timedelta(days=i) for i in range(1, WINDOW_DAYS + 1))
            c.day = next((day for day in days if self._is_bookable(day, None) and day not in not_then), None)
        if c.day and not c.slot:
            c.slot = next((slot for slot in SLOT_OVER if self._is_bookable(c.day, slot) and slot not in not_then), None)

    def _cannot_come(self, c: Conversation) -> bool:
        """Says so. True after the third day that does not work: then a person looks for one with them."""
        c.day, c.bad_days = None, c.bad_days + 1
        if c.bad_days >= MAX_MISSES:
            self._hand_off(c, "no_day_fits")
            return True
        self._say(c, "day_unavailable")
        return False

    def _continue_reattempt(self, c: Conversation) -> None:
        c.pending = None
        if c.day and c.day.weekday() == 6 and self._today() <= c.day <= self._today() + dt.timedelta(days=WINDOW_DAYS):
            near = (c.day + dt.timedelta(days=1), c.day - dt.timedelta(days=1))
            c.day = next((d for d in near if self._is_bookable(d, c.slot)), None)
            if c.day:
                self._say(c, "sunday", day=c.day)
        if c.day and not self._is_bookable(c.day, c.slot) and self._cannot_come(c):
            return None
        if c.day and c.slot:
            return self._ask_confirmation(c, REATTEMPT)
        c.misses, c.expecting = 0, "slot" if c.day else "day"
        self._ask(c)

    # --- address ---
    def _continue_address(self, c: Conversation, new: Address) -> None:
        c.pending = None
        if c.address.line1 and new.extra:  # "4th floor" does not replace the flat
            c.address.line1 += "" if new.extra.lower() in c.address.line1.lower() else f", {new.extra}"
        else:
            c.address.line1 = new.line1 or c.address.line1
        if new.same and not c.address.line1:
            c.address.line1 = c.address.kept = self._house_on_the_order(c)
        c.address.area = new.area or c.address.area
        c.address.digipin = new.digipin or c.address.digipin
        asked_before = c.misses or c.address.digipin or c.address.landmark or c.address.pincode
        if not c.address.line1 and asked_before and c.expecting == "line1":
            c.address.line1 = c.address.area  # no house number even when asked for it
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
        missing = next((part for part, have in (("line1", c.address.line1), ("landmark", c.address.landmark_line),
                                                ("pincode", c.address.pincode)) if not have), None)
        if missing is None:
            return self._ask_confirmation(c, ADDRESS)
        # Asking for the same thing twice running is not progress.
        c.misses = c.misses + 1 if missing == c.expecting and not (new.landmark or new.pincode or new.digipin) else 0  # but a pincode sent early is
        if c.misses >= MAX_MISSES:
            return self._hand_off(c, "not_understood")
        c.expecting = missing
        self._ask(c)

    def _house_on_the_order(self, c: Conversation) -> str | None:
        """Their house and street as the courier has them. None when there is no house number, or no answer: then we ask."""
        try:
            line = (self.tms.shipment(c.ndr.awb).get("address") or {}).get("line1") or ""
        except TmsError:
            return None
        return line if re.search(r"\d", line) else None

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
        if action not in self.allowed_actions:
            return self._hand_off(c, f"brand_does_not_allow:{action}")
        c.pending, c.expecting = action, None
        self._ask(c)

    def _commit(self, c: Conversation) -> None:
        action = c.pending
        too_late = action == REATTEMPT and not self._is_bookable(c.day, c.slot)
        if too_late and not self.was_saved(c, action):
            return self._continue_reattempt(c)
        ndr = c.ndr
        c.pending, c.written = None, action
        try:
            if too_late:  # but it stands there already: saved a moment before our server died
                result = {}
            elif action == REATTEMPT:
                if self.tms.settled_otherwise(ndr.awb, c.day.isoformat(), c.slot):
                    raise TmsConflict("ALREADY_DONE_DIFFERENTLY")
                result = self.tms.reattempt(ndr.ndr_id, ndr.awb, c.day.isoformat(), c.slot,
                                            note=courier_note(c.requests, c.nobody_came))
            elif action == ADDRESS:
                a = c.address
                result = self.tms.update_address(ndr.ndr_id, ndr.awb, {
                    "line1": a.line1, "landmark": a.landmark_line, "city": self._city(c), "pincode": a.pincode})
            elif action == PREPAID:
                result = self.tms.switch_to_prepaid(ndr.ndr_id, ndr.awb)
            else:
                result = self.tms.return_to_origin(ndr.ndr_id, ndr.awb, c.rto_reason)
        except TmsOptedOut:
            c.written, c.state, c.outcome = None, OPTED_OUT, OPT_OUT
            self.opted_out.add(ndr.contact or ndr.awb)
            return None
        except TmsRejected as e:
            c.written = None
            if e.code in ("BAD_PINCODE", "NOT_SERVICEABLE"):
                message = "bad_pincode" if e.code == "BAD_PINCODE" else "not_serviceable"
                return self._pincode_failed(c, message, c.address.pincode)
            return self._hand_off(c, f"tms_rejected:{e.code}", "outcome_unclear")
        except TmsConflict:
            return self._hand_off(c, "already_done_differently", "outcome_unclear")
        except TmsError:
            return self._hand_off(c, "write_outcome_unknown", "outcome_unclear")
        if action == PREPAID and not result.get("payment_link"):
            return self._hand_off(c, "no_payment_link", "outcome_unclear")

        c.state, c.outcome = DONE, action
        # Neither an address fix nor a prepaid switch books a delivery in the TMS.
        c.desk_reason = "book_delivery" if action in (ADDRESS, PREPAID) else None
        self._say(c, f"done_{action}", day=c.day, slot=c.slot, link=result.get("payment_link"))
        if action == ADDRESS:
            c.state, c.address_saved = ACTIVE, True
            self._continue_reattempt(c)

    def _ask_once_more(self, c: Conversation) -> None:
        """This yes may answer a person of the team, so nothing is written and our question comes again.

        A return cannot be undone. There we start over with "do you still want your order?".
        """
        self._forget_a_past_time(c)
        action, c.pending = c.pending, None
        if action in (None, RTO):
            c.expecting = c.expecting or "want"
            return self._ask(c)
        self._ask_confirmation(c, action)

    def _city(self, c: Conversation) -> str:
        return city_for(c.address.pincode, c.ndr.city, c.ndr.pincode)

    def _opt_out(self, c: Conversation) -> None:
        c.state, c.outcome, c.pending = OPTED_OUT, OPT_OUT, None
        self.opted_out.add(c.ndr.contact or c.ndr.awb)
        self._save_opt_out(c)
        self._say(c, "opt_out")

    def _save_opt_out(self, c: Conversation) -> None:
        try:
            self.tms.opt_out(c.ndr.ndr_id, c.ndr.awb)
        except TmsOptedOut:
            pass
        except TmsError:
            c.settle_tries += 1
            c.desk_reason = "opt_out_not_saved"  # tick() tries again; we stay silent either way
            return
        c.desk_reason = "wish_after_stop" if c.wish_after_stop else None

    def settle(self, c: Conversation) -> list[str]:
        """Finish a write whose outcome was unknown. Safe to repeat, because the key is the same."""
        action = c.written
        if self._silenced(c) or c.desk_reason not in UNKNOWN:
            return []
        if c.desk_reason == "changed_while_unknown":
            return self._after_a_change_of_mind(c)
        if action == REATTEMPT and not self._is_bookable(c.day, c.slot):
            if self.was_saved(c):  # it was saved. Its time is over, so we only ask later if it came
                c.state, c.outcome, c.desk_reason = DONE, action, None
            else:
                c.settle_tries += 1  # too late to send again; after a few rounds a person may close it
            return []
        before, sent = copy.deepcopy(c), len(c.messages)
        c.state, c.desk_reason, c.pending = ACTIVE, None, action
        self._commit(c)
        if c.desk_reason == "write_outcome_unknown":  # still no answer: say nothing twice
            c.__dict__.update(before.__dict__)
            c.settle_tries += 1
            return []
        return [text for _, text in c.messages[sent:]]

    def _after_a_change_of_mind(self, c: Conversation) -> list[str]:
        """Their first wish may be saved, but they no longer want it. We send nothing and only look. It is there: the team changes it. It is not: we start over."""
        saved = self.was_saved(c)
        if saved is None:
            c.settle_tries += 1
        elif saved:
            c.outcome, c.desk_reason = c.written, "change_after_done"
        else:
            c.state, c.desk_reason, c.written, c.day, c.slot, c.misses, c.expecting = ACTIVE, None, None, None, None, 0, "want"
            self._ask(c)
            return [c.messages[-1][1]]
        return []

    def was_saved(self, c: Conversation, action: str | None = None) -> bool | None:
        """Does the courier system have the booking or the return whose answer never reached us? None: we cannot tell."""
        action = action or c.written
        if action not in (REATTEMPT, RTO):
            return None  # an address or a payment link: a person looks
        when = (c.day.isoformat(), c.slot) if action == REATTEMPT else ()
        return self.tms.was_saved(c.ndr.ndr_id, c.ndr.awb, action, *when)

    # --- talking ---
    def _ask(self, c: Conversation) -> None:
        if c.pending:
            a, city = c.address, self._city(c)
            if c.pending == REATTEMPT and c.requests:
                return self._say(c, "confirm_reattempt_with", day=c.day, slot=c.slot, requests=c.requests)
            self._say(c, f"confirm_{c.pending}", day=c.day, slot=c.slot,
                      line1=house_line(a.line1, a.kept, c.language), landmark=a.landmark_line,
                      pincode=a.pincode if not a.pincode or city == c.ndr.city else f"{city} {a.pincode}")
        elif c.expecting == "slot":
            self._say(c, "ask_slot", day=c.day)
        elif c.expecting == "day":
            days = [self._today() + dt.timedelta(days=i) for i in range(WINDOW_DAYS + 1)]
            self._say(c, "ask_day", last=[d for d in days if d.weekday() != 6][-1])
        elif c.expecting in ("line1", "landmark", "pincode"):
            has_more = c.expecting == "line1" and (c.address.landmark or c.address.pincode)
            self._say(c, "still_line1" if has_more else f"ask_{c.expecting}")
        elif question := {"want": "ask_want", "pay": "ask_cod", "change": "ask_change"}.get(c.expecting):
            self._say(c, question)

    def _miss(self, c: Conversation, message: str | None, repeat_question: bool = False) -> None:
        c.misses += 1
        if c.misses >= MAX_MISSES:
            return self._hand_off(c, "not_understood")
        if message:
            self._say(c, message)
        if repeat_question:
            self._ask(c)

    def _hand_off(self, c: Conversation, reason: str, message: str = "handoff") -> None:
        c.state, c.desk_reason, c.pending = HANDED_OFF, reason, None
        self.trace("handed_to_desk", reason=reason)
        self._say(c, message)

    def _set_outcome(self, c: Conversation, outcome: str) -> None:
        if not c.address_saved:  # a saved address stays the result unless a booking follows
            c.outcome = outcome

    def _say(self, c: Conversation, name: str, **values) -> None:
        self.trace("said", template=name)
        c.last_said = name
        today = self._today() if name in ("ask_slot", "confirm_reattempt", "confirm_reattempt_with") else None  # "(tomorrow)" next to the date
        c.messages.append(("agent", render(name, c.language, self.tone, today, brand=c.ndr.brand, amount=c.ndr.cod_amount, **values)))
        c.last_sent_at = self.clock.now()


def _is_village(text: str, u: Understanding) -> bool:
    """A place without a house number, such as "Ram Nagar gaon, Sasaram"."""
    return bool(u.address.area and u.intent is None and PLACE.search(clean(text)) and not QUESTION.search(clean(text)))


WISHES = rx(r"good (?:night|day|morning|evening|afternoon)|(?:happy|merry) (?:new year|christmas|xmas|holidays|diwali|pongal)|(?:have a )?(?:nice|good|great) (?:day|evening|one)|god bless(?: you)?|take care|see you|शुभ (?:रात्रि|दिन)", "இனிய ")
THANKS = YES_WORDS | YES_FILLER | set("bro yaar da pa dear boss madam mam uncle aunty didi beta thambi team welcome bye tata nice super awesome cool same to accha acha achha भाई अच्छा ப்ரோ அண்ணா அண்ணே அக்கா தம்பி சார் மேடம்".split())


def _is_thanks(text: str, u: Understanding) -> bool:
    """Thanks, a wish or a smile: nothing to do, and nothing to answer."""
    text = WISHES.sub(" ", FRIENDLY.sub(" ", usual(clean(text))))
    return u.yes or all(word in THANKS for word in re.sub(r"[.,!।]", " ", text.lower()).split())
