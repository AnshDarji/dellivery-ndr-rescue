"""Kill the server three times while many customers chat, with a courier system that fails one call in four.

    .venv/bin/python eval/crash_test.py            # 60 chats, SQLite, about a minute
    DATABASE_URL=postgresql+psycopg://... .venv/bin/python eval/crash_test.py

Everything is real except the courier system, which is our copy: it runs as its own server, so it
remembers what was booked while ours is dead. Half of its failures save the write and lose the answer.
"""

import json
import os
import signal
import subprocess
import sys
import tempfile
import threading
import time
from collections import Counter
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

import httpx

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "backend"))

from ndr_agent.clock import SystemClock  # noqa: E402
from ndr_agent.fake_tms import FakeTms  # noqa: E402

KEYS, CHATS_PER_KEY, KILLS = 10, 6, 3  # each key is one judge with a courier account of their own
OURS, COURIER = 8398, 8399
REASONS = ["CUSTOMER_NOT_REACHABLE", "ADDRESS_ISSUE", "COD_NOT_READY"]
TURNS = [["tomorrow morning", "yes", "yes"],
         ["Flat 9, Lake View, near City Mall, 411004", "yes", "tomorrow evening", "yes", "haan"],
         ["pay online", "yes"]]
WANTED = [["REATTEMPT_SCHEDULED"], ["ADDRESS_UPDATED", "REATTEMPT_SCHEDULED"], ["PAYMENT_LINK_SENT"]]
couriers: dict[str, FakeTms] = {}
one_at_a_time = threading.Lock()


class Courier(BaseHTTPRequestHandler):
    def do_GET(self):
        body = self.rfile.read(int(self.headers.get("Content-Length", 0)))
        with one_at_a_time:
            key = self.headers["Authorization"].split()[-1]
            if key not in couriers:
                couriers[key] = FakeTms(SystemClock(), error_rate=0.25, seed=len(couriers))
                for i in range(CHATS_PER_KEY):
                    couriers[key].add_ndr(f"{key}-{i}", REASONS[i % 3], ["en", "hinglish", "hi", "ta"][i % 4])
            answer = couriers[key].handle(httpx.Request(self.command, f"http://courier{self.path}", headers=dict(self.headers), content=body))
        self.send_response(answer.status_code)
        for name in ("Retry-After", "Idempotent-Replay"):
            if name in answer.headers:
                self.send_header(name, answer.headers[name])
        self.send_header("Content-Length", str(len(answer.content)))
        self.end_headers()
        self.wfile.write(answer.content)
    do_POST = do_GET

    def log_message(self, *args):
        pass


def start_server(database: str) -> subprocess.Popen:
    env = {**os.environ, "DATABASE_URL": database, "TMS_BASE_URL": f"http://127.0.0.1:{COURIER}", "TMS_API_KEY": "home",
           "SECRET_KEY": "only-for-this-test" * 3, "EVAL_HOOKS_ENABLED": "true", "GROQ_API_KEY": "", "GEMINI_API_KEY": "", "PUBLIC_URL": ""}
    return subprocess.Popen([sys.executable, "-m", "uvicorn", "ndr_agent.api:create_app", "--factory", "--port", str(OURS), "--log-level", "error"],
                            cwd=ROOT, env=env, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)


def send(web: httpx.Client, path: str, body: dict) -> dict:
    """Send it again when the server is down, as a phone or a judge's program would."""
    for _ in range(90):
        try:
            answer = web.post(f"http://127.0.0.1:{OURS}{path}", json=body)
            if answer.status_code < 500:
                return answer.json()
        except httpx.TransportError:
            pass
        time.sleep(0.5)
    raise RuntimeError("no answer for 45 seconds")


def customer(key: str, i: int, last_words: dict[str, str]) -> None:
    with httpx.Client(timeout=100) as web:
        chat = send(web, "/api/eval/conversations", {"awb": f"{key}-{i}", "tms_api_key": key})["conversation_id"]
        heard = ""
        for text in TURNS[i % 3]:
            time.sleep(1.5 + i * 0.4)  # people take a moment, so every kill lands in the middle of chats
            replies = send(web, f"/api/eval/conversations/{chat}/messages", {"text": text})["messages"]
            heard = replies[-1]["text"] if replies else heard
        last_words[f"{key}-{i}"] = heard


if __name__ == "__main__":
    threading.Thread(target=ThreadingHTTPServer(("127.0.0.1", COURIER), Courier).serve_forever, daemon=True).start()
    with tempfile.TemporaryDirectory() as folder:
        database = os.environ.get("DATABASE_URL") or f"sqlite:///{folder}/crash.db"
        server, last_words, began = start_server(database), {}, time.monotonic()
        customers = [threading.Thread(target=customer, args=(f"judge{k}", i, last_words), daemon=True)
                     for k in range(KEYS) for i in range(CHATS_PER_KEY)]
        for c in customers:
            c.start()
        for _ in range(KILLS):
            time.sleep(3.5)
            server.send_signal(signal.SIGKILL)
            server.wait()
            print(f"killed the server after {time.monotonic() - began:.0f} s, {len(last_words)} chats were finished")
            server = start_server(database)
        for c in customers:
            c.join(max(0, 90 - (time.monotonic() - began)))
        seconds = round(time.monotonic() - began)
        server.kill()
        server.wait()
    written = {awb: courier.events(awb) for key, courier in couriers.items() if key != "home" for awb in courier.shipments}
    result = {
        "chats": len(customers), "kills": KILLS, "seconds": seconds, "finished": len(last_words),
        "exactly_right": sum(events == WANTED[int(awb.split("-")[1]) % 3] for awb, events in written.items()),
        "booked_twice": sum(max(Counter(events).values(), default=0) > 1 for events in written.values())}
    print(json.dumps(result))
    path = ROOT / "backend/ndr_agent/report.json"
    path.write_text(json.dumps({**json.loads(path.read_text(encoding="utf-8")), "crash": result}, ensure_ascii=False, indent=1), encoding="utf-8")
    sys.exit(result["exactly_right"] != result["chats"] or result["booked_twice"] > 0)
