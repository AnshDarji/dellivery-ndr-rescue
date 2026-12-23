"""Score how well single realistic messages are understood, by language.

    .venv/bin/python eval/run_messages.py messages_outside --show        # rules, then our own examples
    .venv/bin/python eval/run_messages.py messages_outside --show --llm  # rules, then the real AI (keys in .env)

This is a measurement, not a pass mark: a wrong action is far worse than a miss, so they are counted apart.
A message is right only if everything in it was read: what is wanted, the day, the time, a request for the rider.
"""

import datetime as dt
import json
import sys
import time
from collections import Counter, defaultdict
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "backend"))

from ndr_agent.config import Settings  # noqa: E402
from ndr_agent.reader import Reader  # noqa: E402
from ndr_agent.similar import Similar  # noqa: E402
from ndr_agent.understand import Understanding, is_twisted, understand, with_second_opinion  # noqa: E402

TODAY = dt.date(2026, 12, 21)
similar, reader = Similar(), Reader(Settings.load()) if "--llm" in sys.argv else None


def second_look(text: str, today: dt.date) -> tuple[Understanding | None, str]:
    """As the service does it: the AI if there is one, otherwise the most alike of our examples."""
    for _ in range(4 if reader else 0):
        read, call = reader.read(text, today)
        if call and call.answer:
            return read, "AI"
        time.sleep(15)  # free plans allow a few calls a minute
    return similar.read(text, today)[0], "example"


scores = defaultdict(Counter)
name = next((a for a in sys.argv[1:] if not a.startswith("-")), "messages_blind")
for line in (ROOT / f"eval/data/{name}.jsonl").open(encoding="utf-8"):
    row = json.loads(line)
    today = dt.date.fromisoformat(row.get("today", str(TODAY)))
    first, by = understand(row["text"], today), "rules"
    got, unclear = first, first.intent is None and not (first.yes or first.address.landmark or first.address.pincode or first.address.line1)
    if unclear or reader and is_twisted(row["text"]) and not (first.yes or first.address.landmark or first.address.pincode):
        read, by = second_look(row["text"], today)
        got = with_second_opinion(first, read, unclear)
    offset = (got.day - today).days if got.day else None
    right = (got.intent != "rto" if row["intent"] == "not_a_return" else got.intent == row["intent"]) and set(row.get("requests", [])) <= set(got.requests)
    if row["intent"] == "reattempt":
        right = right and (offset, got.slot) == (row["day_offset"], row["slot"])
    if row.get("pincode"):
        right = right and first.address.pincode == row["pincode"]
    if row.get("nobody_came"):
        right = right and got.nobody_came
    result = "right" if right else "missed" if got.intent is None else "wrong"
    for group in (row["language"], "all"):
        scores[group][result] += 1
    if result != "right" and "--show" in sys.argv:
        print(f"{result} by {by}: {row['text']} -> {got.intent} {offset} {got.slot} {first.requests}")

for language, n in scores.items():
    print(f"{language:<9} right {n['right']}/{n.total()}, missed {n['missed']}, wrong {n['wrong']}")
