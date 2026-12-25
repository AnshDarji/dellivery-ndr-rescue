"""Database tables. Postgres in production, SQLite for a one-command local run."""

import datetime as dt

from sqlalchemy import JSON, Boolean, DateTime, Float, ForeignKey, Integer, String, Text, UniqueConstraint, create_engine, inspect, text
from sqlalchemy.orm import DeclarativeBase, Mapped, mapped_column, sessionmaker
from sqlalchemy.types import TypeDecorator


class UtcTime(TypeDecorator):
    """Always timezone-aware UTC, also on SQLite, which forgets time zones."""

    impl = DateTime(timezone=True)
    cache_ok = True

    def process_bind_param(self, value, dialect):
        return value.astimezone(dt.UTC) if value else None

    def process_result_value(self, value, dialect):
        return value.replace(tzinfo=dt.UTC) if value and value.tzinfo is None else value


class Base(DeclarativeBase):
    type_annotation_map = {dt.datetime: UtcTime, dict: JSON}


class Tenant(Base):
    """One TMS key. The key is stored encrypted; the id is a hash of it."""

    __tablename__ = "tenants"
    id: Mapped[str] = mapped_column(String(40), primary_key=True)
    key: Mapped[str] = mapped_column(Text)


class NdrRow(Base):
    __tablename__ = "ndrs"
    tenant_id: Mapped[str] = mapped_column(ForeignKey("tenants.id"), primary_key=True)
    ndr_id: Mapped[str] = mapped_column(String(64), primary_key=True)
    awb: Mapped[str] = mapped_column(String(64), index=True)
    brand: Mapped[str] = mapped_column(String(80))
    reason_code: Mapped[str] = mapped_column(String(40))
    city: Mapped[str] = mapped_column(String(80))
    pincode: Mapped[str | None] = mapped_column(String(6))  # decides which town is drawn
    language: Mapped[str | None] = mapped_column(String(12))
    attempt_no: Mapped[int] = mapped_column(Integer)
    attempted_at: Mapped[dt.datetime]
    cod_amount: Mapped[float] = mapped_column(Float)
    contact: Mapped[str] = mapped_column(String(64))  # what an opt-out covers
    phone_end: Mapped[str] = mapped_column(String(4))  # last two digits, all the console ever shows
    private: Mapped[str] = mapped_column(Text)  # name and street, encrypted; needed to mask them before an LLM call
    group: Mapped[str] = mapped_column(String(10))  # agent, holdout or backlog


class ConversationRow(Base):
    __tablename__ = "conversations"
    id: Mapped[str] = mapped_column(String(32), primary_key=True)
    tenant_id: Mapped[str] = mapped_column(String(40), index=True)
    ndr_id: Mapped[str] = mapped_column(String(64), index=True)
    channel: Mapped[str] = mapped_column(String(8))  # web, auto or eval
    mode: Mapped[str] = mapped_column(String(8), default="agent")  # agent or human
    data: Mapped[dict]  # the engine's Conversation, without its messages
    # Copies of fields in `data`, for filtering and metrics.
    state: Mapped[str] = mapped_column(String(12), index=True)
    outcome: Mapped[str | None] = mapped_column(String(20))
    desk_reason: Mapped[str | None] = mapped_column(String(60))
    language: Mapped[str] = mapped_column(String(12))
    created_at: Mapped[dt.datetime]
    updated_at: Mapped[dt.datetime]
    resolved_at: Mapped[dt.datetime | None]
    next_check: Mapped[dt.datetime | None] = mapped_column(index=True)  # when the worker should look again
    # Only one worker handles a conversation at a time. A lease that runs out frees it after a crash.
    lease: Mapped[str | None] = mapped_column(String(32))
    lease_until: Mapped[dt.datetime | None]


class MessageRow(Base):
    __tablename__ = "messages"
    __table_args__ = (UniqueConstraint("conversation_id", "client_id"),)
    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    conversation_id: Mapped[str] = mapped_column(ForeignKey("conversations.id"), index=True)
    sender: Mapped[str] = mapped_column(String(8))  # customer, agent or ops
    text: Mapped[str] = mapped_column(Text)
    at: Mapped[dt.datetime]
    handled: Mapped[bool] = mapped_column(Boolean, default=True, index=True)
    reply_to: Mapped[int | None]
    client_id: Mapped[str | None] = mapped_column(String(64))  # set by the browser, so a resend is ignored


class EventRow(Base):
    """Every step of every decision, in order. Holds no names, phone numbers or addresses."""

    __tablename__ = "events"
    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    conversation_id: Mapped[str] = mapped_column(ForeignKey("conversations.id"), index=True)
    kind: Mapped[str] = mapped_column(String(24))
    data: Mapped[dict]
    at: Mapped[dt.datetime]


class WriteRow(Base):
    """One row per idempotency key: proof of what we asked the TMS to do."""

    __tablename__ = "tms_writes"
    key: Mapped[str] = mapped_column(String(64), primary_key=True)
    conversation_id: Mapped[str] = mapped_column(ForeignKey("conversations.id"), index=True)
    action: Mapped[str] = mapped_column(String(32))
    status: Mapped[str] = mapped_column(String(12))  # sending, confirmed, refused or unknown
    tries: Mapped[int] = mapped_column(Integer, default=0)
    at: Mapped[dt.datetime]


class OptOutRow(Base):
    __tablename__ = "optouts"
    contact: Mapped[str] = mapped_column(String(64), primary_key=True)
    at: Mapped[dt.datetime]


class PauseRow(Base):
    """While this row exists, and until its end if it has one, the agent does nothing for this account."""
    __tablename__ = "pauses"
    tenant_id: Mapped[str] = mapped_column(String(64), primary_key=True)
    until: Mapped[dt.datetime | None]


class LlmCallRow(Base):
    __tablename__ = "llm_calls"
    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    conversation_id: Mapped[str] = mapped_column(String(32), index=True)
    model: Mapped[str] = mapped_column(String(60))
    tokens_in: Mapped[int]
    tokens_out: Mapped[int]
    rupees: Mapped[float]
    ms: Mapped[int]
    at: Mapped[dt.datetime] = mapped_column(index=True)


def _add_missing_columns(engine) -> None:
    """create_all makes new tables but never touches old ones. New columns are always optional, so adding them is safe."""
    for table in Base.metadata.sorted_tables:
        have = {column["name"] for column in inspect(engine).get_columns(table.name)}
        for column in table.columns:
            if column.name not in have:
                with engine.begin() as c:
                    c.execute(text(f"alter table {table.name} add column {column.name} {column.type.compile(engine.dialect)}"))


def connect(url: str):
    options = {"connect_args": {"timeout": 30}} if url.startswith("sqlite") else {"pool_pre_ping": True, "pool_size": 20, "max_overflow": 40}
    engine = create_engine(url, hide_parameters=True, **options)  # an error must never print what a customer wrote
    Base.metadata.create_all(engine)
    _add_missing_columns(engine)
    return sessionmaker(engine, expire_on_commit=False)
