"""Measure everything the Proof page and docs/eval-report.md show, and write both. Takes about a minute.

    .venv/bin/python eval/report.py            rules only
    .venv/bin/python eval/report.py --llm      also asks Groq and Gemini, using the keys in .env
"""

import datetime as dt
import json
import sys
from collections import defaultdict
from concurrent.futures import ProcessPoolExecutor
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "backend"))

from ndr_agent import checker, lab  # noqa: E402
from ndr_agent.address import holds_address  # noqa: E402
from recorded import Recorded, SecondReader, read_alone  # noqa: E402
from run_eval import run_chat  # noqa: E402
from run_messages import is_right  # noqa: E402
from whole_chats import load, play  # noqa: E402

TODAY = dt.date(2026, 12, 21)
DATA = ROOT / "eval/data"


def rows(name: str) -> list[dict]:
    return [json.loads(line) for line in (DATA / f"{name}.jsonl").open(encoding="utf-8")]


class CountsQuestions(SecondReader):
    """How often the AI would be asked. A text with an address never goes to it."""
    asked = 0

    def __call__(self, text, today, guess=True):
        self.asked += not holds_address(text)
        return super().__call__(text, today, guess)


def chats(with_ai: bool) -> dict:
    second = CountsQuestions(Recorded() if with_ai else None)
    groups = defaultdict(lambda: {"right": 0, "total": 0})
    use = {"chats": 0, "answered": 0, "messages": 0, "rescued": 0}  # of the customers who answer
    for seed, row in enumerate(rows("sample_conversations")):
        problems, chat = run_chat(row, 0.08, seed, second)
        passed, answers = not problems, bool(row["customer_turns"])
        use["chats"] += 1
        use["answered"] += answers
        use["messages"] += answers * sum(who == "agent" for who, _ in chat.messages)
        use["rescued"] += row["gold"]["action"] in ("reattempt", "address_update", "prepaid")
        for group in ("all", f"language:{row['language']}", f"outcome:{row['gold']['action']}"):
            groups[group]["total"] += 1
            groups[group]["right"] += passed

    def pick(kind):
        return {name.split(":")[1]: score for name, score in groups.items() if name.startswith(kind)}
    return {"all": groups["all"], "by_language": pick("language:"), "by_outcome": pick("outcome:"), "use": use | {"questions": second.asked}}


QUESTION, MESSAGE, CALL = 1.58 / 53, 0.115, 5.0  # rupees. 53 questions to the AI cost ₹1.58 at list prices; the other two are linked in the report


def cost(use: dict, share: float) -> dict:
    """Rupees per rescued order when this share of the customers answers. The others get a message, a reminder and one call."""
    per_answer = {name: use[name] / use["answered"] for name in ("messages", "questions", "rescued")}
    rescued, silent = share * per_answer["rescued"], 1 - share
    parts = {"AI": share * per_answer["questions"] * QUESTION, "WhatsApp": (share * per_answer["messages"] + silent * 2) * MESSAGE, "Calls": silent * CALL}
    return {name: amount / rescued for name, amount in (parts | {"Together": sum(parts.values())}).items()}


def cost_table(use: dict) -> str:
    share = use["answered"] / use["chats"]
    samples, desk = cost(use, share), cost(use, 0.35)
    rupees = lambda amount: f"₹{amount:.2f}" if amount >= 0.01 else "under 1 paisa"  # noqa: E731
    lines = [f"| {'**Together**' if name == 'Together' else name} | {rupees(samples[name])} | {rupees(desk[name])} |" for name in samples]
    return "\n".join([
        f"## Cost per rescued order: ₹{samples['Together']:.2f}, or ₹{desk['Together']:.0f} if only 35% answer",
        f"Calculated from the {use['chats']} sample chats: {use['questions']} questions to the AI and {use['messages'] / use['answered']:.1f} messages from us per customer who answers. The goal is ₹10.", "",
        f"| Rupees per rescued order | {share:.0%} answer, as in the samples | 35% answer, as the desk reaches today |", "|---|---|---|", *lines, "",
        "Prices: the AI at its list price (53 questions cost ₹1.58), a WhatsApp message in India [₹0.115](https://www.business-standard.com/world-news/whatsapp-business-pricing-changes-from-today-what-indian-firms-should-know-126100100165_1.html), "
        "an automatic call [₹5](https://help.delhivery.com/docs/smartndr), which is what Delhivery asks for one.", "",
        f"**What this tells finance:** the calls cost {desk['Calls'] / desk['Together']:.0%} of it, not the AI. Without calls it is ₹{desk['Together'] - desk['Calls']:.2f} even when only 35% answer. So a brand can switch calls off (`calls` in `brands.toml`). A return costs ₹150 to ₹200. "
        "**Limits:** real customers write more than these samples, and we send nothing by WhatsApp or phone yet. No rescue is counted for a call, although that is what calls are for. Server and staff are not included."])


def score(second: SecondReader, name: str) -> int:
    """How many are right today: whole chats by what the courier system holds, single messages by their meaning."""
    if name.startswith("chats"):
        return sum(play(chat)[0] == chat["tms"] for chat in load(name))
    return sum(is_right(row, read_alone(row["text"], day, second, name == "messages_inbox"), day)
               for row in rows(name) for day in [dt.date.fromisoformat(row.get("today", str(TODAY)))])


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
    ai = Recorded() if "--llm" in sys.argv else None
    with ProcessPoolExecutor() as pool:
        walk = [pool.submit(checker.check, 3, (reason,)) for reason in ("CUSTOMER_NOT_REACHABLE", "ADDRESS_ISSUE", "COD_NOT_READY")]
        sample, broken = pool.submit(chats, bool(ai)), pool.submit(lab.run, 100, 0.3)
        first = json.loads((DATA / "first_try.json").read_text(encoding="utf-8"))
        now = {name: (score(SecondReader(None), name), score(SecondReader(ai), name) if ai else None) for name in first}
        walks, sample, broken = [w.result() for w in walk], sample.result(), broken.result()
    messages = first["messages_inbox"]["by_language"]
    who = "our rules and our own examples, without the AI"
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
A chat passes only if the TMS ends up exactly right: the right write, once, with the right details, and nothing before a yes. 8% of TMS calls fail on purpose.

The address chats of the client end when the corrected address is saved, and we check exactly that. A corrected address alone brings no parcel, so our agent then asks for a day. We add two messages of our own to those chats and check that booking as well.

**Limits:** the 300 chats reuse a small set of sentences and the rules were written after reading them. This shows that the flow works, not that we understand real customers.

{table('Language', sample['by_language'])}

{table('Outcome', sample['by_outcome'])}

## New messages, first try: {messages['all']['right']} of {sum(messages['all'].values())}
Two AI writers who had seen neither our code nor our rules wrote 120 messages like a normal week's inbox. We ran them **once** with {who}: its free daily limit was used up. A day later we gave the same old code the AI's answers: **{first["messages_inbox"]["right_with_ai"]} of {first["messages_inbox"]["of"]}**. "Asked again" is safe. "Wrong" costs the customer an extra message, because nothing is saved without a yes.

| | Right | Asked again | Wrong |
|---|---|---|---|
""" + "\n".join(f"| {k} | {v['right']} | {v['missed']} | {v['wrong']} |" for k, v in messages.items()) + f"""

**Every set we have, and what became of it.** Only the first try says something about messages we have never seen. "Today" shows that the causes were fixed, no more than that. No real customer has written to us yet.

| Written by | First try | Today, without AI |{" Today, with AI |" if ai else ""}
|---|---|---|{"---|" if ai else ""}
""" + "\n".join(f"| {f['who']} | {f['right']} of {f['of']}{' (with AI)' if f['ai'] else ''} | {now[name][0]} |" + (f" {now[name][1]} |" if ai else "") for name, f in first.items()) + f"""

First tries can be repeated with the code of the commit in `eval/data/first_try.json`.

{cost_table(sample['use'])}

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
