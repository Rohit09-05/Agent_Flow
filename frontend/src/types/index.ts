// All types mirror the backend Pydantic schemas exactly.
// Keep in sync with backend/app/schemas.py.

export type RunStatus =
  | 'created'
  | 'planning'
  | 'awaiting_approval'
  | 'running'
  | 'completed'
  | 'failed'
  | 'partial';

export type StepStatus = 'pending' | 'running' | 'completed' | 'failed' | 'skipped';

export interface PlanStep {
  id: string;
  description: string;
  tool_hint: string | null;
  depends_on: string[];
  order: number;
}

export interface StepResult extends PlanStep {
  status: StepStatus;
  output: string | null;
  validator_verdict: ValidatorVerdict | null;
  retry_count: number;
  tokens_used: number;
  latency_ms: number;
}

export interface ValidatorVerdict {
  passed: boolean;
  issues: string[];
  confidence: number;
}

export interface MetricsSummary {
  total_tokens: number;
  total_cost_usd: number;
  total_latency_ms: number;
  llm_calls: number;
  retries: number;
  validator_pass_rate: number;
  per_agent: Record<string, AgentMetrics>;
}

export interface AgentMetrics {
  tokens: number;
  calls: number;
  cost_usd: number;
  latency_ms: number;
}

export interface RunResponse {
  id: string;
  workflow_id: string;
  status: RunStatus;
  inputs: Record<string, string>;
  plan: PlanStep[] | null;
  steps: StepResult[];
  final_output: Record<string, string> | null;
  metrics: MetricsSummary | null;
  error_message: string | null;
  created_at: string;
  updated_at: string;
}

export interface RunSummary {
  id: string;
  workflow_id: string;
  status: RunStatus;
  created_at: string;
  updated_at: string;
  metrics: MetricsSummary | null;
  error_message: string | null;
}

export interface InputField {
  name: string;
  label: string;
  type: 'text' | 'url' | 'textarea' | 'file' | 'select';
  required: boolean;
  placeholder: string;
  accept: string;
  options: string[];
}

export interface WorkflowInfo {
  id: string;
  name: string;
  description: string;
  input_fields: InputField[];
  agents_used: string[];
}

export interface ModelInfo {
  provider: string;
  model: string;
  validator_model: string;
  base_url: string;
}

// SSE event shapes
export type SSEEventType =
  | 'run_started'
  | 'step_started'
  | 'tool_called'
  | 'tool_result'
  | 'step_validated'
  | 'step_completed'
  | 'step_failed'
  | 'step_retried'
  | 'run_completed'
  | 'run_failed'
  | 'followup_complete'
  | 'followup_failed'
  | 'stream_end';

export interface SSEEvent {
  event_id: number;
  event_type: SSEEventType;
  data: Record<string, unknown>;
  created_at: string;
}

// Live agent card state (derived from SSE events)
export interface AgentCardState {
  name: string;
  status: 'idle' | 'running' | 'done' | 'error';
  currentStep: string;
  toolCalls: number;
  retries: number;
  validatorNotes: string[];
}
