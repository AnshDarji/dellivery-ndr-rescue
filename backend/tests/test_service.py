"""Crashes, duplicates, several workers, and the desk. Runs on SQLite, or on Postgres with TEST_DATABASE_URL."""

import datetime as dt
import json
import os
import threading

import httpx
import pytest
from sqlalchemy import create_engine, select, text

from ndr_agent import db, metrics
from ndr_agent.config import Settings
from ndr_agent.reader import Reader
from ndr_agent.service import NotAllowed, Service

SECRET = "test-secret"


def fresh_database(tmp_path) -> str:
    url = os.environ.get("TEST_DATABASE_URL")
    if url:
        with db.connect(url)() as s:
            for table in reversed(db.Base.metadata.sorted_tables):
                s.execute(text(f"delete from {table.name}"))
            s.commit()
    return url or f"sqlite:///{tmp_path}/test.db"


@pytest.fixture
def settings(tmp_path):
    return Settings(database_url=fresh_database(tmp_path), secret_key=SECRET, auto_contact_hours=24)


@pytest.fixture
def service(settings, clock, fake):
    fake.shipments.clear()
    fake.add_ndr("AWB9")
    return Service(settings, clock=clock, transport=fake.transport)


def begin(service, awb="AWB9"):
    return service.start_by_awb(service.home_tenant, awb, "web")[0]


def row(service, conversation_id):
    with service.session() as s:
        return s.get(db.ConversationRow, conversation_id)


def test_a_rescue_survives_a_restart(service, settings, clock, fake):
    cid = begin(service)
    service.receive(cid, "tomorrow morning")
    again = Service(settings, clock=clock, transport=fake.transport)
    assert "booked" in again.receive(cid, "yes")[0]
    assert fake.events("AWB9") == ["REATTEMPT_SCHEDULED"] and row(again, cid).outcome == "reattempt"


def test_same_browser_message_twice_is_handled_once(service, fake):
    cid = begin(service)
    service.receive(cid, "tomorrow morning")
    assert service.receive(cid, "yes", client_id="m1") and service.receive(cid, "yes", client_id="m1") == []
    assert fake.events("AWB9") == ["REATTEMPT_SCHEDULED"]


def test_crash_after_the_tms_write_is_finished_later_without_a_second_booking(service, clock, fake, monkeypatch):
    cid = begin(service)
    service.receive(cid, "tomorrow morning")
    store = service._store
    monkeypatch.setattr(service, "_store", lambda *a: (_ for _ in ()).throw(RuntimeError("server died")))
    with pytest.raises(RuntimeError):
        service.receive(cid, "yes")
    assert fake.events("AWB9") == ["REATTEMPT_SCHEDULED"] and row(service, cid).state == "active"
    monkeypatch.setattr(service, "_store", store)
    clock.advance(301)
    service.run_due()
    assert fake.events("AWB9") == ["REATTEMPT_SCHEDULED"] and row(service, cid).state == "done"


def test_after_a_crash_the_customer_is_answered_at_once(service, fake, monkeypatch):
    cid = begin(service)
    service.receive(cid, "tomorrow morning")
    store, free = service._store, service._free
    monkeypatch.setattr(service, "_store", lambda *a: (_ for _ in ()).throw(RuntimeError("server died")))
    monkeypatch.setattr(service, "_free", lambda lease: None)  # a dead server frees nothing
    with pytest.raises(RuntimeError):
        service.receive(cid, "yes")
    monkeypatch.setattr(service, "_store", store)
    monkeypatch.setattr(service, "_free", free)
    service.after_restart()
    replies = service.receive(cid, "yes")  # they send it again, and hear the answer to the first one
    assert len(replies) == 1 and "booked" in replies[0]
    assert fake.events("AWB9") == ["REATTEMPT_SCHEDULED"]


def test_many_workers_book_once(service, fake):
    cid = begin(service)
    service.receive(cid, "tomorrow morning")
    threads = [threading.Thread(target=service.receive, args=(cid, "yes")) for _ in range(6)]
    [t.start() for t in threads]
    [t.join() for t in threads]
    assert fake.events("AWB9") == ["REATTEMPT_SCHEDULED"]


def test_unknown_write_is_settled_and_the_customer_told(service, clock, fake):
    cid = begin(service)
    service.receive(cid, "tomorrow morning")
    fake.script = ["500"] * 30
    assert "isn't confirmed" in service.receive(cid, "yes")[0]
    clock.advance(180)
    service.run_due()
    fake.script = []
    clock.advance(180)
    service.run_due()
    with service.session() as s:
        texts = list(s.scalars(select(db.MessageRow.text).order_by(db.MessageRow.id)))
    assert "booked" in texts[-1] and sum("isn't confirmed" in t for t in texts) == 1
    assert fake.events("AWB9") == ["REATTEMPT_SCHEDULED"]


def test_stop_is_remembered_for_the_next_conversation(service):
    service.receive(begin(service), "STOP")
    assert service.start_by_awb(service.home_tenant, "AWB9", "web")[1] == []


def test_reminder_then_desk(service, clock):
    cid = begin(service)
    for _ in range(3):
        clock.advance(61 * 60)
        service.run_due()
    assert (row(service, cid).state, row(service, cid).desk_reason) == ("handed_off", "no_reply")


def test_polling_contacts_new_ndrs_once_and_keeps_a_holdout(service, fake):
    fake.add_ndr("OLD", attempted_at="2026-12-19T10:00:00Z")
    fake.shipments.pop("AWB9")
    for i in range(60):
        fake.add_ndr(f"NEW{i}")
    first, second = service.poll(), service.poll()
    with service.session() as s:
        groups = [r.group for r in s.scalars(select(db.NdrRow))]
    assert groups.count("backlog") == 1
    assert first + groups.count("holdout") == 60 and second == 0 and 4 <= groups.count("holdout") <= 22


def test_takeover_silences_the_agent_but_not_stop(service, fake):
    cid = begin(service)
    service.set_mode(cid, "human")
    assert service.receive(cid, "tomorrow morning") == []
    service.desk_reply(cid, "Hello, this is the desk")
    assert len(service.receive(cid, "STOP")) == 1 and fake.shipments["AWB9"]["opted_out"]
    with pytest.raises(NotAllowed):
        service.desk_reply(cid, "one more thing")


def test_hand_back_lets_the_agent_continue(service, fake):
    cid = begin(service)
    service.receive(cid, "HELP")
    service.set_mode(cid, "human")
    service.set_mode(cid, "agent")
    service.receive(cid, "tomorrow morning")
    service.receive(cid, "yes")
    assert fake.events("AWB9") == ["REATTEMPT_SCHEDULED"]


def test_desk_changes_a_booking_when_the_customer_asks_after_it_was_saved(service, fake):
    cid = begin(service)
    for message in ("tomorrow morning", "yes", "actually evening please"):
        service.receive(cid, message)
    with service.session() as s:
        assert s.get(db.ConversationRow, cid).desk_reason == "change_after_done"
    service.correct_booking(cid, dt.date(2026, 12, 22), "evening", "customer asked for the evening")
    with service.session() as s:
        row = s.get(db.ConversationRow, cid)
        assert (row.state, row.desk_reason, row.data["slot"]) == ("done", None, "evening")
    assert fake.events("AWB9").count("REATTEMPT_SCHEDULED") == 2  # the agent's one, and the desk's replacement on purpose
    service.receive(cid, "STOP")
    with pytest.raises(NotAllowed):
        service.correct_booking(cid, dt.date(2026, 12, 23), "evening", "after STOP nobody writes")


def test_desk_corrects_a_wrong_booking_once_and_on_record(service, fake):
    cid = begin(service)
    with pytest.raises(NotAllowed):
        service.correct_booking(cid, dt.date(2026, 12, 23), "evening", "x")
    service.receive(cid, "tomorrow morning")
    service.receive(cid, "yes")
    service.correct_booking(cid, dt.date(2026, 12, 23), "evening", "customer meant Wednesday")
    assert fake.shipments["AWB9"]["next_attempt"] == {"date": "2026-12-23", "slot": "evening"}
    with service.session() as s:
        event = s.scalars(select(db.EventRow).where(db.EventRow.kind == "booking_corrected")).one()
    assert event.data["old_day"] == "2026-12-22" and event.data["why"] == "customer meant Wednesday"


def test_llm_sees_only_masked_text_and_cannot_say_yes(settings, clock, fake):
    seen = []

    def llm(request):
        seen.append(json.loads(request.content)["messages"][1]["content"])
        answer = {"meaning": "wants_delivery", "day": "tomorrow", "time": "evening", "sure": True}
        return httpx.Response(200, json={"choices": [{"message": {"content": json.dumps(answer)}}],
                                         "usage": {"prompt_tokens": 400, "completion_tokens": 30}})
    fake.add_ndr("AWB9")
    settings = Settings(**{**settings.__dict__, "groq_api_key": "k"})
    service = Service(settings, clock=clock, transport=fake.transport, reader=Reader(settings, httpx.MockTransport(llm)))
    cid = begin(service)
    replies = service.receive(cid, "Customer here from Gandhi Nagar, my no 98765 43210, drop it once office gets over")
    assert "Tuesday, 22 Dec" in replies[0] and fake.events("AWB9") == []
    assert not any(word in seen[0] for word in ("Customer", "Gandhi", "98765", "43210"))
    with service.session() as s:
        stored = json.dumps([e.data for e in s.scalars(select(db.EventRow))])
        assert s.scalars(select(db.LlmCallRow)).one().rupees > 0
    assert "Gandhi" not in stored and "98765" not in stored


def test_llm_failure_only_means_asking_again(settings, clock, fake):
    fake.add_ndr("AWB9")
    settings = Settings(**{**settings.__dict__, "groq_api_key": "k"})
    reader = Reader(settings, httpx.MockTransport(lambda r: httpx.Response(500)))
    service = Service(settings, clock=clock, transport=fake.transport, reader=reader)
    assert "only help with your Wakefit delivery" in service.receive(begin(service), "blah blah thing")[0]


def test_personal_data_is_not_stored_in_the_clear(service):
    begin(service)
    with service.session() as s:
        ndr, tenant = s.scalars(select(db.NdrRow)).one(), s.scalars(select(db.Tenant)).one()
    stored = " ".join(str(v) for v in {**vars(ndr), **vars(tenant)}.values())
    assert "9876543210" not in stored and "Test Customer" not in stored and tenant.key != "local"


def test_one_broken_conversation_does_not_stop_the_others(service, clock, fake, monkeypatch):
    fake.add_ndr("AWB8")
    broken, fine = begin(service), begin(service, "AWB8")
    work = service.work_on
    monkeypatch.setattr(service, "work_on", lambda cid, wait=True: 1 / 0 if cid == broken else work(cid, wait))
    clock.advance(31 * 60)
    service.run_due()
    assert row(service, fine).data["reminded"] and not row(service, broken).data["reminded"]
    assert row(service, broken).next_check > clock.now()  # tried again later, not in a tight loop


def test_polling_waits_for_a_busy_tms_instead_of_starting_over(service, clock, fake):
    for i in range(130):
        fake.add_ndr(f"N{i}")
    fake.rate_limit = 1  # someone else is using almost the whole limit
    service.poll()
    with service.session() as s:
        assert len(s.scalars(select(db.NdrRow)).all()) == 131


def test_the_team_can_finish_an_order_and_hears_from_the_customer_again(service, fake):
    cid = begin(service)
    with pytest.raises(NotAllowed):  # the agent is still working on it
        service.finish(cid)
    service.receive(cid, "HELP")
    service.finish(cid)
    with service.session() as s:
        row = s.get(db.ConversationRow, cid)
        assert (row.state, row.mode, row.outcome, row.desk_reason) == ("done", "agent", "by_team", None)
    service.receive(cid, "tomorrow morning")
    with service.session() as s:
        assert s.get(db.ConversationRow, cid).state == "handed_off"  # back to the team, and nothing was booked
    assert fake.events("AWB9") == []


def test_finishing_keeps_stop_and_never_hides_an_unknown_booking(service, fake):
    cid = begin(service)
    service.receive(cid, "tomorrow morning")
    fake.script = ["500"] * 50
    service.receive(cid, "yes")
    with pytest.raises(NotAllowed):  # we do not know yet if the courier saved it
        service.finish(cid)
    fake.script = []
    service.receive(cid, "STOP")
    service.set_mode(cid, "human")
    service.finish(cid)
    with service.session() as s:
        row = s.get(db.ConversationRow, cid)
        assert (row.state, row.mode, row.outcome) == ("opted_out", "agent", "opt_out")
    assert service.receive(cid, "hello") == []


def test_anything_like_an_address_never_goes_to_an_ai_company(service, monkeypatch):
    seen = []
    monkeypatch.setattr(type(service.reader), "ready", property(lambda self: True))
    monkeypatch.setattr(service.reader, "read", lambda text, today, private=(): (seen.append(text), (None, None))[1])
    cid = begin(service)
    for words in ("reduce 50 rs", "12 Rose Street something", "blah blah"):
        service.receive(cid, words)
    assert seen == ["blah blah"]


def test_without_an_ai_the_agent_still_reads_a_message_the_rules_miss(service, fake):
    cid = begin(service)
    replies = service.receive(cid, "no idea who orderd this")
    assert "send this order back" in replies[-1] and fake.events("AWB9") == []
    with service.session() as s:
        kinds = [e.kind for e in s.scalars(select(db.EventRow).where(db.EventRow.conversation_id == cid))]
    assert "looks_like" in kinds and "asked_ai" not in kinds


def test_the_team_sees_that_nobody_came(service):
    cid = begin(service)
    service.receive(cid, "nobody came, I was home")
    with service.session() as s:
        assert s.get(db.ConversationRow, cid).data["nobody_came"] is True
    assert metrics.compute(service.session, service.now())["nobody_came"] == 1


def test_no_request_ever_needs_two_database_connections(tmp_path, clock, fake):
    """A request that holds one connection and waits for another can freeze the whole site on a busy day."""
    fake.add_ndr("AWB9")
    service = Service(Settings(database_url=fresh_database(tmp_path), secret_key=SECRET), clock=clock, transport=fake.transport)
    old = service.session.kw["bind"]
    service.session.configure(bind=create_engine(old.url, pool_size=1, max_overflow=0, pool_timeout=1))
    chat = begin(service)
    for message in ("tomorrow morning", "yes"):
        service._clients.clear()  # as after a restart: the courier client must be made again
        service.receive(chat, message)
    service._clients.clear()
    service.correct_booking(chat, dt.date(2026, 12, 23), "evening", "customer called")
    assert fake.events("AWB9").count("REATTEMPT_SCHEDULED") == 2  # the agent's, and the desk's correction on purpose
