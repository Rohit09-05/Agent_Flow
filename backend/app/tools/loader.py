"""
Import all tool modules to trigger @tool_registry.register decorators.
Call load_all_tools() once at application startup.
"""
from __future__ import annotations


def load_all_tools() -> None:
    """Force-import every tool module so decorators execute and tools register."""
    from app.tools import calc, matching, resume, search, web  # noqa: F401
