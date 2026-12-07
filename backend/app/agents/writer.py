"""
WriterAgent: assembles the final deliverable from all validated step outputs.

For job_application: match analysis, tailored summary, cover letter.
For research_report: a cited report with clickable source links.
For interview_prep: likely questions, model answers, gap list.

Also handles follow-up instructions ("make the cover letter shorter").
"""
from __future__ import annotations

import logging
from typing import Any

from app.agents.base import BaseAgent, AgentResult
from app.tools.registry import ToolRegistry

logger = logging.getLogger(__name__)


class WriterAgent(BaseAgent):
    """Composes the final, human-readable output for a completed run."""

    async def compose(
        self,
        workflow_id: str,
        step_outputs: dict[str, str],
        final_output_sections: list[str],
        original_inputs: dict[str, Any],
    ) -> dict[str, str]:
        """
        Assemble the final deliverable.

        Args:
            workflow_id:            The workflow being executed.
            step_outputs:           {step_id: output_text} for all completed steps.
            final_output_sections:  Section names from workflows.yaml (e.g. ["match_analysis", "cover_letter"]).
            original_inputs:        Sanitised original user inputs.

        Returns:
            dict mapping section_name -> rendered markdown string.
        """
        message = self._build_compose_message(
            workflow_id, step_outputs, final_output_sections, original_inputs
        )
        result: AgentResult = await self.run(message, step_id="compose")

        # Try to parse sections from the output; fall back to a single "output" key
        sections = self._parse_sections(result.content, final_output_sections)
        return sections

    async def followup(
        self,
        instruction: str,
        current_output: dict[str, str],
        step_outputs: dict[str, str],
        original_inputs: dict[str, Any],
    ) -> dict[str, str]:
        """
        Apply a follow-up refinement instruction to the current final output.

        Only the affected section(s) should change.
        """
        message = self._build_followup_message(instruction, current_output, step_outputs, original_inputs)
        result: AgentResult = await self.run(message, step_id="followup")
        refined = self._parse_sections(result.content, list(current_output.keys()))
        # Merge: only update keys that appear in the refined output
        merged = dict(current_output)
        for k, v in refined.items():
            if v.strip():
                merged[k] = v
        return merged

    # ── Message builders ──────────────────────────────────────────────────────

    def _build_compose_message(
        self,
        workflow_id: str,
        step_outputs: dict[str, str],
        sections: list[str],
        inputs: dict[str, Any],
    ) -> str:
        parts = [
            f"# Final composition task\nWorkflow: **{workflow_id}**",
            "## Step outputs (use these as your source material)",
        ]
        for sid, text in step_outputs.items():
            parts.append(f"### {sid}\n{text[:2000]}")

        parts.append(
            "## Required output sections\n"
            "Produce each section below as a clearly labelled markdown section.\n"
            "Use the format:\n"
            "### SECTION: <section_name>\n<content>\n"
        )
        for section in sections:
            parts.append(f"- {section}")

        # Slim input context for grounding
        slim_inputs = {k: str(v)[:300] for k, v in inputs.items() if v and k != "resume_bytes"}
        if slim_inputs:
            parts.append(f"## Original inputs (for factual accuracy)\n{slim_inputs}")

        parts.append(
            "\n## Rules\n"
            "- Only state facts that are present in the step outputs or original inputs.\n"
            "- Do not invent qualifications, employers, or numbers.\n"
            "- Use markdown formatting for readability.\n"
            "- Label every section with '### SECTION: <name>' exactly."
        )
        return "\n\n".join(parts)

    def _build_followup_message(
        self,
        instruction: str,
        current_output: dict[str, str],
        step_outputs: dict[str, str],
        inputs: dict[str, Any],
    ) -> str:
        parts = [
            f"## Follow-up instruction\n{instruction}",
            "## Current output sections",
        ]
        for section, content in current_output.items():
            parts.append(f"### SECTION: {section}\n{content[:1500]}")

        parts.append(
            "## Instructions\n"
            "Apply the follow-up instruction. Re-emit ALL sections using the same\n"
            "'### SECTION: <name>' format. Only change what the instruction requires."
        )
        return "\n\n".join(parts)

    # ── Output parser ─────────────────────────────────────────────────────────

    def _parse_sections(self, raw: str, expected_sections: list[str]) -> dict[str, str]:
        """
        Extract '### SECTION: name' blocks from the Writer's output.
        Falls back to returning the full text under "output" if no sections found.
        """
        import re
        sections: dict[str, str] = {}
        # Find all section markers
        pattern = re.compile(r"###\s+SECTION:\s+(\S+)\s*\n(.*?)(?=###\s+SECTION:|\Z)", re.DOTALL)
        for match in pattern.finditer(raw):
            name = match.group(1).strip().lower()
            content = match.group(2).strip()
            sections[name] = content

        if not sections:
            # Fallback: map the whole output to "output"
            sections["output"] = raw.strip()

        return sections
