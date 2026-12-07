"""
Application-level Registry: loads agents.yaml and workflows.yaml once at startup
and exposes AgentRegistry + WorkflowRegistry singletons.

Design: both registries are built from plain dicts loaded from YAML.
Adding a new workflow or agent requires only a YAML change — no Python edits.
"""
from __future__ import annotations

import logging
from pathlib import Path
from typing import Any

import yaml

from app.agents.registry import AgentRegistry
from app.schemas import InputField, WorkflowInfo
from app.tools.loader import load_all_tools
from app.tools.registry import tool_registry

logger = logging.getLogger(__name__)

# Resolve paths relative to the backend root (two levels up from this file)
_CONFIG_DIR = Path(__file__).parent.parent / "config"


def _load_yaml(filename: str) -> Any:
    path = _CONFIG_DIR / filename
    if not path.exists():
        raise FileNotFoundError(f"Config file not found: {path}")
    with path.open() as f:
        return yaml.safe_load(f)


class WorkflowRegistry:
    """Loads and exposes workflow definitions from workflows.yaml."""

    def __init__(self, workflows_data: list[dict[str, Any]]) -> None:
        self._workflows: dict[str, dict[str, Any]] = {
            wf["id"]: wf for wf in workflows_data
        }

    def get(self, workflow_id: str) -> dict[str, Any]:
        wf = self._workflows.get(workflow_id)
        if wf is None:
            raise ValueError(f"Unknown workflow: {workflow_id!r}. Available: {self.list_ids()}")
        return wf

    def list_ids(self) -> list[str]:
        return list(self._workflows.keys())

    def list_info(self) -> list[WorkflowInfo]:
        """Return public-facing workflow info (for GET /api/workflows)."""
        result: list[WorkflowInfo] = []
        for wf in self._workflows.values():
            fields = [
                InputField(
                    name=f["name"],
                    label=f["label"],
                    type=f["type"],
                    required=f.get("required", True),
                    placeholder=f.get("placeholder", ""),
                    accept=f.get("accept", ""),
                    options=f.get("options", []),
                )
                for f in wf.get("input_fields", [])
            ]
            result.append(
                WorkflowInfo(
                    id=wf["id"],
                    name=wf["name"],
                    description=wf.get("description", ""),
                    input_fields=fields,
                    agents_used=wf.get("agents_used", []),
                )
            )
        return result


# ── Singleton instances (populated by bootstrap()) ───────────────────────────
_agent_registry: AgentRegistry | None = None
_workflow_registry: WorkflowRegistry | None = None


def bootstrap() -> tuple[AgentRegistry, WorkflowRegistry]:
    """
    Load all YAML configs, register all tools, and build registries.
    Call once at application startup (from main.py lifespan).
    Returns (agent_registry, workflow_registry).
    """
    global _agent_registry, _workflow_registry

    # Load tools first (decorator-based registration)
    load_all_tools()

    # Load YAML
    agents_data: dict[str, Any] = _load_yaml("agents.yaml")
    workflows_data: dict[str, Any] = _load_yaml("workflows.yaml")

    agents_list: list[dict] = agents_data.get("agents", [])
    workflows_list: list[dict] = workflows_data.get("workflows", [])

    logger.info(
        "Registry bootstrap: %d agents, %d workflows, %d tools",
        len(agents_list),
        len(workflows_list),
        len(tool_registry.all_names()),
    )

    _agent_registry = AgentRegistry(agents_list, tool_registry)
    _workflow_registry = WorkflowRegistry(workflows_list)
    return _agent_registry, _workflow_registry


def get_agent_registry() -> AgentRegistry:
    if _agent_registry is None:
        raise RuntimeError("Registry not bootstrapped — call bootstrap() at startup")
    return _agent_registry


def get_workflow_registry() -> WorkflowRegistry:
    if _workflow_registry is None:
        raise RuntimeError("Registry not bootstrapped — call bootstrap() at startup")
    return _workflow_registry
