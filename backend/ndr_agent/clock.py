"""Time source. Injected everywhere so tests and evals never sleep for real."""

import datetime as dt
import time

IST = dt.timezone(dt.timedelta(hours=5, minutes=30))


class SystemClock:
    def now(self) -> dt.datetime:
        return dt.datetime.now(IST)

    def monotonic(self) -> float:
        return time.monotonic()

    def sleep(self, seconds: float) -> None:
        time.sleep(seconds)


class FakeClock:
    def __init__(self, start: dt.datetime):
        self._now = start.astimezone(IST)
        self.slept = 0.0

    def now(self) -> dt.datetime:
        return self._now

    def monotonic(self) -> float:
        return self._now.timestamp()

    def advance(self, seconds: float) -> None:
        self._now += dt.timedelta(seconds=seconds)

    def sleep(self, seconds: float) -> None:
        self.slept += seconds
        self.advance(seconds)
