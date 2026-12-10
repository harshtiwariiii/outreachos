from datetime import datetime, timezone
from typing import Any, Optional

from sqlalchemy import JSON, Boolean, DateTime, Float, ForeignKey, Integer, String, Text
from sqlalchemy.orm import Mapped, mapped_column, relationship
from sqlalchemy.types import TypeDecorator

from .db import Base


def utcnow() -> datetime:
    return datetime.now(timezone.utc)


class UTCDateTime(TypeDecorator):
    """Stores datetimes as UTC and always returns timezone-aware values
    (SQLite drops tz info otherwise)."""

    impl = DateTime
    cache_ok = True

    def process_bind_param(self, value, dialect):
        if value is not None and value.tzinfo is None:
            value = value.replace(tzinfo=timezone.utc)
        return value.astimezone(timezone.utc).replace(tzinfo=None) if value else value

    def process_result_value(self, value, dialect):
        return value.replace(tzinfo=timezone.utc) if value is not None else value


class User(Base):
    """A team member who signs in with their own email and password."""

    __tablename__ = "users"

    id: Mapped[int] = mapped_column(primary_key=True)
    email: Mapped[str] = mapped_column(String(254), unique=True, index=True)
    name: Mapped[str] = mapped_column(String(200))
    password_hash: Mapped[str] = mapped_column(String(300))
    role: Mapped[str] = mapped_column(String(20), default="rep")  # admin | rep
    active: Mapped[bool] = mapped_column(Boolean, default=True)
    created_at: Mapped[datetime] = mapped_column(UTCDateTime, default=utcnow)


class AppSetting(Base):
    """Small key/value store for settings edited in the UI (e.g. signal weights)."""

    __tablename__ = "app_settings"

    key: Mapped[str] = mapped_column(String(100), primary_key=True)
    value: Mapped[Any] = mapped_column(JSON)
    updated_at: Mapped[datetime] = mapped_column(UTCDateTime, default=utcnow, onupdate=utcnow)


class Account(Base):
    __tablename__ = "accounts"

    id: Mapped[int] = mapped_column(primary_key=True)
    name: Mapped[str] = mapped_column(String(200), index=True)
    industry: Mapped[str | None] = mapped_column(String(120), index=True)
    website: Mapped[str | None] = mapped_column(String(300))
    size: Mapped[str | None] = mapped_column(String(50))
    location: Mapped[str | None] = mapped_column(String(120))
    description: Mapped[str | None] = mapped_column(Text)
    # Public job-board slug (Greenhouse / Lever) used by the hiring-signal connector
    job_board: Mapped[str | None] = mapped_column(String(100))
    owner_id: Mapped[int | None] = mapped_column(ForeignKey("users.id", ondelete="SET NULL"))
    created_at: Mapped[datetime] = mapped_column(UTCDateTime, default=utcnow)

    owner: Mapped[Optional["User"]] = relationship()
    contacts: Mapped[list["Contact"]] = relationship(
        back_populates="account", cascade="all, delete-orphan", order_by="Contact.id"
    )
    signals: Mapped[list["Signal"]] = relationship(
        back_populates="account",
        cascade="all, delete-orphan",
        order_by="Signal.created_at.desc()",
    )
    analyses: Mapped[list["Analysis"]] = relationship(
        back_populates="account",
        cascade="all, delete-orphan",
        order_by="Analysis.created_at.desc()",
    )
    emails: Mapped[list["OutreachEmail"]] = relationship(
        back_populates="account",
        cascade="all, delete-orphan",
        order_by="OutreachEmail.created_at.desc()",
    )
    documents: Mapped[list["KnowledgeDoc"]] = relationship(
        back_populates="account",
        cascade="all, delete-orphan",
        order_by="KnowledgeDoc.created_at.desc()",
    )

    @property
    def latest_analysis(self) -> Optional["Analysis"]:
        return self.analyses[0] if self.analyses else None


class Contact(Base):
    __tablename__ = "contacts"

    id: Mapped[int] = mapped_column(primary_key=True)
    account_id: Mapped[int] = mapped_column(
        ForeignKey("accounts.id", ondelete="CASCADE"), index=True
    )
    name: Mapped[str] = mapped_column(String(200))
    title: Mapped[str | None] = mapped_column(String(200))
    email: Mapped[str | None] = mapped_column(String(254))
    linkedin_url: Mapped[str | None] = mapped_column(String(300))
    created_at: Mapped[datetime] = mapped_column(UTCDateTime, default=utcnow)

    account: Mapped[Account] = relationship(back_populates="contacts")


class Signal(Base):
    """A live buyer-intent signal, e.g. a funding round or a hiring spike."""

    __tablename__ = "signals"

    id: Mapped[int] = mapped_column(primary_key=True)
    account_id: Mapped[int] = mapped_column(
        ForeignKey("accounts.id", ondelete="CASCADE"), index=True
    )
    type: Mapped[str] = mapped_column(String(50), index=True)
    detail: Mapped[str] = mapped_column(Text)
    source: Mapped[str | None] = mapped_column(String(120))
    url: Mapped[str | None] = mapped_column(String(500))
    # Set for signals found by a connector, so the same event is never added twice
    external_id: Mapped[str | None] = mapped_column(String(300))
    occurred_at: Mapped[datetime | None] = mapped_column(UTCDateTime)
    created_at: Mapped[datetime] = mapped_column(UTCDateTime, default=utcnow)

    account: Mapped[Account] = relationship(back_populates="signals")

    @property
    def automatic(self) -> bool:
        return self.external_id is not None


class Analysis(Base):
    """One run of the Research -> Scoring agent pipeline for an account."""

    __tablename__ = "analyses"

    id: Mapped[int] = mapped_column(primary_key=True)
    account_id: Mapped[int] = mapped_column(
        ForeignKey("accounts.id", ondelete="CASCADE"), index=True
    )
    company_overview: Mapped[str] = mapped_column(Text, default="")
    icp_fit_score: Mapped[float] = mapped_column(Float, default=0.0)
    key_pain_points: Mapped[list[str]] = mapped_column(JSON, default=list)
    decision_makers: Mapped[list[dict[str, Any]]] = mapped_column(JSON, default=list)
    intent_score: Mapped[int] = mapped_column(Integer, default=0, index=True)
    rule_score: Mapped[int] = mapped_column(Integer, default=0)
    llm_score: Mapped[int | None] = mapped_column(Integer)
    stage: Mapped[str] = mapped_column(String(30), default="awareness")
    reason: Mapped[str] = mapped_column(Text, default="")
    engine: Mapped[str] = mapped_column(String(20), default="heuristic")
    model: Mapped[str | None] = mapped_column(String(100))
    context_chunks_used: Mapped[int] = mapped_column(Integer, default=0)
    duration_ms: Mapped[int] = mapped_column(Integer, default=0)
    created_at: Mapped[datetime] = mapped_column(UTCDateTime, default=utcnow)

    account: Mapped[Account] = relationship(back_populates="analyses")


class OutreachEmail(Base):
    __tablename__ = "outreach_emails"

    id: Mapped[int] = mapped_column(primary_key=True)
    account_id: Mapped[int] = mapped_column(
        ForeignKey("accounts.id", ondelete="CASCADE"), index=True
    )
    contact_id: Mapped[int | None] = mapped_column(
        ForeignKey("contacts.id", ondelete="SET NULL"), index=True
    )
    subject: Mapped[str] = mapped_column(String(300))
    body: Mapped[str] = mapped_column(Text)
    tone: Mapped[str] = mapped_column(String(30), default="professional")
    status: Mapped[str] = mapped_column(String(20), default="draft", index=True)
    engine: Mapped[str] = mapped_column(String(20), default="heuristic")
    created_at: Mapped[datetime] = mapped_column(UTCDateTime, default=utcnow)
    sent_at: Mapped[datetime | None] = mapped_column(UTCDateTime)
    # Follow-ups point at the email they follow up on; step 1 is the first touch
    parent_id: Mapped[int | None] = mapped_column(
        ForeignKey("outreach_emails.id", ondelete="SET NULL")
    )
    step: Mapped[int | None] = mapped_column(Integer, default=1)
    # Intent score when the email went out – lets the dashboard check whether
    # higher scores really get more replies
    score_at_send: Mapped[int | None] = mapped_column(Integer)
    sent_via: Mapped[str | None] = mapped_column(String(20))  # manual | smtp
    message_id: Mapped[str | None] = mapped_column(String(300))
    outcome_at: Mapped[datetime | None] = mapped_column(UTCDateTime)

    account: Mapped[Account] = relationship(back_populates="emails")
    contact: Mapped[Contact | None] = relationship()


class KnowledgeDoc(Base):
    """Free text about an account (website copy, call notes, news) used for RAG."""

    __tablename__ = "knowledge_docs"

    id: Mapped[int] = mapped_column(primary_key=True)
    account_id: Mapped[int] = mapped_column(
        ForeignKey("accounts.id", ondelete="CASCADE"), index=True
    )
    title: Mapped[str] = mapped_column(String(200))
    content: Mapped[str] = mapped_column(Text)
    created_at: Mapped[datetime] = mapped_column(UTCDateTime, default=utcnow)

    account: Mapped[Account] = relationship(back_populates="documents")
    chunks: Mapped[list["KnowledgeChunk"]] = relationship(
        back_populates="document", cascade="all, delete-orphan"
    )

    @property
    def chunk_count(self) -> int:
        return len(self.chunks)

    @property
    def embedded(self) -> bool:
        return bool(self.chunks) and all(c.embedding for c in self.chunks)


class KnowledgeChunk(Base):
    __tablename__ = "knowledge_chunks"

    id: Mapped[int] = mapped_column(primary_key=True)
    doc_id: Mapped[int] = mapped_column(
        ForeignKey("knowledge_docs.id", ondelete="CASCADE"), index=True
    )
    account_id: Mapped[int] = mapped_column(Integer, index=True)
    content: Mapped[str] = mapped_column(Text)
    embedding: Mapped[list[float] | None] = mapped_column(JSON)

    document: Mapped[KnowledgeDoc] = relationship(back_populates="chunks")
