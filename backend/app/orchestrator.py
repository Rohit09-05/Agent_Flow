"""
Orchestrator: the execution engine for AgentFlow.

State machine:
  created -> planning -> awaiting_approval -> running -> completed | failed | partial

Key design decisions:
- Steps execute in dependency order using a topological readiness check.
- Executor → Validator → (retry if failed) per step.
- Hard caps on tool calls, retries, LLM calls, and wall-clock time.
- All state is persisted to SQLite at every transition; a page refresh or
  server restart never loses progress.
- Single-agent baseline mode: skip the Validator and use one agent for
  everything — used by the benchmark script.
- The Orchestrator is the only place that writes to the DB and emits events;
  agents are pure LLM wrappers.
"""
from __future__ import annotations

import asyncio
import logging
import time
from typing import Any

from sqlalchemy.ext.asyncio import AsyncSession

from app.agents.registry import AgentRegistry
from app.config import get_settings
from app.db import Run, RunStatus, Step, StepStatus
from app.events import emit, drop_queue
from app.run_context import RunContext, StepRecord
from app.schemas import MetricsSummary, PlanStep

logger = logging.getLogger(__name__)
settings = get_settings()

# Sentinel placed on the SSE queue to signal end-of-stream
_END_SENTINEL = "__END__"


class Orchestrator:
    """
    Coordinates planning, execution, validation, and composition for one run.

    Args:
        agent_registry:  Loaded AgentRegistry (from YAML).
        workflow_config: Dict from workflows.yaml for the active workflow.
        db:              AsyncSession for all DB writes.
    """

    def __init__(
        self,
        agent_registry: AgentRegistry,
        workflow_config: dict[str, Any],
        db: AsyncSession,
    ) -> None:
        self.agent_registry = agent_registry
        self.workflow = workflow_config
        self.db = db

    # ── Public entrypoints ────────────────────────────────────────────────────

    async def plan(self, ctx: RunContext) -> list[PlanStep]:
        """
        Run the Planner agent and return a validated plan.
        Updates the DB run row to status=awaiting_approval.
        """
        await self._set_run_status(ctx.run_id, RunStatus.planning)

        planner = self.agent_registry.get(
            "planner",
            event_emitter=self._make_emitter(ctx),
        )
        from app.agents.planner import PlannerAgent
        assert isinstance(planner, PlannerAgent)

        goal = self._build_goal(ctx)
        plan_template = self.workflow.get("plan_template", "")

        await emit(ctx.run_id, "run_started", {"workflow": ctx.workflow_id, "goal": goal}, self.db)

        # May raise ValueError if JSON is unparseable after repair attempt
        steps = await planner.plan(
            workflow_id=ctx.workflow_id,
            goal=goal,
            plan_template=plan_template,
            input_context=ctx.original_inputs,
        )
        ctx.plan = steps
        ctx.accumulate_metrics(
            "planner",
            0, 0, 0.0, 0.0,
        )

        # Persist plan to DB
        run = await self.db.get(Run, ctx.run_id)
        if run:
            run.plan = [s.model_dump() for s in steps]
            run.status = RunStatus.awaiting_approval
            await self.db.commit()

        return steps

    async def execute(self, ctx: RunContext) -> None:
        """
        Execute the approved plan.
        Called after the user clicks "Approve and Run" and the backend receives
        POST /api/tasks/{id}/approve.

        Walks steps in dependency order. Each step: execute → validate → retry.
        On completion, calls the Writer to compose the final output.
        """
        ctx.init_step_records()
        ctx.run_start_time = time.monotonic()
        await self._set_run_status(ctx.run_id, RunStatus.running)

        # Persist step rows
        await self._persist_steps(ctx)

        try:
            await self._run_steps(ctx)
        except _HardCapReached as exc:
            logger.warning("Hard cap reached for run %s: %s", ctx.run_id, exc)
            await emit(ctx.run_id, "run_failed", {"reason": str(exc)}, self.db)
            await self._set_run_status(ctx.run_id, RunStatus.failed, error=str(exc))
            return
        finally:
            ctx.compute_validator_pass_rate()
            ctx.metrics.retries = sum(r.retry_count for r in ctx.step_records.values())

        # Compose final output
        final_output = await self._compose(ctx)

        # Determine terminal status
        status = RunStatus.partial if ctx.has_any_failed() else RunStatus.completed
        await self._finalise_run(ctx, final_output, status)

    # ── Step execution loop ────────────────────────────────────────────────────

    async def _run_steps(self, ctx: RunContext) -> None:
        """
        Execute all steps respecting dependency order.
        Uses a simple polling loop — works for plans up to ~20 steps without
        needing a full DAG library.
        """
        max_wall = settings.max_run_time_seconds

        while not ctx.all_resolved():
            # Check wall-clock cap
            if time.monotonic() - ctx.run_start_time > max_wall:
                raise _HardCapReached(f"Run exceeded {max_wall}s wall-clock limit")

            # Check LLM call cap
            if ctx.llm_call_count >= settings.max_llm_calls_per_run:
                raise _HardCapReached(f"Run exceeded {settings.max_llm_calls_per_run} LLM calls")

            # Find steps that are ready to run
            ready = self._ready_steps(ctx)
            if not ready:
                # Nothing ready but not all resolved → dependency deadlock (should not happen)
                logger.error("Dependency deadlock detected in run %s", ctx.run_id)
                for sid, rec in ctx.step_records.items():
                    if rec.status == "pending":
                        rec.status = "skipped"
                break

            # Execute ready steps (sequentially — simple and predictable)
            for step_id in ready:
                await self._execute_step(ctx, step_id)

    def _ready_steps(self, ctx: RunContext) -> list[str]:
        """Return IDs of steps whose dependencies are all completed."""
        ready: list[str] = []
        for sid, rec in ctx.step_records.items():
            if rec.status != "pending":
                continue
            deps_ok = all(
                ctx.step_records[dep].status == "completed"
                for dep in rec.step.depends_on
                if dep in ctx.step_records
            )
            # Also skip if any dependency failed and was not retried to success
            deps_failed = any(
                ctx.step_records[dep].status == "failed"
                for dep in rec.step.depends_on
                if dep in ctx.step_records
            )
            if deps_failed:
                # Skip steps whose dependencies failed
                rec.status = "skipped"
                continue
            if deps_ok:
                ready.append(sid)
        return ready

    async def _execute_step(self, ctx: RunContext, step_id: str) -> None:
        """Execute → validate → retry loop for one step."""
        rec = ctx.step_records[step_id]
        rec.status = "running"
        await self._persist_step(ctx.run_id, rec)
        await emit(ctx.run_id, "step_started", {"step_id": step_id, "description": rec.step.description}, self.db)

        validator_feedback: list[str] = []

        for attempt in range(settings.max_retries_per_step + 1):
            if attempt > 0:
                rec.retry_count += 1
                await emit(
                    ctx.run_id, "step_retried",
                    {"step_id": step_id, "attempt": attempt, "issues": validator_feedback},
                    self.db,
                )

            # ── Execute ────────────────────────────────────────────────────────
            executor_name = self._pick_executor(ctx.workflow_id)
            executor = self.agent_registry.get(executor_name, event_emitter=self._make_emitter(ctx))

            exec_result = await executor.execute_step(
                step_id=step_id,
                step_description=rec.step.description,
                prior_outputs=ctx.get_prior_outputs(step_id),
                original_inputs=ctx.original_inputs,
                validator_feedback=validator_feedback if attempt > 0 else None,
            )
            ctx.accumulate_metrics(
                "executor",
                exec_result.metrics.input_tokens,
                exec_result.metrics.output_tokens,
                exec_result.metrics.latency_ms,
                exec_result.metrics.cost_usd,
            )
            rec.tool_calls = exec_result.tool_calls
            rec.tool_results = exec_result.tool_results
            rec.tokens_used += exec_result.metrics.total_tokens
            rec.latency_ms += exec_result.metrics.latency_ms

            # ── Validate (skipped in single-agent mode) ────────────────────────
            if ctx.mode == "single":
                rec.status = "completed"
                rec.output = exec_result.content
                break

            validator = self.agent_registry.get("validator", event_emitter=self._make_emitter(ctx))
            from app.agents.validator import ValidatorAgent
            assert isinstance(validator, ValidatorAgent)

            verdict = await validator.validate(
                step_id=step_id,
                step_description=rec.step.description,
                output=exec_result.content,
                validator_rules=self.workflow.get("validator_rules"),
                original_inputs={k: str(v)[:300] for k, v in ctx.original_inputs.items() if v},
            )
            ctx.accumulate_metrics(
                "validator",
                0, 0,  # rough — validator tokens not tracked separately here
                0.0, 0.0,
            )
            rec.validator_verdict = verdict
            await emit(
                ctx.run_id, "step_validated",
                {"step_id": step_id, "passed": verdict["passed"], "issues": verdict["issues"]},
                self.db,
            )

            if verdict["passed"]:
                rec.status = "completed"
                rec.output = exec_result.content
                break

            # Failed — will retry if attempts remain
            validator_feedback = verdict["issues"]

        else:
            # All retry attempts exhausted
            rec.status = "failed"
            rec.output = exec_result.content  # keep partial output

        await self._persist_step(ctx.run_id, rec)

        event_type = "step_completed" if rec.status == "completed" else "step_failed"
        await emit(
            ctx.run_id, event_type,
            {
                "step_id": step_id,
                "status": rec.status,
                "retry_count": rec.retry_count,
                "output_preview": (rec.output or "")[:200],
            },
            self.db,
        )

    # ── Writer composition ─────────────────────────────────────────────────────

    async def _compose(self, ctx: RunContext) -> dict[str, Any]:
        """Call the Writer agent to assemble the final deliverable."""
        writer = self.agent_registry.get("writer", event_emitter=self._make_emitter(ctx))
        from app.agents.writer import WriterAgent
        assert isinstance(writer, WriterAgent)

        sections = self.workflow.get("final_output_sections", ["output"])
        final = await writer.compose(
            workflow_id=ctx.workflow_id,
            step_outputs=ctx.all_step_outputs(),
            final_output_sections=sections,
            original_inputs=ctx.original_inputs,
        )
        ctx.accumulate_metrics("writer", 0, 0, 0.0, 0.0)
        return final

    async def execute_followup(
        self,
        ctx: RunContext,
        instruction: str,
        current_output: dict[str, str],
    ) -> dict[str, str]:
        """Apply a follow-up instruction via the Writer agent."""
        writer = self.agent_registry.get("writer", event_emitter=self._make_emitter(ctx))
        from app.agents.writer import WriterAgent
        assert isinstance(writer, WriterAgent)

        return await writer.followup(
            instruction=instruction,
            current_output=current_output,
            step_outputs=ctx.all_step_outputs(),
            original_inputs=ctx.original_inputs,
        )

    async def retry_step(self, ctx: RunContext, step_id: str) -> None:
        """Reset and re-execute a single previously-failed step."""
        rec = ctx.step_records.get(step_id)
        if not rec:
            raise ValueError(f"Unknown step {step_id!r}")
        rec.status = "pending"
        rec.retry_count = 0
        rec.output = ""
        rec.validator_verdict = None
        await self._execute_step(ctx, step_id)

        # Re-compose final output with updated step
        final_output = await self._compose(ctx)
        status = RunStatus.partial if ctx.has_any_failed() else RunStatus.completed
        await self._finalise_run(ctx, final_output, status)

    # ── DB persistence helpers ─────────────────────────────────────────────────

    async def _set_run_status(
        self, run_id: str, status: RunStatus, error: str | None = None
    ) -> None:
        run = await self.db.get(Run, run_id)
        if run:
            run.status = status
            if error:
                run.error_message = error
            await self.db.commit()

    async def _persist_steps(self, ctx: RunContext) -> None:
        """Insert Step rows for all plan steps (once, at run start)."""
        for order, step in enumerate(ctx.plan):
            db_step = Step(
                id=f"{ctx.run_id}:{step.id}",
                run_id=ctx.run_id,
                order=order,
                description=step.description,
                tool_hint=step.tool_hint,
                depends_on=step.depends_on,
                status=StepStatus.pending,
            )
            self.db.add(db_step)
        await self.db.commit()

    async def _persist_step(self, run_id: str, rec: StepRecord) -> None:
        """Update a Step row with current status and output."""
        db_step = await self.db.get(Step, f"{run_id}:{rec.step.id}")
        if db_step:
            db_step.status = StepStatus(rec.status)
            db_step.output = rec.output
            db_step.validator_verdict = rec.validator_verdict
            db_step.retry_count = rec.retry_count
            db_step.tokens_used = rec.tokens_used
            db_step.latency_ms = rec.latency_ms
            await self.db.commit()

    async def _finalise_run(
        self, ctx: RunContext, final_output: dict[str, Any], status: RunStatus
    ) -> None:
        ctx.compute_validator_pass_rate()
        run = await self.db.get(Run, ctx.run_id)
        if run:
            run.status = status
            run.final_output = final_output
            run.metrics = ctx.metrics.model_dump()
            await self.db.commit()

        await emit(
            ctx.run_id, "run_completed",
            {
                "status": status.value,
                "metrics": ctx.metrics.model_dump(),
                "has_partial": ctx.has_any_failed(),
            },
            self.db,
        )
        # Put end sentinel on queue so SSE handler can close the connection
        from app.events import get_or_create_queue
        q = get_or_create_queue(ctx.run_id)
        await q.put(_END_SENTINEL)

    # ── Utilities ──────────────────────────────────────────────────────────────

    def _make_emitter(self, ctx: RunContext):
        """Return an async callable (event_type, data) -> None bound to this run."""
        async def _emit(event_type: str, data: dict) -> None:
            await emit(ctx.run_id, event_type, data, self.db)
        return _emit

    def _build_goal(self, ctx: RunContext) -> str:
        """Derive a human-readable goal string from inputs."""
        inputs = ctx.original_inputs
        goal = inputs.get("goal") or inputs.get("topic") or inputs.get("instructions") or ""
        if inputs.get("job_url"):
            goal = f"Job posting at: {inputs['job_url']}"
        elif inputs.get("job_text"):
            goal = f"Job posting (provided as text): {str(inputs['job_text'])[:200]}…"
        return goal or f"Complete {ctx.workflow_id} workflow"

    def _pick_executor(self, workflow_id: str) -> str:
        """
        Choose which agent name acts as executor for this workflow.
        research_report uses 'researcher' for all data-gathering steps.
        """
        if workflow_id == "research_report":
            return "researcher"
        return "executor"


class _HardCapReached(Exception):
    """Raised when a hard safety cap is exceeded."""
    pass
