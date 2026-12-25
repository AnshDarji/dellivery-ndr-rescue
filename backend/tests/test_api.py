import threading
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from ndr_agent import db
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
    assert desk.get("/api/counts").json() == {"desk": 0, "silent": 0, "active": 0, "done": 1, "tests": 0, "rupees_waiting": 0, "late": 0, "oldest": None}
    numbers = desk.get("/api/metrics").json()
    assert (numbers["contacted"], numbers["rescued"], numbers["double_bookings"]) == (1, 1, 0)
    assert numbers["where"] == {"rescued": 1, "returned": 0, "waiting": 0, "stopped": 0, "desk": 0, "silent": 0, "other": 0}
    assert sum(c["chats"] for c in numbers["by_city"]) == 1 and len(numbers["days"]) == 7
    assert (numbers["days"][-1]["contacted"], numbers["days"][-1]["rescued"]) == (1, 1)


def test_every_chat_is_counted_in_exactly_one_place(desk):
    for texts in (["HELP"], ["STOP"], ["I don't want it, take it back", "yes"], [], ["tomorrow morning", "yes"], ["tomorrow morning", "yes", "actually evening please"]):
        chat = desk.post("/api/demo/start", json={"reason_code": "CUSTOMER_NOT_REACHABLE", "language": "en"}).json()["chat"]
        for text in texts:
            desk.post(f"/api/chat/{chat}", json={"text": text})
    numbers = desk.get("/api/metrics").json()
    assert numbers["where"] == {"rescued": 2, "returned": 1, "waiting": 1, "stopped": 1, "desk": 1, "silent": 0, "other": 0}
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


def test_chats_of_the_judges_have_their_own_list_and_today_and_orders_agree(desk, app):
    service = app.state.service
    mine = desk.post("/api/demo/start", json={"reason_code": "CUSTOMER_NOT_REACHABLE", "language": "en"}).json()["chat"]
    test, _ = service.start_by_awb(service.home_tenant, "AWB9", "eval")
    for chat in (mine, test):
        service.receive(chat, "HELP")
    ids = lambda **q: [r["id"] for r in desk.get("/api/conversations", params=q).json()]  # noqa: E731
    counts = desk.get("/api/counts").json()
    assert (counts["desk"], counts["tests"]) == (1, 1) == (sum(c["need"] for c in desk.get("/api/overview").json()["cities"]), 1)
    assert (ids(state="desk"), ids(state="tests"), ids(state="")) == ([mine], [test], [mine])
    assert ids(search="AWB9") == [test]  # somebody who looks for their own order finds it


def test_somebody_who_never_answered_is_not_the_same_as_somebody_who_waits(desk, app):
    service = app.state.service
    asks, silent = (desk.post("/api/demo/start", json={"reason_code": "CUSTOMER_NOT_REACHABLE", "language": "en"}).json()["chat"] for _ in range(2))
    service.receive(asks, "HELP")
    service.receive(silent, "wait")  # one word, and then nothing more: the parts must still add up
    with service.session() as s:
        row = s.get(db.ConversationRow, silent)
        row.state, row.desk_reason = "handed_off", "no_reply"
        s.commit()
    ids = lambda state: [r["id"] for r in desk.get("/api/conversations", params={"state": state}).json()]  # noqa: E731
    counts, overview, numbers = (desk.get(f"/api/{name}").json() for name in ("counts", "overview", "metrics"))
    assert (ids("desk"), ids("silent")) == ([asks], [silent]) and (counts["desk"], counts["silent"]) == (1, 1)
    assert [(c["need"], c["silent"]) for c in overview["cities"]] == [(1, 1)]
    assert overview["flow"] == {"CUSTOMER_NOT_REACHABLE": {"desk": 1, "silent": 1}}
    assert (numbers["contacted"], numbers["answered"], numbers["where"]["desk"], numbers["where"]["silent"]) == (2, 1, 1, 1)
    assert numbers["by_reason"] == [{"name": "CUSTOMER_NOT_REACHABLE", "chats": 1, "rescued": 0}]  # of those who answered
    desk.post(f"/api/conversations/{silent}/takeover")  # now a person has it
    assert ids("silent") == [] and set(ids("desk")) == {asks, silent}


def test_an_order_shows_the_rules_of_its_brand(desk):
    chat = desk.post("/api/demo/start", json={"reason_code": "CUSTOMER_NOT_REACHABLE", "language": "en"}).json()["chat"]
    rules = desk.get(f"/api/conversations/{chat}").json()["rules"]
    assert rules["tone"] == "warm" and "rto" in rules["actions"] and rules["calls"] is True


def test_a_link_checker_gets_an_answer_and_pages_travel_small(web):
    assert web.head("/health").status_code == 200
    if (Path(__file__).parents[2] / "frontend/dist").exists():
        assert web.head("/").status_code == 200 and web.head("/proof").status_code == 200
    answer = web.get("/api/quality", headers={"Accept-Encoding": "gzip"})
    assert answer.headers.get("content-encoding") == "gzip"
    assert "no-store" in answer.headers["Cache-Control"]


def test_search_finds_an_order_by_number_city_or_shop(desk):
    chat = desk.post("/api/demo/start", json={"reason_code": "COD_NOT_READY", "language": "en"}).json()["chat"]
    row = desk.get(f"/api/conversations/{chat}").json()
    for words in (row["awb"].lower(), row["city"].lower(), row["brand"][:4].lower()):
        assert [r["id"] for r in desk.get("/api/conversations", params={"search": words}).json()] == [chat]
    assert desk.get("/api/conversations", params={"search": "%"}).json() == []


def test_signing_out_closes_the_console(desk):
    desk.post("/api/logout")
    assert desk.get("/api/counts").status_code == 401


def start_demo(web, reason, language="en", **more):
    return web.post("/api/demo/start", json={"reason_code": reason, "language": language, **more}).json()["chat"]


def test_a_shared_place_becomes_the_landmark_after_a_yes(desk, fake):
    chat = start_demo(desk, "ADDRESS_ISSUE")
    say = lambda text: desk.post(f"/api/chat/{chat}", json={"text": text}).json()["messages"][-1]["text"]  # noqa: E731
    assert desk.get(f"/api/chat/{chat}").json()["wants_place"]
    say("Ram Nagar village")
    replies = desk.post(f"/api/chat/{chat}/place", json={"lat": 13.11179621, "lon": 80.20264269}).json()["messages"]
    assert "6-digit pincode" in replies[-1]["text"]
    assert "near DIGIPIN 4T396F42L7" in say("600040")
    say("yes")
    awb = desk.get(f"/api/conversations/{chat}").json()["awb"]
    assert fake.shipments[awb]["address"]["landmark"] == "DIGIPIN 4T396F42L7"
    assert desk.post(f"/api/chat/{chat}/place", json={"lat": 51.5, "lon": 0}).status_code == 422


def test_silence_brings_one_reminder_then_one_call_and_the_team(desk, fake):
    chat = start_demo(desk, "CUSTOMER_NOT_REACHABLE", "hi")
    skip = lambda: desk.post(f"/api/chat/{chat}/skip-the-wait")  # noqa: E731
    view = lambda: desk.get(f"/api/chat/{chat}").json()  # noqa: E731
    skip()
    assert len(view()["messages"]) == 2 and view()["call"] is None
    skip()
    skip()
    seen = view()
    assert len(seen["messages"]) == 2 and seen["call"] == "ringing" and seen["state"] == "handed_off"
    assert [k["key"] for k in seen["keys"]] == ["1", "2", "3", "0"] and "दबाइए" in seen["keys"][0]["say"]
    assert sum(s["kind"] == "phoned" for s in seen["steps"]) == 1
    desk.post(f"/api/chat/{chat}/call", json={"answered": True})
    desk.post(f"/api/chat/{chat}", json={"text": seen["keys"][0]["sends"]})
    pressed_yes = view()["keys"][0]["sends"]
    desk.post(f"/api/chat/{chat}", json={"text": pressed_yes})
    assert view()["state"] == "done" and view()["call"] == "answered"
    awb = desk.get(f"/api/conversations/{chat}").json()["awb"]
    assert fake.events(awb) == ["REATTEMPT_SCHEDULED"]


def test_nobody_is_called_after_stop_or_twice(desk, clock):
    chat = start_demo(desk, "CUSTOMER_NOT_REACHABLE")
    assert desk.post(f"/api/conversations/{chat}/call").status_code == 409  # still being handled
    desk.post(f"/api/chat/{chat}", json={"text": "STOP"})
    for _ in range(3):
        desk.post(f"/api/chat/{chat}/skip-the-wait")
    seen = desk.get(f"/api/chat/{chat}").json()
    assert seen["call"] is None and len(seen["messages"]) == 3
    assert desk.post(f"/api/conversations/{chat}/call").status_code == 409


def test_a_courier_system_that_loses_answers_still_gets_one_booking(desk, fake):
    chat = start_demo(desk, "CUSTOMER_NOT_REACHABLE", answers_get_lost=True)
    desk.post(f"/api/chat/{chat}", json={"text": "tomorrow morning"})
    desk.post(f"/api/chat/{chat}", json={"text": "yes"})
    view = desk.get(f"/api/conversations/{chat}").json()
    assert view["state"] == "done" and fake.events(view["awb"]) == ["REATTEMPT_SCHEDULED"]
    assert view["writes"][0]["tries"] == 3 and view["writes"][0]["status"] == "confirmed"
    assert [s["data"]["status"] for s in view["steps"] if s["kind"] == "tms_write"] == ["sending", "asked again", "asked again", "confirmed"]


def test_only_demo_orders_can_skip_the_wait(web, fake):
    started = web.post("/api/eval/conversations", json={"awb": "AWB9", "tms_api_key": "k"}).json()["conversation_id"]
    assert web.post(f"/api/chat/{started}/skip-the-wait").status_code == 404


def test_ready_replies_are_in_the_customers_language(desk):
    chat = start_demo(desk, "CUSTOMER_NOT_REACHABLE", "ta")
    replies = desk.get(f"/api/conversations/{chat}").json()["replies"]
    assert "Which day" in replies[1]["means"] and "எந்த நாள்" in replies[1]["text"]


def test_many_slow_courier_answers_do_not_stop_the_site(app, monkeypatch):
    """60 chats wait for the courier system at once; everyone else must still be served."""
    go = threading.Event()
    monkeypatch.setattr(app.state.service, "start_by_awb", lambda *a: (go.wait(20), ("id", []))[1])
    with TestClient(app) as web:
        waiting = [threading.Thread(target=web.post, args=("/api/eval/conversations",), kwargs={"json": {"awb": "A", "tms_api_key": "k"}})
                   for _ in range(60)]
        [t.start() for t in waiting]
        answered = threading.Event()
        threading.Thread(target=lambda: (web.get("/health"), answered.set()), daemon=True).start()
        ok = answered.wait(5)
        go.set()
        [t.join() for t in waiting]
    assert ok


def test_the_couriers_own_record_is_shown_for_demo_orders_only(desk, web):
    chat = start_demo(desk, "ADDRESS_ISSUE", answers_get_lost=True)
    for text in ("Flat 9, Lake View, near City Mall, 411004", "yes", "tomorrow morning", "yes"):
        desk.post(f"/api/chat/{chat}", json={"text": text})
    record = desk.get(f"/api/chat/{chat}/courier")
    assert [e["event"] for e in record.json()["events"]] == ["DELIVERY_FAILED", "ADDRESS_UPDATED", "REATTEMPT_SCHEDULED"]
    assert "Lake View" not in record.text and "411004" not in record.text
    judge = web.post("/api/eval/conversations", json={"awb": "AWB9", "tms_api_key": "k"}).json()["conversation_id"]
    assert web.get(f"/api/chat/{judge}/courier").status_code == 404


def test_a_chat_link_stays_private(web):
    chat = start_demo(web, "CUSTOMER_NOT_REACHABLE")
    headers = web.get(f"/api/chat/{chat}").headers
    assert headers["Referrer-Policy"] == "same-origin" and headers["Cache-Control"] == "no-store"
    assert "frame-ancestors 'none'" in headers["Content-Security-Policy"]


def test_a_zero_byte_never_reaches_the_database(web):
    chat = start_demo(web, "CUSTOMER_NOT_REACHABLE")
    web.post(f"/api/chat/{chat}", json={"text": "tomorrow\0 morning"})
    assert web.get(f"/api/chat/{chat}").json()["messages"][1]["text"] == "tomorrow morning"


def test_a_customer_changes_the_language_in_the_middle_of_the_chat(web, app, fake):
    chat = start_demo(web, "CUSTOMER_NOT_REACHABLE")
    speak = lambda language: web.post(f"/api/chat/{chat}/language", json={"language": language}).status_code  # noqa: E731
    last = lambda: web.get(f"/api/chat/{chat}").json()["messages"][-1]["text"]  # noqa: E731
    order = list(fake.shipments)[-1]
    web.post(f"/api/chat/{chat}", json={"text": "tomorrow morning"})
    assert speak("ta") == 200 and "செவ்வாய்" in last() and "22" in last()  # the same question, with its day, in Tamil
    before = len(web.get(f"/api/chat/{chat}").json()["messages"])
    assert speak("ta") == 200 and len(web.get(f"/api/chat/{chat}").json()["messages"]) == before  # twice is no second question
    assert fake.events(order) == []  # a choice of language is no yes
    web.post(f"/api/chat/{chat}", json={"text": "yes"})
    assert fake.events(order) == ["REATTEMPT_SCHEDULED"] and web.get(f"/api/chat/{chat}").json()["language"] == "ta"  # it stays, though they typed in English
    assert speak("fr") == 422 and web.post("/api/chat/nobody/language", json={"language": "ta"}).status_code == 404


def test_no_language_menu_where_the_agent_is_silent(desk):
    chat = start_demo(desk, "CUSTOMER_NOT_REACHABLE")
    menu = lambda: desk.get(f"/api/chat/{chat}").json()["languages"]  # noqa: E731
    assert menu() == ["en", "hinglish", "hi", "ta"]
    desk.post(f"/api/conversations/{chat}/takeover")
    assert menu() == [] and desk.post(f"/api/chat/{chat}/language", json={"language": "hi"}).status_code == 409
    desk.post(f"/api/conversations/{chat}/handback")
    desk.post(f"/api/chat/{chat}", json={"text": "STOP"})
    before = desk.get(f"/api/chat/{chat}").json()["messages"]
    desk.post(f"/api/chat/{chat}/language", json={"language": "hi"})
    assert menu() == [] and desk.get(f"/api/chat/{chat}").json()["messages"] == before  # after a STOP nothing more is said


def test_a_new_language_never_repeats_a_time_that_is_over(web, clock):
    clock.advance(115 * 60)  # 11:55
    chat = start_demo(web, "CUSTOMER_NOT_REACHABLE")
    web.post(f"/api/chat/{chat}", json={"text": "today morning"})
    clock.advance(600)
    web.post(f"/api/chat/{chat}/language", json={"language": "hinglish"})
    now = web.get(f"/api/chat/{chat}").json()
    assert not now["pending"] and now["day"] is None and "21 Dec" not in now["messages"][-1]["text"]


@pytest.fixture
def three_orders(desk, app):
    """Three demo chats that need the team: another reason, language, brand, city and value each."""
    chats = [start_demo(desk, reason, language) for reason, language in (("ADDRESS_ISSUE", "hi"), ("COD_NOT_READY", "en"), ("COD_NOT_READY", "ta"))]
    with app.state.service.session() as s:
        for chat, (brand, city, amount) in zip(chats, (("Snitch", "Patna", 900), ("Wakefit", "Pune", 300), ("Wakefit", "agra", 5000)), strict=True):
            row = s.get(db.ConversationRow, chat)
            order = s.get(db.NdrRow, (row.tenant_id, row.ndr_id))
            order.brand, order.city, order.cod_amount = brand, city, amount
        s.commit()
    for chat in chats:
        desk.post(f"/api/chat/{chat}", json={"text": "HELP"})
        app.state.service.clock.advance(60)
    return chats


def test_orders_can_be_sorted(desk, three_orders):
    patna, pune, agra = three_orders
    ids = lambda sort: [r["id"] for r in desk.get("/api/conversations", params={"state": "desk", "sort": sort}).json()]  # noqa: E731
    assert ids("newest") == [agra, pune, patna] and ids("oldest") == [patna, pune, agra]
    assert ids("value") == [agra, patna, pune] and ids("value_low") == [pune, patna, agra]
    assert ids("city") == [agra, patna, pune]  # "agra" with a small letter comes first all the same
    assert ids("urgent") == ids("") == [agra, patna, pune]
    assert desk.get("/api/conversations", params={"sort": "'; drop table"}).status_code == 422


def test_a_broken_promise_is_urgent_before_any_amount(desk, app, three_orders):
    with app.state.service.session() as s:
        s.get(db.ConversationRow, three_orders[1]).desk_reason = "promise_broken"
        s.commit()
    assert desk.get("/api/conversations", params={"state": "desk"}).json()[0]["id"] == three_orders[1]


def test_filters_can_be_combined_and_every_choice_says_how_many_it_would_show(desk, three_orders):
    patna, pune, agra = three_orders
    ids = lambda **q: {r["id"] for r in desk.get("/api/conversations", params={"state": "desk", **q}).json()}  # noqa: E731
    assert ids(reason="COD_NOT_READY") == {pune, agra} and ids(language=["hi", "ta"]) == {patna, agra}
    assert ids(reason="COD_NOT_READY", language=["hi", "ta"]) == {agra} and ids(brand="Snitch", city=["Patna", "Agra"]) == {patna}
    choices = lambda **q: desk.get("/api/choices", params={"state": "desk", **q}).json()  # noqa: E731
    everything = choices()
    assert everything["total"] == 3 and everything["reason"] == {"COD_NOT_READY": 2, "ADDRESS_ISSUE": 1} and everything["brand"] == {"Wakefit": 2, "Snitch": 1}
    some = choices(language=["hi", "ta"])
    assert some["total"] == 2 and some["reason"] == {"ADDRESS_ISSUE": 1, "COD_NOT_READY": 1}  # counted with the languages picked
    assert some["language"] == {"hi": 1, "en": 1, "ta": 1}  # its own group still shows what else there is
    assert sum(some["city"].values()) == 2


def test_the_list_shows_what_they_wrote_last_and_who_is_over_the_goal(desk, app, three_orders):
    patna, pune, agra = three_orders
    desk.post(f"/api/chat/{pune}", json={"text": "kab aaoge " + "x" * 300})
    rows = {r["id"]: r for r in desk.get("/api/conversations", params={"state": "desk"}).json()}
    assert rows[patna]["said"] == "HELP" and rows[pune]["said"].startswith("kab aaoge") and len(rows[pune]["said"]) == 160
    silent = start_demo(desk, "ADDRESS_ISSUE")
    assert next(r for r in desk.get("/api/conversations").json() if r["id"] == silent)["said"] == ""
    counts = desk.get("/api/counts").json()
    assert counts["late"] == 0 and counts["oldest"] and counts["rupees_waiting"] == 6200
    app.state.service.clock.advance(3 * 3600)
    assert desk.get("/api/counts").json()["late"] == 3


def test_search_stays_inside_the_open_list(desk, three_orders):
    find = lambda **q: [r["id"] for r in desk.get("/api/conversations", params=q).json()]  # noqa: E731
    assert find(state="desk", search="patna") == [three_orders[0]] and find(state="done", search="patna") == []
    assert desk.get("/api/choices", params={"state": "desk", "search": "wakefit"}).json()["total"] == 2


def test_odd_input_is_answered_and_not_a_server_error(web):
    chat = start_demo(web, "CUSTOMER_NOT_REACHABLE")
    say = lambda body: web.post(f"/api/chat/{chat}", content=body, headers={"Content-Type": "application/json"}).status_code  # noqa: E731
    assert say(('{"text":"' + "please come " * 400 + '"}').encode()) == 200
    assert say(b'{"text":"hello \\ud83d"}') == 200
    assert web.get("/api/conversations", headers={"Cookie": b"session=1.\xe9"}).status_code == 401


def test_handing_back_answers_what_the_customer_wrote_meanwhile(desk, fake):
    chat = start_demo(desk, "CUSTOMER_NOT_REACHABLE")
    desk.post(f"/api/conversations/{chat}/takeover")
    desk.post(f"/api/chat/{chat}", json={"text": "tomorrow morning"})
    desk.post(f"/api/conversations/{chat}/handback")
    now = desk.get(f"/api/chat/{chat}").json()
    assert now["pending"] and "?" in now["messages"][-1]["text"]


def test_every_order_is_in_one_tab_and_the_report_counts_what_today_counts(desk):
    for texts in (["STOP"], ["HELP"], ["tomorrow morning", "yes"]):
        chat = start_demo(desk, "CUSTOMER_NOT_REACHABLE")
        for text in texts:
            desk.post(f"/api/chat/{chat}", json={"text": text})
    counts = desk.get("/api/counts").json()
    assert counts["desk"] + counts["silent"] + counts["active"] + counts["done"] == 3 == len(desk.get("/api/conversations").json())
    assert len(desk.get("/api/conversations?state=done").json()) == counts["done"] == 2
    assert desk.get("/api/metrics").json()["needs_team"] == counts["desk"]
