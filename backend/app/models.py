from datetime import UTC, date, datetime
from uuid import uuid4

import numpy as np
from pgvector.sqlalchemy import Vector as PgVector
from sqlalchemy import (
    JSON,
    Boolean,
    Date,
    DateTime,
    Float,
    ForeignKey,
    Integer,
    LargeBinary,
    Numeric,
    String,
    Text,
    TypeDecorator,
    UniqueConstraint,
)
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.db import Base

DIMENSIONS = 384


def new_id() -> str:
    return uuid4().hex


def now() -> datetime:
    return datetime.now(UTC)


class UtcDateTime(TypeDecorator):
    """SQLite drops the timezone; put UTC back when reading."""

    impl = DateTime(timezone=True)
    cache_ok = True

    def process_result_value(self, value, dialect):
        return value.replace(tzinfo=UTC) if value is not None and value.tzinfo is None else value


class Vector(TypeDecorator):
    """A pgvector column on PostgreSQL and plain bytes on SQLite."""

    impl = LargeBinary
    cache_ok = True

    def load_dialect_impl(self, dialect):
        if dialect.name == "postgresql":
            return dialect.type_descriptor(PgVector(DIMENSIONS))
        return dialect.type_descriptor(LargeBinary())

    def process_bind_param(self, value, dialect):
        if value is None or dialect.name == "postgresql":
            return value
        return np.asarray(value, dtype=np.float32).tobytes()

    def process_result_value(self, value, dialect):
        if value is None:
            return None
        if dialect.name == "postgresql":
            return np.asarray(value, dtype=np.float32)
        return np.frombuffer(value, dtype=np.float32)


class User(Base):
    __tablename__ = "users"

    id: Mapped[str] = mapped_column(String(32), primary_key=True, default=new_id)
    email: Mapped[str] = mapped_column(String(200), unique=True)
    name: Mapped[str] = mapped_column(String(120))
    title: Mapped[str] = mapped_column(String(120))
    password_hash: Mapped[str] = mapped_column(String(200))
    # What this person may read: a document is open to everyone who shares a group with it.
    groups: Mapped[list[str]] = mapped_column(JSON)
    manager_id: Mapped[str | None] = mapped_column(ForeignKey("users.id"))
    librarian: Mapped[bool] = mapped_column(Boolean, default=False)
    active: Mapped[bool] = mapped_column(Boolean, default=True)

    manager: Mapped["User | None"] = relationship(remote_side=id)


class Document(Base):
    """One version of a document. Versions of the same document share a `series`."""

    __tablename__ = "documents"
    __table_args__ = (UniqueConstraint("series", "version"),)

    id: Mapped[str] = mapped_column(String(32), primary_key=True, default=new_id)
    series: Mapped[str] = mapped_column(String(80), index=True)
    version: Mapped[int] = mapped_column(Integer)
    title: Mapped[str] = mapped_column(String(200))
    filename: Mapped[str] = mapped_column(String(200))
    kind: Mapped[str] = mapped_column(String(8))  # pdf, docx or md
    sha256: Mapped[str] = mapped_column(String(64))
    # Only the newest version is searched. Older ones stay readable.
    current: Mapped[bool] = mapped_column(Boolean, default=True)
    uploaded_by: Mapped[str] = mapped_column(String(120))
    created_at: Mapped[datetime] = mapped_column(UtcDateTime, default=now)

    access: Mapped[list["DocumentAccess"]] = relationship(
        cascade="all, delete-orphan", lazy="selectin"
    )
    passages: Mapped[list["Passage"]] = relationship(
        cascade="all, delete-orphan", order_by="Passage.position", back_populates="document"
    )

    @property
    def groups(self) -> list[str]:
        return sorted(entry.group for entry in self.access)


class DocumentAccess(Base):
    __tablename__ = "document_access"

    document_id: Mapped[str] = mapped_column(
        ForeignKey("documents.id", ondelete="CASCADE"), primary_key=True
    )
    group: Mapped[str] = mapped_column("group_name", String(40), primary_key=True)


class DocumentFile(Base):
    """The original, apart from the document so that lists do not load it."""

    __tablename__ = "document_files"

    document_id: Mapped[str] = mapped_column(
        ForeignKey("documents.id", ondelete="CASCADE"), primary_key=True
    )
    data: Mapped[bytes] = mapped_column(LargeBinary)


class Passage(Base):
    """A section of a document, or a part of a long one: what search finds and answers cite."""

    __tablename__ = "passages"

    id: Mapped[str] = mapped_column(String(32), primary_key=True, default=new_id)
    document_id: Mapped[str] = mapped_column(
        ForeignKey("documents.id", ondelete="CASCADE"), index=True
    )
    position: Mapped[int] = mapped_column(Integer)
    headings: Mapped[list[str]] = mapped_column(JSON)  # from the outermost to the innermost
    page: Mapped[int | None] = mapped_column(Integer)
    # Paragraphs, list items and tables, each with its numbered units. See app.ingest.passages.
    blocks: Mapped[list[dict]] = mapped_column(JSON)
    text: Mapped[str] = mapped_column(Text)  # title, headings and content, for searching
    embedding: Mapped[np.ndarray] = mapped_column(Vector)

    document: Mapped[Document] = relationship(back_populates="passages")


class AccessLog(Base):
    """Who was shown which document, by opening it or through an answer."""

    __tablename__ = "access_log"

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    document_id: Mapped[str] = mapped_column(
        ForeignKey("documents.id", ondelete="CASCADE"), index=True
    )
    user_id: Mapped[str] = mapped_column(ForeignKey("users.id"))
    how: Mapped[str] = mapped_column(String(20))  # opened, downloaded or answer
    at: Mapped[datetime] = mapped_column(UtcDateTime, default=now)

    user: Mapped[User] = relationship()


class Trip(Base):
    __tablename__ = "trips"

    id: Mapped[str] = mapped_column(String(12), primary_key=True)
    user_id: Mapped[str] = mapped_column(ForeignKey("users.id"), index=True)
    city: Mapped[str] = mapped_column(String(80))
    purpose: Mapped[str] = mapped_column(String(200))
    starts_on: Mapped[date] = mapped_column(Date)
    ends_on: Mapped[date] = mapped_column(Date)

    expenses: Mapped[list["Expense"]] = relationship(order_by="Expense.spent_on, Expense.id")


class Expense(Base):
    __tablename__ = "expenses"

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    trip_id: Mapped[str] = mapped_column(ForeignKey("trips.id"), index=True)
    spent_on: Mapped[date] = mapped_column(Date)
    kind: Mapped[str] = mapped_column(String(20))  # flight, train, hotel, meal, taxi, alcohol
    description: Mapped[str] = mapped_column(String(200))
    amount: Mapped[float] = mapped_column(Numeric(10, 2, asdecimal=False))
    nights: Mapped[int] = mapped_column(Integer, default=0)
    receipt: Mapped[bool] = mapped_column(Boolean)


class Question(Base):
    __tablename__ = "questions"

    id: Mapped[str] = mapped_column(String(32), primary_key=True, default=new_id)
    user_id: Mapped[str] = mapped_column(ForeignKey("users.id"), index=True)
    text: Mapped[str] = mapped_column(Text)
    status: Mapped[str] = mapped_column(String(12), default="running")  # running, done, failed
    steps: Mapped[list[dict]] = mapped_column(JSON, default=list)
    # [{"text": ..., "citations": [{"passage": id, "start": 0, "end": 2}]}], in units
    answer: Mapped[list[dict]] = mapped_column(JSON, default=list)
    sources: Mapped[list[str]] = mapped_column(JSON, default=list)  # IDs of cited documents
    error: Mapped[str | None] = mapped_column(Text)
    model: Mapped[str | None] = mapped_column(String(60))
    cost_usd: Mapped[float] = mapped_column(Float, default=0.0)
    created_at: Mapped[datetime] = mapped_column(UtcDateTime, default=now)
    finished_at: Mapped[datetime | None] = mapped_column(UtcDateTime)

    user: Mapped[User] = relationship()
    requests: Mapped[list["Request"]] = relationship(order_by="Request.number")
    reports: Mapped[list["Report"]] = relationship()


class Request(Base):
    """Something the company should do: a reimbursement or a ticket. The agent only prepares it."""

    __tablename__ = "requests"

    number: Mapped[int] = mapped_column(Integer, primary_key=True)
    user_id: Mapped[str] = mapped_column(ForeignKey("users.id"), index=True)
    question_id: Mapped[str | None] = mapped_column(ForeignKey("questions.id"))
    kind: Mapped[str] = mapped_column(String(20))  # reimbursement or ticket
    title: Mapped[str] = mapped_column(String(200))
    details: Mapped[dict] = mapped_column(JSON)
    trip_id: Mapped[str | None] = mapped_column(ForeignKey("trips.id"))
    amount: Mapped[float | None] = mapped_column(Numeric(10, 2, asdecimal=False))
    # draft, waiting, approved, declined, open or withdrawn
    status: Mapped[str] = mapped_column(String(12), default="draft")
    created_at: Mapped[datetime] = mapped_column(UtcDateTime, default=now)
    submitted_at: Mapped[datetime | None] = mapped_column(UtcDateTime)
    closed_at: Mapped[datetime | None] = mapped_column(UtcDateTime)

    user: Mapped[User] = relationship()
    approvals: Mapped[list["Approval"]] = relationship(
        order_by="Approval.position", cascade="all, delete-orphan"
    )


class Approval(Base):
    """One decision a request needs, by one person or by anyone in a group."""

    __tablename__ = "approvals"

    id: Mapped[str] = mapped_column(String(32), primary_key=True, default=new_id)
    request_number: Mapped[int] = mapped_column(ForeignKey("requests.number"), index=True)
    position: Mapped[int] = mapped_column(Integer)
    reason: Mapped[str] = mapped_column(String(200))
    user_id: Mapped[str | None] = mapped_column(ForeignKey("users.id"))
    group: Mapped[str | None] = mapped_column("group_name", String(40))
    decision: Mapped[str | None] = mapped_column(String(10))  # approved or declined
    decided_by: Mapped[str | None] = mapped_column(String(120))
    decided_at: Mapped[datetime | None] = mapped_column(UtcDateTime)
    note: Mapped[str | None] = mapped_column(Text)

    user: Mapped[User | None] = relationship()


class Report(Base):
    __tablename__ = "reports"

    id: Mapped[str] = mapped_column(String(32), primary_key=True, default=new_id)
    user_id: Mapped[str] = mapped_column(ForeignKey("users.id"), index=True)
    question_id: Mapped[str | None] = mapped_column(ForeignKey("questions.id"))
    title: Mapped[str] = mapped_column(String(200))
    # [{"heading": ..., "content": [{"text": ..., "citations": [...]}]}]
    sections: Mapped[list[dict]] = mapped_column(JSON)
    sources: Mapped[list[str]] = mapped_column(JSON)
    created_at: Mapped[datetime] = mapped_column(UtcDateTime, default=now)
