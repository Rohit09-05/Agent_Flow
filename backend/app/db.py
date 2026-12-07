"""
Database setup: SQLAlchemy 2.x async engine + session factory.
Tables are created on startup via create_all.
"""
from __future__ import annotations

import enum
import json
from datetime import datetime
from typing import Any, Optional

from sqlalchemy import (
    JSON,
    DateTime,
    Enum,
    Float,
    ForeignKey,
    Integer,
    String,
    Text,
    func,
)
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker, create_async_engine
from sqlalchemy.orm import DeclarativeBase, Mapped, mapped_column, relationship

from app.config import get_settings

settings = get_settings()

def _make_engine():
    url = settings.database_url
    # Neon/Supabase give postgresql:// — SQLAlchemy async needs postgresql+asyncpg://
    # aiosqlite stays as-is for local dev
    if url.startswith("postgresql://") or url.startswith("postgres://"):
        url = url.replace("postgresql://", "postgresql+asyncpg://", 1)
        url = url.replace("postgres://", "postgresql+asyncpg://", 1)
        # asyncpg doesn't accept sslmode or channel_binding as query params —
        # strip them and pass ssl via connect_args instead
        import re as _re
        url = _re.sub(r'[?&]?sslmode=[^&]*', '', url)
        url = _re.sub(r'[?&]?channel_binding=[^&]*', '', url)
        url = _re.sub(r'\?&', '?', url)
        url = url.rstrip('?').rstrip('&')
        return create_async_engine(
            url,
            echo=False,
            pool_size=5,
            max_overflow=10,
            connect_args={"ssl": "require"},
        )
    # SQLite — local dev
    return create_async_engine(url, echo=False)

engine = _make_engine()
AsyncSessionLocal = async_sessionmaker(engine, expire_on_commit=False)


class Base(DeclarativeBase):
    pass


# ── Enums ─────────────────────────────────────────────────────────────────────

class RunStatus(str, enum.Enum):
    created = "created"
    planning = "planning"
    awaiting_approval = "awaiting_approval"
    running = "running"
    completed = "completed"
    failed = "failed"
    partial = "partial"


class StepStatus(str, enum.Enum):
    pending = "pending"
    running = "running"
    completed = "completed"
    failed = "failed"
    skipped = "skipped"


# ── ORM Models ────────────────────────────────────────────────────────────────

class Run(Base):
    __tablename__ = "runs"

    id: Mapped[str] = mapped_column(String(36), primary_key=True)
    workflow_id: Mapped[str] = mapped_column(String(64))
    status: Mapped[RunStatus] = mapped_column(Enum(RunStatus), default=RunStatus.created)
    inputs: Mapped[dict] = mapped_column(JSON, default=dict)  # serialised inputs
    plan: Mapped[Optional[list]] = mapped_column(JSON, nullable=True)
    final_output: Mapped[Optional[dict]] = mapped_column(JSON, nullable=True)
    metrics: Mapped[Optional[dict]] = mapped_column(JSON, nullable=True)
    error_message: Mapped[Optional[str]] = mapped_column(Text, nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime, server_default=func.now())
    updated_at: Mapped[datetime] = mapped_column(
        DateTime, server_default=func.now(), onupdate=func.now()
    )

    steps: Mapped[list["Step"]] = relationship(
        "Step", back_populates="run", cascade="all, delete-orphan", lazy="selectin"
    )
    events: Mapped[list["Event"]] = relationship(
        "Event", back_populates="run", cascade="all, delete-orphan", lazy="selectin"
    )


class Step(Base):
    __tablename__ = "steps"

    id: Mapped[str] = mapped_column(String(64), primary_key=True)
    run_id: Mapped[str] = mapped_column(ForeignKey("runs.id"), index=True)
    order: Mapped[int] = mapped_column(Integer)
    description: Mapped[str] = mapped_column(Text)
    tool_hint: Mapped[Optional[str]] = mapped_column(String(128), nullable=True)
    depends_on: Mapped[list] = mapped_column(JSON, default=list)
    status: Mapped[StepStatus] = mapped_column(Enum(StepStatus), default=StepStatus.pending)
    output: Mapped[Optional[str]] = mapped_column(Text, nullable=True)
    validator_verdict: Mapped[Optional[dict]] = mapped_column(JSON, nullable=True)
    retry_count: Mapped[int] = mapped_column(Integer, default=0)
    tokens_used: Mapped[int] = mapped_column(Integer, default=0)
    latency_ms: Mapped[float] = mapped_column(Float, default=0.0)

    run: Mapped["Run"] = relationship("Run", back_populates="steps")


class Event(Base):
    __tablename__ = "events"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    run_id: Mapped[str] = mapped_column(ForeignKey("runs.id"), index=True)
    event_type: Mapped[str] = mapped_column(String(64))
    data: Mapped[dict] = mapped_column(JSON)
    created_at: Mapped[datetime] = mapped_column(DateTime, server_default=func.now())

    run: Mapped["Run"] = relationship("Run", back_populates="events")


# ── Session dependency ─────────────────────────────────────────────────────────

async def get_db() -> AsyncSession:  # type: ignore[return]
    async with AsyncSessionLocal() as session:
        yield session


async def init_db() -> None:
    """Create all tables (called at startup)."""
    async with engine.begin() as conn:
        await conn.run_sync(Base.metadata.create_all)
