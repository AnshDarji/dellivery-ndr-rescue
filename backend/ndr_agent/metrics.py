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


def is_silent(c: db.ConversationRow) -> bool:
    """No answer to the message, the reminder and the call. The team phones them, after everybody who is waiting for an answer."""
    return c.state == "handed_off" and c.mode == "agent" and c.desk_reason == "no_reply"


def place(c: db.ConversationRow) -> str:
    """Where one failed delivery is now. Each chat is in exactly one place, so the parts add up."""
    if is_rescued(c):  # first, so this part always equals the "rescued" count
        return "rescued"
    if c.state == "opted_out":
        return "stopped"
    if is_silent(c):
        return "silent"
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


NO_CITY = "City not given"
SLOTS = ("morning", "afternoon", "evening")


def result(c: db.ConversationRow) -> str:
    """Where one chat led, for the river on the results page."""
    names = {"reattempt": "booked", "address_update": "address", "prepaid": "online", "rto": "returned"}
    if c.outcome in names:
        return names[c.outcome]
    if c.state == "opted_out":
        return "stopped"
    return place(c) if place(c) in ("desk", "silent") else "waiting" if c.state == "active" else "other"


def overview(session, tenant_id: str) -> dict:
    """Every failed order we know, by city, with what the customers answered after the promised time.

    Orders come from the courier's feed, also those the agent never wrote to. Test chats of the judges are left out.
    """
    with session() as s:
        n = db.NdrRow
        orders = s.execute(select(n.ndr_id, n.city, n.pincode, n.reason_code, n.attempt_no, n.attempted_at).where(n.tenant_id == tenant_id)).all()
        chats = s.scalars(select(db.ConversationRow).where(db.ConversationRow.tenant_id == tenant_id, db.ConversationRow.channel != "eval")).all()
        answers = s.execute(select(db.EventRow.conversation_id, db.EventRow.data).where(db.EventRow.kind == "visit")).all()
    cities, home, reason, failed_at = {}, {}, {}, {}
    hours = [0] * 24
    for ndr_id, city, pincode, why, attempt, at in orders:
        name = " ".join(city.split()).title() or NO_CITY
        c = cities.setdefault(name, {"name": name, "pincodes": Counter(), "orders": 0, "second": 0, "need": 0, "silent": 0, "rescued": 0, "broken": 0,
                                     "reasons": Counter(), "slots": {slot: [0, 0] for slot in SLOTS}})
        c["orders"] += 1
        c["second"] += attempt > 1
        c["pincodes"][pincode] += 1
        c["reasons"][why] += 1
        hours[at.astimezone(IST).hour] += 1
        home[ndr_id], reason[ndr_id], failed_at[ndr_id] = c, why, at
    flow, by_id, booked = {}, {}, {"came": 0, "missed": 0, "open": 0}
    for chat in chats:
        c = by_id[chat.id] = home[chat.ndr_id]
        flow.setdefault(reason[chat.ndr_id], Counter())[result(chat)] += 1
        c["silent"] += is_silent(chat)
        c["need"] += not is_silent(chat) and (chat.state == "handed_off" or chat.mode == "human" or chat.state == "done" and chat.desk_reason is not None or chat.desk_reason == "wish_after_stop")
        if chat.outcome == "reattempt":  # each order once, by its latest answer
            visit = chat.data.get("visit")
            booked["came" if visit == "came" else "missed" if visit in ("nobody", "not_received") else "open"] += 1
        c["rescued"] += is_rescued(chat)
    answers = [(by_id[i], a) for i, a in answers if i in by_id]
    for c, a in answers:
        if a["answer"] != "unclear":
            c["slots"][a["slot"]][0] += 1
            c["slots"][a["slot"]][1] += a["answer"] != "came"
            c["broken"] += a["answer"] != "came"
    demo = {c.id for c in chats if c.channel == "web"}
    rows = [{**{k: v for k, v in c.items() if k != "pincodes"}, "pincode": c["pincodes"].most_common(1)[0][0]} for c in cities.values()]
    return {
        "orders": len(orders), "contacted": len(chats), "hours": hours, "reasons": dict(Counter(reason.values())), "flow": flow, "booked": booked,
        "waits": [{"id": c.id, "city": home[c.ndr_id]["name"], "minutes": round((c.resolved_at - failed_at[c.ndr_id]).total_seconds() / 60, 1)}
                  for c in chats if c.resolved_at],
        "cities": sorted(rows, key=lambda c: (-c["broken"], -c["need"], -c["orders"], c["name"])),
        "visits": visits([a for _, a in answers], chats), "demo_answers": sum(1 for c in chats if c.id in demo and c.data.get("visit") not in (None, "asked")),
    }


def compute(session, now: dt.datetime) -> dict:
    with session() as s:
        pairs = s.execute(select(db.ConversationRow, db.NdrRow).join(
            db.NdrRow, (db.NdrRow.tenant_id == db.ConversationRow.tenant_id) & (db.NdrRow.ndr_id == db.ConversationRow.ndr_id))
            .where(db.ConversationRow.channel != "eval")).all()
        ours = select(db.ConversationRow.id).where(db.ConversationRow.channel != "eval")  # the judges' own test chats are not our results
        spent, llm_calls = s.execute(select(func.coalesce(func.sum(db.LlmCallRow.rupees), 0.0), func.count()).where(db.LlmCallRow.conversation_id.in_(ours))).one()
        judged = select(db.ConversationRow.id).where(db.ConversationRow.tenant_id == db.NdrRow.tenant_id, db.ConversationRow.ndr_id == db.NdrRow.ndr_id, db.ConversationRow.channel == "eval")
        groups = dict(s.execute(select(db.NdrRow.group, func.count()).where(~judged.exists()).group_by(db.NdrRow.group)).all())
        bookings = Counter(s.scalars(select(db.WriteRow.conversation_id).where(
            db.WriteRow.action == "reattempt", db.WriteRow.status == "confirmed")))
        answers = list(s.scalars(select(db.EventRow.data).join(db.ConversationRow, db.ConversationRow.id == db.EventRow.conversation_id).where(
            db.EventRow.kind == "visit", db.ConversationRow.channel != "eval")))
        writes = dict(s.execute(select(db.WriteRow.status, func.count()).where(db.WriteRow.conversation_id.in_(ours)).group_by(db.WriteRow.status)).all())
    chats = [c for c, _ in pairs]
    heard = [pair for pair in pairs if place(pair[0]) not in ("silent", "waiting")]  # who writes once and then stops did not answer either
    rescued = [c for c in chats if is_rescued(c)]
    minutes = sorted((c.resolved_at - n.attempted_at).total_seconds() / 60 for c, n in pairs if c.resolved_at)
    fast = sum(within_30_min(c, n) for c, n in pairs)
    where = Counter(map(place, chats))

    def by(key):
        total, saved = Counter(map(key, heard)), Counter(key(p) for p in pairs if is_rescued(p[0]))
        return [{"name": name, "chats": n, "rescued": saved[name]} for name, n in total.most_common()]

    return {
        "contacted": len(chats), "contacted_within_30_min": fast, "answered": len(heard),
        "resolved": sum(c.resolved_at is not None for c in chats), "rescued": len(rescued),
        "rescued_percent": round(100 * len(rescued) / len(chats), 1) if chats else None,
        "minutes_to_resolve_median": round(median(minutes), 1) if minutes else None,
        "minutes_to_resolve_p90": round(minutes[int(0.9 * (len(minutes) - 1))], 1) if minutes else None,
        "opted_out": sum(c.state == "opted_out" for c in chats),
        "nobody_came": sum(bool(c.data.get("nobody_came")) for c in chats),
        "visits": visits(answers, chats),
        "double_bookings": sum(n > 1 for n in bookings.values()),
        "llm_calls": llm_calls, "llm_rupees": round(spent, 3),
        "rupees_per_rescue": round(spent / len(rescued), 3) if rescued else None,
        "return_cost_avoided_at_most": len(rescued) * RUPEES_PER_RETURN,
        "writes": writes, "groups": groups,
        "by_reason": by(lambda p: p[1].reason_code), "by_language": by(lambda p: p[0].language), "by_city": by(lambda p: p[1].city),
        "where": {name: where[name] for name in ("rescued", "returned", "waiting", "stopped", "desk", "silent", "other")},
        "days": last_days(pairs, now.astimezone(IST).date()),
        "outcomes": dict(Counter(c.outcome or "open" for c in chats)),
    }
