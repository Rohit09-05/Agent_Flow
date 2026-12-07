"""
Integration tests for the FastAPI endpoints.
LLM calls are mocked so no API key is needed.
"""
from __future__ import annotations

import json
import pytest
from unittest.mock import AsyncMock, patch, MagicMock


pytestmark = pytest.mark.asyncio


async def test_health(client):
    resp = await client.get("/health")
    assert resp.status_code == 200
    assert resp.json()["status"] == "ok"


async def test_list_workflows(client):
    resp = await client.get("/api/workflows")
    assert resp.status_code == 200
    workflows = resp.json()
    ids = [w["id"] for w in workflows]
    assert "job_application" in ids
    assert "research_report" in ids
    assert "interview_prep" in ids


async def test_get_model_info(client):
    resp = await client.get("/api/models")
    assert resp.status_code == 200
    data = resp.json()
    assert "model" in data
    assert "provider" in data


async def test_list_tasks_empty(client):
    resp = await client.get("/api/tasks")
    assert resp.status_code == 200
    assert resp.json() == []


async def test_create_task_missing_workflow(client):
    """POST /api/tasks with unknown workflow_id returns 422."""
    resp = await client.post(
        "/api/tasks",
        data={"workflow_id": "nonexistent", "mode": "multi"},
    )
    assert resp.status_code == 422


async def test_create_task_missing_resume(client):
    """job_application requires a resume file."""
    resp = await client.post(
        "/api/tasks",
        data={"workflow_id": "job_application", "mode": "multi", "job_url": "https://example.com/job"},
    )
    assert resp.status_code == 422


async def test_create_task_success(client):
    """
    Mock the Planner so we don't need a real LLM key.
    Verify the run is created and returns run_id + status=planning.
    """
    mock_steps = [
        {"id": "step_1", "description": "Fetch job posting", "tool_hint": "fetch_job_posting", "depends_on": [], "order": 0},
        {"id": "step_2", "description": "Match resume", "tool_hint": "keyword_match", "depends_on": ["step_1"], "order": 1},
    ]

    async def mock_plan(*args, **kwargs):
        from app.schemas import PlanStep
        return [PlanStep(**s) for s in mock_steps]

    with patch("app.agents.planner.PlannerAgent.plan", new=mock_plan):
        resume_bytes = b"%PDF-1.4 fake pdf content Python developer with SQL"
        resp = await client.post(
            "/api/tasks",
            data={"workflow_id": "job_application", "mode": "multi", "job_url": "https://example.com/job"},
            files={"resume": ("resume.pdf", resume_bytes, "application/pdf")},
        )

    assert resp.status_code == 201
    data = resp.json()
    assert "run_id" in data
    assert data["status"] == "planning"


async def test_get_task_not_found(client):
    resp = await client.get("/api/tasks/nonexistent-id")
    assert resp.status_code == 404


async def test_approve_wrong_state(client):
    """Approving a run that isn't awaiting_approval returns 409."""
    # First create a run
    mock_steps_data = [
        {"id": "step_1", "description": "Step", "tool_hint": None, "depends_on": [], "order": 0}
    ]
    async def mock_plan(*args, **kwargs):
        from app.schemas import PlanStep
        return [PlanStep(**s) for s in mock_steps_data]

    with patch("app.agents.planner.PlannerAgent.plan", new=mock_plan):
        create_resp = await client.post(
            "/api/tasks",
            data={"workflow_id": "research_report", "mode": "multi", "topic": "AI"},
        )
    assert create_resp.status_code == 201
    run_id = create_resp.json()["run_id"]

    # Try to approve immediately (status is still "planning")
    approve_resp = await client.post(
        f"/api/tasks/{run_id}/approve",
        json={"plan": mock_steps_data},
    )
    # Either 409 (wrong state) or 202 if planning completed very fast
    assert approve_resp.status_code in (409, 202)
