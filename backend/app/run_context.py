"""
RunContext: shared state object threaded through the entire orchestration.

Agents never read from each other directly — the Orchestrator passes each
agent only the slice of RunContext it needs (principle of least context).

Design: a plain dataclass with no async logic, so it's easy to serialise,
inspect, and test without spinning up an event loop.
"""
from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any

from app.schemas import MetricsSummary, PlanStep


@dataclass
class StepRecord:
    """Mutable state for a single plan step during execution."""
    step: PlanStep
    status: str = "pending"          # pending | running | completed | failed | skipped
    output: str = ""
    validator_verdict: dict[str, Any] | None = None
    retry_count: int = 0
    tokens_used: int = 0
    latency_ms: float = 0.0
    tool_calls: list[dict] = field(default_factory=list)
    tool_results: list[dict] = field(default_factory=list)


@dataclass
class RunContext:
    """
    Holds everything the orchestrator needs for one run.

    Fields:
        run_id:              UUID of the run (matches DB row).
        workflow_id:         Which workflow is being executed.
        original_inputs:     Sanitised user inputs (texts, metadata — no raw bytes).
        plan:                Ordered list of PlanSteps after user approval.
        step_records:        {step_id: StepRecord} — updated as steps execute.
        metrics:             Accumulated cost / token / latency counters.
        llm_call_count:      Hard-cap guard for total LLM calls per run.
        run_start_time:      epoch seconds, for the wall-clock cap.
        mode:                "multi" (3-agent) or "single" (baseline).
    """
    run_id: str
    workflow_id: str
    original_inputs: dict[str, Any] = field(default_factory=dict)
    plan: list[PlanStep] = field(default_factory=list)
    step_records: dict[str, StepRecord] = field(default_factory=dict)
    metrics: MetricsSummary = field(default_factory=MetricsSummary)
    llm_call_count: int = 0
    run_start_time: float = 0.0
    mode: str = "multi"

    # ── Helpers ───────────────────────────────────────────────────────────────

    def init_step_records(self) -> None:
        """Populate step_records from the approved plan (call after approval).
        
        Also sanitises depends_on: any reference to a step ID that doesn't
        exist in the plan is silently dropped so we never deadlock on a
        hallucinated dependency.
        """
        valid_ids = {step.id for step in self.plan}
        self.step_records = {}
        for step in self.plan:
            # Drop any depends_on entries that point to non-existent steps
            clean_deps = [d for d in step.depends_on if d in valid_ids]
            if len(clean_deps) != len(step.depends_on):
                step = step.model_copy(update={"depends_on": clean_deps})
            self.step_records[step.id] = StepRecord(step=step)

    def get_prior_outputs(self, step_id: str) -> dict[str, str]:
        """
        Return outputs of all steps that the given step depends on.
        Only pass completed outputs — pending/failed steps are excluded.
        """
        step = next((s for s in self.plan if s.id == step_id), None)
        if not step:
            return {}
        result: dict[str, str] = {}
        for dep_id in step.depends_on:
            record = self.step_records.get(dep_id)
            if record and record.status == "completed" and record.output:
                result[dep_id] = record.output
        return result

    def all_step_outputs(self) -> dict[str, str]:
        """Return all completed step outputs for the Writer agent."""
        return {
            sid: rec.output
            for sid, rec in self.step_records.items()
            if rec.status == "completed" and rec.output
        }

    def has_any_failed(self) -> bool:
        return any(r.status == "failed" for r in self.step_records.values())

    def all_resolved(self) -> bool:
        """True when every step is in a terminal state (completed/failed/skipped)."""
        return all(
            r.status in ("completed", "failed", "skipped")
            for r in self.step_records.values()
        )

    def accumulate_metrics(
        self,
        agent_name: str,
        input_tokens: int,
        output_tokens: int,
        latency_ms: float,
        cost_usd: float,
    ) -> None:
        """Add a single agent-call's stats to the run totals."""
        self.metrics.total_tokens += input_tokens + output_tokens
        self.metrics.total_cost_usd += cost_usd
        self.metrics.total_latency_ms += latency_ms
        self.metrics.llm_calls += 1
        self.llm_call_count += 1

        per = self.metrics.per_agent.setdefault(
            agent_name,
            {"tokens": 0, "calls": 0, "cost_usd": 0.0, "latency_ms": 0.0},
        )
        per["tokens"] += input_tokens + output_tokens
        per["calls"] += 1
        per["cost_usd"] += cost_usd
        per["latency_ms"] += latency_ms

    def compute_validator_pass_rate(self) -> None:
        """Calculate and store the final validator pass rate."""
        verdicts = [
            r.validator_verdict
            for r in self.step_records.values()
            if r.validator_verdict is not None
        ]
        if not verdicts:
            self.metrics.validator_pass_rate = 1.0
            return
        passed = sum(1 for v in verdicts if v.get("passed", False))
        self.metrics.validator_pass_rate = round(passed / len(verdicts), 2)
