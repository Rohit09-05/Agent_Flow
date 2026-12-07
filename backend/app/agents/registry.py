"""
AgentRegistry: instantiates agents from YAML config on demand.

Maps role name -> agent class so the orchestrator can get the right
agent type for each step without if/else chains.
"""
from __future__ import annotations

import logging
from typing import Any

from app.agents.base import BaseAgent, EventEmitter
from app.agents.executor import ExecutorAgent
from app.agents.planner import PlannerAgent
from app.agents.researcher import ResearcherAgent
from app.agents.validator import ValidatorAgent
from app.agents.writer import WriterAgent
from app.tools.registry import ToolRegistry

logger = logging.getLogger(__name__)

# Maps role name (from agents.yaml) -> agent class
_ROLE_CLASS_MAP: dict[str, type[BaseAgent]] = {
    "planner": PlannerAgent,
    "executor": ExecutorAgent,
    "validator": ValidatorAgent,
    "writer": WriterAgent,
    "researcher": ResearcherAgent,
}


class AgentRegistry:
    """Builds and caches agent instances from loaded YAML configs."""

    def __init__(
        self,
        agents_config: list[dict[str, Any]],
        tool_registry: ToolRegistry,
    ) -> None:
        # name -> config dict
        self._configs: dict[str, dict[str, Any]] = {
            cfg["name"]: cfg for cfg in agents_config
        }
        self._tool_registry = tool_registry

    def get(
        self,
        name: str,
        event_emitter: EventEmitter | None = None,
    ) -> BaseAgent:
        """
        Return a fresh agent instance for the given role name.

        Each call returns a new instance so event emitters can be scoped
        per-run without shared state between concurrent runs.
        """
        config = self._configs.get(name)
        if config is None:
            raise ValueError(f"Unknown agent role: {name!r}. Available: {list(self._configs)}")

        role = config.get("role", name).lower()
        cls = _ROLE_CLASS_MAP.get(role, BaseAgent)

        agent = cls(
            role_config=config,
            tool_registry=self._tool_registry,
            event_emitter=event_emitter,
        )
        logger.debug("AgentRegistry: created %s (role=%s, model=%s)", name, role, agent.model)
        return agent

    def available(self) -> list[str]:
        return list(self._configs.keys())
