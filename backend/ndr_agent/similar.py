"""Reads a message by asking: which of our examples does it look like?

It runs on our own server, so it needs no key, costs nothing and shows nothing to an AI company.
Messages are compared by their small pieces of 2 to 4 letters, which survives typing mistakes
("delivry", "nhi chahye"). When the best examples disagree or are not close, it says nothing.
"""

import datetime as dt
import math
from collections import Counter, defaultdict
from pathlib import Path

from .spelling import clean, usual
from .understand import NOT_ORDERED, OPT_OUT, REATTEMPT, RTO, Understanding, understand

CLOSE = 0.30  # how alike the best example must be, from 0 to 1
VERY_CLOSE = 0.45  # for a STOP, which cannot be taken back
AGREE = 0.6  # the share of the votes one meaning needs


def _pieces(text: str) -> Counter:
    text = f" {clean(text).lower().strip(' .!?।')} "
    return Counter(text[i:i + size] for size in (2, 3, 4) for i in range(len(text) - size + 1))


class Similar:
    def __init__(self, path: Path = Path(__file__).parent / "examples.txt"):
        meaning, self.examples = "", []
        for line in path.read_text(encoding="utf-8").splitlines():
            if line.startswith("["):
                meaning = line.strip("[]")
            elif line and not line.startswith("#"):
                self.examples.append((line, meaning))
        pieces = [_pieces(text) for text, _ in self.examples]
        seen = Counter(piece for p in pieces for piece in p)
        # Rare pieces say more about the meaning than common ones.
        self.weight = {piece: math.log((len(pieces) + 1) / count) for piece, count in seen.items()}
        self.vectors = [self._vector(p) for p in pieces]

    def _vector(self, pieces: Counter) -> dict[str, float]:
        v = {piece: (1 + math.log(n)) * self.weight.get(piece, math.log(len(self.examples) + 1)) for piece, n in pieces.items()}
        length = math.sqrt(sum(x * x for x in v.values())) or 1
        return {piece: x / length for piece, x in v.items()}

    def nearest(self, text: str, count: int = 5) -> list[tuple[float, str, str]]:
        """The most alike examples: (how alike, example, meaning)."""
        asked = self._vector(_pieces(text))
        scores = [(sum(x * v.get(piece, 0) for piece, x in asked.items()), *example)
                  for v, example in zip(self.vectors, self.examples, strict=True)]
        return sorted(scores, reverse=True)[:count]

    def read(self, text: str, today: dt.date) -> tuple[Understanding | None, str | None]:
        """The meaning and the example it was taken from, or nothing."""
        best = self.nearest(text)
        votes = defaultdict(float)
        for alike, _, meaning in best:
            votes[meaning] += alike ** 2  # a close example counts far more than a distant one
        meaning = max(votes, key=votes.get)
        needed = VERY_CLOSE if meaning == OPT_OUT else CLOSE
        example = next(example for _, example, m in best if m == meaning)
        if best[0][0] < needed or votes[meaning] < AGREE * sum(votes.values()) or meaning == "other":
            return None, None
        u = Understanding(intent=meaning, by="examples")
        if meaning == REATTEMPT:
            said = understand(text, today)  # days and times always come from the rules, never from a guess
            u.day, u.slot, u.nobody_came = said.day, said.slot, said.nobody_came or understand(example, today).nobody_came
        if meaning == RTO:
            u.rto_reason = "customer says not ordered" if NOT_ORDERED.search(usual(clean(example))) else "customer does not want it"
        return u, example
