"""The web API. Start with: uvicorn ndr_agent.api:create_app --factory"""

import datetime as dt
import hashlib
import hmac
import json
import logging
import time
from collections import defaultdict, deque
from contextlib import asynccontextmanager
from functools import lru_cache
from pathlib import Path
from typing import Annotated, Literal

from anyio import to_thread
from fastapi import Cookie, Depends, FastAPI, HTTPException, Query, Request, Response
from fastapi.middleware.gzip import GZipMiddleware
from fastapi.responses import FileResponse, JSONResponse
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel, BeforeValidator, Field
from sqlalchemy import and_, case, func, or_, select

from . import db, lab, metrics
from .config import ROOT, Settings, brand_rules
from .digipin import digipin
from .engine import SILENCE
from .messages import choices, phone_keys, team_replies
from .privacy import HideNumbers
from .service import NotAllowed, NotFound, PromiseStopped, Service
from .tms import TmsError, TmsRejected
from .worker import Worker

REASONS = ["CUSTOMER_NOT_REACHABLE", "ADDRESS_ISSUE", "FUTURE_DELIVERY_REQUESTED", "CUSTOMER_REFUSED", "COD_NOT_READY"]
SESSION_HOURS = 12
# A request may have to wait a minute for the courier system. With the usual 40, that many waiting requests
# would stop the whole site; a waiting thread costs almost nothing.
WAITING_ROOM = 400


# Handed over by the agent, taken over by a person, or saved with a delivery still to be booked.
# No answer to the message, the reminder and the call: the team phones them, but whoever is waiting for an answer comes first.
SILENT = and_(db.ConversationRow.state == "handed_off", db.ConversationRow.mode == "agent", db.ConversationRow.desk_reason.is_not_distinct_from("no_reply"))
NEEDS_TEAM = and_(~SILENT, or_(db.ConversationRow.state == "handed_off", db.ConversationRow.mode == "human",
                               (db.ConversationRow.state == "done") & db.ConversationRow.desk_reason.is_not(None),
                               db.ConversationRow.desk_reason.is_not_distinct_from("wish_after_stop")))


# The Orders page: what its filter can pick, and in which orders the list can be.
SAME_CITY = func.lower(func.trim(db.NdrRow.city))  # " patna" and "Patna" are one place
FINISHED = ("done", "opted_out", "closed")
GROUPS = {"reason": db.NdrRow.reason_code, "language": db.ConversationRow.language, "brand": db.NdrRow.brand, "city": SAME_CITY}
AT_RISK = (db.NdrRow.cod_amount + metrics.RUPEES_PER_RETURN) * case((db.NdrRow.attempt_no > 1, 1.5), else_=1)  # as in _at_risk below
SORTS = {
    "urgent": (case((db.ConversationRow.desk_reason == "promise_broken", 0), else_=1), AT_RISK.desc()),
    "newest": (db.ConversationRow.updated_at.desc(),), "oldest": (db.ConversationRow.updated_at,),
    "value": (db.NdrRow.cod_amount.desc(),), "value_low": (db.NdrRow.cod_amount,), "city": (SAME_CITY,),
}
Values = Annotated[list[str], Query(max_length=100)]


def picked(reason: Values = (), language: Values = (), brand: Values = (), city: Values = ()) -> dict[str, list[str]]:
    """What the desk picked in each group of the filter. Several in one group mean "or", the groups together mean "and"."""
    cities = ["" if c == metrics.NO_CITY else " ".join(c.split()).lower() for c in city if c]
    return {"reason": [v for v in reason if v], "language": [v for v in language if v], "brand": [v for v in brand if v], "city": cities}


Pick = Annotated[dict, Depends(picked)]


class StartEval(BaseModel):
    awb: str = Field(max_length=64)
    tms_api_key: str = Field(max_length=200)


class Text(BaseModel):
    # Postgres refuses a zero byte, and half an emoji cannot be saved. The service keeps the first 2,000 characters.
    text: Annotated[str, BeforeValidator(lambda text: text.replace("\0", "").encode("utf-8", "ignore").decode() if isinstance(text, str) else text)] = Field(max_length=20000)
    client_id: str | None = Field(None, max_length=64)


class StartDemo(BaseModel):
    reason_code: str
    language: str
    answers_get_lost: bool = False


class Choice(BaseModel):
    language: Literal["en", "hinglish", "hi", "ta"]


class Place(BaseModel):
    lat: float
    lon: float


class Answer(BaseModel):
    answered: bool


class Pause(BaseModel):
    on: bool


class Login(BaseModel):
    username: str
    password: str


class Correction(BaseModel):
    date: dt.date
    slot: str = Field(pattern="^(morning|afternoon|evening)$")
    reason: str = Field(min_length=3, max_length=200)


class LabRun(BaseModel):
    failure_rate: float = Field(0.3, ge=0, le=0.6)


class Limit:
    """A small per-visitor limit for the public pages."""

    def __init__(self, calls: int, seconds: int):
        self.calls, self.seconds, self.seen = calls, seconds, defaultdict(deque)

    def __call__(self, request: Request) -> None:
        # Our own proxy adds the visitor's address last; earlier entries can be faked.
        forwarded = request.headers.get("x-forwarded-for", "").split(",")[-1].strip()
        times, now = self.seen[forwarded or request.client.host], time.monotonic()
        while times and now - times[0] > self.seconds:
            times.popleft()
        if len(times) >= self.calls:
            raise HTTPException(429, "Too many tries. Please wait a few minutes.")
        times.append(now)


def messages(texts: list[str]) -> dict:
    return {"messages": [{"text": text} for text in texts]}


def create_app(service: Service | None = None, background: bool = True) -> FastAPI:
    for handler in logging.getLogger().handlers or [logging.StreamHandler()]:
        handler.addFilter(HideNumbers())
        logging.getLogger().addHandler(handler)
    for name in ("uvicorn.access", "uvicorn.error"):
        logging.getLogger(name).addFilter(HideNumbers())
    settings = service.settings if service else Settings.load()
    service = service or Service(settings)
    worker = Worker(service)

    @asynccontextmanager
    async def lifespan(app: FastAPI):
        to_thread.current_default_thread_limiter().total_tokens = WAITING_ROOM
        if background:
            service.after_restart()
            worker.start()
        yield
        worker.stop()

    app = FastAPI(title="Dellivery NDR Rescue", lifespan=lifespan)

    app.add_middleware(GZipMiddleware, minimum_size=1000)

    @app.middleware("http")
    async def careful(request: Request, call_next):
        """A chat link is a key to that chat, so no other site may see it, show it in a frame or keep a copy."""
        response = await call_next(request)
        response.headers["Referrer-Policy"] = "same-origin"
        response.headers["X-Content-Type-Options"] = "nosniff"
        response.headers["Content-Security-Policy"] = "frame-ancestors 'none'"
        if request.url.path.startswith("/api/"):
            response.headers["Cache-Control"] = "no-store"
        elif request.url.path.startswith("/assets/"):  # a changed file gets a new name, so a browser may keep these
            response.headers["Cache-Control"] = "public, max-age=31536000, immutable"
        if request.headers.get("x-forwarded-proto") == "https":
            response.headers["Strict-Transport-Security"] = "max-age=86400"
        return response

    @app.exception_handler(NotFound)
    def not_found(request, e):
        return JSONResponse({"detail": str(e)}, 404)

    @app.exception_handler(NotAllowed)
    def not_allowed(request, e):
        return JSONResponse({"detail": str(e), **({"instead": e.instead} if isinstance(e, PromiseStopped) else {})}, 409)

    @app.exception_handler(TmsError)
    def tms_failed(request, e):
        if isinstance(e, TmsRejected) and e.status in (401, 403):
            return JSONResponse({"detail": "The TMS did not accept this key"}, 401)
        return JSONResponse({"detail": "The TMS is not answering. Please try again."}, 503)

    # --- judges' test hooks: paths and shapes are fixed by the brief ---
    if settings.eval_hooks:
        @app.post("/api/eval/conversations")
        def eval_start(body: StartEval):
            conversation_id, texts = service.start_by_awb(service.tenant_for(body.tms_api_key), body.awb, "eval")
            return {"conversation_id": conversation_id, **messages(texts)}

        @app.post("/api/eval/conversations/{conversation_id}/messages")
        def eval_message(conversation_id: str, body: Text):
            return messages(service.receive(conversation_id, body.text))

    # --- customer chat ---
    @app.post("/api/demo/start", dependencies=[Depends(Limit(12, 600))])
    def demo_start(body: StartDemo):
        if body.reason_code not in REASONS or body.language not in ("en", "hinglish", "hi", "ta"):
            raise HTTPException(422, "Unknown reason or language")
        item = service.tms(service.home_tenant).create_test_ndr(body.reason_code, body.language)
        row, _ = service.save_ndr(service.home_tenant, item, "agent")
        return {"chat": service.start(row, "web", body.answers_get_lost)[0]}

    @app.get("/api/chat/{conversation_id}")
    def chat(conversation_id: str):
        with service.session() as s:
            row = s.get(db.ConversationRow, conversation_id)
            if not row:
                raise NotFound("No such chat")
            live = row.state == "active" or row.state == "handed_off" and row.desk_reason in SILENCE
            live = live or row.state == "done" and row.data["expecting"] == "visit"
            answers = choices(row.language, bool(row.data["pending"]), row.data["expecting"]) if live and row.mode == "agent" else []
            steps = _steps(s, conversation_id, public=True)
            call = _call(steps, service.now())
            order = s.get(db.NdrRow, (row.tenant_id, row.ndr_id))
            quiet = row.mode != "agent" or row.state == "opted_out" or bool(service.paused(row.tenant_id, row.channel))
            return {"languages": [] if quiet else brand_rules(order.brand)["languages"], "brand": row.data["ndr"]["brand"], "city": order.city, "pincode": order.pincode, "state": row.state, "pending": bool(row.data["pending"]),
                    "choices": answers, "call": call, "keys": phone_keys(row.language, answers) if call else [],
                    "wants_place": live and row.data["expecting"] in ("line1", "landmark"), "language": row.language, "with_person": row.mode == "human",
                    "paused": row.mode == "agent" and bool(service.paused(row.tenant_id, row.channel)),
                    "outcome": row.outcome, "day": row.data["day"], "slot": row.data["slot"],
                    "messages": _messages(s, conversation_id), "steps": steps}

    @app.post("/api/chat/{conversation_id}", dependencies=[Depends(Limit(60, 300))])
    def chat_message(conversation_id: str, body: Text):
        return messages(service.receive(conversation_id, body.text, body.client_id))

    @app.post("/api/chat/{conversation_id}/language", dependencies=[Depends(Limit(20, 300))])
    def choose_language(conversation_id: str, body: Choice):
        service.choose_language(conversation_id, body.language)

    @app.post("/api/chat/{conversation_id}/place", dependencies=[Depends(Limit(20, 300))])
    def share_place(conversation_id: str, body: Place):
        """The customer's phone gives its place. It becomes one ordinary message, so nothing about it is special."""
        try:
            code = digipin(body.lat, body.lon)
        except ValueError:
            raise HTTPException(422, "That place is outside India. Please type a landmark instead.") from None
        return messages(service.receive(conversation_id, f"DIGIPIN {code}"))

    @app.post("/api/chat/{conversation_id}/call", dependencies=[Depends(Limit(20, 300))])
    def answer_call(conversation_id: str, body: Answer):
        service.answer_call(conversation_id, body.answered)

    @app.get("/api/chat/{conversation_id}/courier", dependencies=[Depends(Limit(20, 300))])
    def courier_record(conversation_id: str):
        """Demo orders only: what the courier system itself holds, read fresh. No address, no phone."""
        with service.session() as s:
            c = s.get(db.ConversationRow, conversation_id)
            if not c or c.channel != "web":
                raise NotFound("No such demo chat")
            awb, tenant = c.data["ndr"]["awb"], c.tenant_id
        shipment = service.tms(tenant).shipment(awb)
        return {"awb": awb, "next_attempt": shipment["next_attempt"],
                "events": [{"at": e["at"], "event": e["event"]} for e in shipment["timeline"]]}

    @app.post("/api/chat/{conversation_id}/skip-the-wait", dependencies=[Depends(Limit(20, 300))])
    def skip_the_wait(conversation_id: str):
        service.skip_the_wait(conversation_id)

    # --- console ---
    def signature(expires: str) -> str:
        return hmac.new(settings.secret_key.encode(), f"console:{expires}".encode(), hashlib.sha256).hexdigest()

    def desk(session: str = Cookie("")) -> None:
        expires, _, given = session.partition(".")
        if not hmac.compare_digest(given.encode(), signature(expires).encode()) or int(expires) < time.time():
            raise HTTPException(401, "Please sign in")

    @app.post("/api/login", dependencies=[Depends(Limit(10, 300))])
    def login(body: Login, response: Response):
        right = hmac.compare_digest(body.username.encode(), settings.console_user.encode()) \
            & hmac.compare_digest(body.password.encode(), settings.console_password.encode())
        if not right:
            raise HTTPException(401, "Wrong name or password")
        expires = str(int(time.time()) + SESSION_HOURS * 3600)
        response.set_cookie("session", f"{expires}.{signature(expires)}", httponly=True, samesite="strict",
                            secure=settings.public_url.startswith("https"), max_age=SESSION_HOURS * 3600)
        return {"ok": True}

    @app.post("/api/logout")
    def logout(response: Response):
        response.delete_cookie("session")

    @app.get("/api/pause", dependencies=[Depends(desk)])
    def pause_now():
        """Is the agent paused, until when, and which customers have written since?"""
        pause = service.paused(service.home_tenant)
        with service.session() as s:
            waiting = s.scalars(select(db.ConversationRow.id).join(db.MessageRow, db.MessageRow.conversation_id == db.ConversationRow.id).where(
                ~db.MessageRow.handled, db.ConversationRow.mode == "agent", db.ConversationRow.state != "opted_out", db.ConversationRow.channel != "eval",
                db.ConversationRow.tenant_id == service.home_tenant).group_by(db.ConversationRow.id)
                .order_by(func.min(db.MessageRow.id))).all() if pause else []
        return {"paused": bool(pause), "until": pause.until if pause else None, "waiting": list(waiting)}

    @app.post("/api/pause", dependencies=[Depends(desk)])
    def set_pause(body: Pause):
        service.pause(body.on)
        return pause_now()

    def orders(state: str, pick: dict, *columns, search: str = "", leave_out: str = ""):
        """The orders of one list that match what the desk picked. `leave_out` ignores one group of the filter."""
        query = select(*columns).select_from(db.ConversationRow).join(
            db.NdrRow, (db.NdrRow.tenant_id == db.ConversationRow.tenant_id) & (db.NdrRow.ndr_id == db.ConversationRow.ndr_id))
        if state == "tests":
            query = query.where(db.ConversationRow.channel == "eval")
        elif state or not search:  # chats through the judges' hooks have their own list, but a search through everything finds them
            query = query.where(db.ConversationRow.channel != "eval")
        if state in ("desk", "silent"):
            query = query.where(NEEDS_TEAM if state == "desk" else SILENT)
        elif state == "active":
            query = query.where(db.ConversationRow.state == state, ~NEEDS_TEAM)
        elif state == "done":  # finished, stopped by the customer, or closed politely
            query = query.where(db.ConversationRow.state.in_(FINISHED), ~NEEDS_TEAM)
        for group, column in GROUPS.items():
            if group != leave_out and pick[group]:
                query = query.where(column.in_(pick[group]))
        if search:
            words = search.strip()
            query = query.where(or_(*(column.icontains(words, autoescape=True) for column in (db.NdrRow.awb, db.NdrRow.city, db.NdrRow.brand, db.NdrRow.pincode))))
        return query

    @app.get("/api/conversations", dependencies=[Depends(desk)])
    def conversations(pick: Pick, state: str = "", search: str = "", sort: Literal["", *SORTS] = ""):
        order = SORTS[sort or ("urgent" if state in ("desk", "silent") else "newest")]
        with service.session() as s:
            rows = s.execute(orders(state, pick, db.ConversationRow, db.NdrRow, search=search).order_by(*order, db.ConversationRow.updated_at.desc()).limit(300)).all()
            newest = select(func.max(db.MessageRow.id)).where(db.MessageRow.sender == "customer", db.MessageRow.conversation_id.in_([c.id for c, _ in rows])).group_by(db.MessageRow.conversation_id)
            said = {m.conversation_id: m.text for m in s.scalars(select(db.MessageRow).where(db.MessageRow.id.in_(newest)))}
        return [{**_summary(c, n, service.now()), "said": said.get(c.id, "")[:160]} for c, n in rows]

    @app.get("/api/choices", dependencies=[Depends(desk)])
    def filter_choices(pick: Pick, state: str = "", search: str = ""):
        """Every choice of the filter with the number of orders it would show, next to what is picked in the other groups."""
        with service.session() as s:
            found = {group: {value: n for value, n in s.execute(orders(state, pick, column, func.count(), search=search, leave_out=group)
                                                               .group_by(column).order_by(func.count().desc(), column))} for group, column in GROUPS.items()}
            total = s.scalar(orders(state, pick, func.count(), search=search))
        return {"total": total, **found, "city": {name.title() or metrics.NO_CITY: n for name, n in found["city"].items()}}

    @app.get("/api/counts", dependencies=[Depends(desk)])
    def counts():
        """How many chats each console view holds, and the order value waiting for the desk."""
        with service.session() as s:
            rows = s.execute(select(db.ConversationRow.state, NEEDS_TEAM, SILENT, db.NdrRow.cod_amount, db.NdrRow.attempted_at).join(
                db.NdrRow, (db.NdrRow.tenant_id == db.ConversationRow.tenant_id) & (db.NdrRow.ndr_id == db.ConversationRow.ndr_id))
                .where(db.ConversationRow.channel != "eval")).all()
            tests = s.scalar(select(func.count()).select_from(db.ConversationRow).where(db.ConversationRow.channel == "eval"))
        waiting = [(amount, at) for _, needs_team, _, amount, at in rows if needs_team]
        others = [state for state, needs_team, *_ in rows if not needs_team]
        late = [at for _, at in waiting if service.now() - at > GOAL_TO_RESOLVE]
        return {"desk": len(waiting), "silent": sum(silent for _, _, silent, *_ in rows), "active": others.count("active"), "done": sum(state in FINISHED for state in others),
                "tests": tests, "rupees_waiting": sum(amount for amount, _ in waiting), "late": len(late), "oldest": min((at for _, at in waiting), default=None)}

    @app.get("/api/conversations/{conversation_id}", dependencies=[Depends(desk)])
    def conversation(conversation_id: str):
        with service.session() as s:
            c = s.get(db.ConversationRow, conversation_id)
            if not c:
                raise NotFound("No such conversation")
            n = s.get(db.NdrRow, (c.tenant_id, c.ndr_id))
            writes = [{"key": w.key, "action": w.action, "status": w.status, "tries": w.tries} for w in s.scalars(
                select(db.WriteRow).where(db.WriteRow.conversation_id == c.id).order_by(db.WriteRow.at))]
            return {**_summary(c, n, service.now()), "messages": _messages(s, c.id), "steps": _steps(s, c.id), "writes": writes,
                    "replies": team_replies(c.language), "rules": brand_rules(n.brand),
                    "booked": {"date": c.data["day"], "slot": c.data["slot"]} if c.outcome == "reattempt" else None}

    @app.get("/api/conversations/{conversation_id}/tms", dependencies=[Depends(desk)])
    def tms_timeline(conversation_id: str):
        with service.session() as s:
            c = s.get(db.ConversationRow, conversation_id)
            if not c:
                raise NotFound("No such conversation")
            awb = c.data["ndr"]["awb"]
        shipment = service.tms(c.tenant_id).shipment(awb)
        return {"status": shipment["status"], "payment_mode": shipment["payment_mode"], "next_attempt": shipment["next_attempt"],
                "opted_out": shipment["opted_out"], "timeline": shipment["timeline"]}

    @app.post("/api/conversations/{conversation_id}/takeover", dependencies=[Depends(desk)])
    def takeover(conversation_id: str):
        service.set_mode(conversation_id, "human")

    @app.post("/api/conversations/{conversation_id}/handback", dependencies=[Depends(desk)])
    def handback(conversation_id: str):
        service.set_mode(conversation_id, "agent")

    @app.post("/api/conversations/{conversation_id}/call", dependencies=[Depends(desk)])
    def call_customer(conversation_id: str):
        service.call_customer(conversation_id)

    @app.post("/api/conversations/{conversation_id}/finish", dependencies=[Depends(desk)])
    def finish(conversation_id: str):
        service.finish(conversation_id)

    @app.post("/api/conversations/{conversation_id}/reply", dependencies=[Depends(desk)])
    def reply(conversation_id: str, body: Text):
        service.desk_reply(conversation_id, body.text)

    @app.post("/api/conversations/{conversation_id}/correct", dependencies=[Depends(desk)])
    def correct(conversation_id: str, body: Correction):
        service.correct_booking(conversation_id, body.date, body.slot, body.reason)

    @app.get("/api/overview", dependencies=[Depends(desk)])
    def overview():
        return metrics.overview(service.session, service.home_tenant)

    @app.get("/api/find", dependencies=[Depends(desk)])
    def find(q: str = ""):
        """The search box: cities and orders, also orders the agent never wrote to."""
        words, n = q.strip()[:80], db.NdrRow
        if len(words) < 2:
            return {"cities": [], "orders": []}
        with service.session() as s:
            ours = n.tenant_id == service.home_tenant
            same_city = func.lower(func.trim(n.city))
            cities = s.execute(select(same_city, func.min(n.pincode), func.count()).where(ours, same_city.startswith(words.lower(), autoescape=True))
                               .group_by(same_city).order_by(func.count().desc()).limit(5)).all()
            orders = s.scalars(select(n).where(ours, or_(n.awb.istartswith(words, autoescape=True), n.pincode == words)).order_by(n.awb).limit(6)).all()
            chat = db.ConversationRow
            newest = {o.ndr_id: s.scalar(select(chat.id).where(chat.tenant_id == o.tenant_id, chat.ndr_id == o.ndr_id, chat.channel != "eval")
                                         .order_by(chat.created_at.desc()).limit(1)) for o in orders}
        return {"cities": [{"name": name.title(), "pincode": pin, "orders": count} for name, pin, count in cities],
                "orders": [{"awb": o.awb, "city": o.city or metrics.NO_CITY, "pincode": o.pincode, "brand": o.brand, "id": newest[o.ndr_id]} for o in orders]}

    @app.get("/api/metrics", dependencies=[Depends(desk)])
    def numbers():
        result = metrics.compute(service.session, service.now())
        result["needs_team"] = counts()["desk"]  # the same count as on Today and Orders
        return result

    # --- proof, public on purpose ---
    @app.get("/api/quality")
    def quality():
        path = Path(__file__).parent / "report.json"
        return json.loads(path.read_text(encoding="utf-8")) if path.exists() else {}

    @lru_cache  # the same seeds give the same answer, so each setting runs once
    def lab_result(failure_rate: float) -> dict:
        return lab.run(100, failure_rate)

    @app.post("/api/lab", dependencies=[Depends(Limit(40, 300))])
    def lab_run(body: LabRun):
        return lab_result(round(body.failure_rate, 1))

    # --- other ---
    @app.api_route("/health", methods=["GET", "HEAD"])
    def health():
        with service.session() as s:
            s.execute(select(1))
        return {"ok": True}

    pages = ROOT / "frontend" / "dist"
    if pages.exists():
        app.mount("/assets", StaticFiles(directory=pages / "assets"), name="assets")

        @app.api_route("/{path:path}", methods=["GET", "HEAD"], include_in_schema=False)  # HEAD: "does this page exist?"
        def page(path: str):
            if path.startswith("api/"):
                raise HTTPException(404, "Not found")
            return FileResponse(pages / "index.html")
    app.state.service = service
    return app


def _messages(s, conversation_id: str) -> list[dict]:
    rows = s.scalars(select(db.MessageRow).where(db.MessageRow.conversation_id == conversation_id).order_by(db.MessageRow.id))
    return [{"id": m.id, "from": m.sender, "text": m.text, "at": m.at} for m in rows]


GOAL_TO_RESOLVE = dt.timedelta(hours=2)  # from the failed delivery; the client's own goal
RINGS_FOR = dt.timedelta(minutes=30)  # a web page can only ring while it is open, so give it time


def _call(steps: list[dict], now: dt.datetime) -> str | None:
    """None, ringing, answered, declined or missed: read from the recorded steps."""
    calls = [s for s in steps if s["kind"] in ("phoned", "call_answered", "call_declined")]
    if not calls:
        return None
    if calls[-1]["kind"] != "phoned":
        return calls[-1]["kind"].removeprefix("call_")
    return "ringing" if now - calls[-1]["at"] < RINGS_FOR else "missed"


def _steps(s, conversation_id: str, public: bool = False) -> list[dict]:
    """Every decision, in order. What the desk typed as a reason, or was stopped from sending, stays inside the company."""
    rows = s.scalars(select(db.EventRow).where(db.EventRow.conversation_id == conversation_id).order_by(db.EventRow.id))
    return [{"at": e.at, "kind": e.kind, "data": {k: v for k, v in e.data.items() if not (public and k == "why")}}
            for e in rows if not (public and e.kind == "promise_stopped")]


def _summary(c: db.ConversationRow, n: db.NdrRow, now: dt.datetime) -> dict:
    return {"id": c.id, "awb": n.awb, "brand": n.brand, "reason": n.reason_code, "city": n.city, "pincode": n.pincode, "language": c.language,
            "attempt": n.attempt_no, "cod_amount": n.cod_amount, "phone": f"••••••••{n.phone_end}", "channel": c.channel,
            "state": c.state, "mode": c.mode, "outcome": c.outcome, "desk_reason": c.desk_reason, "called": bool(c.data.get("called")),
            "failed_at": n.attempted_at, "updated_at": c.updated_at, "at_risk": _at_risk(n),
            "nobody_came": bool(c.data.get("nobody_came")), "visit": c.data.get("visit"), "requests": c.data.get("requests") or []}


def _at_risk(n: db.NdrRow) -> int:
    """Rupees at risk: the order value plus a return's freight, counted 1.5 times on a second failed attempt."""
    return round((n.cod_amount + metrics.RUPEES_PER_RETURN) * (1.5 if n.attempt_no > 1 else 1))
