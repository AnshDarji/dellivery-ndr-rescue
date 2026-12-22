"""Score how well our rules alone understand single realistic messages, by language.

This is a measurement, not a pass mark: a wrong action is far worse than a miss, so they are counted apart.
"""

import datetime as dt
import json
import sys
from collections import Counter, defaultdict
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "backend"))

from ndr_agent.understand import understand  # noqa: E402

TODAY = dt.date(2026, 12, 21)

scores = defaultdict(Counter)
name = next((a for a in sys.argv[1:] if not a.startswith("-")), "messages_blind")
for line in (ROOT / f"eval/data/{name}.jsonl").open(encoding="utf-8"):
    row = json.loads(line)
    got = understand(row["text"], TODAY)
    offset = (got.day - TODAY).days if got.day else None
    right = got.intent == row["intent"]
    if row["intent"] == "reattempt":
        right = right and (offset, got.slot) == (row["day_offset"], row["slot"])
    result = "right" if right else "missed" if got.intent is None else "wrong"
    for group in (row["language"], "all"):
        scores[group][result] += 1
    if result != "right" and "--show" in sys.argv:
        print(f"{result}: {row['text']} -> {got.intent} {offset} {got.slot}")

for language, n in scores.items():
    print(f"{language:<9} right {n['right']}/{n.total()}, missed {n['missed']}, wrong {n['wrong']}")
