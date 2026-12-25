"""Run every quality check. Exit code 0 means the project may be committed.

    .venv/bin/python scripts/check.py          all checks
    .venv/bin/python scripts/check.py --fast   without the planted bugs
"""

import os
import re
import shutil
import subprocess
import sys
import tempfile
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]

# Each planted bug breaks a promise the product makes. The tests or evals must notice every one.
# (what breaks, file, code to replace, replacement)
ENGINE, UNDERSTAND, TMS = (f"backend/ndr_agent/{name}.py" for name in ("engine", "understand", "tms"))
YES, WHEN = "backend/ndr_agent/yes.py", "backend/ndr_agent/when.py"
PLANTED_BUGS = [
    ("writes without a yes", ENGINE, "if c.pending and u.yes:", "if c.pending:"),
    ("the stored house and street are read out", "backend/ndr_agent/messages.py", "return line1.replace(kept, KEPT[language], 1) if line1 and kept else line1", "return line1"),
    ("a repaired house number is hidden from the customer", ENGINE, 'fixed = "" if c.address.kept else fix_part(c.address.line1, text)', "fixed = fix_part(c.address.line1, text)"),
    ("a yes with a condition counts as a yes", YES, " and all(w in YES_WORDS or w in around for w in words)", ""),
    ("a yes that names another day counts as a yes", YES, "u.intent == question and u.day in (None, day) and u.slot in (None, slot)", "u.intent == question"),
    ("words we do not know next to a yes are ignored", YES, "all(word in harmless for word in _words(besides))", "True"),
    ("yes, morning and evening books one of them", YES, " and not u.another_time", ""),
    ("a reminder asks for a yes to a time that is over", ENGINE, "if c.day and not self._is_bookable(c.day, c.slot):\n            if c.pending", "if False:\n            if c.pending"),
    ("a new language is answered even after a STOP", ENGINE, "if self._silenced(c) or language not in", "if language not in"),
    ("yes, I will take it sends the parcel back", YES, "around = PLAIN if question == RTO else FILLER | ALSO[question]", "around = FILLER | ALSO[question]"),
    ("yes, and come tomorrow loses the new address", YES, "goes_on = question == ADDRESS and u.intent == REATTEMPT and (u.day or u.slot)", "goes_on = False"),
    ("the fourth floor replaces the flat", ENGINE, "if c.address.line1 and new.extra:", "if False:"),
    ("the note for the rider is lost with a new time", ENGINE, "if u.no and c.pending == REATTEMPT and intent is None:", "if u.no and c.pending == REATTEMPT:"),
    ("sorry changes the language to English", UNDERSTAND, 'if current not in (None, "en") and all(word in _LOAN for word in english):', "if False:"),
    ("not today counts as no to the parcel", YES, "and all(w in NO_WORDS or w in NO_FILLER for w in words)", ""),
    ("a STOP with more words is not heard", UNDERSTAND, 'for part in re.split(r"[.,!?।\\n]| - ", FRIENDLY.sub(" ", text)))', "for part in [text])"),
    ("stop the return silences the customer", UNDERSTAND, 'STOP.search(part) and _only(AROUND_STOP, STOP.sub(" ", part))', "STOP.search(part)"),
    ("a wish next to a STOP is lost", ENGINE, "c.wish_after_stop = u.also_wants", "pass"),
    ("the note that nobody came never reaches the courier", ENGINE, "note=courier_note(c.requests, c.nobody_came)", "note=courier_note(c.requests, False)"),
    ("a request for the rider is lost", ENGINE, " + [code for code in u.requests if code not in asked]", ""),
    ("a yes covers a wish that our question did not name", ENGINE, "u.yes = False  # the question", "pass  # the question"),
    ("a denied cancel is read as a cancel", UNDERSTAND, 'WHO_CANCELLED.sub(" ", NOT_CANCELLED.sub(" ", text))))', 'WHO_CANCELLED.sub(" ", text)))'),
    ("an empty ok counts as booked", TMS, "if applied(result) and not result.get(REPLAYED):", "if True:"),
    ("trusts an old answer of the courier system", TMS, "if applied(result) and not result.get(REPLAYED):", "if applied(result):"),
    ("STOP does not count in a second chat", ENGINE, "in self.opted_out:\n            c.state, c.outcome, c.pending", "in set():\n            c.state, c.outcome, c.pending"),
    ("a second phone call", ENGINE, "if c.called or c.state not in", "if c.state not in"),
    ("a new key for each body allows two bookings", TMS,
     "key = idempotency_key(self.tenant, ndr_id, action + suffix)", "key = idempotency_key(self.tenant, ndr_id, action + str(body))"),
    ("STOP is not saved in the TMS", ENGINE, "self.tms.opt_out(c.ndr.ndr_id, c.ndr.awb)", "pass"),
    ("keeps talking after STOP", ENGINE, "if not self._silenced(c):\n            if not c.language_chosen", "if True:\n            if not c.language_chosen"),
    ("claims a booking when the outcome is unknown", TMS, "if applied(shipment):\n                return", "if True:\n                return"),
    ("books a slot that has passed", ENGINE,
     "too_late = action == REATTEMPT and not self._is_bookable(c.day, c.slot)", "too_late = False"),
    ("accepts any pincode", ENGINE, "if not serviceable:", "if False:"),
    ("a reminder hides the question a yes will answer", ENGINE, "self._ask(c)  # a", "pass  # a"),
    ("confirms an old booking as the new one", TMS, "and date in booked and slot in booked", ""),
    ("HELP is ignored", ENGINE, "if intent == HUMAN:", "if False:"),
    ("STOP is ignored after a handover", ENGINE, "if u.intent == OPT_OUT:", "if u.intent == OPT_OUT and c.state != HANDED_OFF:"),
    ("asks about a delivery before its time is over", ENGINE, "if due and (waited or due <= self.clock.now()):", "if due:"),
    ("a broken promise counts as a rescue", "backend/ndr_agent/metrics.py", ' and c.data.get("visit") not in ("nobody", "not_received")', ""),
    ("the judges' chats get an extra question", "backend/ndr_agent/service.py", 'return channel != "eval"', "return True"),
    ("the team can promise a discount", "backend/ndr_agent/service.py", "if promises_money(text, c.ndr.cod_amount):", "if False:"),
    ("the AI can overrule a word about money", UNDERSTAND, "u.yes or u.intent in (OPT_OUT, PRICE):", "u.yes or u.intent in (OPT_OUT,):"),
    ("a pause does not stop the agent", "backend/ndr_agent/service.py", "if paused:  # only", "if False:  # only"),
    ("a pause also stops STOP", "backend/ndr_agent/service.py", "if is_opt_out(m.text, question)]", "if False]"),
    ("goes on after losing its turn on a chat", "backend/ndr_agent/service.py", "if not saved:", "if False:"),
    ("the team writes while the agent does", "backend/ndr_agent/service.py", "if not lease:\n            raise", "if False:\n            raise"),
    ("asks again for a day although the delivery is booked", "backend/ndr_agent/service.py", "if c.outcome in (REATTEMPT, RTO):", "if False:"),
    ("handing back ends the search for a lost booking", "backend/ndr_agent/service.py", 'if mode == "agent" and c.desk_reason in UNKNOWN:', "if False:"),
    ("a booking begun before a crash stays unknown to the team", "backend/ndr_agent/service.py", " or self._was_writing(conversation_id)", ""),
    ("an order saved during a pause is never written to", "backend/ndr_agent/service.py", "or not new and self._has_chat(row)", "or not new"),
    ("always replies in English", ENGINE, "c.language = detect_language(text, c.language)", "c.language = 'en'"),
    ("saves the wrong city", ENGINE, '"city": self._city(c)', '"city": "Delhi"'),
    ("a yes to a person of the team counts for our question", ENGINE, "if c.pending and u.yes and instead:", "if False:"),
    ("a changed mind does not stop an unconfirmed write", ENGINE, "and self._takes_it_back(c, u):", "and False:"),
    ("books over a booking the team made", ENGINE, "if self.tms.settled_otherwise(", "if False and self.tms.settled_otherwise("),
    ("reads a day the customer ruled out as a request", WHEN, "when.refused |= busy", "pass"),
    ("books at the wrong address", ENGINE, 'or c.expecting == "line1" and not c.misses)', ")"),
    ("a spare key is used to get past the daily limit", "backend/ndr_agent/reader.py", 'return response.status_code in (400, 401, 403) and "api key" in response.text.lower()', "return response.status_code >= 400"),
    ("a name reaches the AI company", "backend/ndr_agent/privacy.py", "return _hide_names(text)", "return text"),
]

SECRETS = re.compile(
    r"AKIA[0-9A-Z]{16}|sk-ant-[\w-]{20,}|gh[pousr]_\w{30,}|-----BEGIN [A-Z ]*PRIVATE KEY-----"
    r"|(?:api_key|secret|password|token)\s*[=:]\s*[\"'][^\"'\s]{16,}[\"']", re.I)
PHONE = re.compile(r"(?<![\d.])(?:\+?91[ -]?)?[6-9]\d{9}(?![\d.])")
FAKE_PHONES = {"9876543210"}  # the usual placeholder, used in tests


def run(*command, cwd=ROOT) -> tuple[bool, str]:
    done = subprocess.run([sys.executable, *command], cwd=cwd, capture_output=True, text=True)
    return done.returncode == 0, (done.stdout + done.stderr).strip()


def lint():
    return run("-m", "ruff", "check", "--output-format=concise", "backend", "eval", "scripts")


def tests():
    ok, out = run("-m", "pytest", "-q", "-x", "-n", "auto", cwd=ROOT / "backend")
    return ok, out.splitlines()[-1] if ok else out


def evals():
    lines, ok = [], True
    for name in ("sample_conversations", "paraphrases"):
        passed, out = run("eval/run_eval.py", "--file", name)
        ok &= passed
        total = next((line for line in out.splitlines() if line.startswith("all ")), out)
        lines.append(f"{name}: {' '.join(total.split()[2:])}" if passed else out)
    return ok, "\n".join(lines)


def private_data():
    files = subprocess.run(["git", "ls-files", "-co", "--exclude-standard"], cwd=ROOT, capture_output=True, text=True)
    problems = []
    for name in files.stdout.splitlines():
        try:
            text = (ROOT / name).read_text(encoding="utf-8")
        except (UnicodeDecodeError, FileNotFoundError):
            continue
        for number, line in enumerate(text.splitlines(), 1):
            if SECRETS.search(line):
                problems.append(f"{name}:{number} looks like a secret")
            if any(re.sub(r"\D", "", p)[-10:] not in FAKE_PHONES for p in PHONE.findall(line)):
                problems.append(f"{name}:{number} looks like a phone number")
    return not problems, "\n".join(problems)


def planted_bugs_fit():
    """Quick, so it runs before every commit: each planted bug must still find the one line it changes."""
    lost = [what for what, name, old, _ in PLANTED_BUGS if (ROOT / name).read_text(encoding="utf-8").count(old) != 1]
    return not lost, "\n".join(f"{what}: the code it changes has moved, update PLANTED_BUGS" for what in lost)


def safety_checker():
    """Three messages deep, one process per reason. The ordinary tests go two deep."""
    code = ("import sys; from ndr_agent import checker; found = checker.check(3, (sys.argv[1],)); "
            "print(found['states'], 'states', *found['violations'][:3], sep='; '); sys.exit(bool(found['violations']))")
    with ThreadPoolExecutor(3) as pool:
        walks = list(pool.map(lambda reason: run("-c", code, reason, cwd=ROOT / "backend"), ("CUSTOMER_NOT_REACHABLE", "ADDRESS_ISSUE", "COD_NOT_READY")))
    return all(ok for ok, _ in walks), "\n".join(text for ok, text in walks if not ok)


def random_rounds():
    """Everything that can go wrong, mixed at random. A tenth of it runs with the ordinary tests."""
    return run("backend/tests/test_random_rounds.py", "1000")


def planted_bugs():
    def plant(bug):
        what, name, old, new = bug
        with tempfile.TemporaryDirectory() as tmp:
            copy = Path(tmp)
            for folder in ("backend", "eval"):
                shutil.copytree(ROOT / folder, copy / folder, ignore=shutil.ignore_patterns("__pycache__", "*.egg-info"))
            source = (copy / name).read_text(encoding="utf-8")
            (copy / name).write_text(source.replace(old, new), encoding="utf-8")
            # The slow ones are left out: the ordinary tests must notice these on their own.
            quick = ("-m", "pytest", "-q", "-x", "--ignore=tests/test_checker.py", "--ignore=tests/test_hard_chats.py", "--ignore=tests/test_random_rounds.py")
            caught = not run(*quick, cwd=copy / "backend")[0] or not run("eval/run_eval.py", cwd=copy)[0]
            return None if caught else f"{what}: nothing noticed"

    with ThreadPoolExecutor(os.cpu_count()) as pool:
        missed = [problem for problem in pool.map(plant, PLANTED_BUGS) if problem]
    return not missed, "\n".join(missed) or f"{len(PLANTED_BUGS)} of {len(PLANTED_BUGS)} caught"


def main() -> int:
    checks = [lint, tests, evals, private_data, planted_bugs_fit] + [safety_checker, random_rounds] * ("--fast" not in sys.argv)
    with ThreadPoolExecutor(len(checks)) as pool:
        results = list(zip(checks, pool.map(lambda check: check(), checks), strict=True))
    if "--fast" not in sys.argv:
        results.append((planted_bugs, planted_bugs()))
    for check, (ok, detail) in results:
        print(f"{'PASS' if ok else 'FAIL'}  {check.__name__.replace('_', ' ')}" + (f"\n{detail}" if detail else ""))
    return 0 if all(ok for _, (ok, _) in results) else 1


if __name__ == "__main__":
    sys.exit(main())
