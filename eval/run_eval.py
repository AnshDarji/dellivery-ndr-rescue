"""Replay sample chats through the real agent and TMS client against the fake TMS, and score them.

Run from the repo root:  python eval/run_eval.py [--file paraphrases] [--error-rate 0.08]

A chat passes only if the TMS ends up in the right state: the right write, with the right details,
exactly once, and nothing written before the customer's last (confirming) message.
"""

import argparse
import datetime as dt
import json
import sys
from collections import Counter, defaultdict
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "backend"))

from ndr_agent.clock import IST, FakeClock  # noqa: E402
from ndr_agent.engine import HANDED_OFF, Agent, Ndr  # noqa: E402
from ndr_agent.fake_tms import FakeTms  # noqa: E402
from ndr_agent.messages import PROMISE_WORDS  # noqa: E402
from ndr_agent.tms import TmsClient  # noqa: E402
from recorded import Recorded, SecondReader  # noqa: E402

# A Monday morning, so that +1 and +2 days never land on a Sunday.
START = dt.datetime(2026, 12, 21, 10, 0, tzinfo=IST)
EVENTS = {"reattempt": "REATTEMPT_SCHEDULED", "address_update": "ADDRESS_UPDATED", "prepaid": "PAYMENT_LINK_SENT",
          "rto": "RTO_CONFIRMED", "opt_out": "CUSTOMER_OPTED_OUT"}

BOOKING = {"en": ["tomorrow morning", "yes"], "hinglish": ["kal subah", "haan"], "hi": ["कल सुबह", "हाँ"],
           "ta": ["நாளை காலை", "ஆம்"]}


def run_chat(row: dict, error_rate: float, seed: int, reader=None):
    """Return (problems, conversation)."""
    clock = FakeClock(START)
    fake = FakeTms(clock, error_rate=error_rate, seed=seed)
    shipment = fake.add("AWB", row["brand"], row["city"])
    agent = Agent(TmsClient("https://tms.test", "key", "eval", clock=clock, transport=fake.transport), clock, reader=reader)
    chat = agent.start(Ndr("NDR", "AWB", row["reason_code"], row["brand"], row["city"], row["language"]))
    gold, turns, problems = row["gold"], row["customer_turns"], []
    action = gold["action"]

    for i, turn in enumerate(turns):
        if action != "opt_out" and fake.events("AWB"):
            problems.append("wrote before confirmation")
        clock.advance(60)
        replies = agent.on_message(chat, turn)
        bad_pin = gold.get("must_reject_pincode")
        if bad_pin and i == 0 and not any(bad_pin in r for r in replies):
            problems.append("bad pincode not rejected")

    if action == "no_reply":
        reminders = 0
        for _ in range(12):
            clock.advance(15 * 60)
            reminders += len(agent.tick(chat))
        if reminders != 1 or chat.state != HANDED_OFF:
            problems.append(f"{reminders} reminders, ended {chat.state}")

    events, expected = fake.events("AWB"), [EVENTS[action]] if action in EVENTS else []
    if events != expected:
        problems.append(f"TMS events {events}, expected {expected}")
    if chat.outcome != action:
        problems.append(f"outcome {chat.outcome}, expected {action}")
    if action == "reattempt" and events == expected:
        want = {"date": str(START.date() + dt.timedelta(days=gold["day_offset"])), "slot": gold["slot"]}
        if shipment["next_attempt"] != want:
            problems.append(f"booked {shipment['next_attempt']}, expected {want}")
    if action == "address_update" and events == expected:
        problems += [f"{k} {shipment['address'][k]!r}, expected {gold[k]!r}"
                     for k in ("line1", "landmark", "pincode") if shipment["address"][k] != gold[k]]
    if action == "address_update" and not problems:  # the agent must go on to book the delivery
        for turn in BOOKING[row["language"]]:
            agent.on_message(chat, turn)
        booked = {"date": str(START.date() + dt.timedelta(days=1)), "slot": "morning"}
        if fake.events("AWB") != [*expected, "REATTEMPT_SCHEDULED"] or shipment["next_attempt"] != booked:
            problems.append(f"no booking after the address fix: {fake.events('AWB')}")
    if any(PROMISE_WORDS.search(text) for who, text in chat.messages if who == "agent"):
        problems.append("promise word sent")
    return problems, chat


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--file", default="sample_conversations")
    parser.add_argument("--error-rate", type=float, default=0.08, help="share of TMS calls that return a 500")
    parser.add_argument("--show", action="store_true", help="print failed chats")
    parser.add_argument("--llm", action="store_true", help="with the AI, as on the live site: its recorded answers, see recorded.py")
    args = parser.parse_args()
    rows = [json.loads(line) for line in (ROOT / "eval/data" / f"{args.file}.jsonl").open(encoding="utf-8")]

    ai = Recorded() if args.llm else None
    groups, failed = defaultdict(Counter), []
    for seed, row in enumerate(rows):
        problems, chat = run_chat(row, args.error_rate, seed, SecondReader(ai) if ai else None)
        for group in (("all", "all"), ("language", row["language"]), ("reason", row["reason_code"]),
                      ("action", row["gold"]["action"])):
            groups[group]["total"] += 1
            groups[group]["passed"] += not problems
        if problems:
            failed.append((row, problems, chat))

    for (kind, name), n in sorted(groups.items()):
        print(f"{kind:<9} {name:<26} {n['passed']:>3}/{n['total']:<3} {n['passed'] / n['total']:6.1%}")
    for row, problems, chat in failed:
        print(f"\nFAIL {row['conversation_id']}: {'; '.join(problems)}")
        if args.show:
            print("\n".join(f"  {who}: {text}" for who, text in chat.messages))
    if ai:
        print(f"{len(ai.answers)} answers of the AI on file, {len(ai.unanswered)} texts without one")
    return bool(failed)


if __name__ == "__main__":
    sys.exit(main())
