"""Probe the Dellivery TMS sandbox and record how it really behaves.

Run:  python scripts/probe_tms.py
Reads TMS_BASE_URL and TMS_API_KEY from .env (or the environment).
Every request/response is saved to scripts/probe_output/probe-<time>.jsonl (gitignored).

Only writes to NDRs this script creates itself (POST /v1/sandbox/ndr), never to the seeded ones.
Uses only the standard library so it runs before the backend exists.
"""

import datetime as dt
import json
import os
import random
import time
import urllib.error
import urllib.request
import uuid
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
MIN_GAP_SECONDS = 2.2  # one call every 2.2 s keeps us under 30 requests/minute
IST = dt.timezone(dt.timedelta(hours=5, minutes=30))


def load_env() -> dict:
    env = {}
    env_file = ROOT / ".env"
    if env_file.exists():
        for line in env_file.read_text(encoding="utf-8").splitlines():
            line = line.strip()
            if line and not line.startswith("#") and "=" in line:
                k, v = line.split("=", 1)
                env[k.strip()] = v.strip()
    env.update({k: v for k, v in os.environ.items() if k.startswith("TMS_")})
    return env


def find_first(obj, key):
    """Return the first value stored under `key` anywhere in a JSON structure."""
    if isinstance(obj, dict):
        if key in obj:
            return obj[key]
        for v in obj.values():
            found = find_first(v, key)
            if found is not None:
                return found
    elif isinstance(obj, list):
        for v in obj:
            found = find_first(v, key)
            if found is not None:
                return found
    return None


class Probe:
    def __init__(self, base_url: str, api_key: str, out_path: Path):
        self.base_url = base_url.rstrip("/")
        self.api_key = api_key
        self.out = out_path.open("w", encoding="utf-8")
        self.last_call = 0.0
        self.calls = 0

    def call(self, label, method, path, body=None, idem_key=None, retry=True):
        """One logical request. Retries 5xx/timeouts (same Idempotency-Key) and honours 429 Retry-After."""
        status, data = None, None
        for attempt in range(1, 6):
            wait = self.last_call + MIN_GAP_SECONDS - time.monotonic()
            if wait > 0:
                time.sleep(wait)
            req = urllib.request.Request(
                self.base_url + path,
                method=method,
                data=json.dumps(body).encode() if body is not None else None,
            )
            req.add_header("Authorization", f"Bearer {self.api_key}")
            if body is not None:
                req.add_header("Content-Type", "application/json")
            if idem_key:
                req.add_header("Idempotency-Key", idem_key)
            started = time.monotonic()
            try:
                with urllib.request.urlopen(req, timeout=30) as resp:
                    status, headers, raw = resp.status, dict(resp.headers), resp.read()
            except urllib.error.HTTPError as e:
                status, headers, raw = e.code, dict(e.headers), e.read()
            except Exception as e:  # timeout or connection error
                status, headers, raw = None, {}, repr(e).encode()
            self.last_call = time.monotonic()
            self.calls += 1
            try:
                data = json.loads(raw) if raw else None
            except ValueError:
                data = raw.decode(errors="replace")[:500]
            interesting = {k: v for k, v in headers.items() if k.lower().startswith(("retry", "x-rate", "ratelimit", "idempot"))}
            self.out.write(json.dumps({
                "label": label, "attempt": attempt, "method": method, "path": path, "body": body,
                "idempotency_key": idem_key, "status": status, "ms": round((self.last_call - started) * 1000),
                "headers": interesting, "response": data,
            }, ensure_ascii=False) + "\n")
            self.out.flush()
            print(f"[{self.calls:02d}] {label:<38} {method:<4} {path:<45} -> {status} (try {attempt}) {json.dumps(data, ensure_ascii=False)[:160]}")
            if status == 429 and retry:
                time.sleep(float(headers.get("Retry-After", 5)) + 0.5)
                continue
            if (status is None or status >= 500) and retry:
                time.sleep(min(8, 0.5 * 2 ** (attempt - 1)) + random.random() * 0.3)
                continue
            return status, data
        return status, data


def next_valid_days(today: dt.date, n=4):
    """Re-attempt window per docs: today to 3 days ahead, not Sunday."""
    days = [today + dt.timedelta(days=i) for i in range(0, 4)]
    return [d for d in days if d.weekday() != 6][:n]


def main():
    env = load_env()
    base, key = env.get("TMS_BASE_URL"), env.get("TMS_API_KEY")
    if not base or not key:
        raise SystemExit("Set TMS_BASE_URL and TMS_API_KEY in .env first")
    out_dir = ROOT / "scripts" / "probe_output"
    out_dir.mkdir(parents=True, exist_ok=True)
    out_path = out_dir / f"probe-{dt.datetime.now():%Y%m%d-%H%M%S}.jsonl"
    p = Probe(base, key, out_path)

    today = dt.datetime.now(IST).date()
    valid = next_valid_days(today)
    print(f"IST today {today} ({today:%a}); valid re-attempt days: {[str(d) for d in valid]}\n")

    # --- Reads ---
    _, page1 = p.call("ndr list page 1", "GET", "/v1/ndr?status=open&page=1&per_page=50")
    seed_awb = find_first(page1, "awb")
    seed_pin = find_first(find_first(page1, "address") or {}, "pincode")
    p.call("ndr list page 40", "GET", "/v1/ndr?status=open&page=40&per_page=50")
    p.call("ndr list page 41 (past end)", "GET", "/v1/ndr?status=open&page=41&per_page=50")
    p.call("ndr list closed", "GET", "/v1/ndr?status=closed&page=1&per_page=50")
    p.call("ndr by awb (seed)", "GET", f"/v1/ndr?awb={seed_awb}")
    p.call("shipment (seed)", "GET", f"/v1/shipments/{seed_awb}")
    p.call("shipment (unknown awb)", "GET", "/v1/shipments/NOPE000")
    p.call("pincode from seed NDR", "GET", f"/v1/pincodes/{seed_pin}")
    p.call("pincode 5-digit", "GET", "/v1/pincodes/40002")
    p.call("pincode 999999", "GET", "/v1/pincodes/999999")

    # --- Fresh test NDRs (we only write to these) ---
    def make_ndr(reason, lang, name):
        status, data = p.call(f"sandbox ndr {reason}/{lang}", "POST", "/v1/sandbox/ndr",
                              {"reason_code": reason, "language": lang, "customer_name": name})
        return status, find_first(data, "awb"), data

    st, awb_a, _ = make_ndr("CUSTOMER_NOT_REACHABLE", "hinglish", "Probe One")
    if st and st >= 400:
        st, awb_a, _ = make_ndr("CUSTOMER_NOT_REACHABLE", "hi", "Probe One")
    _, awb_b, _ = make_ndr("ADDRESS_ISSUE", "ta", "Probe Two")
    _, awb_c, _ = make_ndr("COD_NOT_READY", "hi", "Probe Three")
    _, awb_d, _ = make_ndr("CUSTOMER_REFUSED", "en", "Probe Four")
    p.call("ndr by awb (new A)", "GET", f"/v1/ndr?awb={awb_a}")

    # --- Re-attempt validation + idempotency (NDR A) ---
    late = today + dt.timedelta(days=5)
    p.call("reattempt +5 days (bad)", "POST", f"/v1/shipments/{awb_a}/reattempt",
           {"date": str(late), "slot": "morning", "note": "probe"}, idem_key=str(uuid.uuid4()))
    p.call("reattempt yesterday (bad)", "POST", f"/v1/shipments/{awb_a}/reattempt",
           {"date": str(today - dt.timedelta(days=1)), "slot": "morning", "note": "probe"}, idem_key=str(uuid.uuid4()))
    p.call("reattempt slot night (bad)", "POST", f"/v1/shipments/{awb_a}/reattempt",
           {"date": str(valid[-1]), "slot": "night", "note": "probe"}, idem_key=str(uuid.uuid4()))
    k1 = f"probe-reattempt-{uuid.uuid4()}"
    good = {"date": str(valid[-1]), "slot": "morning", "note": "probe"}
    p.call("reattempt valid (K1)", "POST", f"/v1/shipments/{awb_a}/reattempt", good, idem_key=k1)
    p.call("reattempt replay same K1", "POST", f"/v1/shipments/{awb_a}/reattempt", good, idem_key=k1)
    p.call("reattempt K1 different body", "POST", f"/v1/shipments/{awb_a}/reattempt",
           {**good, "slot": "evening"}, idem_key=k1)
    p.call("reattempt new key same body", "POST", f"/v1/shipments/{awb_a}/reattempt", good, idem_key=str(uuid.uuid4()))
    p.call("reattempt no idempotency key", "POST", f"/v1/shipments/{awb_a}/reattempt",
           {"date": str(valid[0]), "slot": "afternoon", "note": "probe"}, retry=False)
    p.call("shipment A timeline", "GET", f"/v1/shipments/{awb_a}")

    # --- Address (NDR B) ---
    p.call("address 5-digit pincode", "POST", f"/v1/shipments/{awb_b}/address",
           {"line1": "Flat 302, Shanti Apartments", "landmark": "SBI ATM", "city": "Pune", "pincode": "41102"},
           idem_key=str(uuid.uuid4()))
    p.call("address pincode 999999", "POST", f"/v1/shipments/{awb_b}/address",
           {"line1": "Flat 302, Shanti Apartments", "landmark": "SBI ATM", "city": "Pune", "pincode": "999999"},
           idem_key=str(uuid.uuid4()))
    p.call("address valid", "POST", f"/v1/shipments/{awb_b}/address",
           {"line1": "Flat 302, Shanti Apartments, Sector 21", "landmark": "SBI ATM", "city": "Pune", "pincode": "411021"},
           idem_key=f"probe-address-{uuid.uuid4()}")
    p.call("shipment B timeline", "GET", f"/v1/shipments/{awb_b}")

    # --- Prepaid (NDR C) ---
    kc = f"probe-prepaid-{uuid.uuid4()}"
    p.call("payment-mode prepaid", "POST", f"/v1/shipments/{awb_c}/payment-mode", {"mode": "prepaid"}, idem_key=kc)
    p.call("payment-mode replay", "POST", f"/v1/shipments/{awb_c}/payment-mode", {"mode": "prepaid"}, idem_key=kc)
    p.call("shipment C timeline", "GET", f"/v1/shipments/{awb_c}")

    # --- RTO + opt-out (NDR D) ---
    p.call("rto", "POST", f"/v1/shipments/{awb_d}/rto", {"reason": "customer says not ordered"},
           idem_key=f"probe-rto-{uuid.uuid4()}")
    p.call("opt-out", "POST", f"/v1/shipments/{awb_d}/opt-out", {}, idem_key=f"probe-optout-{uuid.uuid4()}")
    p.call("reattempt after rto+opt-out", "POST", f"/v1/shipments/{awb_d}/reattempt", good, idem_key=str(uuid.uuid4()))
    p.call("shipment D timeline", "GET", f"/v1/shipments/{awb_d}")
    p.call("ndr by awb (D after rto)", "GET", f"/v1/ndr?awb={awb_d}")

    print(f"\n{p.calls} HTTP calls. Full log: {out_path.relative_to(ROOT)}")


if __name__ == "__main__":
    main()
