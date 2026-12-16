from datetime import date, datetime
from typing import Any
from uuid import UUID, uuid4

from sqlalchemy import (
    CheckConstraint,
    Computed,
    DateTime,
    ForeignKey,
    Index,
    String,
    UniqueConstraint,
    func,
    text,
)
from sqlalchemy.dialects.postgresql import JSONB, TSVECTOR, ExcludeConstraint
from sqlalchemy.orm import DeclarativeBase, Mapped, mapped_column
from sqlalchemy.types import UserDefinedType


class Vector(UserDefinedType):
    cache_ok = True

    def get_col_spec(self, **kw):
        return "vector(384)"


class Base(DeclarativeBase):
    pass


class Record:
    id: Mapped[UUID] = mapped_column(primary_key=True, default=uuid4)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())


class User(Record, Base):
    __tablename__ = "users"
    __table_args__ = (CheckConstraint("role in ('DOCTOR', 'PATIENT', 'ADMIN')"),)

    email: Mapped[str] = mapped_column(String(254), unique=True)
    name: Mapped[str] = mapped_column(String(120))
    role: Mapped[str] = mapped_column(String(12))
    password_hash: Mapped[str] = mapped_column(String(512))
    profile: Mapped[dict[str, Any]] = mapped_column(JSONB, default=dict)


class Assignment(Base):
    __tablename__ = "assignments"

    doctor_id: Mapped[UUID] = mapped_column(ForeignKey("users.id"), primary_key=True)
    patient_id: Mapped[UUID] = mapped_column(ForeignKey("users.id"), primary_key=True, index=True)


class RefreshSession(Record, Base):
    __tablename__ = "refresh_sessions"

    user_id: Mapped[UUID] = mapped_column(ForeignKey("users.id"), index=True)
    digest: Mapped[str] = mapped_column(String(64), unique=True)
    expires_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    access_id: Mapped[UUID]


class Appointment(Record, Base):
    __tablename__ = "appointments"
    __table_args__ = (
        CheckConstraint("starts_at < ends_at"),
        CheckConstraint("status in ('PENDING','CONFIRMED','COMPLETED','CANCELLED','RESCHEDULED')"),
        ExcludeConstraint(
            ("doctor_id", "="),
            (func.tstzrange(text("starts_at"), text("ends_at"), "[)"), "&&"),
            where=text("status in ('PENDING','CONFIRMED')"),
            using="gist",
            name="doctor_no_overlap",
        ),
        ExcludeConstraint(
            ("patient_id", "="),
            (func.tstzrange(text("starts_at"), text("ends_at"), "[)"), "&&"),
            where=text("status in ('PENDING','CONFIRMED')"),
            using="gist",
            name="patient_no_overlap",
        ),
    )

    doctor_id: Mapped[UUID] = mapped_column(ForeignKey("users.id"), index=True)
    patient_id: Mapped[UUID] = mapped_column(ForeignKey("users.id"), index=True)
    starts_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    ends_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    status: Mapped[str] = mapped_column(String(14), default="PENDING")
    mode: Mapped[str] = mapped_column(String(12))
    proposed_start: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    proposal_by: Mapped[UUID | None] = mapped_column(ForeignKey("users.id"))


class Exercise(Record, Base):
    __tablename__ = "exercises"
    doctor_id: Mapped[UUID | None] = mapped_column(ForeignKey("users.id"), index=True)
    name: Mapped[str] = mapped_column(String(120))
    instructions: Mapped[str]


class Treatment(Record, Base):
    __tablename__ = "treatments"
    doctor_id: Mapped[UUID] = mapped_column(ForeignKey("users.id"), index=True)
    patient_id: Mapped[UUID] = mapped_column(ForeignKey("users.id"), index=True)
    content: Mapped[dict[str, Any]] = mapped_column(JSONB)
    active: Mapped[bool] = mapped_column(default=True)


class VideoJob(Record, Base):
    __tablename__ = "video_jobs"
    doctor_id: Mapped[UUID] = mapped_column(ForeignKey("users.id"), index=True)
    treatment_id: Mapped[UUID] = mapped_column(ForeignKey("treatments.id"), index=True)
    exercise_id: Mapped[UUID] = mapped_column(ForeignKey("exercises.id"))
    prompt: Mapped[str]
    status: Mapped[str] = mapped_column(String(12), default="QUEUED")
    metadata_json: Mapped[dict[str, Any] | None] = mapped_column(JSONB)
    processing_since: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))


class Progress(Record, Base):
    __tablename__ = "progress"
    __table_args__ = (UniqueConstraint("patient_id", "day"),)
    patient_id: Mapped[UUID] = mapped_column(ForeignKey("users.id"))
    day: Mapped[date]
    content: Mapped[dict[str, Any]] = mapped_column(JSONB)


class Knowledge(Record, Base):
    __tablename__ = "clinical_knowledge_entries"
    doctor_id: Mapped[UUID] = mapped_column(ForeignKey("users.id"), index=True)
    content: Mapped[dict[str, Any]] = mapped_column(JSONB)
    version: Mapped[int] = mapped_column(default=1)
    status: Mapped[str] = mapped_column(String(12), default="INDEXED")
    archived: Mapped[bool] = mapped_column(default=False)


class Chunk(Record, Base):
    __tablename__ = "knowledge_chunks"
    __table_args__ = (
        Index("chunks_fts", "search_vector", postgresql_using="gin"),
        Index(
            "chunks_trigram",
            "body",
            postgresql_using="gin",
            postgresql_ops={"body": "gin_trgm_ops"},
        ),
        Index(
            "chunks_embedding",
            "embedding",
            postgresql_using="hnsw",
            postgresql_ops={"embedding": "vector_cosine_ops"},
        ),
    )
    entry_id: Mapped[UUID | None] = mapped_column(
        ForeignKey("clinical_knowledge_entries.id", ondelete="CASCADE"), index=True
    )
    doctor_id: Mapped[UUID | None] = mapped_column(ForeignKey("users.id"), index=True)
    digest: Mapped[str] = mapped_column(String(64), unique=True)
    title: Mapped[str]
    body: Mapped[str]
    source: Mapped[str | None]
    category: Mapped[str] = mapped_column(String(32))
    region: Mapped[str | None]
    severity: Mapped[str | None]
    embedding: Mapped[Any] = mapped_column(Vector())
    embedding_provider: Mapped[str] = mapped_column(String(16))
    search_vector: Mapped[Any] = mapped_column(
        TSVECTOR, Computed("to_tsvector('english', body)", persisted=True)
    )


class Conversation(Record, Base):
    __tablename__ = "conversations"
    owner_id: Mapped[UUID] = mapped_column(ForeignKey("users.id"), index=True)
    patient_id: Mapped[UUID] = mapped_column(ForeignKey("users.id"))


class Message(Record, Base):
    __tablename__ = "messages"
    conversation_id: Mapped[UUID] = mapped_column(
        ForeignKey("conversations.id", ondelete="CASCADE"), index=True
    )
    role: Mapped[str] = mapped_column(String(12))
    body: Mapped[str]
    citations: Mapped[list[dict[str, Any]]] = mapped_column(JSONB, default=list)


class AppointmentNotice(Record, Base):
    __tablename__ = "appointment_notices"
    __table_args__ = (UniqueConstraint("reminder_patient_id", "reminder_day"),)

    recipient: Mapped[str] = mapped_column(String(254))
    invoice_id: Mapped[UUID | None] = mapped_column(ForeignKey("invoices.id"))
    reminder_patient_id: Mapped[UUID | None] = mapped_column(ForeignKey("users.id"))
    reminder_day: Mapped[date | None]
    missed_exercises: Mapped[dict[str, str] | None] = mapped_column(JSONB)
    next_attempt: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), index=True
    )
    attempts: Mapped[int] = mapped_column(default=0)
    finished: Mapped[bool] = mapped_column(default=False)


class Notification(Record, Base):
    __tablename__ = "notifications"

    recipient_id: Mapped[UUID] = mapped_column(ForeignKey("users.id"), index=True)
    title: Mapped[str] = mapped_column(String(150))
    destination: Mapped[str] = mapped_column(String(180))
    read: Mapped[bool] = mapped_column(default=False)


class Invoice(Record, Base):
    __tablename__ = "invoices"

    doctor_id: Mapped[UUID] = mapped_column(ForeignKey("users.id"), index=True)
    patient_id: Mapped[UUID] = mapped_column(ForeignKey("users.id"), index=True)
    description: Mapped[str] = mapped_column(String(500))
    currency: Mapped[str] = mapped_column(String(3))
    amount_minor: Mapped[int]


class ExerciseReminder(Record, Base):
    __tablename__ = "exercise_reminders"
    patient_id: Mapped[UUID] = mapped_column(ForeignKey("users.id"), unique=True)
    email: Mapped[str] = mapped_column(String(254))
    enabled_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))
