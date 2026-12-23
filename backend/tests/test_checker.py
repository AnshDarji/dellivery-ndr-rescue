import json
import secrets
from pathlib import Path

from ndr_agent import checker, lab, tms
from ndr_agent.engine import Agent


def problems(depth=2):
    return {v["problem"] for v in checker.check(depth)["violations"]}


def test_no_promise_is_broken():
    assert problems() == set()


def test_checker_notices_a_key_that_changes(monkeypatch):
    monkeypatch.setattr(tms, "idempotency_key", lambda *a: secrets.token_hex(8))
    monkeypatch.setattr(tms.TmsClient, "MAX_ATTEMPTS", 1)
    write = tms.TmsClient._write

    def retry_with_new_key(self, *args):
        try:
            return write(self, *args)
        except tms.TmsUnavailable:
            return write(self, *args)
    monkeypatch.setattr(tms.TmsClient, "_write", retry_with_new_key)
    monkeypatch.setattr(tms.TmsClient, "shipment", lambda self, awb: {})
    assert "two bookings" in problems()


def test_checker_notices_the_reminder_bug_we_once_had(monkeypatch):
    def old_tick(self, c):
        if c.state == "active":
            self._say(c, "reminder")
            return [c.messages[-1][1]]
        return []
    monkeypatch.setattr(Agent, "tick", old_tick)
    assert any("without a yes to exactly that question" in p for p in problems(3))


def test_lab_compares_fairly():
    result = lab.run(chats=40)
    assert result["ours"]["booked_twice"] == 0 and result["ours"]["wrongly_confirmed"] == 0
    assert result["simple"]["booked_twice"] > 0
    calm = lab.run(chats=10, failure_rate=0)
    assert calm["simple"]["booked_once"] == calm["ours"]["booked_once"] == 10  # equal when nothing fails


def test_the_report_we_publish_has_no_broken_promise():
    report = json.loads((Path(__file__).parents[1] / "ndr_agent/report.json").read_text(encoding="utf-8"))
    assert report["checker"]["violations"] == 0 and report["chats"]["all"]["right"] == report["chats"]["all"]["total"]
