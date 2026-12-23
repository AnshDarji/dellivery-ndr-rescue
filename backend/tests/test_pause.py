"""One switch stops the agent for the whole team: no messages, no calls, no bookings. STOP still works."""

import dataclasses

import pytest
from fastapi.testclient import TestClient
from test_service import begin, service, settings  # noqa: F401

from ndr_agent import db
from ndr_agent.api import create_app
from ndr_agent.service import NotAllowed, Service


def said(service, chat):  # noqa: F811
    with service.session() as s:
        return [(m.sender, m.text) for m in s.query(db.MessageRow).filter_by(conversation_id=chat).order_by(db.MessageRow.id)]


def test_a_yes_during_a_pause_books_nothing_until_it_ends(service, fake, clock):  # noqa: F811
    chat = begin(service)
    service.receive(chat, "tomorrow morning")
    service.pause(True)
    assert service.receive(chat, "yes") == [] and fake.events("AWB9") == []
    clock.advance(120)
    service.run_due()
    assert fake.events("AWB9") == []
    service.pause(False)
    service.run_due()
    assert fake.events("AWB9") == ["REATTEMPT_SCHEDULED"] and "Done" in said(service, chat)[-1][1]


def test_stop_works_during_a_pause_even_behind_a_waiting_message(service, fake, clock):  # noqa: F811
    chat = begin(service)
    service.receive(chat, "tomorrow morning")
    service.pause(True)
    service.receive(chat, "yes")
    assert len(service.receive(chat, "STOP")) == 1 and fake.events("AWB9") == ["CUSTOMER_OPTED_OUT"]
    service.pause(False)
    clock.advance(120)
    service.run_due()
    assert fake.events("AWB9") == ["CUSTOMER_OPTED_OUT"] and said(service, chat)[-1][0] == "agent"
    assert [who for who, _ in said(service, chat)].count("agent") == 3  # opener, question, one goodbye


def test_nobody_is_contacted_reminded_or_called_during_a_pause(service, fake, clock):  # noqa: F811
    chat = begin(service)
    service.pause(True)
    fake.add_ndr("AWB10")
    assert service.poll() == 0
    clock.advance(3 * 3600)
    service.run_due()
    assert len(said(service, chat)) == 1
    with pytest.raises(NotAllowed):
        service.skip_the_wait(chat)
    service.pause(False)
    service.run_due()
    assert len(said(service, chat)) == 2


def test_a_new_failed_delivery_is_not_forgotten_after_a_pause(service, fake):  # noqa: F811
    service.pause(True)
    for n in range(20, 30):
        fake.add_ndr(f"AWB{n}")
    service.poll()
    service.pause(False)
    assert service.poll() > 0


def test_a_person_can_take_over_and_answer_during_a_pause(service):  # noqa: F811
    chat = begin(service)
    service.pause(True)
    service.receive(chat, "is anybody there?")
    service.set_mode(chat, "human")
    service.desk_reply(chat, "Yes, how can I help?")
    service.receive(chat, "send it tomorrow")
    service.pause(False)
    service.run_due()
    assert [who for who, _ in said(service, chat)] == ["agent", "customer", "ops", "customer"]


def test_a_restart_does_not_end_a_pause(service, settings, clock, fake):  # noqa: F811
    service.pause(True)
    assert Service(settings, clock=clock, transport=fake.transport).paused(service.home_tenant)


def test_the_judges_tests_go_on_and_a_forgotten_pause_ends_on_the_test_site(settings, clock, fake):  # noqa: F811
    fake.shipments.clear()
    fake.add_ndr("AWB9")
    service = Service(dataclasses.replace(settings, eval_hooks=True), clock=clock, transport=fake.transport)  # noqa: F811
    web = TestClient(create_app(service, background=False))
    assert web.post("/api/pause", json={"on": True}).status_code == 401
    web.post("/api/login", json={"username": "ops", "password": "ops"})
    assert web.post("/api/pause", json={"on": True}).json()["paused"] is True
    refused = web.post("/api/demo/start", json={"reason_code": "CUSTOMER_NOT_REACHABLE", "language": "en"})
    assert refused.status_code == 409 and "paused" in refused.json()["detail"]
    chat = web.post("/api/eval/conversations", json={"awb": "AWB9", "tms_api_key": service.settings.tms_api_key}).json()["conversation_id"]
    for text in ("tomorrow morning", "yes"):
        web.post(f"/api/eval/conversations/{chat}/messages", json={"text": text})
    assert fake.events("AWB9") == ["REATTEMPT_SCHEDULED"]
    clock.advance(16 * 60)
    assert web.get("/api/pause").json() == {"paused": False, "until": None, "waiting": []}


def test_the_team_sees_who_wrote_during_a_pause(service, clock):  # noqa: F811
    chat = begin(service)
    service.pause(True)
    service.receive(chat, "hello?")
    web = TestClient(create_app(service, background=False))
    web.post("/api/login", json={"username": "ops", "password": "ops"})
    assert web.get("/api/pause").json() == {"paused": True, "until": None, "waiting": [chat]}
    assert web.get(f"/api/chat/{chat}").json()["paused"] is True
