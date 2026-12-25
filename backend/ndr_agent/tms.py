"""Dellivery TMS client. Behaviour it relies on is measured in docs/tms-notes.md.

Every write carries a key derived from (tenant, ndr_id, action) only. The body is left out on
purpose: the TMS replays a repeated key, so one NDR can never get two bookings from us.
Exceptions carry error codes, never request bodies, so addresses cannot leak into logs.
"""

import copy
import hashlib
import logging
import random
import re
import threading
from collections import deque

import httpx

from .clock import SystemClock

# httpx logs full URLs at INFO, and ours can contain a pincode.
logging.getLogger("httpx").setLevel(logging.WARNING)


PINCODE_SECONDS = 3600
LOOKING_RESERVE = 14  # of our 28 calls a minute. When fewer are free, we write without the extra look


class TmsError(Exception):
    def __init__(self, code: str, status: int | None = None):
        super().__init__(f"{code} (HTTP {status})" if status else code)
        self.code, self.status = code, status


class TmsRejected(TmsError):
    """The TMS refused the request (4xx), so nothing was changed."""


class TmsOptedOut(TmsRejected):
    """409: this customer opted out. Send them nothing more."""


class TmsUnavailable(TmsError):
    """Retries ran out. For a write, the outcome is unknown until the shipment is re-read."""


class TmsConflict(TmsError):
    """The TMS already holds a different result for this action, so ours was not applied."""


class RateLimiter:
    """At most `limit` calls in any `window` seconds. Share one instance per API key.

    The TMS allows 30. We stop at 28 because our clocks do not agree exactly.
    """

    def __init__(self, clock, limit: int = 28, window: float = 60.0):
        self.clock, self.limit, self.window = clock, limit, window
        self._calls: deque[float] = deque()
        self._lock = threading.Lock()

    def try_acquire(self, reserve: int = 0) -> float:
        """Take a slot and return 0, or return the seconds until one frees up.

        `reserve` slots are left alone, so background work never makes a customer wait.
        """
        with self._lock:
            now = self.clock.monotonic()
            while self._calls and now - self._calls[0] >= self.window:
                self._calls.popleft()
            allowed = self.limit - reserve
            if len(self._calls) < allowed:
                self._calls.append(now)
                return 0.0
            return self.window - (now - self._calls[len(self._calls) - allowed]) + 0.01


def idempotency_key(tenant: str, ndr_id: str, action: str) -> str:
    return "ndr-" + hashlib.sha256("\x1f".join((tenant, ndr_id, action)).encode()).hexdigest()[:40]


REPLAYED = "_replayed"  # marks the stored answer to a key that was used before


class LosesAnswers:
    """Demo only: the courier system really saves each write, but its first answers never reach us."""

    def __init__(self, http: httpx.Client, times: int = 2):
        self.http, self.left = http, times

    def request(self, method: str, path: str, **kwargs) -> httpx.Response:
        response = self.http.request(method, path, **kwargs)
        if method == "POST" and "/shipments/" in path and self.left:
            self.left -= 1
            raise httpx.ReadTimeout("lost on purpose")
        return response


class TmsClient:
    MAX_ATTEMPTS = 5

    def __init__(self, base_url: str, api_key: str, tenant: str, *, clock=None, limiter=None,
                 transport: httpx.BaseTransport | None = None, max_wait: float = 75.0, reserve: int = 0):
        self.tenant = tenant
        self.clock = clock or SystemClock()
        self.limiter = limiter or RateLimiter(self.clock)
        self.reserve = reserve  # set for polling, see RateLimiter
        self.max_wait = max_wait  # seconds one call may spend waiting; must exceed one rate-limit window
        self._pincodes: dict[str, tuple[bool, float]] = {}  # answers we already have, and when we got them
        self.log = lambda **call: None  # told about every write, see with_log
        # The sandbox answers in under a quarter second, so a call that hangs for 6 is asked again.
        self._http = httpx.Client(base_url=base_url, transport=transport, timeout=6,
                                  headers={"Authorization": f"Bearer {api_key}"})

    def with_log(self, log) -> "TmsClient":
        """The same connection and rate limit, reporting its writes to `log`."""
        client = copy.copy(self)
        client.log = log
        return client

    def losing_answers(self) -> "TmsClient":
        client = copy.copy(self)
        client._http = LosesAnswers(self._http)
        return client

    # --- reads ---
    def ndr(self, awb: str) -> dict | None:
        rows = self._call("GET", "/v1/ndr", shows="data", params={"awb": awb})["data"]
        return rows[0] if rows else None

    def create_test_ndr(self, reason_code: str, language: str) -> dict:
        body = {"reason_code": reason_code, "language": language, "customer_name": "Test Customer"}
        return self._call("POST", "/v1/sandbox/ndr", json=body)

    def list_ndrs(self, status: str = "open", per_page: int = 50):
        page = 1
        while page:
            body = self._call("GET", "/v1/ndr", shows="data", params={"status": status, "page": page, "per_page": per_page})
            yield from body["data"]
            page = body.get("next_page")

    def shipment(self, awb: str) -> dict:
        return self._call("GET", f"/v1/shipments/{awb}", shows="status")

    def pincode_ok(self, pincode: str) -> bool:
        """Remembered for an hour: with 30 calls a minute, asking twice makes someone else wait."""
        known, asked_at = self._pincodes.get(pincode, (False, -PINCODE_SECONDS))
        if self.clock.monotonic() - asked_at < PINCODE_SECONDS:
            return known
        body = self._call("GET", f"/v1/pincodes/{pincode}", shows="valid")
        ok = bool(body.get("valid") and body.get("serviceable"))
        self._pincodes[pincode] = ok, self.clock.monotonic()
        return ok

    # --- writes ---
    def reattempt(self, ndr_id: str, awb: str, date: str, slot: str, correction: int = 0, note: str = "customer chat") -> dict:
        """`correction` is only for a desk agent deliberately replacing a wrong booking: it gets its own key."""
        return self._write(ndr_id, awb, "reattempt", {"date": date, "slot": slot, "note": note}, lambda s: _this_booking(s, date, slot),
                           lambda s: _other_booking(s, date, slot), f"#ops-{correction}" if correction else "")

    def was_saved(self, ndr_id: str, awb: str, action: str, date: str = "", slot: str = "") -> bool | None:
        """For a booking or a return that we must not send again: does the courier system have it? None when we cannot look."""
        try:
            shipment = self.shipment(awb)
        except TmsError:
            return None
        saved = _this_booking(shipment, date, slot) if action == "reattempt" else shipment.get("status") == "RTO_CONFIRMED"
        if saved:
            self.log(key=idempotency_key(self.tenant, ndr_id, action), action=action, status="confirmed")
        return saved

    def settled_otherwise(self, awb: str, date: str, slot: str) -> bool:
        """Just before a booking: has the team or another chat settled this order since we asked? Only a person may change that.

        One quick try, and only while half of the calls are free, so no customer waits for this look. False when we cannot look.
        """
        quick = copy.copy(self)
        quick.MAX_ATTEMPTS, quick.max_wait, quick.reserve = 1, 0, LOOKING_RESERVE
        try:
            now = quick.shipment(awb)
        except TmsError:
            return False
        days = re.findall(r"\d{4}-\d\d-\d\d", str(now.get("next_attempt")))
        to_come = not days or max(days) >= self.clock.now().date().isoformat()  # an old booking that failed settles nothing
        return now.get("status") == "RTO_CONFIRMED" or now.get("status") == "REATTEMPT_SCHEDULED" and to_come and not _this_booking(now, date, slot)

    def update_address(self, ndr_id: str, awb: str, address: dict) -> dict:
        def applied(s):
            now = s.get("address") or {}
            return all(_same(now.get(k), address[k]) for k in ("line1", "landmark", "pincode"))
        return self._write(ndr_id, awb, "address", address, applied)

    def switch_to_prepaid(self, ndr_id: str, awb: str) -> dict:
        return self._write(ndr_id, awb, "payment-mode", {"mode": "prepaid"}, lambda s: bool(s.get("payment_link")))

    def return_to_origin(self, ndr_id: str, awb: str, reason: str) -> dict:
        return self._write(ndr_id, awb, "rto", {"reason": reason}, lambda s: s.get("status") == "RTO_CONFIRMED",
                           lambda s: s.get("status") == "REATTEMPT_SCHEDULED")

    def opt_out(self, ndr_id: str, awb: str) -> dict:
        return self._write(ndr_id, awb, "opt-out", {}, lambda s: s.get("opted_out") is True)

    def _write(self, ndr_id, awb, action, body, applied, differs=lambda s: False, suffix="") -> dict:
        key = idempotency_key(self.tenant, ndr_id, action + suffix)
        self.log(key=key, action=action + suffix, status="sending")
        try:
            again = lambda code: self.log(key=key, action=action + suffix, status="asked again", code=code)  # noqa: E731
            result = self._write_once(awb, action, body, key, applied, differs, again)
        except TmsError as e:
            unknown = isinstance(e, TmsUnavailable)
            self.log(key=key, action=action + suffix, status="unknown" if unknown else "refused", code=e.code)
            raise
        self.log(key=key, action=action + suffix, status="confirmed")
        return result

    def _write_once(self, awb, action, body, key, applied, differs, again) -> dict:
        try:
            result = self._call("POST", f"/v1/shipments/{awb}/{action}", json=body, headers={"Idempotency-Key": key}, again=again)
        except TmsUnavailable:
            # A failed response does not prove a failed write, so look before reporting.
            shipment = self._look(awb)
            if applied(shipment):
                return shipment
            raise
        if applied(result) and not result.get(REPLAYED):
            return result
        # "Ok" is not proof, and the answer to a repeated key is an old one: somebody may have changed the order since.
        shipment = self._look(awb)
        if applied(shipment):
            return shipment
        # A repeated key returns the first result, whatever we ask for now, so another booking may stand there.
        raise TmsConflict("ALREADY_DONE_DIFFERENTLY") if differs(shipment) else TmsUnavailable("NOT_SHOWN")

    def _look(self, awb: str) -> dict:
        """The shipment after a write we are not sure about. If we cannot even look, the outcome stays unknown."""
        try:
            return self.shipment(awb)
        except TmsError as e:
            raise TmsUnavailable(e.code, e.status) from e

    def _call(self, method: str, path: str, again=lambda code: None, shows: str = "", **kwargs) -> dict:
        """`shows`: a field that the answer to this read must have. An empty "ok" tells us nothing, so we ask again."""
        waited, code, status = 0.0, "NO_RESPONSE", None

        def wait(seconds: float) -> bool:
            nonlocal waited
            if waited + seconds > self.max_wait:
                return False
            waited += seconds
            self.clock.sleep(seconds)
            return True

        for attempt in range(self.MAX_ATTEMPTS):
            while delay := self.limiter.try_acquire(self.reserve):
                if not wait(delay):
                    raise TmsUnavailable("RATE_LIMITED")
            try:
                resp = self._http.request(method, path, **kwargs)
            except httpx.TransportError:
                resp, code, status = None, "NO_RESPONSE", None
            if resp is not None:
                status = resp.status_code
                try:
                    body = resp.json()
                except ValueError:
                    body = None
                if status < 300 and isinstance(body, dict) and (not shows or shows in body):
                    return body | {REPLAYED: True} if resp.headers.get("Idempotent-Replay") == "true" else body
                code = _error_code(body)
                if status == 409 and code == "OPTED_OUT":
                    raise TmsOptedOut(code, status)
                if 400 <= status < 500 and status != 429:
                    raise TmsRejected(code, status)
            if attempt == self.MAX_ATTEMPTS - 1:
                break
            if status == 429:
                delay = _retry_after(resp) + 0.5
            else:
                delay = min(8.0, 0.5 * 2**attempt) + random.random() * 0.3
            if not wait(delay):
                break
            again(code)
        raise TmsUnavailable(code, status)


def _this_booking(shipment: dict, date: str, slot: str) -> bool:
    """Date and slot must match too: someone else's booking must not be reported as ours."""
    booked = str(shipment.get("next_attempt"))
    return shipment.get("status") == "REATTEMPT_SCHEDULED" and date in booked and slot in booked


def _same(a, b) -> bool:
    """The same text, whatever a system did to its spaces and capitals."""
    return " ".join(str(a or "").split()).casefold() == " ".join(str(b or "").split()).casefold()


def _other_booking(shipment: dict, date: str, slot: str) -> bool:
    """True only if the order clearly went another way: another date or slot, or back to the seller."""
    booked = str(shipment.get("next_attempt"))
    dates, slots = re.findall(r"\d{4}-\d\d-\d\d", booked), re.findall("morning|afternoon|evening", booked)
    return shipment.get("status") == "RTO_CONFIRMED" or bool(dates and date not in dates or slots and slot not in slots)


def _retry_after(resp: httpx.Response) -> float:
    try:
        return max(0.0, float(resp.headers.get("Retry-After", 5)))
    except ValueError:
        return 5.0


def _error_code(body) -> str:
    """Find the code whether it is top level or nested under "error"."""
    if isinstance(body, dict):
        for candidate in (body.get("code"), body.get("error")):
            if isinstance(candidate, dict):
                candidate = candidate.get("code")
            if isinstance(candidate, str):
                return candidate
    return "UNKNOWN"
