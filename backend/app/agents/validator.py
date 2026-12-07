"""
ValidatorAgent: checks whether a step's output meets quality requirements.

Returns strict JSON: { "passed": bool, "issues": [str], "confidence": float 0-1 }
Uses a potentially cheaper/faster model (VALIDATOR_MODEL env var).
"""
from __future__ import annotations

import logging
from typing import Any

from app.agents.base import BaseAgent, AgentResult
from app.config import get_settings
from app.llm.client import extract_json
from app.tools.registry import ToolRegistry

logger = logging.getLogger(__name__)
settings = get_settings()

VALIDATOR_OUTPUT_SCHEMA = """
Return ONLY valid JSON — no prose — in this exact structure:
{
  "passed": true,
  "issues": [],
  "confidence": 0.9
}
- passed: true if the output satisfies the step requirements, false otherwise.
- issues: list of specific, actionable problems (empty if passed=true).
- confidence: float 0.0-1.0 reflecting how certain you are of this verdict.
"""


class ValidatorAgent(BaseAgent):
    """Validates a step's output against its description and optional rules."""

    def __init__(self, role_config: dict[str, Any], tool_registry: ToolRegistry, event_emitter=None) -> None:
        super().__init__(role_config, tool_registry, event_emitter)
        # Validator may use a cheaper/faster model
        if settings.validator_model:
            self.model = settings.validator_model

    async def validate(
        self,
        step_id: str,
        step_description: str,
        output: str,
        validator_rules: list[str] | None = None,
        original_inputs: dict[str, Any] | None = None,
    ) -> dict[str, Any]:
        """
        Validate a step output.

        Args:
            step_id:           Step identifier (for event tagging).
            step_description:  The step's task description.
            output:            The executor's produced output.
            validator_rules:   Workflow-level extra validation rules.
            original_inputs:   Slim input context (e.g. resume text for hallucination checks).

        Returns:
            dict with keys: passed (bool), issues (list[str]), confidence (float).
        """
        message = self._build_message(
            step_description, output, validator_rules, original_inputs
        )
        result: AgentResult = await self.run(message, step_id=step_id)
        return self._parse_verdict(result.content)

    def _build_message(
        self,
        description: str,
        output: str,
        rules: list[str] | None,
        inputs: dict[str, Any] | None,
    ) -> str:
        parts = [
            f"## Step to validate\n{description}",
            f"## Step output (to evaluate)\n{output[:3000]}",
        ]
        if rules:
            parts.append("## Validation rules (all must pass)")
            for rule in rules:
                parts.append(f"- {rule}")
        if inputs:
            # Only send slim context (not full documents)
            slim = {k: str(v)[:300] for k, v in inputs.items() if v}
            if slim:
                parts.append(f"## Original inputs (for factual grounding)\n{slim}")
        parts.append(VALIDATOR_OUTPUT_SCHEMA)
        return "\n\n".join(parts)

    def _parse_verdict(self, raw: str) -> dict[str, Any]:
        """Parse validator JSON; fall back to a failed verdict on error."""
        try:
            data = extract_json(raw)
            return {
                "passed": bool(data.get("passed", False)),
                "issues": list(data.get("issues", [])),
                "confidence": float(data.get("confidence", 0.5)),
            }
        except (ValueError, KeyError, TypeError) as exc:
            logger.warning("ValidatorAgent: could not parse verdict — %s", exc)
            return {
                "passed": False,
                "issues": [f"Validator returned unparseable response: {raw[:200]}"],
                "confidence": 0.0,
            }
