"""The numbers behind Today, Cities, a city page and the river on Results."""

import pytest
from test_api import app, desk, web  # noqa: F401
from test_service import service, settings  # noqa: F401
from test_visit import booked, later

from ndr_agent import metrics


def add(service, fake, awb, city, pincode, group="agent", reason="CUSTOMER_NOT_REACHABLE", attempt=1):  # noqa: F811
    item = fake.add_ndr(awb, reason, attempt_no=attempt)
    item["address"] = {**item["address"], "city": city, "pincode": pincode}
    return service.save_ndr(service.home_tenant, item, group)[0]


def overview(service):  # noqa: F811
    return metrics.overview(service.session, service.home_tenant)


def test_every_failed_order_counts_also_without_a_chat(service, fake):  # noqa: F811
    add(service, fake, "A1", "Patna", "800001", "backlog")
    add(service, fake, "A2", "patna ", "800020", "holdout", attempt=2)
    add(service, fake, "A3", "Shillong", "793001", reason="ADDRESS_ISSUE")
    o = overview(service)
    patna = next(c for c in o["cities"] if c["name"] == "Patna")
    assert (patna["orders"], patna["second"], patna["pincode"]) == (2, 1, "800001")
    assert o["orders"] == 3 and sum(o["hours"]) == 3 and o["reasons"] == {"CUSTOMER_NOT_REACHABLE": 2, "ADDRESS_ISSUE": 1}
    assert o["flow"] == {} and o["demo_answers"] == 0


def test_answers_are_counted_by_city_and_time_of_day(service, clock, fake):  # noqa: F811
    cid = booked(service)
    later(service, clock)
    service.receive(cid, "nobody came")
    o = overview(service)
    pune = o["cities"][0]
    assert pune["name"] == "Pune" and pune["slots"]["morning"] == [1, 1] and pune["slots"]["evening"] == [0, 0]
    assert pune["need"] == 1 and pune["broken"] == 1 and o["demo_answers"] == 1
    assert o["flow"] == {"CUSTOMER_NOT_REACHABLE": {"booked": 1}} and o["visits"]["nobody"] == 1


def test_an_unclear_answer_is_not_counted_as_a_broken_promise(service, clock):  # noqa: F811
    cid = booked(service)
    later(service, clock)
    service.receive(cid, "the box was wet and the seal looked strange")
    assert overview(service)["cities"][0]["slots"]["morning"] == [0, 0]


def test_the_judges_chats_and_other_accounts_stay_out(service, fake):  # noqa: F811
    booked(service, "eval")
    other = service.tenant_for("their-key")
    service.save_ndr(other, fake.add_ndr("B1"), "agent")
    o = overview(service)
    assert o["orders"] == 1 and o["flow"] == {} and o["cities"][0]["need"] == 0  # the order is ours, its test chat is not


def test_the_most_urgent_city_comes_first(service, clock, fake):  # noqa: F811
    for i in range(3):
        add(service, fake, f"D{i}", "Delhi", "110001", "backlog")
    cid = booked(service)
    later(service, clock)
    service.receive(cid, "nobody came")
    assert [c["name"] for c in overview(service)["cities"]] == ["Pune", "Delhi"]


@pytest.mark.parametrize("path", ["/api/overview", "/api/find?q=pune"])
def test_only_the_team_sees_it(web, path):  # noqa: F811
    assert web.get(path).status_code == 401


def test_find_a_city_a_pincode_or_an_order(desk):  # noqa: F811
    desk.app.state.service.start_by_awb(desk.app.state.service.home_tenant, "AWB9", "web")
    assert desk.get("/api/find", params={"q": "pun"}).json()["cities"] == [{"name": "Pune", "pincode": "411001", "orders": 1}]
    assert desk.get("/api/find", params={"q": "411001"}).json()["orders"][0]["awb"] == "AWB9"
    assert desk.get("/api/find", params={"q": "awb9"}).json()["orders"][0]["id"]
    assert desk.get("/api/find", params={"q": "%"}).json() == {"cities": [], "orders": []}


def test_the_list_can_be_cut_to_one_city(desk):  # noqa: F811
    s = desk.app.state.service
    s.start_by_awb(s.home_tenant, "AWB9", "web")
    assert len(desk.get("/api/conversations", params={"city": "PUNE"}).json()) == 1
    assert desk.get("/api/conversations", params={"city": "Pun"}).json() == []
    assert desk.get("/api/conversations").json()[0]["pincode"] == "411001"


def test_the_chat_knows_its_town(web):  # noqa: F811
    s = web.app.state.service
    cid = s.start_by_awb(s.home_tenant, "AWB9", "web")[0]
    chat = web.get(f"/api/chat/{cid}").json()
    assert (chat["city"], chat["pincode"]) == ("Pune", "411001")


def test_every_solved_order_shows_how_long_the_customer_waited(service, clock):  # noqa: F811
    clock.advance(600)
    cid = booked(service)
    assert overview(service)["waits"] == [{"id": cid, "city": "Pune", "minutes": 10.0}]
