"""
ToolRegistry: decorator-based registration with auto-generated OpenAI-compatible
JSON schemas. Agents declare which tools they may call in their YAML config;
the orchestrator enforces that whitelist.

Design: each tool is a plain async function decorated with @tool_registry.register.
The registry introspects the function's type hints and docstring to build the
JSON schema automatically.
"""
from __future__ import annotations

import inspect
import logging
from typing import Any, Callable, Coroutine, get_type_hints

logger = logging.getLogger(__name__)

# Python type -> JSON Schema type mapping
_TYPE_MAP: dict[type, str] = {
    str: "string",
    int: "integer",
    float: "number",
    bool: "boolean",
    list: "array",
    dict: "object",
}


def _python_type_to_json(t: Any) -> str:
    return _TYPE_MAP.get(t, "string")


class ToolRegistry:
    def __init__(self) -> None:
        self._tools: dict[str, Callable] = {}
        self._schemas: dict[str, dict] = {}

    # ── Registration ──────────────────────────────────────────────────────────

    def register(self, func: Callable) -> Callable:
        """Decorator: register an async tool function."""
        name = func.__name__
        self._tools[name] = func
        self._schemas[name] = self._build_schema(func)
        logger.debug("Registered tool: %s", name)
        return func

    def _build_schema(self, func: Callable) -> dict:
        """Build an OpenAI function-calling schema from the function signature."""
        sig = inspect.signature(func)
        try:
            hints = get_type_hints(func)
        except Exception:
            hints = {}

        doc = inspect.getdoc(func) or ""
        # First line of docstring is the tool description
        description = doc.split("\n")[0].strip()

        properties: dict[str, dict] = {}
        required: list[str] = []

        for param_name, param in sig.parameters.items():
            if param_name == "self":
                continue
            py_type = hints.get(param_name, str)
            json_type = _python_type_to_json(py_type)
            # Extract per-param doc from docstring "param_name: description" lines
            param_doc = ""
            for line in doc.split("\n"):
                if line.strip().startswith(f"{param_name}:"):
                    param_doc = line.strip()[len(param_name) + 1:].strip()
                    break
            properties[param_name] = {"type": json_type, "description": param_doc}
            if param.default is inspect.Parameter.empty:
                required.append(param_name)

        return {
            "type": "function",
            "function": {
                "name": func.__name__,
                "description": description,
                "parameters": {
                    "type": "object",
                    "properties": properties,
                    "required": required,
                },
            },
        }

    # ── Lookup ────────────────────────────────────────────────────────────────

    def get(self, name: str) -> Callable | None:
        return self._tools.get(name)

    def schema_for(self, name: str) -> dict | None:
        return self._schemas.get(name)

    def schemas_for(self, names: list[str]) -> list[dict]:
        """Return OpenAI-format tool schemas for the given tool names."""
        return [self._schemas[n] for n in names if n in self._schemas]

    def all_names(self) -> list[str]:
        return list(self._tools.keys())

    async def call(self, name: str, arguments: dict[str, Any]) -> Any:
        """Invoke a registered tool by name with a dict of arguments."""
        func = self._tools.get(name)
        if func is None:
            raise ValueError(f"Unknown tool: {name!r}")
        result = func(**arguments)
        if inspect.isawaitable(result):
            result = await result
        return result


# Global singleton — imported everywhere
tool_registry = ToolRegistry()
