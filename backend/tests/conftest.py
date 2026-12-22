import datetime as dt

import pytest

from ndr_agent.clock import IST, FakeClock
from ndr_agent.fake_tms import FakeTms
from ndr_agent.tms import TmsClient


@pytest.fixture
def clock():
    return FakeClock(dt.datetime(2026, 12, 21, 10, 0, tzinfo=IST))  # a Monday


@pytest.fixture
def fake(clock):
    fake = FakeTms(clock)
    fake.add("AWB1")
    return fake


@pytest.fixture
def tms(clock, fake):
    return TmsClient("https://tms.test", "key", "tenant", clock=clock, transport=fake.transport)
