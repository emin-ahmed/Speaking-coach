import uuid
from datetime import UTC, datetime
from decimal import Decimal

from sqlalchemy import (
    JSON,
    Boolean,
    DateTime,
    ForeignKey,
    Index,
    Integer,
    Numeric,
    String,
    Text,
    UniqueConstraint,
    Uuid,
)
from sqlalchemy.orm import Mapped, mapped_column

from coach.db import Base


def utcnow() -> datetime:
    return datetime.now(UTC)


class User(Base):
    __tablename__ = "users"

    id: Mapped[uuid.UUID] = mapped_column(Uuid, primary_key=True, default=uuid.uuid4)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)
    interface_language: Mapped[str] = mapped_column(String(8), default="fr")
    level_fr: Mapped[str] = mapped_column(String(4), default="A2")
    level_en: Mapped[str] = mapped_column(String(4), default="A2")
    recording_consent_at: Mapped[datetime | None] = mapped_column(
        DateTime(timezone=True), nullable=True
    )


class Scenario(Base):
    __tablename__ = "scenarios"

    id: Mapped[str] = mapped_column(String(64), primary_key=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)
    language: Mapped[str] = mapped_column(String(8))
    title: Mapped[str] = mapped_column(String(200))
    goal: Mapped[str] = mapped_column(Text)
    level_min: Mapped[str] = mapped_column(String(4))
    level_max: Mapped[str] = mapped_column(String(4))
    opening_line: Mapped[str] = mapped_column(Text)
    coach_instructions: Mapped[str] = mapped_column(Text)


class PracticeSession(Base):
    __tablename__ = "sessions"

    id: Mapped[uuid.UUID] = mapped_column(Uuid, primary_key=True, default=uuid.uuid4)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)
    user_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("users.id", ondelete="CASCADE"), index=True
    )
    scenario_id: Mapped[str] = mapped_column(ForeignKey("scenarios.id"))
    language: Mapped[str] = mapped_column(String(8))
    started_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)
    ended_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    duration_s: Mapped[int | None] = mapped_column(Integer, nullable=True)
    # active | ended | feedback_ready | feedback_failed
    status: Mapped[str] = mapped_column(String(20), default="active")
    scores: Mapped[dict | None] = mapped_column(JSON, nullable=True)
    feedback: Mapped[dict | None] = mapped_column(JSON, nullable=True)
    ai_cost_usd: Mapped[Decimal] = mapped_column(Numeric(10, 5), default=Decimal(0))
    cost_warned: Mapped[bool] = mapped_column(Boolean, default=False)


class Turn(Base):
    __tablename__ = "turns"
    __table_args__ = (
        UniqueConstraint("session_id", "idx"),
        UniqueConstraint("session_id", "client_turn_id"),
    )

    id: Mapped[uuid.UUID] = mapped_column(Uuid, primary_key=True, default=uuid.uuid4)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)
    session_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("sessions.id", ondelete="CASCADE"), index=True
    )
    idx: Mapped[int] = mapped_column(Integer)
    client_turn_id: Mapped[uuid.UUID | None] = mapped_column(Uuid, nullable=True)
    speaker: Mapped[str] = mapped_column(String(10))  # learner | coach
    kind: Mapped[str] = mapped_column(String(10), default="practice")  # practice | help
    text: Mapped[str] = mapped_column(Text)
    extra: Mapped[dict] = mapped_column(JSON, default=dict)
    audio_key: Mapped[str | None] = mapped_column(String(300), nullable=True)
    pronunciation: Mapped[dict | None] = mapped_column(JSON, nullable=True)


class Mistake(Base):
    __tablename__ = "mistakes"
    __table_args__ = (
        Index(
            "uq_mistakes_user_language_normalized", "user_id", "language", "normalized", unique=True
        ),
    )

    id: Mapped[uuid.UUID] = mapped_column(Uuid, primary_key=True, default=uuid.uuid4)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)
    user_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("users.id", ondelete="CASCADE"), index=True
    )
    session_id: Mapped[uuid.UUID | None] = mapped_column(
        ForeignKey("sessions.id", ondelete="SET NULL"), nullable=True
    )
    turn_id: Mapped[uuid.UUID | None] = mapped_column(
        ForeignKey("turns.id", ondelete="SET NULL"), nullable=True
    )
    language: Mapped[str] = mapped_column(String(8))
    original: Mapped[str | None] = mapped_column(Text, nullable=True)
    corrected: Mapped[str] = mapped_column(Text)
    normalized: Mapped[str] = mapped_column(Text)
    explanation: Mapped[str | None] = mapped_column(Text, nullable=True)
    category: Mapped[str] = mapped_column(String(40))
    source: Mapped[str] = mapped_column(String(10))  # auto | manual
    audio_key: Mapped[str | None] = mapped_column(String(300), nullable=True)
    status: Mapped[str] = mapped_column(String(12), default="to_review")  # to_review | mastered
    due_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    correct_streak: Mapped[int] = mapped_column(Integer, default=0)
    last_reviewed_at: Mapped[datetime | None] = mapped_column(
        DateTime(timezone=True), nullable=True
    )
