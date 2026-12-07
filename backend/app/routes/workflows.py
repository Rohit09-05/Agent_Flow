"""
GET /api/workflows  — returns all workflow definitions for the UI form builder.
GET /api/models     — returns current LLM provider/model config.
"""
from __future__ import annotations

from fastapi import APIRouter

from app.config import get_settings
from app.registry import get_workflow_registry
from app.schemas import ModelInfo, WorkflowInfo

router = APIRouter(prefix="/api")
settings = get_settings()


@router.get("/workflows", response_model=list[WorkflowInfo])
async def list_workflows() -> list[WorkflowInfo]:
    """Return all configured workflows with their input field definitions."""
    return get_workflow_registry().list_info()


@router.get("/models", response_model=ModelInfo)
async def get_model_info() -> ModelInfo:
    """Return the current LLM provider/model configuration (no secrets)."""
    return ModelInfo(
        provider=settings.provider,
        model=settings.model,
        validator_model=settings.validator_model,
        base_url=settings.llm_base_url,
    )
