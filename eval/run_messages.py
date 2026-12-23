"""Score how well single realistic messages are understood, by language.

    .venv/bin/python eval/run_messages.py messages_outside --show        # rules, then our own examples
    .venv/bin/python eval/run_messages.py messages_outside --show --llm  # with the AI: its recorded answers, see recorded.py

This is a measurement, not a pass mark: a wrong action is far worse than a miss, so they are counted apart.
A message is right only if everything in it was read: what is wanted, the day, the time, a request for the rider.
"""

import datetime as dt
import json
import sys
from collections import Counter, defaultdict

from recorded import ROOT, Recorded, SecondReader, read_alone

from ndr_agent.address import parse_address
from ndr_agent.understand import Understanding

TODAY = dt.date(2026, 12, 21)


def is_right(row: dict, got: Understanding, today: dt.date) -> bool:
    offset = (got.day - today).days if got.day else None
    return all((
        got.intent != "rto" if row.get("intent") == "not_a_return" else got.intent == row.get("intent"),
        row.get("intent") != "reattempt" or (offset, got.slot) == (row.get("day_offset", offset), row.get("slot", got.slot)),
        set(row.get("requests", [])) <= set(got.requests),
        "pincode" not in row or parse_address(row["text"]).pincode == row["pincode"],
        got.nobody_came or not row.get("nobody_came")))


def main() -> None:
    ai = Recorded() if "--llm" in sys.argv else None
    second, scores = SecondReader(ai), defaultdict(Counter)
    name = next((a for a in sys.argv[1:] if not a.startswith("-")), "messages_blind")
    for line in (ROOT / f"eval/data/{name}.jsonl").open(encoding="utf-8"):
        row = json.loads(line)
        today = dt.date.fromisoformat(row.get("today", str(TODAY)))
        got = read_alone(row["text"], today, second, name == "messages_inbox")
        result = "right" if is_right(row, got, today) else "missed" if got.intent is None else "wrong"
        for group in (row["language"], "all"):
            scores[group][result] += 1
        if result != "right" and "--show" in sys.argv:
            print(f"{result} by {got.by}: {row['text']} [{row.get('intent')} {row.get('day_offset')} {row.get('slot')} {row.get('requests', '')}] -> {got.intent} {got.day and (got.day - today).days} {got.slot} {got.requests}")
    for language, n in scores.items():
        print(f"{language:<9} right {n['right']}/{n.total()}, missed {n['missed']}, wrong {n['wrong']}")
    if ai:
        print(f"{len(ai.answers)} answers of the AI on file, {len(ai.unanswered)} texts here without one")


if __name__ == "__main__":
    main()
