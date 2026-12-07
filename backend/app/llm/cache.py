"""
Two-layer LLM response cache:
  1. In-memory dict (fast, lost on restart)
  2. SQLite-backed table via SQLAlchemy (persists across restarts)

Key = SHA-256 of (model + sorted messages JSON).
Only cache non-streaming chat completions.
"""
from __future__ import annotations

import hashlib
import json
import logging
from datetime import datetime
from typing import Any

from sqlalchemy import DateTime, String, Text, func, select
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import DeclarativeBase, Mapped, mapped_column

from app.db import Base

logger = logging.getLogger(__name__)

# In-memory layer (keyed by cache_key)
_MEM_CACHE: dict[str, str] = {}


class LLMCacheEntry(Base):
    __tablename__ = "llm_cache"

    cache_key: Mapped[str] = mapped_column(String(64), primary_key=True)
    response_text: Mapped[str] = mapped_column(Text)
    created_at: Mapped[datetime] = mapped_column(DateTime, server_default=func.now())


def _make_key(model: str, messages: list[dict]) -> str:
    payload = json.dumps({"model": model, "messages": messages}, sort_keys=True)
    return hashlib.sha256(payload.encode()).hexdigest()


async def get_cached(
    db: AsyncSession, model: str, messages: list[dict]
) -> str | None:
    key = _make_key(model, messages)
    if key in _MEM_CACHE:
        return _MEM_CACHE[key]
    result = await db.execute(select(LLMCacheEntry).where(LLMCacheEntry.cache_key == key))
    entry = result.scalar_one_or_none()
    if entry:
        _MEM_CACHE[key] = entry.response_text
        return entry.response_text
    return None


async def set_cached(
    db: AsyncSession, model: str, messages: list[dict], response_text: str
) -> None:
    key = _make_key(model, messages)
    _MEM_CACHE[key] = response_text
    existing = await db.execute(
        select(LLMCacheEntry).where(LLMCacheEntry.cache_key == key)
    )
    if not existing.scalar_one_or_none():
        db.add(LLMCacheEntry(cache_key=key, response_text=response_text))
        await db.commit()
