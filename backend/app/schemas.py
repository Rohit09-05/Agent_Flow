"""
Pydantic v2 request/response schemas shared across the application.
Uses Optional[X] for 3.9 compatibility (from __future__ import annotations handles forward refs).
"""
from __future__ import annotations

from datetime import datetime
from typing import Any, Dict, List, Literal, Optional

from pydantic import BaseModel, Field, field_validator


# ── Plan / Step schemas ───────────────────────────────────────────────────────

class PlanStep(BaseModel):
    id: str
    description: str
    tool_hint: Optional[str] = None
    depends_on: List[str] = Field(default_factory=list)
    order: int = 0


class Plan(BaseModel):
    steps: List[PlanStep]

    @field_validator("steps")
    @classmethod
    def validate_steps(cls, steps: List[PlanStep]) -> List[PlanStep]:
        if not steps:
            raise ValueError("Plan must contain at least one step")
        ids = [s.id for s in steps]
        if len(ids) != len(set(ids)):
            raise ValueError("Step IDs must be unique")
        id_set = set(ids)
        for step in steps:
            for dep in step.depends_on:
                if dep not in id_set:
                    raise ValueError(f"Step {step.id} depends on unknown step {dep!r}")
        return steps


# ── Run schemas ───────────────────────────────────────────────────────────────

class StepResult(BaseModel):
    id: str
    description: str
    tool_hint: Optional[str] = None
    depends_on: List[str] = Field(default_factory=list)
    order: int = 0
    status: str = "pending"
    output: Optional[str] = None
    validator_verdict: Optional[Dict[str, Any]] = None
    retry_count: int = 0
    tokens_used: int = 0
    latency_ms: float = 0.0


class MetricsSummary(BaseModel):
    total_tokens: int = 0
    total_cost_usd: float = 0.0
    total_latency_ms: float = 0.0
    llm_calls: int = 0
    retries: int = 0
    validator_pass_rate: float = 0.0
    per_agent: Dict[str, Dict[str, Any]] = Field(default_factory=dict)


class RunResponse(BaseModel):
    id: str
    workflow_id: str
    status: str
    inputs: Dict[str, Any]
    plan: Optional[List[PlanStep]] = None
    steps: List[StepResult] = Field(default_factory=list)
    final_output: Optional[Dict[str, Any]] = None
    metrics: Optional[MetricsSummary] = None
    error_message: Optional[str] = None
    created_at: datetime
    updated_at: datetime


class RunSummary(BaseModel):
    id: str
    workflow_id: str
    status: str
    created_at: datetime
    updated_at: datetime
    metrics: Optional[MetricsSummary] = None
    error_message: Optional[str] = None


# ── Request schemas ────────────────────────────────────────────────────────────

class ApproveRequest(BaseModel):
    plan: List[PlanStep]


class FollowupRequest(BaseModel):
    instruction: str = Field(min_length=1, max_length=2000)


# ── Workflow / input field schemas ────────────────────────────────────────────

class InputField(BaseModel):
    name: str
    label: str
    type: Literal["text", "url", "textarea", "file", "select"]
    required: bool = True
    placeholder: str = ""
    accept: str = ""
    options: List[str] = Field(default_factory=list)


class WorkflowInfo(BaseModel):
    id: str
    name: str
    description: str
    input_fields: List[InputField]
    agents_used: List[str]


# ── Event schema (SSE payload) ────────────────────────────────────────────────

class RunEvent(BaseModel):
    event_id: int
    event_type: str
    data: Dict[str, Any]
    created_at: datetime


# ── Model info ─────────────────────────────────────────────────────────────────

class ModelInfo(BaseModel):
    provider: str
    model: str
    validator_model: str
    base_url: str
