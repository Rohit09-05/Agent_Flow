"""
Tests for the Orchestrator state machine, retry logic, and dependency ordering.
Uses mocked LLM calls so no real API key is needed.
"""
from __future__ import annotations

import asyncio
import pytest
from unittest.mock import AsyncMock, MagicMock, patch

from app.run_context import RunContext, StepRecord
from app.schemas import MetricsSummary, PlanStep


# ── RunContext helpers ────────────────────────────────────────────────────────

def make_ctx(steps: list[PlanStep]) -> RunContext:
    ctx = RunContext(
        run_id="test-run",
        workflow_id="job_application",
        original_inputs={"resume_text": "Python developer"},
        plan=steps,
    )
    ctx.init_step_records()
    return ctx


def test_runcontext_init_step_records():
    steps = [
        PlanStep(id="s1", description="step 1"),
        PlanStep(id="s2", description="step 2", depends_on=["s1"]),
    ]
    ctx = make_ctx(steps)
    assert set(ctx.step_records.keys()) == {"s1", "s2"}
    assert ctx.step_records["s1"].status == "pending"


def test_runcontext_prior_outputs_only_completed():
    steps = [
        PlanStep(id="s1", description="step 1"),
        PlanStep(id="s2", description="step 2", depends_on=["s1"]),
    ]
    ctx = make_ctx(steps)
    ctx.step_records["s1"].status = "completed"
    ctx.step_records["s1"].output = "result of s1"

    outputs = ctx.get_prior_outputs("s2")
    assert outputs == {"s1": "result of s1"}


def test_runcontext_prior_outputs_excludes_pending():
    steps = [
        PlanStep(id="s1", description="step 1"),
        PlanStep(id="s2", description="step 2", depends_on=["s1"]),
    ]
    ctx = make_ctx(steps)
    # s1 still pending
    outputs = ctx.get_prior_outputs("s2")
    assert outputs == {}


def test_runcontext_all_resolved():
    steps = [PlanStep(id="s1", description="step 1")]
    ctx = make_ctx(steps)
    assert not ctx.all_resolved()
    ctx.step_records["s1"].status = "completed"
    assert ctx.all_resolved()


def test_runcontext_has_any_failed():
    steps = [
        PlanStep(id="s1", description="step 1"),
        PlanStep(id="s2", description="step 2"),
    ]
    ctx = make_ctx(steps)
    ctx.step_records["s1"].status = "completed"
    ctx.step_records["s2"].status = "failed"
    assert ctx.has_any_failed()


def test_runcontext_metrics_accumulation():
    steps = [PlanStep(id="s1", description="step 1")]
    ctx = make_ctx(steps)
    ctx.accumulate_metrics("executor", 100, 50, 1200.0, 0.0001)
    assert ctx.metrics.total_tokens == 150
    assert ctx.metrics.llm_calls == 1
    assert ctx.metrics.per_agent["executor"]["tokens"] == 150


def test_runcontext_validator_pass_rate_all_pass():
    steps = [PlanStep(id="s1", description="step 1")]
    ctx = make_ctx(steps)
    ctx.step_records["s1"].validator_verdict = {"passed": True, "issues": [], "confidence": 0.9}
    ctx.compute_validator_pass_rate()
    assert ctx.metrics.validator_pass_rate == 1.0


def test_runcontext_validator_pass_rate_mixed():
    steps = [
        PlanStep(id="s1", description="step 1"),
        PlanStep(id="s2", description="step 2"),
    ]
    ctx = make_ctx(steps)
    ctx.step_records["s1"].validator_verdict = {"passed": True, "issues": [], "confidence": 0.9}
    ctx.step_records["s2"].validator_verdict = {"passed": False, "issues": ["bad"], "confidence": 0.3}
    ctx.compute_validator_pass_rate()
    assert ctx.metrics.validator_pass_rate == 0.5


# ── Orchestrator ready_steps logic ────────────────────────────────────────────

def test_ready_steps_no_deps():
    """Steps with no dependencies are ready immediately."""
    from app.orchestrator import Orchestrator
    ctx = make_ctx([
        PlanStep(id="s1", description="step 1"),
        PlanStep(id="s2", description="step 2"),
    ])
    orch = Orchestrator.__new__(Orchestrator)
    ready = orch._ready_steps(ctx)
    assert set(ready) == {"s1", "s2"}


def test_ready_steps_with_deps():
    """Step with pending dependency is not ready."""
    from app.orchestrator import Orchestrator
    ctx = make_ctx([
        PlanStep(id="s1", description="step 1"),
        PlanStep(id="s2", description="step 2", depends_on=["s1"]),
    ])
    orch = Orchestrator.__new__(Orchestrator)
    ready = orch._ready_steps(ctx)
    assert ready == ["s1"]


def test_ready_steps_skips_on_failed_dep():
    """Step whose dependency failed gets skipped, not queued."""
    from app.orchestrator import Orchestrator
    ctx = make_ctx([
        PlanStep(id="s1", description="step 1"),
        PlanStep(id="s2", description="step 2", depends_on=["s1"]),
    ])
    ctx.step_records["s1"].status = "failed"
    orch = Orchestrator.__new__(Orchestrator)
    orch._ready_steps(ctx)
    assert ctx.step_records["s2"].status == "skipped"


# ── YAML loading ──────────────────────────────────────────────────────────────

def test_workflow_registry_loads():
    from app.registry import bootstrap
    agent_reg, wf_reg = bootstrap()
    assert "job_application" in wf_reg.list_ids()
    assert "research_report" in wf_reg.list_ids()
    assert "interview_prep" in wf_reg.list_ids()


def test_agent_registry_loads():
    from app.registry import bootstrap
    agent_reg, _ = bootstrap()
    assert "planner" in agent_reg.available()
    assert "executor" in agent_reg.available()
    assert "validator" in agent_reg.available()
    assert "writer" in agent_reg.available()
    assert "researcher" in agent_reg.available()


def test_workflow_input_fields_populated():
    from app.registry import bootstrap
    _, wf_reg = bootstrap()
    wf = wf_reg.get("job_application")
    fields = {f["name"] for f in wf["input_fields"]}
    assert "job_url" in fields
    assert "resume" in fields
