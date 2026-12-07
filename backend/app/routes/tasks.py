"""
Task (run) lifecycle routes:

  POST   /api/tasks                     — submit workflow, run planner
  GET    /api/tasks                     — history
  GET    /api/tasks/{id}                — run detail
  POST   /api/tasks/{id}/approve        — approve plan, kick off execution
  GET    /api/tasks/{id}/events         — SSE stream
  POST   /api/tasks/{id}/steps/{sid}/retry
  POST   /api/tasks/{id}/followup
  GET    /api/tasks/{id}/export
"""
from __future__ import annotations

import asyncio
import json
import logging
import uuid
from typing import Any, AsyncGenerator, Optional

from fastapi import (
    APIRouter,
    BackgroundTasks,
    Depends,
    File,
    Form,
    HTTPException,
    Query,
    Request,
    Response,
    UploadFile,
)
from fastapi.responses import StreamingResponse
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.db import Event as EventModel
from app.db import Run, RunStatus, get_db
from app.events import emit, get_or_create_queue
from app.orchestrator import Orchestrator
from app.registry import get_agent_registry, get_workflow_registry
from app.run_context import RunContext
from app.schemas import (
    ApproveRequest,
    FollowupRequest,
    MetricsSummary,
    PlanStep,
    RunResponse,
    RunSummary,
    StepResult,
)
from app.tools.resume import parse_resume_sync

logger = logging.getLogger(__name__)
router = APIRouter(prefix="/api")

# In-memory run context store (keyed by run_id).
# In production this would be a Redis-backed store; SQLite persistence means
# we can rebuild context from DB on restart.
_run_contexts: dict[str, RunContext] = {}

_MAX_UPLOAD_BYTES = 5 * 1024 * 1024  # 5 MB


# ── Helpers ────────────────────────────────────────────────────────────────────

def _run_to_response(run: Run) -> RunResponse:
    steps = []
    for s in sorted(run.steps, key=lambda x: x.order):
        steps.append(
            StepResult(
                id=s.id.split(":")[-1],  # strip run_id prefix
                description=s.description,
                tool_hint=s.tool_hint,
                depends_on=s.depends_on or [],
                order=s.order,
                status=s.status.value,
                output=s.output,
                validator_verdict=s.validator_verdict,
                retry_count=s.retry_count,
                tokens_used=s.tokens_used,
                latency_ms=s.latency_ms,
            )
        )
    metrics = MetricsSummary(**run.metrics) if run.metrics else None
    plan = (
        [PlanStep(**p) for p in run.plan]
        if run.plan
        else None
    )
    return RunResponse(
        id=run.id,
        workflow_id=run.workflow_id,
        status=run.status.value,
        inputs={k: v for k, v in (run.inputs or {}).items() if k != "resume_bytes"},
        plan=plan,
        steps=steps,
        final_output=run.final_output,
        metrics=metrics,
        error_message=run.error_message,
        created_at=run.created_at,
        updated_at=run.updated_at,
    )


async def _get_run_or_404(run_id: str, db: AsyncSession) -> Run:
    run = await db.get(Run, run_id)
    if not run:
        raise HTTPException(status_code=404, detail=f"Run {run_id!r} not found")
    return run


# ── POST /api/tasks ────────────────────────────────────────────────────────────

@router.post("/tasks", status_code=201)
async def create_task(
    background_tasks: BackgroundTasks,
    workflow_id: str = Form(...),
    mode: str = Form(default="multi"),
    job_url: str = Form(default=""),
    job_text: str = Form(default=""),
    topic: str = Form(default=""),
    interview_type: str = Form(default="general"),
    depth: str = Form(default="standard"),
    instructions: str = Form(default=""),
    resume: Optional[UploadFile] = File(default=None),
    db: AsyncSession = Depends(get_db),
) -> dict:
    """
    Submit a new workflow run.
    Validates inputs, parses resume, runs the Planner in the background,
    and returns immediately with run_id + status=planning.
    """
    # Validate workflow exists
    wf_registry = get_workflow_registry()
    try:
        wf_config = wf_registry.get(workflow_id)
    except ValueError as exc:
        raise HTTPException(status_code=422, detail=str(exc))

    # Parse resume if provided
    resume_text = ""
    if resume and resume.filename:
        raw = await resume.read()
        if len(raw) > _MAX_UPLOAD_BYTES:
            raise HTTPException(status_code=413, detail="Resume file exceeds 5 MB limit")
        allowed_exts = (".pdf", ".txt", ".md")
        if not any(resume.filename.lower().endswith(e) for e in allowed_exts):
            raise HTTPException(status_code=422, detail="Resume must be PDF or TXT")
        resume_text = parse_resume_sync(raw, resume.filename)

    # Build sanitised input dict
    inputs: dict[str, Any] = {
        "job_url": job_url.strip(),
        "job_text": job_text.strip(),
        "topic": topic.strip(),
        "interview_type": interview_type,
        "depth": depth,
        "instructions": instructions.strip(),
        "resume_text": resume_text,
    }
    # Remove empty strings
    inputs = {k: v for k, v in inputs.items() if v}

    # Validate required fields per workflow
    required_names = [
        f["name"] for f in wf_config.get("input_fields", []) if f.get("required")
    ]
    for field_name in required_names:
        if field_name == "resume":
            if not resume_text:
                raise HTTPException(status_code=422, detail="Resume file is required")
        elif field_name not in inputs:
            raise HTTPException(status_code=422, detail=f"Field {field_name!r} is required")

    run_id = str(uuid.uuid4())
    run = Run(
        id=run_id,
        workflow_id=workflow_id,
        status=RunStatus.created,
        inputs=inputs,
    )
    db.add(run)
    await db.commit()

    # Build RunContext and store it
    ctx = RunContext(
        run_id=run_id,
        workflow_id=workflow_id,
        original_inputs=inputs,
        mode=mode,
    )
    _run_contexts[run_id] = ctx

    # Run the Planner in the background so the HTTP response is immediate
    background_tasks.add_task(_run_planner, run_id, ctx, wf_config)

    return {"run_id": run_id, "status": "planning"}


async def _run_planner(
    run_id: str, ctx: RunContext, wf_config: dict
) -> None:
    """Background task: execute the Planner and persist the plan."""
    from app.db import AsyncSessionLocal

    async with AsyncSessionLocal() as db:
        try:
            orchestrator = Orchestrator(
                agent_registry=get_agent_registry(),
                workflow_config=wf_config,
                db=db,
            )
            steps = await orchestrator.plan(ctx)
            ctx.plan = steps
            logger.info("Planning complete for run %s: %d steps", run_id, len(steps))

            # Auto-approve and execute if workflow doesn't require human approval
            require_approval = wf_config.get("require_approval", True)
            if not require_approval:
                run = await db.get(Run, run_id)
                if run:
                    run.plan = [s.model_dump() for s in steps]
                    run.status = RunStatus.awaiting_approval
                    await db.commit()
                ctx.plan = steps
                # Execute inline in the same session so we don't lose context
                try:
                    await orchestrator.execute(ctx)
                except Exception as exec_exc:
                    logger.error("Auto-execution failed for run %s: %s", run_id, exec_exc, exc_info=True)
                    run2 = await db.get(Run, run_id)
                    if run2:
                        run2.status = RunStatus.failed
                        run2.error_message = str(exec_exc)
                        await db.commit()
                    await emit(run_id, "run_failed", {"reason": str(exec_exc)}, db)

        except Exception as exc:
            logger.error("Planning failed for run %s: %s", run_id, exc, exc_info=True)
            run = await db.get(Run, run_id)
            if run:
                run.status = RunStatus.failed
                run.error_message = f"Planning failed: {exc}"
                await db.commit()
            await emit(run_id, "run_failed", {"reason": str(exc)}, db)


# ── GET /api/tasks ─────────────────────────────────────────────────────────────

@router.get("/tasks", response_model=list[RunSummary])
async def list_tasks(
    limit: int = Query(default=50, le=200),
    db: AsyncSession = Depends(get_db),
) -> list[RunSummary]:
    result = await db.execute(
        select(Run).order_by(Run.created_at.desc()).limit(limit)
    )
    runs = result.scalars().all()
    return [
        RunSummary(
            id=r.id,
            workflow_id=r.workflow_id,
            status=r.status.value,
            created_at=r.created_at,
            updated_at=r.updated_at,
            metrics=MetricsSummary(**r.metrics) if r.metrics else None,
            error_message=r.error_message,
        )
        for r in runs
    ]


# ── GET /api/tasks/{id} ────────────────────────────────────────────────────────

@router.get("/tasks/{run_id}", response_model=RunResponse)
async def get_task(run_id: str, db: AsyncSession = Depends(get_db)) -> RunResponse:
    run = await _get_run_or_404(run_id, db)
    return _run_to_response(run)


# ── POST /api/tasks/{id}/approve ───────────────────────────────────────────────

@router.post("/tasks/{run_id}/approve", status_code=202)
async def approve_task(
    run_id: str,
    body: ApproveRequest,
    background_tasks: BackgroundTasks,
    db: AsyncSession = Depends(get_db),
) -> dict:
    """
    Accept the user's (possibly edited) plan and start execution.
    Re-validates the plan: non-empty, unique IDs, valid dependencies.
    """
    run = await _get_run_or_404(run_id, db)
    if run.status == RunStatus.running:
        # Already approved and executing — idempotent, just return ok
        return {"run_id": run_id, "status": "running"}
    if run.status != RunStatus.awaiting_approval:
        raise HTTPException(
            status_code=409,
            detail=f"Run is in status {run.status.value!r}, expected 'awaiting_approval'",
        )

    # Validate the submitted plan via Pydantic
    try:
        from app.schemas import Plan
        Plan(steps=body.plan)
    except Exception as exc:
        raise HTTPException(status_code=422, detail=str(exc))

    # Persist the approved plan
    run.plan = [s.model_dump() for s in body.plan]
    await db.commit()

    # Restore or rebuild RunContext
    ctx = _run_contexts.get(run_id)
    if ctx is None:
        ctx = RunContext(
            run_id=run_id,
            workflow_id=run.workflow_id,
            original_inputs=run.inputs or {},
        )
        _run_contexts[run_id] = ctx
    ctx.plan = body.plan

    wf_config = get_workflow_registry().get(run.workflow_id)
    background_tasks.add_task(_run_execute, run_id, ctx, wf_config)
    return {"run_id": run_id, "status": "running"}


async def _run_execute(run_id: str, ctx: RunContext, wf_config: dict) -> None:
    from app.db import AsyncSessionLocal

    async with AsyncSessionLocal() as db:
        try:
            orchestrator = Orchestrator(
                agent_registry=get_agent_registry(),
                workflow_config=wf_config,
                db=db,
            )
            await orchestrator.execute(ctx)
        except Exception as exc:
            logger.error("Execution failed for run %s: %s", run_id, exc, exc_info=True)
            run = await db.get(Run, run_id)
            if run:
                run.status = RunStatus.failed
                run.error_message = str(exc)
                await db.commit()
            await emit(run_id, "run_failed", {"reason": str(exc)}, db)


# ── GET /api/tasks/{id}/events  (SSE) ─────────────────────────────────────────

@router.get("/tasks/{run_id}/events")
async def task_events(
    run_id: str,
    request: Request,
    last_event_id: int = Query(default=0, alias="lastEventId"),
    db: AsyncSession = Depends(get_db),
) -> StreamingResponse:
    """
    Server-Sent Events stream for live run progress.

    - Replays all persisted events with id > last_event_id on reconnect.
    - Sends a heartbeat comment every 15 s to keep the connection alive.
    - Closes cleanly when the run reaches a terminal state.
    """
    # Verify run exists
    await _get_run_or_404(run_id, db)

    return StreamingResponse(
        _sse_generator(run_id, last_event_id, request, db),
        media_type="text/event-stream",
        headers={
            "Cache-Control": "no-cache",
            "X-Accel-Buffering": "no",
        },
    )


async def _sse_generator(
    run_id: str,
    last_event_id: int,
    request: Request,
    db: AsyncSession,
) -> AsyncGenerator[str, None]:
    # ── Replay missed events ───────────────────────────────────────────────────
    if last_event_id > 0:
        result = await db.execute(
            select(EventModel)
            .where(EventModel.run_id == run_id, EventModel.id > last_event_id)
            .order_by(EventModel.id)
        )
        for ev in result.scalars().all():
            payload = json.dumps(ev.data)
            yield f"id: {ev.id}\nevent: {ev.event_type}\ndata: {payload}\n\n"

    queue = get_or_create_queue(run_id)
    heartbeat_interval = 15  # seconds

    while True:
        if await request.is_disconnected():
            break

        try:
            event = await asyncio.wait_for(queue.get(), timeout=heartbeat_interval)
        except asyncio.TimeoutError:
            # Send heartbeat comment to keep connection alive
            yield ": heartbeat\n\n"
            continue

        # End sentinel — close the stream
        if event == "__END__":
            yield "event: stream_end\ndata: {}\n\n"
            break

        event_id = event.get("event_id", "")
        event_type = event.get("event_type", "message")
        data = json.dumps(event.get("data", {}))
        created_at = event.get("created_at", "")

        yield (
            f"id: {event_id}\n"
            f"event: {event_type}\n"
            f"data: {data}\n"
            f": {created_at}\n\n"
        )

        # Close on terminal events
        if event_type in ("run_completed", "run_failed"):
            await asyncio.sleep(0.1)  # let client receive the last event
            break


# ── POST /api/tasks/{id}/steps/{step_id}/retry ────────────────────────────────

@router.post("/tasks/{run_id}/steps/{step_id}/retry", status_code=202)
async def retry_step(
    run_id: str,
    step_id: str,
    background_tasks: BackgroundTasks,
    db: AsyncSession = Depends(get_db),
) -> dict:
    run = await _get_run_or_404(run_id, db)
    if run.status not in (RunStatus.completed, RunStatus.partial, RunStatus.failed):
        raise HTTPException(status_code=409, detail="Run must be in a terminal state to retry a step")

    ctx = _run_contexts.get(run_id)
    if ctx is None:
        raise HTTPException(status_code=409, detail="Run context not found — cannot retry")

    if step_id not in ctx.step_records:
        raise HTTPException(status_code=404, detail=f"Step {step_id!r} not found")

    wf_config = get_workflow_registry().get(run.workflow_id)
    background_tasks.add_task(_run_retry_step, run_id, step_id, ctx, wf_config)
    return {"run_id": run_id, "step_id": step_id, "status": "retrying"}


async def _run_retry_step(run_id: str, step_id: str, ctx: RunContext, wf_config: dict) -> None:
    from app.db import AsyncSessionLocal

    async with AsyncSessionLocal() as db:
        try:
            orchestrator = Orchestrator(
                agent_registry=get_agent_registry(),
                workflow_config=wf_config,
                db=db,
            )
            await orchestrator.retry_step(ctx, step_id)
        except Exception as exc:
            logger.error("Step retry failed run=%s step=%s: %s", run_id, step_id, exc)


# ── POST /api/tasks/{id}/followup ─────────────────────────────────────────────

@router.post("/tasks/{run_id}/followup", status_code=200)
async def followup(
    run_id: str,
    body: FollowupRequest,
    background_tasks: BackgroundTasks,
    db: AsyncSession = Depends(get_db),
) -> dict:
    run = await _get_run_or_404(run_id, db)
    if run.status not in (RunStatus.completed, RunStatus.partial):
        raise HTTPException(status_code=409, detail="Run must be completed to send a follow-up")

    ctx = _run_contexts.get(run_id)
    if ctx is None:
        raise HTTPException(status_code=409, detail="Run context not found")

    wf_config = get_workflow_registry().get(run.workflow_id)
    background_tasks.add_task(
        _run_followup, run_id, body.instruction, ctx, run.final_output or {}, wf_config
    )
    return {"run_id": run_id, "status": "processing_followup"}


async def _run_followup(
    run_id: str,
    instruction: str,
    ctx: RunContext,
    current_output: dict,
    wf_config: dict,
) -> None:
    from app.db import AsyncSessionLocal

    async with AsyncSessionLocal() as db:
        try:
            orchestrator = Orchestrator(
                agent_registry=get_agent_registry(),
                workflow_config=wf_config,
                db=db,
            )
            updated = await orchestrator.execute_followup(ctx, instruction, current_output)
            run = await db.get(Run, run_id)
            if run:
                run.final_output = updated
                await db.commit()
            await emit(run_id, "followup_complete", {"output": updated}, db)
        except Exception as exc:
            logger.error("Follow-up failed run=%s: %s", run_id, exc)
            await emit(run_id, "followup_failed", {"reason": str(exc)}, db)


# ── DELETE /api/tasks/{id} ─────────────────────────────────────────────────────

@router.delete("/tasks/{run_id}")
async def delete_task(run_id: str, db: AsyncSession = Depends(get_db)) -> Response:
    """Permanently delete a run and all its steps/events."""
    from sqlalchemy import delete as sql_delete
    from app.db import Step, Event as EventModel

    run = await _get_run_or_404(run_id, db)
    await db.execute(sql_delete(EventModel).where(EventModel.run_id == run_id))
    await db.execute(sql_delete(Step).where(Step.run_id == run_id))
    await db.delete(run)
    await db.commit()
    _run_contexts.pop(run_id, None)
    return Response(status_code=204)


# ── DELETE /api/tasks (delete all) ────────────────────────────────────────────

@router.delete("/tasks")
async def delete_all_tasks(db: AsyncSession = Depends(get_db)) -> Response:
    """Permanently delete all runs, steps, and events."""
    from sqlalchemy import delete as sql_delete
    from app.db import Step, Event as EventModel

    await db.execute(sql_delete(EventModel))
    await db.execute(sql_delete(Step))
    await db.execute(sql_delete(Run))
    await db.commit()
    _run_contexts.clear()
    return Response(status_code=204)



@router.get("/tasks/{run_id}/export")
async def export_task(
    run_id: str,
    format: str = Query(default="md", pattern="^(md|json)$"),
    db: AsyncSession = Depends(get_db),
) -> StreamingResponse:
    run = await _get_run_or_404(run_id, db)
    if not run.final_output:
        raise HTTPException(status_code=404, detail="No output available yet")

    if format == "json":
        content = json.dumps(run.final_output, indent=2)
        media_type = "application/json"
        filename = f"agentflow_{run_id[:8]}.json"
    else:
        lines = [f"# AgentFlow Result — {run.workflow_id}\n"]
        for section, text in run.final_output.items():
            lines.append(f"## {section.replace('_', ' ').title()}\n\n{text}\n")
        content = "\n".join(lines)
        media_type = "text/markdown"
        filename = f"agentflow_{run_id[:8]}.md"

    return StreamingResponse(
        iter([content]),
        media_type=media_type,
        headers={"Content-Disposition": f'attachment; filename="{filename}"'},
    )
