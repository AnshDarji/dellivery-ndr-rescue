"""How fast does the agent answer when many customers write at once?

    .venv/bin/python eval/load_test.py            # 10, 50 and 100 customers, under a minute, SQLite
    DATABASE_URL=postgresql+psycopg://... .venv/bin/python eval/load_test.py

Our real server; the courier system is our copy and takes 0.2 seconds per call, as the real one did when we measured it.
Two customers share one courier key, because each key allows 30 calls a minute: this measures our server, not that limit.
Every customer sends the next message at once, without reading. Real people are slower.
"""

import json
import os
import sys
import tempfile
import threading
import time

import crash_test as c
import httpx

LEVELS, COURIER_SECONDS = (10, 50, 100), 0.2
c.OURS, c.COURIER, c.CHATS_PER_KEY = 8498, 8499, 2
CHAT = ["tomorrow morning", "yes", "thanks"]


class SlowCourier(c.Courier):
    def do_GET(self):
        time.sleep(COURIER_SECONDS)
        super().do_GET()
    do_POST = do_GET


def one_customer(awb: str, key: str, seconds: list, problems: list) -> None:
    with httpx.Client(base_url=f"http://127.0.0.1:{c.OURS}", timeout=60) as web:
        path, body = "/api/eval/conversations", {"awb": awb, "tms_api_key": key}
        for text in [*CHAT, None]:
            began = time.monotonic()
            answer = web.post(path, json=body)
            seconds.append(time.monotonic() - began)
            if answer.status_code != 200:
                return problems.append(answer.status_code)
            if "conversation_id" in answer.json():
                path = f"/api/eval/conversations/{answer.json()['conversation_id']}/messages"
            body = {"text": text}


def level(n: int) -> dict:
    seconds, problems, began = [], [], time.monotonic()
    people = [threading.Thread(target=one_customer, args=(f"load{n}x{i // 2}-{i % 2}", f"load{n}x{i // 2}", seconds, problems)) for i in range(n)]
    for p in people:
        p.start()
    for p in people:
        p.join()
    took, seconds = time.monotonic() - began, sorted(seconds)
    booked = [courier.events(awb) for key, courier in c.couriers.items() if key.startswith(f"load{n}x") for awb in courier.shipments]
    return {"customers": n, "messages": len(seconds), **{f"p{p}": round(seconds[int(len(seconds) * p / 100)], 1) for p in (50, 95, 99)},
            "per_second": round(len(seconds) / took), "errors": len(problems),
            "booked_once": sum(events == ["REATTEMPT_SCHEDULED"] for events in booked)}


if __name__ == "__main__":
    real = c.FakeTms
    c.FakeTms = lambda clock, error_rate, seed: real(clock, error_rate=0, seed=seed)  # failures have their own test
    c.REASONS = ["CUSTOMER_NOT_REACHABLE"] * 3
    threading.Thread(target=c.ThreadingHTTPServer(("127.0.0.1", c.COURIER), SlowCourier).serve_forever, daemon=True).start()
    with tempfile.TemporaryDirectory() as folder:
        server = c.start_server(os.environ.get("DATABASE_URL") or f"sqlite:///{folder}/load.db")
        try:
            for _ in range(100):
                try:
                    httpx.get(f"http://127.0.0.1:{c.OURS}/health")
                    break
                except httpx.TransportError:
                    time.sleep(0.2)
            levels = [level(n) for n in LEVELS]
        finally:
            server.kill()
            server.wait()
    for row in levels:
        print(json.dumps(row))
    path = c.ROOT / "backend/ndr_agent/report.json"
    path.write_text(json.dumps({**json.loads(path.read_text(encoding="utf-8")), "load": levels}, ensure_ascii=False, indent=1), encoding="utf-8")
    sys.exit(any(row["errors"] or row["booked_once"] != row["customers"] for row in levels))
