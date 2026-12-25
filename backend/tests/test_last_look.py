"""Found on 25 December, in the last look before submission. Each test failed before its fix."""

import pytest
from test_service import begin, row, service, settings  # noqa: F401

from ndr_agent.address import city_for, parse_address
from ndr_agent.messages import all_templates

QUESTIONS = [  # what the customer wrote before our question, why the first delivery failed, and what a yes would have written
    (["tomorrow morning"], "CUSTOMER_NOT_REACHABLE", "REATTEMPT_SCHEDULED"),
    (["Flat 9, Orchid Heights, Wakad, near Phoenix Mall, 411057"], "ADDRESS_ISSUE", "ADDRESS_UPDATED"),
    (["can i pay online"], "COD_NOT_READY", "PAYMENT_LINK_SENT"),
    (["I never ordered this, send it back"], "CUSTOMER_REFUSED", "RTO_CONFIRMED"),
]


@pytest.fixture
def ask(service, fake):  # noqa: F811
    def start(words, reason):
        fake.add_ndr("AWB9", reason)
        cid = begin(service)
        for text in words:
            service.receive(cid, text)
        return cid
    return start


@pytest.mark.parametrize("handed_back_first", [False, True])
@pytest.mark.parametrize("words, reason, write", QUESTIONS)
def test_a_yes_to_a_person_is_no_yes_to_our_question(service, fake, ask, words, reason, write, handed_back_first):  # noqa: F811
    """A person asked "Would you like to keep the order?", the customer said yes, and we sent the order back."""
    cid = ask(words, reason)
    service.set_mode(cid, "human")
    service.desk_reply(cid, "Hello, this is Ravi. Would you like to keep the order after all?")
    if handed_back_first:
        service.set_mode(cid, "agent")
    service.receive(cid, "yes")
    service.set_mode(cid, "agent")
    assert fake.events("AWB9") == []
    if write == "RTO_CONFIRMED":  # it cannot be undone, so we start over: do you still want it? No. Send it back? Yes
        service.receive(cid, "no")
    service.receive(cid, "yes")  # now it answers our own question, which came again
    assert fake.events("AWB9") == [write]


def test_a_yes_to_our_question_still_counts_when_the_person_wrote_nothing(service, fake, ask):  # noqa: F811
    cid = ask(*QUESTIONS[0][:2])
    service.set_mode(cid, "human")
    service.receive(cid, "yes")
    service.set_mode(cid, "agent")
    assert fake.events("AWB9") == ["REATTEMPT_SCHEDULED"]


def test_an_ok_after_an_objection_nobody_answered_books_nothing(service, fake, ask):  # noqa: F811
    cid = ask(*QUESTIONS[0][:2])
    service.set_mode(cid, "human")
    service.receive(cid, "wait, I am not at home tomorrow")
    service.receive(cid, "ok")
    service.set_mode(cid, "agent")
    assert fake.events("AWB9") == []


@pytest.mark.parametrize("city, old, new, saved", [
    ("Thane", "400601", "400602", "Thane"), ("Navi Mumbai", "400706", "400703", "Navi Mumbai"), ("Ghaziabad", "201014", "201010", "Ghaziabad"),
    ("New Delhi", "110001", "110085", "New Delhi"), ("Bangalore", "560001", "560034", "Bangalore"), ("Greater Noida", "201310", "201301", "Greater Noida"),
    ("Mumbai", "400050", "400601", "Thane"), ("Noida", "201301", "201010", "Ghaziabad"), ("Pune", "411001", "110017", "Delhi"),
    ("Pune", "", "110017", "Delhi"), ("Pune", "411001", "700001", "Pune"), ("Pune", "411001", None, "Pune")])
def test_only_a_pincode_of_another_place_changes_the_city(city, old, new, saved):
    assert city_for(new, city, old) == saved


def test_a_new_house_number_in_thane_stays_in_thane(service, fake):  # noqa: F811
    fake.add_ndr("AWB9", "ADDRESS_ISSUE", city="Thane")["address"]["pincode"] = "400601"
    cid = begin(service)
    question = service.receive(cid, "Flat 12, Lake View, Ghodbunder Road, near Hiranandani, 400607")[-1]
    service.receive(cid, "yes")
    assert "Mumbai" not in question and fake.shipments["AWB9"]["address"]["city"] == "Thane"


@pytest.mark.parametrize("first, second, reason", [
    ("I want to return it", "yes", "CUSTOMER_REFUSED"), ("tomorrow evening", "yes", "CUSTOMER_NOT_REACHABLE"), ("can i pay online", "ok", "COD_NOT_READY")])
def test_a_yes_written_before_our_question_does_not_count(service, fake, clock, ask, first, second, reason):  # noqa: F811
    """They type fast, or we are slow: both messages are there before we answer the first one."""
    cid = ask([], reason)
    service.pause(True)
    service.receive(cid, first)
    service.receive(cid, second)
    service.pause(False)
    clock.advance(120)
    service.run_due()
    assert fake.events("AWB9") == []
    service.receive(cid, "yes")  # now they have read it
    assert len(fake.events("AWB9")) == 1


def test_a_yes_counts_when_they_had_read_the_same_question_before(service, fake, clock, ask):  # noqa: F811
    cid = ask(["tomorrow evening"], "CUSTOMER_NOT_REACHABLE")
    service.pause(True)
    service.receive(cid, "how much is it")  # we answer, and our question comes again below their yes
    service.receive(cid, "yes")
    service.pause(False)
    clock.advance(120)
    service.run_due()
    assert fake.events("AWB9") == ["REATTEMPT_SCHEDULED"]


def test_wait_and_then_yes_books(service, fake, ask):  # noqa: F811
    cid = ask(["tomorrow evening", "wait", "yes"], "CUSTOMER_NOT_REACHABLE")
    assert cid and fake.events("AWB9") == ["REATTEMPT_SCHEDULED"]


def test_after_a_hand_back_everything_unanswered_is_read_in_order(service, fake, ask):  # noqa: F811
    cid = ask([], "ADDRESS_ISSUE")
    service.set_mode(cid, "human")
    service.receive(cid, "Flat 9, Orchid Heights, Wakad")
    service.receive(cid, "near Phoenix Mall, 411057")  # before, only this one was read and the flat was lost
    service.set_mode(cid, "agent")
    service.receive(cid, "yes")
    assert fake.shipments["AWB9"]["address"]["line1"].startswith("Flat 9") and "Phoenix Mall" in fake.shipments["AWB9"]["address"]["landmark"]


# --- found by four helpers who tried to break the fixes of the same day ---
@pytest.mark.parametrize("first, reason, answer", [
    ("tomorrow evening", "CUSTOMER_NOT_REACHABLE", "ok i will confirm tomorrow"), ("tomorrow evening", "CUSTOMER_NOT_REACHABLE", "yes i'll confirm later"),
    ("can i pay online", "COD_NOT_READY", "ok i will confirm"), ("tomorrow evening", "CUSTOMER_NOT_REACHABLE", "haan confirm kar dunga"),
    ("send it back", "CUSTOMER_REFUSED", "yes don't be late"), ("send it back", "CUSTOMER_REFUSED", "ok dont be late"),
    *[("Flat 9, Orchid Heights, Wakad, near Phoenix Mall, 411057", "ADDRESS_ISSUE", answer) for answer in (
        "yes update the pincode", "haan pincode update kar do", "yes update the landmark", "haan update kar do mera number", "yes i will update it",
        "ok i will send the correct address", "yes i'll send it", "haan address dunga", "haan pata bhej dunga", "ok i will confirm")]])
def test_a_yes_that_puts_it_off_or_corrects_it_saves_nothing(service, fake, ask, first, reason, answer):  # noqa: F811
    service.receive(ask([first], reason), answer)
    assert fake.events("AWB9") == []


@pytest.mark.parametrize("reason, first, then", [
    ("CUSTOMER_REFUSED", "I dont want it, return it", "no wait, I want it, please don't send it back"),
    ("CUSTOMER_REFUSED", "I dont want it, return it", "Sorry, I changed my mind, deliver it tomorrow evening"),
    ("CUSTOMER_NOT_REACHABLE", "tomorrow morning", "sorry not tomorrow, come on wednesday evening")])
@pytest.mark.parametrize("person", [False, True])
def test_a_changed_mind_stops_a_write_that_was_not_confirmed(service, fake, clock, ask, reason, first, then, person):  # noqa: F811
    """The courier system was down when they said yes. They changed their mind, and minutes later we saved the first wish."""
    cid = ask([first], reason)
    fake.script = ["500"] * 40
    service.receive(cid, "yes")
    if person:
        service.set_mode(cid, "human")
    service.receive(cid, then)
    if person:
        service.desk_reply(cid, "Okay, noted.")
        service.set_mode(cid, "agent")
    assert row(service, cid).desk_reason == "changed_while_unknown"
    fake.script = []
    for _ in range(5):
        clock.advance(180)
        service.run_due()
    assert fake.events("AWB9") == [] and row(service, cid).state == "active"  # nothing was saved, so we ask again what they want


@pytest.mark.parametrize("person", [False, True])
@pytest.mark.parametrize("reason, first, then, write", [
    ("CUSTOMER_REFUSED", "I dont want it, return it", "no wait, I want it", "RTO_CONFIRMED"),
    ("CUSTOMER_NOT_REACHABLE", "tomorrow morning", "sorry not tomorrow, come on wednesday evening", "REATTEMPT_SCHEDULED")])
def test_a_changed_mind_when_the_first_wish_was_saved_after_all(service, fake, clock, ask, reason, first, then, write, person):  # noqa: F811
    """Only the answer was lost. The team must see that something is saved which the customer no longer wants."""
    cid = ask([first], reason)
    fake.script = ["500-applied"] + ["500"] * 40
    service.receive(cid, "yes")
    service.receive(cid, then)
    fake.script = []
    if person:
        service.set_mode(cid, "human")
        service.set_mode(cid, "agent")
    clock.advance(180)
    service.run_due()
    assert fake.events("AWB9") == [write]
    assert (row(service, cid).desk_reason, row(service, cid).outcome) == ("change_after_done", {"RTO_CONFIRMED": "rto"}.get(write, "reattempt"))


def test_an_order_the_team_closes_says_what_the_courier_system_holds(service, fake, ask):  # noqa: F811
    cid = ask(["tomorrow morning"], "CUSTOMER_NOT_REACHABLE")
    fake.script = ["500-applied"] + ["500"] * 40
    service.receive(cid, "yes")
    fake.script = []
    service.set_mode(cid, "human")
    service.finish(cid)
    assert (row(service, cid).state, row(service, cid).outcome) == ("done", "reattempt")


def test_thanks_or_a_question_does_not_stop_it(service, fake, clock, ask):  # noqa: F811
    cid = ask(["tomorrow morning"], "CUSTOMER_NOT_REACHABLE")
    fake.script = ["500"] * 40
    for text in ("yes", "ok thanks", "is it booked?"):
        service.receive(cid, text)
    fake.script = []
    clock.advance(180)
    service.run_due()
    assert fake.events("AWB9") == ["REATTEMPT_SCHEDULED"]


def test_a_booking_the_team_made_after_our_question_is_kept(service, fake, ask):  # noqa: F811
    cid = ask(["tomorrow evening"], "CUSTOMER_NOT_REACHABLE")
    fake.shipments["AWB9"].update(status="REATTEMPT_SCHEDULED", next_attempt={"date": "2026-12-23", "slot": "morning"})
    service.receive(cid, "yes")
    assert fake.events("AWB9") == [] and row(service, cid).desk_reason == "already_done_differently"


@pytest.mark.parametrize("calls_this_minute, asked", [(0, ["GET", "POST"]), (20, ["POST"])])
def test_in_a_busy_minute_nobody_waits_for_the_look_before_a_booking(service, fake, clock, ask, calls_this_minute, asked):  # noqa: F811
    """The courier allows 30 calls a minute. When half of them are used, we book without the extra look."""
    cid = ask(["tomorrow evening"], "CUSTOMER_NOT_REACHABLE")
    for _ in range(calls_this_minute):
        service.tms(service.home_tenant).limiter.try_acquire()
    fake.requests.clear()
    before = clock.monotonic()
    service.receive(cid, "yes")
    assert fake.events("AWB9") == ["REATTEMPT_SCHEDULED"] and clock.monotonic() == before
    assert [method for method, _ in fake.requests] == asked


def test_an_old_booking_that_failed_is_no_reason_to_stop(service, fake, ask):  # noqa: F811
    cid = ask([], "CUSTOMER_NOT_REACHABLE")
    fake.shipments["AWB9"].update(status="REATTEMPT_SCHEDULED", next_attempt={"date": "2026-12-19", "slot": "morning"})
    service.receive(cid, "tomorrow evening")
    service.receive(cid, "yes")
    assert fake.events("AWB9") == ["REATTEMPT_SCHEDULED"]


def test_our_question_does_not_wait_for_the_courier_system(service, fake, clock, ask):  # noqa: F811
    cid, fake.script, before = ask([], "CUSTOMER_NOT_REACHABLE"), ["500"] * 40, clock.monotonic()
    assert "Reply YES" in service.receive(cid, "tomorrow evening")[-1] and clock.monotonic() == before


@pytest.mark.parametrize("text", ["did my parcel get lost?", "I think my parcel will get lost"])
def test_a_worry_is_no_insult(service, ask, text):  # noqa: F811
    cid = ask([text], "CUSTOMER_NOT_REACHABLE")
    assert row(service, cid).state == "active"


@pytest.mark.parametrize("text", ["mujhe help chahiye", "help karo", "can you help me please", "can someone help me", "please help me with this"])
def test_an_ordinary_call_for_help_reaches_a_person(service, ask, text):  # noqa: F811
    assert row(service, ask([text], "CUSTOMER_NOT_REACHABLE")).state == "handed_off"


@pytest.mark.parametrize("text", ["rider was near my house but did not call", "I was at home near the gate, nobody called me", "leave it at the shop next to my house"])
def test_a_story_with_near_in_it_is_no_address(service, fake, ask, text):  # noqa: F811
    cid = ask([text, "tomorrow morning", "yes"], "CUSTOMER_NOT_REACHABLE")
    assert cid and fake.events("AWB9") == ["REATTEMPT_SCHEDULED"]


@pytest.mark.parametrize("text, line1, landmark, pincode", [
    ("23 Laxmi Nagar, near post office, 411038 not 411039", "23 Laxmi Nagar", "post office", "411038"),
    ("23 Laxmi Nagar, near post office, not 411039, it is 411038", "23 Laxmi Nagar", "post office", "411038"),
    ("please change address to flat 12, sai kripa, kothrud, near karve statue 411038", "flat 12, sai kripa, kothrud", "karve statue", "411038"),
    ("The house number is wrong, it should be 23 Laxmi Nagar, near post office, 411038", "23 Laxmi Nagar", "post office", "411038"),
    ("12 Landmark Residency, Baner, near Dmart, 411045", "12 Landmark Residency, Baner", "Dmart", "411045"),
    ("Flat 5, Gate 2 near Dmart, 411045", "Flat 5, Gate 2", "Dmart", "411045"),
    ("near Shiv mandir opposite post office", None, "Shiv mandir opposite post office", None)])
def test_everyday_ways_to_write_an_address(text, line1, landmark, pincode):
    a = parse_address(text)
    assert (a.line1, a.landmark, a.pincode) == (line1, landmark, pincode)


def test_every_question_that_waits_for_a_yes_has_a_question_mark():
    """`_read_instead` finds our questions by it, in all four languages. "Take your time" must have none."""
    questions = [text for name, _, text in all_templates() if name.startswith("confirm_")]
    assert len(questions) >= 20 and all("?" in text for text in questions)
    assert not [text for name, _, text in all_templates() if name == "take_your_time" and "?" in text]
