"""Measure everything the Proof page and docs/eval-report.md show, and write both. Takes about a minute.

    .venv/bin/python eval/report.py            rules only
    .venv/bin/python eval/report.py --llm      also asks Groq and Gemini, using the keys in .env
"""

import datetime as dt
import json
import sys
import time
from collections import Counter, defaultdict
from concurrent.futures import ProcessPoolExecutor
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "backend"))

from ndr_agent import checker, lab  # noqa: E402
from ndr_agent.config import Settings  # noqa: E402
from ndr_agent.reader import Reader  # noqa: E402
from ndr_agent.similar import Similar  # noqa: E402
from ndr_agent.understand import understand  # noqa: E402
from run_eval import run_chat  # noqa: E402

TODAY = dt.date(2026, 12, 21)
DATA = ROOT / "eval/data"


def rows(name: str) -> list[dict]:
    return [json.loads(line) for line in (DATA / f"{name}.jsonl").open(encoding="utf-8")]


def chats() -> dict:
    groups = defaultdict(lambda: {"right": 0, "total": 0})
    for seed, row in enumerate(rows("sample_conversations")):
        passed = not run_chat(row, 0.08, seed)[0]
        for group in ("all", f"language:{row['language']}", f"outcome:{row['gold']['action']}"):
            groups[group]["total"] += 1
            groups[group]["right"] += passed

    def pick(kind):
        return {name.split(":")[1]: score for name, score in groups.items() if name.startswith(kind)}
    return {"all": groups["all"], "by_language": pick("language:"), "by_outcome": pick("outcome:")}


def single_messages(reader: Reader | None, name: str) -> dict:
    """Read one message at a time as the service does: rules, then the AI if there is one, then our examples."""
    similar = Similar()
    scores, cost, asked = defaultdict(Counter), 0.0, 0
    for row in rows(name):
        got = understand(row["text"], TODAY)
        if got.intent is None and not (got.yes or got.address.landmark or got.address.pincode):
            use_ai = reader and not got.address.line1
            read, call = reader.read(row["text"], TODAY) if use_ai else (None, None)
            for _ in range(4 if use_ai else 0):  # free plans allow a few calls a minute; we measure understanding, not the plan
                if call and call.answer:
                    break
                time.sleep(20)
                read, call = reader.read(row["text"], TODAY)
            asked, cost = asked + bool(use_ai), cost + (call.rupees if call else 0)
            if not (call and call.answer):
                read, _ = similar.read(row["text"], TODAY)
            got = read or got
        right = got.intent == row["intent"]
        if row["intent"] == "reattempt":
            right = right and ((got.day - TODAY).days if got.day else None, got.slot) == (row["day_offset"], row["slot"])
        result = "right" if right else "missed" if got.intent is None else "wrong"
        for group in ("all", row["language"]):
            scores[group][result] += 1
    if reader:
        print(f"{name}: asked the LLM {asked} times, {cost:.3f} rupees in total")
    return {group: {"right": n["right"], "missed": n["missed"], "wrong": n["wrong"]} for group, n in scores.items()}


def speed(levels: list[dict]) -> str:
    lines = [f"| {n['customers']} | {n['p50']} s | {n['p95']} s | {n['p99']} s | {n['errors']} | {n['booked_once']} |" for n in levels]
    return "\n".join(["", "## Speed, when many customers write at once",
                      "Made by `eval/load_test.py` on a 4-core cloud machine with a copy of the courier system that takes 0.2 seconds per call. "
                      "Without the AI step, and not on the live server, which is smaller. Nobody waits for more than one message at a time.", "",
                      "| Customers at once | Half answered within | 95% within | 99% within | Errors | Booked once |", "|---|---|---|---|---|---|", *lines, ""])


def table(title: str, scores: dict) -> str:
    lines = [f"| {title} | Right |", "|---|---|"] + [f"| {k} | {v['right']} of {v['total']} |" for k, v in scores.items()]
    return "\n".join(lines)


if __name__ == "__main__":
    reader = Reader(Settings.load()) if "--llm" in sys.argv else None
    if reader and not reader.ready:
        sys.exit("Set GROQ_API_KEY or GEMINI_API_KEY in .env first")
    with ProcessPoolExecutor() as pool:
        walk = [pool.submit(checker.check, 3, (reason,)) for reason in ("CUSTOMER_NOT_REACHABLE", "ADDRESS_ISSUE", "COD_NOT_READY")]
        sample, broken = pool.submit(chats), pool.submit(lab.run, 100, 0.3)
        messages = single_messages(reader, "messages_blind")
        studied = sum(single_messages(None, name)["all"]["right"] for name in ("messages", "messages_fresh", "messages_unseen"))
        walks, sample, broken = [w.result() for w in walk], sample.result(), broken.result()
    who = "our rules, then the AI for what they miss" if reader else "our rules and our own examples; the AI step is not measured yet"
    states = {"depth": 3, "states": sum(w["states"] for w in walks), "steps_tried": sum(w["steps_tried"] for w in walks),
              "violations": sum(len(w["violations"]) for w in walks)}
    report = {"made_on": str(dt.date.today()), "chats": sample, "messages": messages, "reader": who, "checker": states}
    path = ROOT / "backend/ndr_agent/report.json"
    if path.exists():  # made by eval/crash_test.py and eval/load_test.py
        before = json.loads(path.read_text(encoding="utf-8"))
        report |= {name: before[name] for name in ("crash", "load") if name in before}
    path.write_text(json.dumps(report, ensure_ascii=False, indent=1), encoding="utf-8")

    ours, simple = broken["ours"], broken["simple"]
    text = f"""# Evaluation report

Made by `eval/report.py` on {report['made_on']}. Do not edit by hand.

## Sample chats: {sample['all']['right']} of {sample['all']['total']}
A chat passes only if the TMS ends up exactly right: the right write, once, with the right details, and nothing before a yes. 8% of TMS calls fail on purpose. After each address fix the chat goes on to book the delivery.

**Limits:** the 300 chats reuse a small set of sentences and the rules were written after reading them. This shows that the flow works, not that we understand real customers.

{table('Language', sample['by_language'])}

{table('Outcome', sample['by_outcome'])}

## New, messy messages: {messages['all']['right']} of {sum(messages['all'].values())}
Read by {who}. "Asked again" is safe. "Wrong" costs the customer an extra message, because nothing is saved without a yes.

**How fair is this?** We wrote these 105 messages after improving the agent and ran them once: 66 were right. The agent we had the day before got 37. After that first run we fixed a few day names and tuned the matcher on its own examples, so the score above is a little flattered. On the 291 messages we did study it gets {studied}, which says little.

| | Right | Asked again | Wrong |
|---|---|---|---|
""" + "\n".join(f"| {k} | {v['right']} | {v['missed']} | {v['wrong']} |" for k, v in messages.items()) + f"""

## Failing TMS: 100 customers, 30% of calls fail
Half of the failures lose the answer after the write went through. The simple agent retries without an idempotency key.

| | Simple agent | Ours |
|---|---|---|
| Booked once | {simple['booked_once']} | {ours['booked_once']} |
| Courier sent twice | {simple['booked_twice']} | {ours['booked_twice']} |
| Told "booked" when it was not | {simple['wrongly_confirmed']} | {ours['wrongly_confirmed']} |

## Safety checker: {states['violations']} broken promises
{states['states']:,} conversation states and {states['steps_tried']:,} steps, {states['depth']} steps deep, over {len(checker.MESSAGES)} messages, silence, and a TMS that is down or loses answers. It covers those messages in every order, not every possible sentence.
"""
    text += speed(report["load"]) if "load" in report else ""
    (ROOT / "docs/eval-report.md").write_text(text, encoding="utf-8")
    print(json.dumps({"chats": sample["all"], "messages": messages["all"], "lab": broken, "checker": states}))
