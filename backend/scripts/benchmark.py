"""
Benchmark script: runs N sample tasks per workflow in multi-agent vs single-agent
mode and writes a CSV comparing accuracy (validator score), cost, latency, tokens.

Usage:
  cd backend
  python scripts/benchmark.py --samples 2 --output results/benchmark.csv

Requirements: backend server must be running on localhost:8000.
              A valid API key must be configured in .env.
"""
from __future__ import annotations

import argparse
import asyncio
import csv
import json
import os
import sys
import time
from pathlib import Path
from typing import Any

import httpx

BASE_URL = os.getenv("AGENTFLOW_URL", "http://localhost:8000")
TIMEOUT = 600  # seconds per run
POLL_INTERVAL = 3

SAMPLES_DIR = Path(__file__).parent.parent / "samples"


async def wait_for_plan(client: httpx.AsyncClient, run_id: str) -> dict[str, Any]:
    """Poll until the run reaches awaiting_approval or a terminal state."""
    deadline = time.monotonic() + 60
    while time.monotonic() < deadline:
        resp = await client.get(f"/api/tasks/{run_id}")
        resp.raise_for_status()
        data = resp.json()
        if data["status"] in ("awaiting_approval", "failed"):
            return data
        await asyncio.sleep(1)
    raise TimeoutError("Planning did not complete within 60s")


async def auto_approve(client: httpx.AsyncClient, run_id: str, plan: list) -> None:
    """Approve the plan as-is."""
    resp = await client.post(f"/api/tasks/{run_id}/approve", json={"plan": plan})
    resp.raise_for_status()


async def wait_for_completion(client: httpx.AsyncClient, run_id: str) -> dict[str, Any]:
    """Poll until the run reaches a terminal state."""
    deadline = time.monotonic() + TIMEOUT
    while time.monotonic() < deadline:
        resp = await client.get(f"/api/tasks/{run_id}")
        resp.raise_for_status()
        data = resp.json()
        if data["status"] in ("completed", "partial", "failed"):
            return data
        await asyncio.sleep(POLL_INTERVAL)
    raise TimeoutError(f"Run {run_id} did not complete within {TIMEOUT}s")


def load_samples(workflow_id: str) -> list[dict[str, Any]]:
    """Load all sample JSON files for the given workflow."""
    samples = []
    for path in sorted(SAMPLES_DIR.glob(f"{workflow_id}_*.json")):
        with path.open() as f:
            samples.append(json.load(f))
    return samples


async def run_one(
    client: httpx.AsyncClient,
    sample: dict[str, Any],
    mode: str,
) -> dict[str, Any]:
    """Run one benchmark sample; return a result dict."""
    workflow_id = sample["workflow_id"]
    inputs = sample["inputs"]

    t0 = time.monotonic()

    # POST /api/tasks
    form_data = {"workflow_id": workflow_id, "mode": mode}
    form_data.update({k: v for k, v in inputs.items() if isinstance(v, str)})

    resp = await client.post("/api/tasks", data=form_data)
    resp.raise_for_status()
    run_id = resp.json()["run_id"]
    print(f"  Created run {run_id[:8]} (mode={mode})", flush=True)

    # Wait for plan
    run_data = await wait_for_plan(client, run_id)
    if run_data["status"] == "failed":
        return {"run_id": run_id, "mode": mode, "workflow": workflow_id, "status": "failed",
                "error": run_data.get("error_message", ""), "latency_s": time.monotonic() - t0}

    # Auto-approve
    await auto_approve(client, run_id, run_data["plan"])

    # Wait for completion
    result = await wait_for_completion(client, run_id)
    elapsed = time.monotonic() - t0

    metrics = result.get("metrics") or {}
    validator_pass_rate = metrics.get("validator_pass_rate", 0)
    total_tokens = metrics.get("total_tokens", 0)
    total_cost = metrics.get("total_cost_usd", 0)

    return {
        "run_id": run_id,
        "workflow": workflow_id,
        "mode": mode,
        "status": result["status"],
        "validator_pass_rate": round(validator_pass_rate, 3),
        "total_tokens": total_tokens,
        "cost_usd": round(total_cost, 5),
        "latency_s": round(elapsed, 1),
        "llm_calls": metrics.get("llm_calls", 0),
        "retries": metrics.get("retries", 0),
    }


async def main(n_samples: int, output: str) -> None:
    workflows = ["job_application", "research_report", "interview_prep"]
    rows: list[dict[str, Any]] = []

    async with httpx.AsyncClient(base_url=BASE_URL, timeout=120) as client:
        # Verify server is up
        health = await client.get("/health")
        health.raise_for_status()
        print(f"Server up: {health.json()}")

        for wf in workflows:
            samples = load_samples(wf)[:n_samples]
            if not samples:
                print(f"No samples for {wf} — skipping")
                continue

            print(f"\n=== {wf} ({len(samples)} samples x 2 modes) ===")
            for i, sample in enumerate(samples):
                print(f"  Sample {i+1}/{len(samples)}")
                for mode in ("multi", "single"):
                    try:
                        result = await run_one(client, sample, mode)
                        print(f"    {mode}: {result['status']} | pass_rate={result.get('validator_pass_rate', 'N/A')} | tokens={result.get('total_tokens', 0)} | cost=${result.get('cost_usd', 0):.5f} | {result.get('latency_s', 0):.1f}s")
                        rows.append(result)
                    except Exception as exc:
                        print(f"    {mode}: ERROR — {exc}")
                        rows.append({"workflow": wf, "mode": mode, "status": "error", "error": str(exc)})

    # Write CSV
    output_path = Path(output)
    output_path.parent.mkdir(parents=True, exist_ok=True)
    if rows:
        fieldnames = ["workflow", "mode", "status", "validator_pass_rate", "total_tokens",
                      "cost_usd", "latency_s", "llm_calls", "retries", "run_id", "error"]
        with output_path.open("w", newline="") as f:
            writer = csv.DictWriter(f, fieldnames=fieldnames, extrasaction="ignore")
            writer.writeheader()
            writer.writerows(rows)
        print(f"\nResults written to {output_path}")

    # Print summary table
    print("\n── Summary ──────────────────────────────────────────")
    print(f"{'Workflow':<20} {'Mode':<8} {'Pass%':<8} {'Tokens':<8} {'Cost':<10} {'Time':<8}")
    for r in rows:
        if r.get("status") in ("completed", "partial"):
            print(f"{r.get('workflow',''):<20} {r.get('mode',''):<8} "
                  f"{r.get('validator_pass_rate',0)*100:>5.0f}%  "
                  f"{r.get('total_tokens',0):>7}  "
                  f"${r.get('cost_usd',0):>7.5f}  "
                  f"{r.get('latency_s',0):>5.1f}s")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description="AgentFlow benchmark")
    parser.add_argument("--samples", type=int, default=2, help="Samples per workflow (default 2)")
    parser.add_argument("--output", default="results/benchmark.csv", help="Output CSV path")
    args = parser.parse_args()
    asyncio.run(main(args.samples, args.output))
