"""Numbers for the console. Test chats from the judges' hooks are left out."""

from collections import Counter
from statistics import median

from sqlalchemy import func, select

from . import db

RESCUED = ("reattempt", "address_update", "prepaid")
RUPEES_PER_RETURN = 175  # the brief says a return costs 150 to 200


def compute(session) -> dict:
    with session() as s:
        pairs = s.execute(select(db.ConversationRow, db.NdrRow).join(
            db.NdrRow, (db.NdrRow.tenant_id == db.ConversationRow.tenant_id) & (db.NdrRow.ndr_id == db.ConversationRow.ndr_id))
            .where(db.ConversationRow.channel != "eval")).all()
        spent = s.scalar(select(func.coalesce(func.sum(db.LlmCallRow.rupees), 0.0))) or 0.0
        llm_calls = s.scalar(select(func.count()).select_from(db.LlmCallRow))
        groups = dict(s.execute(select(db.NdrRow.group, func.count()).group_by(db.NdrRow.group)).all())
        bookings = Counter(s.scalars(select(db.WriteRow.conversation_id).where(
            db.WriteRow.action == "reattempt", db.WriteRow.status == "confirmed")))
        writes = dict(s.execute(select(db.WriteRow.status, func.count()).group_by(db.WriteRow.status)).all())
    chats = [c for c, _ in pairs]
    rescued = [c for c in chats if c.outcome in RESCUED]
    minutes = sorted((c.resolved_at - n.attempted_at).total_seconds() / 60 for c, n in pairs if c.resolved_at)
    fast = sum((c.created_at - n.attempted_at).total_seconds() <= 1800 for c, n in pairs)

    def by(key):
        total, saved = Counter(map(key, pairs)), Counter(key(p) for p in pairs if p[0].outcome in RESCUED)
        return [{"name": name, "chats": n, "rescued": saved[name]} for name, n in total.most_common()]

    return {
        "contacted": len(chats), "contacted_within_30_min": fast,
        "resolved": sum(c.resolved_at is not None for c in chats), "rescued": len(rescued),
        "rescued_percent": round(100 * len(rescued) / len(chats), 1) if chats else None,
        "minutes_to_resolve_median": round(median(minutes), 1) if minutes else None,
        "minutes_to_resolve_p90": round(minutes[int(0.9 * (len(minutes) - 1))], 1) if minutes else None,
        "opted_out": sum(c.state == "opted_out" for c in chats),
        "with_desk": sum(c.state == "handed_off" or c.mode == "human" for c in chats),
        "double_bookings": sum(n > 1 for n in bookings.values()),
        "llm_calls": llm_calls, "llm_rupees": round(spent, 3),
        "rupees_per_rescue": round(spent / len(rescued), 3) if rescued else None,
        "return_cost_avoided_at_most": len(rescued) * RUPEES_PER_RETURN,
        "writes": writes, "groups": groups,
        "by_reason": by(lambda p: p[1].reason_code), "by_language": by(lambda p: p[0].language),
        "outcomes": dict(Counter(c.outcome or "open" for c in chats)),
    }
