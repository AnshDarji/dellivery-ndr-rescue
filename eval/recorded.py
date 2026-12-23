"""The real AI's answers, kept on file, so that every score with the AI can be repeated without keys, limits or cost.

On file (eval/data/ai_answers.jsonl): the masked text the AI saw, its answer, and a fingerprint of the question we ask it,
so that answers to an old question do not count for a new one. With keys in .env, a text that is not on file yet is asked
live and added. Without keys it stays unanswered, as if the AI were busy: the rules decide, and the score says how many.
"""

import datetime as dt
import json
import sys
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "backend"))

from ndr_agent.config import Settings  # noqa: E402
from ndr_agent.privacy import mask  # noqa: E402
from ndr_agent.reader import QUESTION, Call, Reader, to_understanding  # noqa: E402
from ndr_agent.similar import Similar  # noqa: E402
from ndr_agent.address import holds_address  # noqa: E402
from ndr_agent.understand import REATTEMPT, RTO, Understanding, is_twisted, understand, with_second_opinion  # noqa: E402
from ndr_agent.yes import is_no  # noqa: E402

FILE = ROOT / "eval/data/ai_answers.jsonl"


class Recorded:
    """Answers like `Reader`, from the file first."""

    def __init__(self):
        rows = map(json.loads, FILE.open(encoding="utf-8")) if FILE.exists() else []
        self.answers = {row["saw"]: row["answer"] for row in rows if row["question"] == QUESTION}
        self.live, self.unanswered, self.rupees = Reader(Settings.load()), set(), 0.0

    def read(self, text: str, today: dt.date) -> tuple[Understanding | None, Call | None]:
        saw = mask(text)[:500]
        for _ in range(5 if saw not in self.answers and self.live.ready else 0):
            _, call = self.live.read(text, today)
            if call.answer:
                self.answers[saw], self.rupees = call.answer, self.rupees + call.rupees
                with FILE.open("a", encoding="utf-8") as f:
                    f.write(json.dumps({"question": QUESTION, "saw": saw, "answer": call.answer}, ensure_ascii=False) + "\n")
                break
            time.sleep(12)  # free plans allow a few calls a minute
        if saw not in self.answers:
            self.unanswered.add(saw)
            return None, None
        return to_understanding(self.answers[saw], today), Call("on file", saw, answer=self.answers[saw])


class SecondReader:
    """What the service does for the engine: the AI, unless the text holds an address; for a guess, our own examples."""

    def __init__(self, ai: Recorded | None):
        self.ai, self.similar = ai, Similar()

    def __call__(self, text: str, today: dt.date, guess: bool = True) -> Understanding | None:
        if self.ai and not holds_address(text):
            meaning, call = self.ai.read(text, today)
            if call:
                return meaning
        return self.similar.read(text, today)[0] if guess else None


def read_alone(text: str, today: dt.date, second: SecondReader, first_answer: bool = False) -> Understanding:
    """One message, read as the engine does it. `first_answer`: written as the reply to "Do you still want it?", so a bare yes or no means something."""
    u = understand(text, today)
    if first_answer and u.intent is None and (u.yes or is_no(text)):
        u.intent = REATTEMPT if u.yes else RTO
    if u.yes or u.address.landmark or u.address.pincode:
        return u
    unclear = u.intent is None
    return with_second_opinion(u, second(text, today, unclear), text, unclear) if unclear or is_twisted(text, u) else u
