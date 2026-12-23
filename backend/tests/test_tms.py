import pytest

from ndr_agent.tms import TmsClient, TmsConflict, TmsOptedOut, TmsRejected, TmsUnavailable, idempotency_key


@pytest.mark.parametrize("fault", ["500", "500-applied", "timeout-applied"])
def test_retried_write_books_once(tms, fake, fault):
    fake.script = [fault, fault]
    tms.reattempt("N1", "AWB1", "2026-12-22", "morning")
    assert fake.events("AWB1") == ["REATTEMPT_SCHEDULED"]


def test_second_booking_with_other_details_is_not_added(tms, fake):
    tms.reattempt("N1", "AWB1", "2026-12-22", "morning")
    with pytest.raises(TmsConflict):
        tms.reattempt("N1", "AWB1", "2026-12-23", "evening")
    assert fake.events("AWB1") == ["REATTEMPT_SCHEDULED"]


def test_key_depends_on_tenant_ndr_and_action():
    keys = {idempotency_key(*k) for k in [("t", "n", "a"), ("u", "n", "a"), ("t", "m", "a"), ("t", "n", "b"), ("tn", "", "a")]}
    assert len(keys) == 5


def test_exhausted_write_is_confirmed_by_rereading(tms, fake):
    fake.script = ["500-applied"] * 5
    assert tms.reattempt("N1", "AWB1", "2026-12-22", "morning")["status"] == "REATTEMPT_SCHEDULED"


def test_exhausted_write_that_never_landed_is_reported(tms, fake):
    fake.script = ["500"] * 5
    with pytest.raises(TmsUnavailable):
        tms.reattempt("N1", "AWB1", "2026-12-22", "morning")
    assert fake.events("AWB1") == []


def test_someone_elses_booking_is_not_claimed_as_ours(tms, fake):
    fake.shipments["AWB1"].update(status="REATTEMPT_SCHEDULED", next_attempt={"date": "2026-12-24", "slot": "evening"})
    fake.script = ["500"] * 5
    with pytest.raises(TmsUnavailable):
        tms.reattempt("N1", "AWB1", "2026-12-22", "morning")


def test_a_sunday_inside_the_window_is_refused_like_in_the_real_system(tms, clock):
    clock.advance(3 * 24 * 3600)  # Thursday, 24 December
    with pytest.raises(TmsRejected) as e:
        tms.reattempt("N1", "AWB1", "2026-12-27", "morning")
    assert e.value.code == "SUNDAY"


def test_rejection_is_not_retried_and_leaves_key_usable(tms, fake):
    with pytest.raises(TmsRejected) as e:
        tms.reattempt("N1", "AWB1", "2026-12-30", "morning")
    assert e.value.code == "BAD_DATE" and len(fake.requests) == 1
    tms.reattempt("N1", "AWB1", "2026-12-22", "morning")
    assert fake.events("AWB1") == ["REATTEMPT_SCHEDULED"]


def test_write_after_opt_out(tms):
    tms.opt_out("N1", "AWB1")
    with pytest.raises(TmsOptedOut):
        tms.switch_to_prepaid("N1", "AWB1")


def test_limiter_stays_under_the_limit(tms, fake, clock):
    for _ in range(65):
        tms.shipment("AWB1")
    assert len(fake.requests) == 65  # no 429 was ever hit, so nothing was repeated
    assert clock.slept >= 60


def test_429_waits_for_retry_after(clock, fake):
    fake.rate_limit = 1
    tms = TmsClient("https://tms.test", "k", "t", clock=clock, transport=fake.transport, max_wait=70)
    tms.shipment("AWB1")
    tms.shipment("AWB1")
    assert clock.slept >= 60


def test_gives_up_when_the_wait_is_too_long(clock, fake):
    fake.rate_limit = 1
    tms = TmsClient("https://tms.test", "k", "t", clock=clock, transport=fake.transport, max_wait=10)
    tms.shipment("AWB1")
    with pytest.raises(TmsUnavailable):
        tms.shipment("AWB1")
    assert clock.slept <= 10


def test_listing_follows_pages(tms, fake):
    for i in range(120):
        fake.add(f"X{i}")
    assert len(list(tms.list_ndrs())) == 121


def test_a_pincode_is_asked_once_an_hour(tms, fake, clock):
    asked = len(fake.requests)
    assert tms.pincode_ok("411021") and tms.pincode_ok("411021") and tms.with_log(print).pincode_ok("411021")
    assert len(fake.requests) == asked + 1
    clock.advance(3601)
    assert tms.pincode_ok("411021") and len(fake.requests) == asked + 2
