"""
AgentFlow FastAPI application entry point.

Startup sequence:
  1. Bootstrap registries (load YAML, register tools).
  2. Init DB (create tables if missing).
  3. Mark any runs stuck in "running" as "failed (interrupted)" — crash recovery.
  4. Mount routers.
"""
from __future__ import annotations

import logging
import sys
from contextlib import asynccontextmanager
from typing import AsyncGenerator

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

from app.config import get_settings
from app.db import AsyncSessionLocal, RunStatus, init_db
from app.registry import bootstrap
from app.routes import health, tasks, workflows

# ── Logging setup ──────────────────────────────────────────────────────────────
logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s %(levelname)s %(name)s %(message)s",
    stream=sys.stdout,
)
logger = logging.getLogger(__name__)
settings = get_settings()


@asynccontextmanager
async def lifespan(app: FastAPI) -> AsyncGenerator[None, None]:
    # ── Startup ────────────────────────────────────────────────────────────────
    logger.info("AgentFlow starting up…")
    await init_db()
    bootstrap()
    await _recover_interrupted_runs()
    logger.info("AgentFlow ready.")
    yield
    # ── Shutdown ────────────────────────────────────────────────────────────────
    logger.info("AgentFlow shutting down.")


async def _recover_interrupted_runs() -> None:
    """
    On startup, any run stuck in 'running' was interrupted by a server crash.
    Mark them failed so the user can retry.
    """
    from sqlalchemy import select, update

    async with AsyncSessionLocal() as db:
        result = await db.execute(
            select(__import__("app.db", fromlist=["Run"]).Run).where(
                __import__("app.db", fromlist=["Run"]).Run.status == RunStatus.running
            )
        )
        stuck_runs = result.scalars().all()
        for run in stuck_runs:
            run.status = RunStatus.failed
            run.error_message = "Server restarted while run was in progress. Please retry."
        if stuck_runs:
            await db.commit()
            logger.warning("Recovered %d interrupted run(s)", len(stuck_runs))


# ── App factory ────────────────────────────────────────────────────────────────

app = FastAPI(
    title="AgentFlow",
    version="1.0.0",
    description="Extensible multi-agent workflow platform",
    lifespan=lifespan,
)

import re as _re

def _build_cors(origins: list[str]) -> tuple[list[str], str | None]:
    filtered, regex = [], None
    for o in origins:
        if "*" in o:
            regex = _re.escape(o).replace(r"\*", ".*")
        else:
            filtered.append(o)
    return filtered or ["*"], regex

_cors_origins, _cors_regex = _build_cors(settings.cors_origins)

app.add_middleware(
    CORSMiddleware,
    allow_origins=_cors_origins,
    allow_origin_regex=_cors_regex,
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

app.include_router(health.router)
app.include_router(workflows.router)
app.include_router(tasks.router)
