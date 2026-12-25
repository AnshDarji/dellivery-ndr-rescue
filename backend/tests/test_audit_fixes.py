"""One test for each problem the 25 December audit found. The customer texts are the auditors' own."""

import pytest

from ndr_agent.address import parse_address
from ndr_agent.engine import Agent, Ndr


@pytest.fixture
def play(fake, tms, clock):
    agent = Agent(tms, clock)

    def say(*turns, reason="CUSTOMER_NOT_REACHABLE", language="en", brand="Wakefit"):
        c = agent.start(Ndr("N1", "AWB1", reason, brand, "Pune", language))
        for turn in turns:
            agent.on_message(c, turn)
        return c
    return say


@pytest.mark.parametrize("yes", [
    "yes he will be there", "yes i will be at home", "of course", "yes. dont be late", "yes, I am available", "haan main rahunga", "haan ghar pe hi hu",
    "yes please confirm the booking", "yes that time is fine", "yes book the slot", "yes, see you then", "yes, thank you for your help", "Yes, that is perfect, thank you very much for your help",
    "Ji haan bilkul sahi hai, dhanyavaad aapka", "जी बिलकुल", "हाँ बिलकुल", "जी हाँ बिल्कुल सही है, आपका बहुत बहुत धन्यवाद", "हाँ मैं घर पर रहूँगा",
    "ஆம், சரியானது", "ஆம், மிக்க நன்றி", "ஆம் சரிதான், மிகவும் நன்றி", "ஆம், இப்போ சரி", "ஆமாம் சரியா இருக்கு", "Yes I'm sure",
])
def test_an_ordinary_yes_books(play, fake, yes):
    play("tomorrow evening", yes)
    assert fake.events("AWB1") == ["REATTEMPT_SCHEDULED"]


@pytest.mark.parametrize("yes", ["Yes I'm sure", "Yes, I am sure, send it back", "haan bhej do wapas"])
def test_an_ordinary_yes_returns(play, fake, yes):
    play("I never ordered this, send it back", yes, reason="CUSTOMER_REFUSED")
    assert fake.events("AWB1") == ["RTO_CONFIRMED"]


@pytest.mark.parametrize("yes", ["yes i will be at home", "yes I want it", "of course I want it", "haan main rahunga"])
def test_being_at_home_is_no_yes_to_a_return(play, fake, yes):
    play("send it back", yes, reason="CUSTOMER_REFUSED")
    assert fake.events("AWB1") == []


@pytest.mark.parametrize("yes", ["yes i will pay now", "haan upi se", "haan online karunga"])
def test_an_ordinary_yes_switches_to_online(play, fake, yes):
    play("can i pay online", yes, reason="COD_NOT_READY")
    assert fake.events("AWB1") == ["PAYMENT_LINK_SENT"]


@pytest.mark.parametrize("yes", ["yes update it", "yes please update", "haan update kar do", "haan update karo"])
def test_an_ordinary_yes_saves_the_address(play, fake, yes):
    play("Flat 9, Orchid Heights, Wakad, near Phoenix Mall, 411057", yes, reason="ADDRESS_ISSUE")
    assert fake.events("AWB1") == ["ADDRESS_UPDATED"]


@pytest.mark.parametrize("words", ["yes but afternoon instead of morning", "yes but evening instead of morning", "haan par subah ki jagah shaam ko"])
def test_instead_of_never_books_the_time_they_left(play, fake, words):
    c = play("day after tomorrow morning", words)
    assert fake.events("AWB1") == [] and c.slot != "morning"


@pytest.mark.parametrize("text", ["Can you help me book a train ticket?", "yes, thanks for your help"])
def test_the_word_help_alone_does_not_end_the_chat(play, fake, text):
    c = play(text, "deliver tomorrow evening", "yes")
    assert fake.events("AWB1") == ["REATTEMPT_SCHEDULED"] and c.state != "handed_off"


@pytest.mark.parametrize("text", ["help", "help me please", "I need help"])
def test_asking_for_help_still_gets_a_person(play, text):
    assert play(text).state == "handed_off"


@pytest.mark.parametrize("text, line", [
    ("Correct one is Flat 1104, Palm Grove Towers, Baner Road, near HDFC Bank, pincode 411045", "Flat 1104, Palm Grove Towers, Baner Road"),
    ("Courier has my old address. New one: Shop 8, Ganesh Market, Civil Lines, pincode 302006", "Shop 8, Ganesh Market, Civil Lines"),
    ("New one: Shop 8, Ganesh Market, Civil Lines, behind Police Station, pincode 302006", "Shop 8, Ganesh Market, Civil Lines"),
    ("Sahi address ye hai: A-9, Rajendra Nagar, Gol Market ke samne, pincode 800016", "A-9, Rajendra Nagar"),
    ("Ghar ka number reh gaya tha. Makan 73, Gali 6, Laxmi Nagar, Post Office ke paas, 110092", "Makan 73, Gali 6, Laxmi Nagar"),
    ("Naya address likh lo: Flat 3, Om Sai Society, Thane West, Ram Maruti Mandir ke peeche, 400601", "Flat 3, Om Sai Society, Thane West"),
    ("Mera address badal gaya hai: D-14, Alambagh, bus stand ke paas, 226005", "D-14, Alambagh"),
    ("पता गलत लिखा है। मकान नंबर 45, गांधी नगर, शिव मंदिर के पास, पिनकोड 226001", "मकान नंबर 45, गांधी नगर"),
    ("पता गलत था, सही पता मकान 22, लाजपत नगर, गुरुद्वारे के पास, पिनकोड 110024", "मकान 22, लाजपत नगर"),
    ("पता गलत है, सही पता 56, सुभाष मार्ग, बस स्टैंड के सामने, पिनकोड 800004", "56, सुभाष मार्ग"),
    ("முகவரி தவறு, சரியான முகவரி 7, கம்பர் தெரு, ரயில் நிலையம் அருகில், பின்கோடு 600045", "7, கம்பர் தெரு"),
    ("சரியான முகவரி: 23, Nehru Street, Saibaba Colony, SBI ATM அருகில், பின்கோடு 641011", "23, Nehru Street, Saibaba Colony"),
])
def test_opening_words_are_not_part_of_the_street(text, line):
    assert parse_address(text).line1 == line


@pytest.mark.parametrize("text, landmark", [
    ("its flat 12 b, rose villa, kothrud near ganpati temple 411038", "ganpati temple"),
    ("flat 7 shiv shakti apartment vaishali nagar, icici bank k pas 302021", "icici bank"),
])
def test_a_landmark_typed_loosely_is_found(text, landmark):
    assert parse_address(text).landmark == landmark


def test_lenskart_returns_are_saved_too(play, fake):
    play("I never ordered this", "yes send it back", reason="CUSTOMER_REFUSED", brand="Lenskart Lite")
    assert fake.events("AWB1") == ["RTO_CONFIRMED"]


def test_a_move_to_another_city_saves_and_reads_out_the_new_city(play, fake):
    c = play("I moved to Delhi. House 45, Lajpat Nagar, near Central Market, pincode 110024", reason="ADDRESS_ISSUE")
    assert "Delhi" in c.messages[-1][1]
    play("House 45, Lajpat Nagar, near Central Market, pincode 110024", "yes", reason="ADDRESS_ISSUE")
    assert fake.shipments["AWB1"]["address"]["city"] == "Delhi"


def test_a_booking_somebody_else_made_is_never_booked_over(play, fake, tms):
    def book(status):
        fake.shipments["AWB1"].update(status=status, next_attempt={"date": "2026-12-23", "slot": "morning"} if status != "RTO_CONFIRMED" else None)
    for status in ("REATTEMPT_SCHEDULED", "RTO_CONFIRMED"):
        fake.shipments["AWB1"]["timeline"][1:] = []
        book(status)
        c = play("tomorrow evening", "yes")
        assert fake.events("AWB1") == [] and c.state == "handed_off"


def test_somebody_who_opted_out_elsewhere_gets_no_write_and_no_more_messages(play, fake):
    fake.shipments["AWB1"]["opted_out"] = True
    c = play("tomorrow evening", "yes")
    assert fake.events("AWB1") == [] and c.state == "opted_out"


def test_a_database_error_never_prints_the_message(tmp_path):
    import logging
    from ndr_agent import db
    from ndr_agent.privacy import HideNumbers
    session = db.connect(f"sqlite:///{tmp_path}/x.db")
    with session() as s:
        s.execute(db.text("drop table messages"))
        s.commit()
        try:
            s.add(db.MessageRow(conversation_id="c", sender="customer", text="I am Priya Sharma", at=db.dt.datetime.now(db.dt.timezone.utc)))
            s.commit()
        except Exception as e:
            assert "Priya" not in str(e)
    record = logging.LogRecord("x", logging.ERROR, "f", 1, "boom", (), (ValueError, ValueError("Priya Sharma 98765 43210"), None))
    HideNumbers().filter(record)
    assert "Priya" not in logging.Formatter().format(record)


def test_small_things_from_the_audit():
    import datetime as dt

    from ndr_agent.when import read_when
    assert parse_address("नया पता: मकान 22, लाजपत नगर, गुरुद्वारे के पास, पिनकोड 110024").line1 == "मकान 22, लाजपत नगर"
    assert read_when("நாளை பிற்பகல்", dt.date(2026, 12, 21)).slot == "afternoon"
