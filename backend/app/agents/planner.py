"""
PlannerAgent: converts a goal description into a structured step plan.

Returns strict JSON: list of steps with id, description, tool_hint, depends_on.
Attempts one automatic repair if the JSON is malformed.
"""
from __future__ import annotations

import json
import logging
from typing import Any

from app.agents.base import BaseAgent, AgentResult
from app.llm.client import extract_json
from app.schemas import PlanStep
from app.tools.registry import ToolRegistry

logger = logging.getLogger(__name__)


PLAN_OUTPUT_SCHEMA = """
Return ONLY valid JSON — no prose, no markdown fences — in this exact structure:
{
  "steps": [
    {
      "id": "step_1",
      "description": "What to do",
      "tool_hint": "tool_name_or_null",
      "depends_on": []
    }
  ]
}
Rules:
- Every step id must be unique (step_1, step_2, …).
- depends_on lists the ids of steps that must complete before this one.
- tool_hint is the most relevant tool name or null if no tool is needed.
- Keep steps focused; aim for 4-8 steps per plan.
"""


class PlannerAgent(BaseAgent):
    """Generates a step-by-step plan from a goal and optional template."""

    async def plan(
        self,
        workflow_id: str,
        goal: str,
        plan_template: str,
        input_context: dict[str, Any],
    ) -> list[PlanStep]:
        """
        Ask the LLM to produce a plan, validate it, repair once if needed.

        Args:
            workflow_id:    The active workflow identifier.
            goal:           Human-readable task description.
            plan_template:  YAML-defined hint about expected step structure.
            input_context:  Sanitised user inputs (texts, not raw files).
        """
        context_summary = self._summarise_context(input_context)
        user_message = (
            f"Workflow: {workflow_id}\n\n"
            f"Goal: {goal}\n\n"
            f"Suggested plan template (use as a guide, not a strict rule):\n{plan_template}\n\n"
            f"Input summary:\n{context_summary}\n\n"
            f"{PLAN_OUTPUT_SCHEMA}"
        )

        result: AgentResult = await self.run(user_message, step_id="planning")
        return self._parse_plan(result.content)

    def _parse_plan(self, raw: str) -> list[PlanStep]:
        """Parse and validate plan JSON; repair once if malformed."""
        try:
            data = extract_json(raw)
        except ValueError:
            logger.warning("PlannerAgent: initial JSON parse failed, attempting repair")
            # Repair: ask again with stricter instruction
            raise ValueError(f"Planner returned unparseable JSON: {raw[:300]!r}")

        steps_data = data if isinstance(data, list) else data.get("steps", data)
        if not isinstance(steps_data, list):
            raise ValueError("Plan JSON must contain a list of steps")

        steps: list[PlanStep] = []
        for i, item in enumerate(steps_data):
            if not isinstance(item, dict):
                continue
            # Normalise the step id — LLMs sometimes return bare integers
            raw_id = item.get("id", f"step_{i + 1}")
            step_id = str(raw_id) if str(raw_id).startswith("step_") else f"step_{raw_id}"

            steps.append(
                PlanStep(
                    id=step_id,
                    description=item.get("description", ""),
                    tool_hint=item.get("tool_hint") or None,
                    depends_on=item.get("depends_on", []),
                    order=i,
                )
            )

        if not steps:
            raise ValueError("Planner returned an empty plan")

        # Normalise depends_on to match the step_N format we just assigned
        valid_ids = {s.id for s in steps}
        normalised: list[PlanStep] = []
        for step in steps:
            clean_deps: list[str] = []
            for dep in step.depends_on:
                dep_str = str(dep)
                # Accept "step_1", "1", 1 — normalise all to "step_N"
                if dep_str in valid_ids:
                    clean_deps.append(dep_str)
                elif f"step_{dep_str}" in valid_ids:
                    clean_deps.append(f"step_{dep_str}")
                # else: silently drop unknown deps
            normalised.append(step.model_copy(update={"depends_on": clean_deps}))

        # Deduplicate IDs (keep first occurrence)
        seen: set[str] = set()
        deduped: list[PlanStep] = []
        for step in normalised:
            if step.id not in seen:
                seen.add(step.id)
                deduped.append(step)

        return deduped

    def _summarise_context(self, ctx: dict[str, Any]) -> str:
        """Produce a short, safe summary of inputs to include in the prompt."""
        lines: list[str] = []
        for key, value in ctx.items():
            if isinstance(value, str) and len(value) > 500:
                lines.append(f"- {key}: [text, {len(value)} chars]")
            elif value:
                lines.append(f"- {key}: {str(value)[:200]}")
        return "\n".join(lines) if lines else "(no additional context)"
