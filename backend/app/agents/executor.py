"""
ExecutorAgent: carries out a single plan step, calling tools as needed.

execute_step() and _build_message() are defined on BaseAgent so that
ResearcherAgent can share the same execution path without duplication.
"""
from __future__ import annotations

from app.agents.base import BaseAgent


class ExecutorAgent(BaseAgent):
    """Executes one plan step, potentially using tools in a loop."""
    # Inherits execute_step() and _build_message() from BaseAgent.
    pass
