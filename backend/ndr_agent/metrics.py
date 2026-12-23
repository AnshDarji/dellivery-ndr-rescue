"""Numbers for the console. Test chats from the judges' hooks are left out."""

import datetime as dt
from collections import Counter
from statistics import median

from sqlalchemy import func, select

from . import db
from .clock import IST

RESCUED = ("reattempt", "address_update", "prepaid")
RUPEES_PER_RETURN = 175  # the brief says a return costs 150 to 200


def is_rescued(c: db.ConversationRow) -> bool:
    """Solved by the agent, unless the customer told us afterwards that the parcel did not come."""
    return c.outcome in RESCUED and c.data.get("visit") not in ("nobody", "not_received")


def visits(events, chats) -> dict:
    """What customers answered after the promised time. Every promise counts once, also when a new one followed."""
    answers = Counter(e["answer"] for e in events)
    return {**{name: answers[name] for name in ("came", "nobody", "not_received", "unclear")},
            "no_answer": sum(c.data.get("visit") == "asked" for c in chats)}


def place(c: db.ConversationRow) -> str:
    """Where one failed delivery is now. Each chat is in exactly one place, so the parts add up."""
    if is_rescued(c):  # first, so this part always equals the "rescued" count
        return "rescued"
    if c.state == "opted_out":
        return "stopped"
    if c.state == "handed_off" or c.mode == "human":
        return "desk"
    if c.outcome == "rto":
        return "returned"
    return "waiting" if c.state == "active" else "other"


def last_days(pairs, today: dt.date, count: int = 7) -> list[dict]:
    """One line per day in India, oldest first."""
    result = []
    for ago in range(count - 1, -1, -1):
        date = today - dt.timedelta(days=ago)
        new = [(c, n) for c, n in pairs if c.created_at.astimezone(IST).date() == date]
        solved = [(c, n) for c, n in pairs if c.resolved_at and c.resolved_at.astimezone(IST).date() == date]
        minutes = [(c.resolved_at - n.attempted_at).total_seconds() / 60 for c, n in solved]
        result.append({"date": date.isoformat(), "contacted": len(new), "fast": sum(within_30_min(c, n) for c, n in new),
                       "rescued": sum(is_rescued(c) for c, _ in solved), "minutes": round(median(minutes), 1) if minutes else None})
    return result


def within_30_min(c: db.ConversationRow, n: db.NdrRow) -> bool:
    return (c.created_at - n.attempted_at).total_seconds() <= 1800


def compute(session, now: dt.datetime) -> dict:
    with session() as s:
        pairs = s.execute(select(db.ConversationRow, db.NdrRow).join(
            db.NdrRow, (db.NdrRow.tenant_id == db.ConversationRow.tenant_id) & (db.NdrRow.ndr_id == db.ConversationRow.ndr_id))
            .where(db.ConversationRow.channel != "eval")).all()
        spent = s.scalar(select(func.coalesce(func.sum(db.LlmCallRow.rupees), 0.0))) or 0.0
        llm_calls = s.scalar(select(func.count()).select_from(db.LlmCallRow))
        groups = dict(s.execute(select(db.NdrRow.group, func.count()).group_by(db.NdrRow.group)).all())
        bookings = Counter(s.scalars(select(db.WriteRow.conversation_id).where(
            db.WriteRow.action == "reattempt", db.WriteRow.status == "confirmed")))
        answers = list(s.scalars(select(db.EventRow.data).join(db.ConversationRow, db.ConversationRow.id == db.EventRow.conversation_id).where(
            db.EventRow.kind == "visit", db.ConversationRow.channel != "eval")))
        writes = dict(s.execute(select(db.WriteRow.status, func.count()).group_by(db.WriteRow.status)).all())
    chats = [c for c, _ in pairs]
    rescued = [c for c in chats if is_rescued(c)]
    minutes = sorted((c.resolved_at - n.attempted_at).total_seconds() / 60 for c, n in pairs if c.resolved_at)
    fast = sum(within_30_min(c, n) for c, n in pairs)
    where = Counter(map(place, chats))

    def by(key):
        total, saved = Counter(map(key, pairs)), Counter(key(p) for p in pairs if is_rescued(p[0]))
        return [{"name": name, "chats": n, "rescued": saved[name]} for name, n in total.most_common()]

    return {
        "contacted": len(chats), "contacted_within_30_min": fast,
        "resolved": sum(c.resolved_at is not None for c in chats), "rescued": len(rescued),
        "rescued_percent": round(100 * len(rescued) / len(chats), 1) if chats else None,
        "minutes_to_resolve_median": round(median(minutes), 1) if minutes else None,
        "minutes_to_resolve_p90": round(minutes[int(0.9 * (len(minutes) - 1))], 1) if minutes else None,
        "opted_out": sum(c.state == "opted_out" for c in chats),
        "with_desk": sum(c.state == "handed_off" or c.mode == "human" for c in chats),
        "nobody_came": sum(bool(c.data.get("nobody_came")) for c in chats),
        "visits": visits(answers, chats),
        "double_bookings": sum(n > 1 for n in bookings.values()),
        "llm_calls": llm_calls, "llm_rupees": round(spent, 3),
        "rupees_per_rescue": round(spent / len(rescued), 3) if rescued else None,
        "return_cost_avoided_at_most": len(rescued) * RUPEES_PER_RETURN,
        "writes": writes, "groups": groups,
        "by_reason": by(lambda p: p[1].reason_code), "by_language": by(lambda p: p[0].language), "by_city": by(lambda p: p[1].city),
        "where": {name: where[name] for name in ("rescued", "returned", "waiting", "stopped", "desk", "other")},
        "days": last_days(pairs, now.astimezone(IST).date()),
        "outcomes": dict(Counter(c.outcome or "open" for c in chats)),
    }
