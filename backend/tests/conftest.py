"""
pytest configuration: shared fixtures for all backend tests.
"""
from __future__ import annotations

import asyncio
import pytest
from httpx import AsyncClient, ASGITransport


@pytest.fixture(scope="session")
def event_loop():
    """Single event loop for the whole test session."""
    loop = asyncio.new_event_loop()
    yield loop
    loop.close()


@pytest.fixture
async def app():
    """
    Return the FastAPI app with an in-memory SQLite database (not the
    production DB) so tests are isolated and fast.
    """
    import os
    os.environ.setdefault("API_KEY", "test-key")
    os.environ.setdefault("DATABASE_URL", "sqlite+aiosqlite:///:memory:")

    # Reload settings singleton so the in-memory URL is picked up
    from app.config import get_settings
    get_settings.cache_clear()

    # Patch DB engine to use in-memory SQLite
    import app.db as db_module
    from sqlalchemy.ext.asyncio import create_async_engine, async_sessionmaker
    db_module.engine = create_async_engine("sqlite+aiosqlite:///:memory:", echo=False)
    db_module.AsyncSessionLocal = async_sessionmaker(db_module.engine, expire_on_commit=False)

    from app.main import app as fastapi_app
    from app.db import init_db
    async with db_module.engine.begin() as conn:
        from app.db import Base
        await conn.run_sync(Base.metadata.create_all)

    yield fastapi_app


@pytest.fixture
async def client(app):
    async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as ac:
        yield ac
