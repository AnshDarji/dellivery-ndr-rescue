import pytest
from fastapi.testclient import TestClient

from ndr_agent.api import create_app
from ndr_agent.config import Settings
from ndr_agent.service import Service


@pytest.fixture
def app(tmp_path, clock, fake):
    fake.shipments.clear()
    fake.add_ndr("AWB9", language="hi")
    settings = Settings(database_url=f"sqlite:///{tmp_path}/t.db", eval_hooks=True)
    return create_app(Service(settings, clock=clock, transport=fake.transport), background=False)


@pytest.fixture
def web(app):
    return TestClient(app)


@pytest.fixture
def desk(web):
    assert web.post("/api/login", json={"username": "ops", "password": "ops"}).status_code == 200
    return web


def test_judges_hooks_have_exactly_the_agreed_shape(web, fake):
    started = web.post("/api/eval/conversations", json={"awb": "AWB9", "tms_api_key": "their-key"}).json()
    assert set(started) == {"conversation_id", "messages"} and set(started["messages"][0]) == {"text"}
    url = f"/api/eval/conversations/{started['conversation_id']}/messages"
    assert "?" in web.post(url, json={"text": "कल सुबह भेज दीजिए"}).json()["messages"][0]["text"]
    fake.script = ["500-applied"]  # the response to a successful write is lost
    assert list(web.post(url, json={"text": "हाँ, सही है"}).json()) == ["messages"]
    assert fake.events("AWB9") == ["REATTEMPT_SCHEDULED"]
    assert web.post(url, json={"text": "STOP"}).json()["messages"] and web.post(url, json={"text": "yes"}).json() == {"messages": []}


def test_hooks_answer_clearly_when_something_is_wrong(web, fake):
    assert web.post("/api/eval/conversations", json={"awb": "NOPE", "tms_api_key": "k"}).status_code == 404
    assert web.post("/api/eval/conversations/none/messages", json={"text": "hi"}).status_code == 404
    fake.script = ["500"] * 5
    assert web.post("/api/eval/conversations", json={"awb": "AWB9", "tms_api_key": "k"}).status_code == 503


def test_hooks_are_off_unless_switched_on(tmp_path, clock, fake):
    settings = Settings(database_url=f"sqlite:///{tmp_path}/off.db")
    web = TestClient(create_app(Service(settings, clock=clock, transport=fake.transport), background=False))
    assert web.post("/api/eval/conversations", json={"awb": "AWB9", "tms_api_key": "k"}).status_code in (404, 405)


@pytest.mark.parametrize("path", ["/api/conversations", "/api/counts", "/api/metrics", "/api/conversations/x", "/api/conversations/x/tms"])
def test_console_needs_a_login(web, path):
    assert web.get(path).status_code == 401
    web.cookies.set("session", "9999999999.forged")
    assert web.get(path).status_code == 401


def test_demo_chat_to_takeover_and_back(desk):
    chat = desk.post("/api/demo/start", json={"reason_code": "COD_NOT_READY", "language": "ta"}).json()["chat"]
    desk.post(f"/api/chat/{chat}", json={"text": "HELP"})
    waiting = desk.get("/api/conversations?state=desk").json()
    assert [w["id"] for w in waiting] == [chat] and waiting[0]["desk_reason"] == "customer_asked"
    desk.post(f"/api/conversations/{chat}/takeover")
    assert desk.post(f"/api/chat/{chat}", json={"text": "நாளை காலை"}).json() == {"messages": []}
    desk.post(f"/api/conversations/{chat}/reply", json={"text": "வணக்கம்"})
    assert desk.get(f"/api/chat/{chat}").json()["messages"][-1]["from"] == "ops"
    desk.post(f"/api/conversations/{chat}/handback")
    assert desk.post(f"/api/chat/{chat}", json={"text": "நாளை காலை"}).json()["messages"]


def test_conversation_view_explains_each_step_without_personal_data(desk):
    chat = desk.post("/api/demo/start", json={"reason_code": "CUSTOMER_NOT_REACHABLE", "language": "en"}).json()["chat"]
    desk.post(f"/api/chat/{chat}", json={"text": "tomorrow morning"})
    desk.post(f"/api/chat/{chat}", json={"text": "yes"})
    view = desk.get(f"/api/conversations/{chat}")
    kinds = [s["kind"] for s in view.json()["steps"]]
    assert kinds[0] == "delivery_failed" and "understood" in kinds and "tms_write" in kinds
    assert "9876543210" not in view.text and "Test Customer" not in view.text
    assert [e["event"] for e in desk.get(f"/api/conversations/{chat}/tms").json()["timeline"]] == ["DELIVERY_FAILED", "REATTEMPT_SCHEDULED"]
    public = desk.get(f"/api/chat/{chat}").json()
    assert (public["outcome"], public["slot"]) == ("reattempt", "morning") and len(public["steps"]) == len(kinds)
    assert desk.get("/api/counts").json() == {"": 1, "desk": 0, "active": 0, "done": 1, "rupees_waiting": 0}
    numbers = desk.get("/api/metrics").json()
    assert (numbers["contacted"], numbers["rescued"], numbers["double_bookings"]) == (1, 1, 0)
    assert numbers["where"] == {"rescued": 1, "returned": 0, "waiting": 0, "stopped": 0, "desk": 0, "other": 0}
    assert sum(c["chats"] for c in numbers["by_city"]) == 1 and len(numbers["days"]) == 7
    assert (numbers["days"][-1]["contacted"], numbers["days"][-1]["rescued"]) == (1, 1)


def test_every_chat_is_counted_in_exactly_one_place(desk):
    for texts in (["HELP"], ["STOP"], ["I don't want it, take it back", "yes"], [], ["tomorrow morning", "yes"], ["tomorrow morning", "yes", "actually evening please"]):
        chat = desk.post("/api/demo/start", json={"reason_code": "CUSTOMER_NOT_REACHABLE", "language": "en"}).json()["chat"]
        for text in texts:
            desk.post(f"/api/chat/{chat}", json={"text": text})
    numbers = desk.get("/api/metrics").json()
    assert numbers["where"] == {"rescued": 2, "returned": 1, "waiting": 1, "stopped": 1, "desk": 1, "other": 0}
    assert sum(numbers["where"].values()) == numbers["contacted"]


def test_the_failure_test_gives_the_same_answer_every_time(web):
    first = web.post("/api/lab", json={"failure_rate": 0.3}).json()
    assert first == web.post("/api/lab", json={"failure_rate": 0.3}).json()
    assert (first["simple"]["booked_twice"], first["ours"]["booked_twice"]) == (17, 0)


def test_an_order_that_still_needs_a_delivery_waits_for_the_team_until_finished(desk):
    chat = desk.post("/api/demo/start", json={"reason_code": "COD_NOT_READY", "language": "en"}).json()["chat"]
    desk.post(f"/api/chat/{chat}", json={"text": "I will pay online"})
    desk.post(f"/api/chat/{chat}", json={"text": "yes"})
    ids = lambda state: [r["id"] for r in desk.get(f"/api/conversations?state={state}").json()]  # noqa: E731
    assert (ids("desk"), ids("done")) == ([chat], [])
    counts = desk.get("/api/counts").json()
    assert (counts["desk"], counts["done"]) == (1, 0)
    assert desk.post(f"/api/conversations/{chat}/finish").status_code == 200
    assert (ids("desk"), ids("done")) == ([], [chat])


def test_search_finds_an_order_by_number_city_or_shop(desk):
    chat = desk.post("/api/demo/start", json={"reason_code": "COD_NOT_READY", "language": "en"}).json()["chat"]
    row = desk.get(f"/api/conversations/{chat}").json()
    for words in (row["awb"].lower(), row["city"].lower(), row["brand"][:4].lower()):
        assert [r["id"] for r in desk.get("/api/conversations", params={"search": words}).json()] == [chat]
    assert desk.get("/api/conversations", params={"search": "%"}).json() == []


def test_signing_out_closes_the_console(desk):
    desk.post("/api/logout")
    assert desk.get("/api/counts").status_code == 401
