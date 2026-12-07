"""
Event bus for SSE streaming.

Each run has an asyncio.Queue of events. The SSE endpoint reads from that queue
and pushes to the browser. Events are also persisted to SQLite so the endpoint
can replay missed events when the client reconnects with Last-Event-ID.

Event types emitted by the orchestrator:
  run_started, step_started, tool_called, tool_result,
  step_validated, step_completed, step_failed, step_retried,
  run_completed, run_failed, heartbeat
"""
from __future__ import annotations

import asyncio
import logging
from datetime import datetime
from typing import Any

from sqlalchemy.ext.asyncio import AsyncSession

from app.db import Event as EventModel

logger = logging.getLogger(__name__)

# run_id -> asyncio.Queue of raw event dicts
_queues: dict[str, asyncio.Queue] = {}


def get_or_create_queue(run_id: str) -> asyncio.Queue:
    if run_id not in _queues:
        _queues[run_id] = asyncio.Queue()
    return _queues[run_id]


def drop_queue(run_id: str) -> None:
    _queues.pop(run_id, None)


async def emit(
    run_id: str,
    event_type: str,
    data: dict[str, Any],
    db: AsyncSession,
) -> None:
    """
    Persist event to SQLite and push to the in-memory queue for SSE delivery.
    """
    # Persist first so replays are consistent
    db_event = EventModel(run_id=run_id, event_type=event_type, data=data)
    db.add(db_event)
    await db.flush()   # get the auto-incremented id
    await db.commit()
    await db.refresh(db_event)

    payload = {
        "event_id": db_event.id,
        "event_type": event_type,
        "data": data,
        "created_at": db_event.created_at.isoformat(),
    }

    queue = get_or_create_queue(run_id)
    await queue.put(payload)
    logger.debug("event emitted run=%s type=%s", run_id, event_type)


async def emit_no_db(run_id: str, event_type: str, data: dict[str, Any]) -> None:
    """Push a transient event (e.g. heartbeat) to the queue only — no DB write."""
    queue = get_or_create_queue(run_id)
    payload = {
        "event_id": -1,
        "event_type": event_type,
        "data": data,
        "created_at": datetime.utcnow().isoformat(),
    }
    await queue.put(payload)
