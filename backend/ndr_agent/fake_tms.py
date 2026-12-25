"""In-memory TMS that copies the sandbox behaviour recorded in docs/tms-notes.md.

Assumption, not measured: a 500 can arrive after the write was applied. The fake does this for
half of its failures because that is the case that causes double bookings.
The error envelope and next_attempt shape are also assumed; the client accepts variants.
"""

import datetime as dt
import json
import random
import re
from collections import deque

import httpx


class FakeTms:
    def __init__(self, clock, *, error_rate: float = 0.0, seed: int = 0, rate_limit: int = 30):
        self.clock, self.error_rate, self.rate_limit = clock, error_rate, rate_limit
        self.random = random.Random(seed)
        self.shipments: dict[str, dict] = {}
        self.replies: dict[str, dict] = {}
        self.calls: deque[float] = deque()
        self.requests: list[tuple[str, str]] = []
        self.script: list[str] = []  # force the next calls: "500", "500-applied", "timeout-applied", "empty", "empty-applied", "ok"
        self.unserviceable = {"999999"}
        self.transport = httpx.MockTransport(self.handle)

    def add(self, awb: str, brand: str = "Wakefit", city: str = "Pune") -> dict:
        self.shipments[awb] = {
            "awb": awb, "brand": brand, "status": "NDR", "payment_mode": "COD", "cod_amount": 999,
            "address": {"line1": "Old address", "landmark": "", "city": city, "pincode": "411001"},
            "next_attempt": None, "opted_out": False, "timeline": [{"at": self.clock.now().isoformat(), "event": "DELIVERY_FAILED"}],
        }
        return self.shipments[awb]

    def add_ndr(self, awb: str, reason: str = "CUSTOMER_NOT_REACHABLE", language: str | None = "en", **values) -> dict:
        s = self.add(awb, values.pop("brand", "Wakefit"), values.pop("city", "Pune"))
        s["ndr"] = {"ndr_id": f"NDR-{awb}", "awb": awb, "brand": s["brand"], "reason_code": reason,
                    "courier_remark": "Phone switched off, no answer at door", "attempt_no": 1,
                    "attempted_at": self.clock.now().isoformat(), "payment_mode": "COD", "cod_amount": 999,
                    "customer": {"name": "Test Customer", "phone": "+919876543210", "preferred_language": language},
                    "address": s["address"], "items": [], **values}
        return s["ndr"]

    def events(self, awb: str) -> list[str]:
        """Timeline without the initial failure: exactly what was written."""
        return [e["event"] for e in self.shipments[awb]["timeline"][1:]]

    def handle(self, req: httpx.Request) -> httpx.Response:
        self.requests.append((req.method, req.url.path))
        now = self.clock.monotonic()
        while self.calls and now - self.calls[0] >= 60:
            self.calls.popleft()
        if len(self.calls) >= self.rate_limit:
            return _error(429, "RATE_LIMITED", {"Retry-After": str(int(60 - (now - self.calls[0])) + 1)})
        self.calls.append(now)

        fault = "ok"
        if self.script and (req.method == "POST" or not self.script[0].endswith("-applied")):  # only a write can be saved without an answer
            fault = self.script.pop(0)
        elif not self.script and self.random.random() < self.error_rate:
            fault = self.random.choice(["500", "500-applied"])
        if fault == "500":
            return _error(500, "INTERNAL")
        if fault == "empty":
            return httpx.Response(200, json={"ok": True})
        resp = self.route(req)
        if fault == "empty-applied":
            return httpx.Response(200, json={})
        if fault == "500-applied":
            return _error(500, "INTERNAL")
        if fault == "timeout-applied":
            raise httpx.ReadTimeout("fake timeout", request=req)
        return resp

    def route(self, req: httpx.Request) -> httpx.Response:
        parts = req.url.path.strip("/").split("/")[1:]
        if parts[0] == "ndr":
            page, size = int(req.url.params.get("page", 1)), int(req.url.params.get("per_page", 50))
            rows = [s.get("ndr", {"awb": a}) for a, s in self.shipments.items()]
            if awb := req.url.params.get("awb"):
                rows = [r for r in rows if r["awb"] == awb]
            more = page * size < len(rows)
            return httpx.Response(200, json={"data": rows[(page - 1) * size:page * size], "page": page,
                                             "per_page": size, "total": len(rows),
                                             "next_page": page + 1 if more else None})
        if parts[0] == "webhooks":
            return httpx.Response(200, json={"ok": True})
        if parts[0] == "sandbox":
            body = json.loads(req.content)
            row = self.add_ndr(f"TEST{len(self.shipments) + 1}", body["reason_code"], body["language"])
            return httpx.Response(201, json=row)
        if parts[0] == "pincodes":
            valid = bool(re.fullmatch(r"\d{6}", parts[1]))
            return httpx.Response(200, json={"pincode": parts[1], "valid": valid,
                                             "serviceable": valid and parts[1] not in self.unserviceable})
        shipment = self.shipments.get(parts[1])
        if shipment is None:
            return _error(404, "NOT_FOUND")
        if req.method == "GET":
            return httpx.Response(200, json=shipment)
        key = req.headers.get("Idempotency-Key")
        if key in self.replies:
            return httpx.Response(200, json=self.replies[key], headers={"Idempotent-Replay": "true"})
        if shipment["opted_out"]:
            return _error(409, "OPTED_OUT")
        code = self.write(shipment, parts[2], json.loads(req.content or b"{}"))
        if code:
            return _error(422, code)  # a rejected write does not use up its key
        reply = json.loads(json.dumps(shipment))
        if key:
            self.replies[key] = reply
        return httpx.Response(200, json=reply)

    def write(self, s: dict, action: str, body: dict) -> str | None:
        if action == "reattempt":
            self.last_note = body.get("note")  # tests look at what the courier would read
            today, date = self.clock.now().date(), dt.date.fromisoformat(body["date"])
            if not today <= date <= today + dt.timedelta(days=3):
                return "BAD_DATE"
            if date.weekday() == 6:
                return "SUNDAY"
            if body["slot"] not in ("morning", "afternoon", "evening"):
                return "BAD_SLOT"
            s["status"], s["next_attempt"] = "REATTEMPT_SCHEDULED", {"date": body["date"], "slot": body["slot"]}
            event = "REATTEMPT_SCHEDULED"
        elif action == "address":
            if not re.fullmatch(r"\d{6}", body["pincode"]):
                return "BAD_PINCODE"
            if body["pincode"] in self.unserviceable:
                return "NOT_SERVICEABLE"
            s["address"], event = body, "ADDRESS_UPDATED"
        elif action == "payment-mode":
            s["payment_mode"], s["payment_link"] = "PREPAID_PENDING", f"https://pay.example/{s['awb']}"
            event = "PAYMENT_LINK_SENT"
        elif action == "rto":
            s["status"], event = "RTO_CONFIRMED", "RTO_CONFIRMED"
        else:
            s["opted_out"], event = True, "CUSTOMER_OPTED_OUT"
        s["timeline"].append({"at": self.clock.now().isoformat(), "event": event})
        return None


def _error(status: int, code: str, headers: dict | None = None) -> httpx.Response:
    return httpx.Response(status, json={"error": {"code": code}}, headers=headers)
