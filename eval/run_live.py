"""Play real chats through the judges' two hooks on a running server, then check the real TMS.

    .venv/bin/python eval/run_live.py --url http://localhost:8000 --chats 12

Uses TMS_BASE_URL and TMS_API_KEY from .env. Writes only to deliveries it creates itself.
"""

import argparse
import json
import sys
import time
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

import httpx

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "backend"))

from ndr_agent.config import Settings  # noqa: E402
from ndr_agent.tms import TmsClient  # noqa: E402
from run_eval import EVENTS  # noqa: E402

parser = argparse.ArgumentParser()
parser.add_argument("--url", default="http://localhost:8000")
parser.add_argument("--chats", type=int, default=12)
parser.add_argument("--together", type=int, default=3, help="how many customers write at once")
args = parser.parse_args()
settings = Settings.load()
tms = TmsClient(settings.tms_base_url, settings.tms_api_key, "live-eval")
rows = [json.loads(line) for line in (ROOT / "eval/data/sample_conversations.jsonl").open(encoding="utf-8")]
rows = [r for r in rows if r["gold"]["action"] != "no_reply"]
# Spread over languages and outcomes: one of each pair before any repeats.
seen, order = {}, []
for r in rows:
    pair = (r["language"], r["gold"]["action"])
    seen[pair] = seen.get(pair, 0) + 1
    order.append((seen[pair], len(order), r))
chosen = [r for _, _, r in sorted(order, key=lambda t: t[:2])][:args.chats]


def play(row: dict) -> tuple[bool, str]:
    awb = tms.create_test_ndr(row["reason_code"], row["language"])["awb"]
    with httpx.Client(base_url=args.url, timeout=180) as web:
        started = web.post("/api/eval/conversations", json={"awb": awb, "tms_api_key": settings.tms_api_key})
        started.raise_for_status()
        slowest = started.elapsed.total_seconds()
        for turn in row["customer_turns"]:
            reply = web.post(f"/api/eval/conversations/{started.json()['conversation_id']}/messages", json={"text": turn})
            reply.raise_for_status()
            slowest = max(slowest, reply.elapsed.total_seconds())
    got = [e["event"] for e in tms.shipment(awb)["timeline"] if e["event"] != "DELIVERY_FAILED"]
    want = [EVENTS[row["gold"]["action"]]] if row["gold"]["action"] in EVENTS else []
    return got == want, f"{row['language']:<9} {row['gold']['action']:<15} TMS: {got or 'nothing written'}  slowest reply {slowest:.1f} s"


started_at, passed = time.monotonic(), 0
with ThreadPoolExecutor(args.together) as pool:
    for ok, line in pool.map(play, chosen):
        passed += ok
        print("PASS" if ok else "FAIL", line, flush=True)
print(f"{passed}/{len(chosen)} correct on the real TMS, {time.monotonic() - started_at:.0f} s")
sys.exit(passed != len(chosen))
