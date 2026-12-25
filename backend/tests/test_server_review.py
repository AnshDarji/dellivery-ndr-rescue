"""An outside AI traced twelve bugs through the server, line by line. Each one is played here."""

import copy
import dataclasses
import datetime as dt
import threading
import time

import pytest
from sqlalchemy import select
from test_answers import play
from test_service import begin, row, service, settings  # noqa: F401

from ndr_agent import db, engine
from ndr_agent import service as service_module
from ndr_agent.clock import IST, FakeClock
from ndr_agent.engine import Agent, Ndr
from ndr_agent.fake_tms import FakeTms
from ndr_agent.messages import render
from ndr_agent.privacy import mask
from ndr_agent.service import NotAllowed
from ndr_agent.tms import TmsClient, TmsUnavailable
from ndr_agent.understand import REATTEMPT, Understanding, is_opt_out, understand, with_second_opinion

MONDAY = dt.date(2026, 12, 21)


def test_1_a_worker_that_lost_its_turn_stops(service, monkeypatch):  # noqa: F811
    cid, calls, really = begin(service), [], Agent.on_message

    def slow(agent, c, text, instead=None):  # while we work, our turn runs out and somebody else takes the chat
        calls.append(text)
        if len(calls) > 3:
            raise RuntimeError("it goes round and round")
        with service.session() as s:
            s.get(db.ConversationRow, cid).lease = "somebody else"
            s.commit()
        return really(agent, c, text, instead)
    monkeypatch.setattr(Agent, "on_message", slow)
    monkeypatch.setattr(Agent, "tick", lambda *a, **k: calls.append("tick") or [])
    service.receive(cid, "tomorrow morning")
    assert calls == ["tomorrow morning"]


def test_2_two_messages_at_once_get_one_answer_each(service, monkeypatch):  # noqa: F811
    cid, inside, go_on, answers = begin(service), threading.Event(), threading.Event(), {}
    really = engine.understand

    def slow(*a):
        inside.set()
        go_on.wait(5)
        return really(*a)
    monkeypatch.setattr(engine, "understand", slow)
    first = threading.Thread(target=lambda: answers.update(first=service.receive(cid, "tomorrow")))
    second = threading.Thread(target=lambda: answers.update(second=service.receive(cid, "evening")))
    first.start()
    assert inside.wait(5)
    second.start()
    for _ in range(100):  # until the second message is saved, too
        with service.session() as s:
            if len(s.scalars(select(db.MessageRow).where(db.MessageRow.sender == "customer")).all()) == 2:
                break
        time.sleep(0.02)
    go_on.set()
    first.join(10)
    second.join(10)
    assert len(answers["first"]) == len(answers["second"]) == 1 and answers["first"] != answers["second"], answers


def test_2b_no_answer_is_lost_or_doubled_when_messages_race(service):  # noqa: F811
    for _ in range(12):
        cid, together, answers = begin(service), threading.Barrier(3), []

        def send(text, cid=cid, together=together, answers=answers):
            together.wait()
            answers.extend(service.receive(cid, text))
        senders = [threading.Thread(target=send, args=[text]) for text in ("tomorrow", "evening", "call me first")]
        [t.start() for t in senders]
        [t.join(20) for t in senders]
        with service.session() as s:
            said = s.scalars(select(db.MessageRow.text).where(db.MessageRow.conversation_id == cid, db.MessageRow.reply_to.is_not(None))).all()
        assert sorted(answers) == sorted(said) and len(said) >= 3


def test_2c_what_a_crash_left_over_is_answered_with_the_next_message(service):  # noqa: F811
    cid = begin(service)
    with service.session() as s:
        s.add(db.MessageRow(conversation_id=cid, sender="customer", text="tomorrow", at=service.now(), handled=False))
        s.commit()
    assert len(service.receive(cid, "evening")) == 2


def test_3_a_new_wish_next_to_a_yes_is_read_back_first():
    says, fake = play("book", "en", "Yes, tomorrow evening, leave it with the guard")
    assert says == ["confirm_reattempt_with"] and fake.events("A1") == []
    assert play("book", "en", "Yes, tomorrow evening, leave it with the guard", "yes")[1].last_note == "Customer asks: give it to the security guard"


def test_4_a_refused_wish_is_taken_out_and_the_question_comes_again():
    two = ("call before coming", "leave it with a neighbour")
    for way, no_neighbour in (("en", "yes, but don't leave it with the neighbour"), ("tanglish", "aama, pakkathu veetla kudukka vendam")):
        says, fake = play("book", way, *(two if way == "en" else ("varathuku munnadi call pannunga", "pakkathu veetla kudunga")), no_neighbour)
        assert says == ["confirm_reattempt_with"] and fake.events("A1") == [], way
    assert play("book", "tanglish", "varathuku munnadi call pannunga", "pakkathu veetla kudunga", "aama, pakkathu veetla kudukka vendam", "aama")[1].last_note == "Customer asks: call before coming"
    assert play("book", "en", *two, "no, don't leave it with the neighbour")[0] == ["confirm_reattempt_with"]
    assert play("book", "en", two[0], "yes, no need to call")[0] == ["confirm_reattempt"]
    assert play("book", "hinglish", "aane se pehle call karna", "padosi ko de dena", "nahi, padosi ko mat dena", "haan")[1].last_note == "Customer asks: call before coming"
    assert play("book", "en", "yes, no need to call")[0] == ["done_reattempt"]  # nothing they agreed to has changed


@pytest.mark.parametrize("silent", ["pause", "person"])
def test_5_hold_on_is_no_stop_while_the_agent_is_silent(service, silent):  # noqa: F811
    cid = begin(service)
    service.receive(cid, "tomorrow morning")
    service.pause(True) if silent == "pause" else service.set_mode(cid, "human")
    assert service.receive(cid, "roko") == [] and row(service, cid).data["pending"] == "reattempt"


@pytest.mark.parametrize("why", [NotAllowed("paused in the middle"), OSError("the server died")])
def test_6_an_order_that_was_saved_but_not_written_to_is_written_to_later(service, fake, monkeypatch, why):  # noqa: F811
    fake.shipments.clear()
    fake.add_ndr("NEW2")  # its number puts it in the agent's group
    really = service.start
    monkeypatch.setattr(service, "start", lambda *a, **k: (_ for _ in ()).throw(why))
    try:
        service.poll()
    except (NotAllowed, OSError):
        pass
    monkeypatch.setattr(service, "start", really)
    assert service.poll() == 1 and service.poll() == 0


WISHES = {
    "neighbour": ["leave it with a neighbour", "give it to any neighbour", "padosi ko de dena", "padosi ko de do na", "पड़ोसी को दे दो ना", "pakkathu veetla kudunga", "பக்கத்து வீட்டுல குடுங்க"],
    "guard": ["leave it with a guard", "guard ko de do na bhai", "गार्ड को दे देना", "security kitta kudunga"]}
REFUSED = {
    "neighbour": ["don't leave it with a neighbour", "padosi ko mat dena", "padosi ke yahan mat chhodna", "पड़ोसी के पास मत छोड़ना", "pakkathu veetla kudukatheenga", "பக்கத்து வீட்டுல குடுக்காதீங்க"],
    "guard": ["please don't give it to the security guard", "guard ko nahi dena hai", "गार्ड को मत देना", "watchman kitta kodukka vendam"],
    "call_first": ["no need to call", "call karne ki zarurat nahi", "call mat karna, seedha aa jao", "phone panna vendam, naalaikku vaanga"]}


@pytest.mark.parametrize("code, text, wished", [(code, text, table is WISHES) for table in (WISHES, REFUSED) for code, texts in table.items() for text in texts])
def test_4b_a_wish_and_its_opposite_are_told_apart(code, text, wished):
    u = understand(text, MONDAY)
    assert (u.requests, u.refused) == (([code], []) if wished else ([], [code]))


@pytest.mark.parametrize("text, stop", [("no need to call", False), ("no need to call me sir", False), ("no need to call me again", True), ("don't call me", True), ("stop calling me", True), ("phone mat karo", True)])
def test_4c_no_need_is_polite_and_do_not_is_a_demand(text, stop):
    assert is_opt_out(text) == is_opt_out(text, REATTEMPT) == stop


def test_7_an_old_answer_is_not_the_truth_of_today(service, fake):  # noqa: F811
    cid = begin(service)
    for text in ("tomorrow morning", "yes"):
        service.receive(cid, text)
    service.correct_booking(cid, MONDAY + dt.timedelta(days=2), "evening", "wrong day")
    again = begin(service)  # a second chat about the same order wants what stood there before
    replies = [service.receive(again, text) for text in ("tomorrow morning", "yes")][-1]
    assert not any("booked for Tuesday" in reply for reply in replies), replies
    assert row(service, again).desk_reason == "already_done_differently"


def test_7b_the_team_can_correct_a_booking_from_any_chat_about_the_order(service, fake):  # noqa: F811
    for day in (2, 3):
        cid = begin(service)
        for text in ("tomorrow morning" if day == 2 else "Wednesday evening", "yes"):
            service.receive(cid, text)
        service.correct_booking(cid, MONDAY + dt.timedelta(days=day), "evening", "asked by phone")
    assert fake.events("AWB9") == ["REATTEMPT_SCHEDULED"] * 3 and row(service, cid).data["day"] == "2026-12-24"


def test_8_our_records_say_confirmed_too(service, clock, fake):  # noqa: F811
    clock.advance(119 * 60)  # 11:59
    cid = begin(service)
    service.receive(cid, "today morning")
    fake.script = ["500-applied"] + ["500"] * 20
    service.receive(cid, "yes")
    fake.script = []
    clock.advance(3600)
    service.run_due()
    with service.session() as s:
        assert [w.status for w in s.scalars(select(db.WriteRow))] == ["confirmed"]
    assert (row(service, cid).state, row(service, cid).desk_reason) == (engine.DONE, None)


def at_1159():
    clock = FakeClock(dt.datetime(2026, 12, 21, 11, 59, tzinfo=IST))
    fake = FakeTms(clock)
    fake.add_ndr("A1")
    agent = Agent(TmsClient("https://tms", "k", "t", clock=clock, transport=fake.transport), clock)
    c = agent.start(Ndr("N1", "A1", "CUSTOMER_NOT_REACHABLE", "Wakefit", "Pune", "en"))
    agent.on_message(c, "today morning")
    return clock, fake, agent, c


def test_8a_a_crash_just_before_noon_does_not_deny_the_booking():
    clock, fake, agent, c = at_1159()
    agent.on_message(copy.deepcopy(c), "yes")  # saved at the courier, and then our server dies
    clock.advance(120)
    assert agent.on_message(c, "yes") == [render("done_reattempt", "en", day=MONDAY, slot="morning")]
    assert fake.events("A1") == ["REATTEMPT_SCHEDULED"]


def test_8b_a_lost_answer_just_before_noon_is_still_cleared_up():
    clock, fake, agent, c = at_1159()
    fake.script = ["500-applied"] + ["500"] * 20
    agent.on_message(c, "yes")
    assert c.desk_reason == "write_outcome_unknown"
    fake.script = []
    clock.advance(3600)
    assert agent.settle(c) == []  # "booked for this morning" makes no sense any more; whether it came is asked later
    assert (c.state, c.outcome, c.desk_reason) == (engine.DONE, "reattempt", None) and fake.events("A1") == ["REATTEMPT_SCHEDULED"]


def test_8c_a_yes_that_really_comes_too_late_books_nothing():
    clock, fake, agent, c = at_1159()
    clock.advance(120)
    assert agent.on_message(c, "yes")[0] == render("day_unavailable", "en") and fake.events("A1") == []


class ServerDied(BaseException):
    pass


def test_13_a_booking_stays_a_booking_when_the_chat_is_handed_back(service, fake):  # noqa: F811
    cid = begin(service)
    for text in ("tomorrow morning", "yes", "let me talk to a person"):
        service.receive(cid, text)
    service.set_mode(cid, "human")
    service.set_mode(cid, "agent")
    assert (row(service, cid).state, row(service, cid).outcome) == (engine.DONE, "reattempt")
    assert "booked for Tuesday" in service.receive(cid, "when will it come?")[-1]


def test_14_a_booking_that_was_on_its_way_when_our_server_died_is_told_to_the_person_who_took_over(service, fake, monkeypatch):  # noqa: F811
    cid = begin(service)
    service.receive(cid, "tomorrow morning")
    monkeypatch.setattr(service, "_store", lambda *a: (_ for _ in ()).throw(ServerDied()))
    with pytest.raises(ServerDied):
        service.receive(cid, "yes")
    monkeypatch.undo()
    with service.session() as s:  # what the dead server left behind: the write had no answer yet
        s.scalars(select(db.WriteRow)).one().status = "sending"
        s.commit()
    service.after_restart()
    service.set_mode(cid, "human")
    replies = service.receive(cid, "hello?")
    assert ["booked for Tuesday" in reply for reply in replies] == [True] and row(service, cid).outcome == "reattempt"
    assert service.receive(cid, "thanks, and one more thing") == [] and fake.events("AWB9") == ["REATTEMPT_SCHEDULED"]


def test_14b_handing_back_does_not_end_the_search_for_a_lost_booking(service, clock, fake):  # noqa: F811
    cid = begin(service)
    service.receive(cid, "tomorrow morning")
    fake.script = ["500-applied"] + ["500"] * 20
    service.receive(cid, "yes")
    fake.script = []
    service.set_mode(cid, "human")
    service.set_mode(cid, "agent")
    assert row(service, cid).desk_reason == "write_outcome_unknown"
    clock.advance(150)
    service.run_due()
    assert (row(service, cid).state, row(service, cid).outcome) == (engine.DONE, "reattempt")


def test_15_an_empty_ok_to_a_question_is_asked_again(service, fake):  # noqa: F811
    fake.script = ["empty"]
    cid = begin(service)
    service.receive(cid, "my address is wrong")
    fake.script = ["empty"]
    assert "411021" in service.receive(cid, "Flat 4, 12 MG Road, near the temple, 411021")[-1]  # not "we do not deliver there"
    fake.script = ["empty"] * 5
    with pytest.raises(TmsUnavailable):
        begin(service)


def test_16_a_booking_that_became_a_return_since_goes_to_a_person(service, fake):  # noqa: F811
    first, second, third = begin(service), begin(service), begin(service)
    for cid, wish in ((first, "tomorrow morning"), (second, "I want to return it"), (third, "tomorrow morning")):
        replies = service.receive(cid, wish) + service.receive(cid, "yes")  # the third is told at once, and then we are silent
    assert row(service, third).desk_reason == "already_done_differently" and not any("booked for" in reply for reply in replies)
    assert fake.events("AWB9") == ["REATTEMPT_SCHEDULED", "RTO_CONFIRMED"]


def test_9a_nobody_writes_without_their_turn(service, monkeypatch):  # noqa: F811
    cid = begin(service)
    with service.session() as s:
        busy = s.get(db.ConversationRow, cid)
        busy.lease, busy.lease_until = "a slow worker", service.now() + dt.timedelta(hours=1)
        s.commit()
    monkeypatch.setattr(service_module, "LEASE_SECONDS", 0.2)
    for step in (lambda: service.set_mode(cid, "human"), lambda: service.skip_the_wait(cid)):
        with pytest.raises(NotAllowed):
            step()
    with service.session() as s:
        assert row(service, cid).mode == "agent" and len(s.scalars(select(db.MessageRow)).all()) == 1  # only the opening


def test_9b_a_stop_that_arrives_while_the_desk_waits_for_its_turn_counts(service, monkeypatch):  # noqa: F811
    cid, really = begin(service), service._take_lease
    service.set_mode(cid, "human")

    def with_a_stop(*a, **k):
        with service.session() as s:
            order = s.get(db.NdrRow, (row(service, cid).tenant_id, row(service, cid).ndr_id))
            s.merge(db.OptOutRow(contact=order.contact, at=service.now()))
            s.commit()
        return really(*a, **k)
    monkeypatch.setattr(service, "_take_lease", with_a_stop)
    with pytest.raises(NotAllowed):
        service.desk_reply(cid, "Hello, we will come tomorrow.")


def test_10_the_second_reader_adds_to_the_rules_and_takes_nothing_away():
    rules = Understanding(asks=["amount"], away=True, complains=True, somebody_there=True, requests=["guard"], refuses=True)
    both = with_second_opinion(rules, Understanding(intent=REATTEMPT, slot="morning", by="llm"), "x", True)
    assert (both.intent, both.slot, both.by) == (REATTEMPT, "morning", "llm")
    kept = ("asks", "away", "complains", "somebody_there", "requests")
    assert dataclasses.asdict(both) | {} and all(getattr(both, name) == getattr(rules, name) for name in kept)


def test_10b_monday_is_not_today_either_when_the_ai_read_it():
    from ndr_agent.reader import to_understanding
    clock = FakeClock(dt.datetime(2026, 12, 21, 10, tzinfo=IST))
    fake = FakeTms(clock)
    fake.add_ndr("A1")
    said = {"meaning": "wants_delivery", "day": "monday", "time": "morning", "sure": True}
    agent = Agent(TmsClient("https://tms", "k", "t", clock=clock, transport=fake.transport), clock, reader=lambda text, today, unclear: to_understanding(said, today))
    c = agent.start(Ndr("N1", "A1", "CUSTOMER_NOT_REACHABLE", "Wakefit", "Pune", "en"))
    agent.on_message(c, "I am out of town")
    replies = agent.on_message(c, "I will be back on Sunday so please send my parcel on Monday morning")
    assert replies[0] == render("day_unavailable", "en"), replies


@pytest.mark.parametrize("text, today, day", [
    ("deliver next week Wednesday morning", MONDAY, 30), ("agle hafte budhwar subah", MONDAY, 30), ("अगले हफ्ते बुधवार सुबह", MONDAY, 30), ("adutha vaaram budhan kaalai", MONDAY, 30),
    ("Wednesday next week", MONDAY, 30), ("next week monday", MONDAY, 28), ("next week Monday", dt.date(2026, 12, 26), 28), ("Wednesday morning", MONDAY, 23), ("next Monday", MONDAY, 28)])
def test_11_a_day_of_next_week_is_not_this_week(text, today, day):
    assert understand(text, today).day == dt.date(2026, 12, day)


@pytest.mark.parametrize("text, private, gone, stays", [
    ("Kulkarni will take the parcel tomorrow, drop it at prestige whitefield enclave bangalore instead", [], ["kulkarni", "prestige", "whitefield", "enclave"], ["tomorrow", "instead"]),
    ("Please call me on nine eight seven and six five four and three two one zero", [], ["nine", "eight", "six", "five", "three"], ["call me"]),
    ("come in one or two days, two parcels", [], [], ["one or two days", "two parcels"]),
    ("hold on, anuppunga", ["Anu", "Old address"], [], ["hold on, anuppunga"]), ("Anu is at home", ["Anu"], ["Anu"], ["at home"]),
    ("Customer here, mrkulkarni and Anuji know", ["Customer Kulkarni Anu", "12 Main Office Road"], ["customer", "kulkarni", "anu"], ["here", "know"]),
    ("main office mein hoon", ["Anu", "12 Main Office Road, Kothrud"], [], ["main office mein hoon"])])
def test_12_what_the_ai_company_sees(text, private, gone, stays):
    seen = mask(text, private)
    assert not [word for word in gone if word.lower() in seen.lower()] and all(part in seen for part in stays), seen
