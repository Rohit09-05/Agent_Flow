/**
 * Typed API client — every call mirrors the backend route signatures.
 * Uses fetch (native); errors throw ApiError with status + message.
 */

import type {
  ModelInfo,
  PlanStep,
  RunResponse,
  RunSummary,
  WorkflowInfo,
} from '../types';

const BASE = (typeof __API_BASE__ !== 'undefined' && __API_BASE__) ? `${__API_BASE__}/api` : '/api';

export class ApiError extends Error {
  constructor(
    public status: number,
    message: string,
  ) {
    super(message);
    this.name = 'ApiError';
  }
}

async function request<T>(
  path: string,
  init?: RequestInit,
): Promise<T> {
  const res = await fetch(`${BASE}${path}`, {
    headers: { 'Content-Type': 'application/json', ...init?.headers },
    ...init,
  });
  if (!res.ok) {
    let detail = `HTTP ${res.status}`;
    try {
      const body = await res.json();
      detail = body.detail ?? detail;
    } catch {
      // ignore parse errors
    }
    throw new ApiError(res.status, detail);
  }
  // 204 or empty body
  const text = await res.text();
  return text ? (JSON.parse(text) as T) : ({} as T);
}

// ── Workflows ─────────────────────────────────────────────────────────────────

export async function fetchWorkflows(): Promise<WorkflowInfo[]> {
  return request<WorkflowInfo[]>('/workflows');
}

export async function fetchModelInfo(): Promise<ModelInfo> {
  return request<ModelInfo>('/models');
}

// ── Tasks ─────────────────────────────────────────────────────────────────────

export async function createTask(formData: FormData): Promise<{ run_id: string; status: string }> {
  const res = await fetch(`${BASE}/tasks`, { method: 'POST', body: formData });
  if (!res.ok) {
    let detail = `HTTP ${res.status}`;
    try {
      const body = await res.json();
      detail = body.detail ?? detail;
    } catch { /* ignore */ }
    throw new ApiError(res.status, detail);
  }
  return res.json();
}

export async function fetchTask(runId: string): Promise<RunResponse> {
  return request<RunResponse>(`/tasks/${runId}`);
}

export async function fetchTasks(limit = 50): Promise<RunSummary[]> {
  return request<RunSummary[]>(`/tasks?limit=${limit}`);
}

export async function approveTask(
  runId: string,
  plan: PlanStep[],
): Promise<{ run_id: string; status: string }> {
  return request(`/tasks/${runId}/approve`, {
    method: 'POST',
    body: JSON.stringify({ plan }),
  });
}

export async function retryStep(
  runId: string,
  stepId: string,
): Promise<{ run_id: string; step_id: string; status: string }> {
  return request(`/tasks/${runId}/steps/${stepId}/retry`, { method: 'POST' });
}

export async function sendFollowup(
  runId: string,
  instruction: string,
): Promise<{ run_id: string; status: string }> {
  return request(`/tasks/${runId}/followup`, {
    method: 'POST',
    body: JSON.stringify({ instruction }),
  });
}

export function exportTaskUrl(runId: string, format: 'md' | 'json'): string {
  return `${BASE}/tasks/${runId}/export?format=${format}`;
}

export async function deleteTask(runId: string): Promise<void> {
  await request(`/tasks/${runId}`, { method: 'DELETE' });
}

export async function deleteAllTasks(): Promise<void> {
  await request('/tasks', { method: 'DELETE' });
}
