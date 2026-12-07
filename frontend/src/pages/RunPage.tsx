/**
 * RunPage: the main run lifecycle page, adapts by status.
 *
 *  awaiting_approval → PlanEditor + Approve button
 *  planning          → spinner
 *  running           → live AgentCards + StepList (SSE-driven)
 *  completed/partial → ResultTabs + MetricsPanel + step retry + followup chat
 *  failed            → error banner + retry option
 *
 * Uses useRunEvents to consume SSE and update local live state.
 * Falls back to polling GET /api/tasks/:id every 3s during planning
 * (before SSE is available) so the page catches awaiting_approval.
 */
import { useCallback, useEffect, useReducer, useState } from 'react';
import { useParams, useNavigate } from 'react-router-dom';
import { useQuery, useQueryClient } from '@tanstack/react-query';
import {
  Loader2, CheckCircle, XCircle, AlertTriangle,
  ChevronDown, ChevronUp, Send,
} from 'lucide-react';

import { fetchTask, approveTask, retryStep, sendFollowup, ApiError } from '../api/client';
import { PlanEditor } from '../components/PlanEditor';
import { StepList } from '../components/StepList';
import { AgentCard } from '../components/AgentCard';
import { MetricsPanel } from '../components/MetricsPanel';
import { ResultTabs } from '../components/ResultTabs';
import { StatusBadge } from '../components/StatusBadge';
import { useRunEvents } from '../hooks/useRunEvents';
import { useToast } from '../hooks/useToast';
import { formatDate, workflowLabel } from '../utils/format';
import type { AgentCardState, PlanStep, RunResponse, SSEEvent, StepResult } from '../types';

// ── Live state derived from SSE events ────────────────────────────────────────

interface LiveState {
  agentCards: Record<string, AgentCardState>;
  steps: Record<string, Partial<StepResult>>;  // partial updates keyed by step_id
  finalStatus: string | null;
}

type LiveAction =
  | { type: 'STEP_STARTED'; stepId: string; description: string }
  | { type: 'TOOL_CALLED'; agent: string; tool: string; stepId: string }
  | { type: 'STEP_VALIDATED'; stepId: string; passed: boolean; issues: string[] }
  | { type: 'STEP_COMPLETED'; stepId: string; retryCount: number }
  | { type: 'STEP_FAILED'; stepId: string }
  | { type: 'STEP_RETRIED'; stepId: string; attempt: number; issues: string[] }
  | { type: 'RUN_COMPLETED'; status: string }
  | { type: 'RUN_FAILED'; reason: string }
  | { type: 'RESET' };

function liveReducer(state: LiveState, action: LiveAction): LiveState {
  const updateAgent = (name: string, patch: Partial<AgentCardState>): LiveState => ({
    ...state,
    agentCards: {
      ...state.agentCards,
      [name]: { ...(state.agentCards[name] ?? defaultCard(name)), ...patch },
    },
  });

  switch (action.type) {
    case 'STEP_STARTED':
      return {
        ...state,
        steps: { ...state.steps, [action.stepId]: { status: 'running' } },
        agentCards: {
          ...state.agentCards,
          executor: { ...(state.agentCards['executor'] ?? defaultCard('executor')), status: 'running', currentStep: action.description },
          researcher: { ...(state.agentCards['researcher'] ?? defaultCard('researcher')), status: 'running', currentStep: action.description },
        },
      };
    case 'TOOL_CALLED': {
      const card = state.agentCards[action.agent] ?? defaultCard(action.agent);
      return updateAgent(action.agent, { toolCalls: (card.toolCalls ?? 0) + 1 });
    }
    case 'STEP_VALIDATED': {
      const valCard = state.agentCards['validator'] ?? defaultCard('validator');
      return {
        ...state,
        steps: { ...state.steps, [action.stepId]: { ...state.steps[action.stepId] } },
        agentCards: {
          ...state.agentCards,
          validator: {
            ...valCard,
            status: 'done',
            validatorNotes: action.passed ? [] : action.issues,
          },
        },
      };
    }
    case 'STEP_COMPLETED':
      return { ...state, steps: { ...state.steps, [action.stepId]: { status: 'completed', retry_count: action.retryCount } } };
    case 'STEP_FAILED':
      return { ...state, steps: { ...state.steps, [action.stepId]: { status: 'failed' } } };
    case 'STEP_RETRIED': {
      const exCard = state.agentCards['executor'] ?? defaultCard('executor');
      return {
        ...state,
        steps: { ...state.steps, [action.stepId]: { status: 'running' } },
        agentCards: {
          ...state.agentCards,
          executor: { ...exCard, retries: (exCard.retries ?? 0) + 1 },
          validator: { ...(state.agentCards['validator'] ?? defaultCard('validator')), validatorNotes: action.issues },
        },
      };
    }
    case 'RUN_COMPLETED':
      return {
        ...state,
        finalStatus: action.status,
        agentCards: Object.fromEntries(
          Object.entries(state.agentCards).map(([k, v]) => [k, { ...v, status: 'done' }]),
        ),
      };
    case 'RUN_FAILED':
      return { ...state, finalStatus: 'failed' };
    case 'RESET':
      return { agentCards: {}, steps: {}, finalStatus: null };
    default:
      return state;
  }
}

function defaultCard(name: string): AgentCardState {
  return { name, status: 'idle', currentStep: '', toolCalls: 0, retries: 0, validatorNotes: [] };
}

// ── Component ─────────────────────────────────────────────────────────────────

// Convert raw backend error messages to user-friendly strings
function friendlyError(msg: string): string {
  if (msg.includes('unparseable JSON') || msg.includes('Planning failed'))
    return 'The AI had trouble generating a plan. This is usually caused by rate limiting — please wait a moment and try again.';
  if (msg.includes('Rate limit') || msg.includes('429') || msg.includes('rate_limit'))
    return 'The AI provider is rate-limited. Please wait a minute and try again.';
  if (msg.includes('wall-clock limit') || msg.includes('exceeded'))
    return 'The run took too long and was stopped. Try a simpler task or use Single Agent mode.';
  if (msg.includes('quota') || msg.includes('RESOURCE_EXHAUSTED'))
    return 'Daily API quota exceeded. Please try again tomorrow or use a different provider.';
  if (msg.includes('model') && msg.includes('not found'))
    return 'The configured AI model is unavailable. Check your .env settings.';
  // Truncate anything else that looks like a raw exception
  if (msg.length > 120) return msg.slice(0, 120) + '…';
  return msg;
}

export function RunPage() {
  const { runId } = useParams<{ runId: string }>();
  const navigate = useNavigate();
  const qc = useQueryClient();
  const { success, error: toastError, info } = useToast();

  const [editedPlan, setEditedPlan] = useState<PlanStep[] | null>(null);
  const [approving, setApproving] = useState(false);
  const [followupText, setFollowupText] = useState('');
  const [sendingFollowup, setSendingFollowup] = useState(false);
  const [metricsOpen, setMetricsOpen] = useState(false);
  const [liveState, dispatch] = useReducer(liveReducer, { agentCards: {}, steps: {}, finalStatus: null });

  // Poll during planning (before SSE is available)
  const { data: run } = useQuery<RunResponse>({
    queryKey: ['run', runId],
    queryFn: () => fetchTask(runId!),
    enabled: !!runId,
    refetchInterval: (query) => {
      const status = (query.state.data as RunResponse | undefined)?.status;
      if (!status || status === 'planning' || status === 'created') return 2000;
      return false;  // stop polling once we have a usable status
    },
  });

  // SSE subscription — only active while running
  const sseActive = run?.status === 'running';

  const handleEvent = useCallback(
    (event: SSEEvent) => {
      const d = event.data as Record<string, unknown>;
      switch (event.event_type) {
        case 'step_started':
          dispatch({ type: 'STEP_STARTED', stepId: String(d.step_id), description: String(d.description ?? '') });
          break;
        case 'tool_called':
          dispatch({ type: 'TOOL_CALLED', agent: String(d.agent ?? 'executor'), tool: String(d.tool ?? ''), stepId: String(d.step_id ?? '') });
          break;
        case 'step_validated':
          dispatch({ type: 'STEP_VALIDATED', stepId: String(d.step_id), passed: Boolean(d.passed), issues: (d.issues as string[]) ?? [] });
          break;
        case 'step_completed':
          dispatch({ type: 'STEP_COMPLETED', stepId: String(d.step_id), retryCount: Number(d.retry_count ?? 0) });
          break;
        case 'step_failed':
          dispatch({ type: 'STEP_FAILED', stepId: String(d.step_id) });
          break;
        case 'step_retried':
          dispatch({ type: 'STEP_RETRIED', stepId: String(d.step_id), attempt: Number(d.attempt ?? 1), issues: (d.issues as string[]) ?? [] });
          break;
        case 'run_completed':
          dispatch({ type: 'RUN_COMPLETED', status: String(d.status ?? 'completed') });
          // Refetch once to get final output + metrics
          setTimeout(() => qc.invalidateQueries({ queryKey: ['run', runId] }), 500);
          break;
        case 'run_failed':
          dispatch({ type: 'RUN_FAILED', reason: String(d.reason ?? '') });
          setTimeout(() => qc.invalidateQueries({ queryKey: ['run', runId] }), 500);
          break;
        case 'followup_complete':
          success('Follow-up applied!');
          qc.invalidateQueries({ queryKey: ['run', runId] });
          setSendingFollowup(false);
          break;
        case 'followup_failed':
          toastError('Follow-up failed: ' + String(d.reason ?? ''));
          setSendingFollowup(false);
          break;
      }
    },
    [runId, qc, success, toastError],
  );

  useRunEvents(runId ?? null, handleEvent, sseActive);

  // Initialise editedPlan when plan first arrives
  useEffect(() => {
    if (run?.plan && !editedPlan) {
      setEditedPlan(run.plan);
    }
  }, [run?.plan, editedPlan]);

  // ── Approve ────────────────────────────────────────────────────────────────
  const handleApprove = async () => {
    if (!runId || !editedPlan) return;
    setApproving(true);
    try {
      await approveTask(runId, editedPlan);
      dispatch({ type: 'RESET' });
      qc.invalidateQueries({ queryKey: ['run', runId] });
      info('Running…');
    } catch (err) {
      toastError(err instanceof ApiError ? err.message : 'Approval failed');
    } finally {
      setApproving(false);
    }
  };

  // ── Retry step ─────────────────────────────────────────────────────────────
  const handleRetryStep = async (stepId: string) => {
    if (!runId) return;
    try {
      await retryStep(runId, stepId);
      info(`Retrying step ${stepId}…`);
      qc.invalidateQueries({ queryKey: ['run', runId] });
    } catch (err) {
      toastError(err instanceof ApiError ? err.message : 'Retry failed');
    }
  };

  // ── Follow-up ──────────────────────────────────────────────────────────────
  const handleFollowup = async () => {
    if (!runId || !followupText.trim()) return;
    setSendingFollowup(true);
    try {
      await sendFollowup(runId, followupText.trim());
      setFollowupText('');
      info('Processing follow-up…');
    } catch (err) {
      toastError(err instanceof ApiError ? err.message : 'Follow-up failed');
      setSendingFollowup(false);
    }
  };

  // ── Render ────────────────────────────────────────────────────────────────

  if (!run) {
    return (
      <div className="flex justify-center py-20">
        <Loader2 className="h-8 w-8 animate-spin text-blue-500" />
      </div>
    );
  }

  // Merge DB steps with live SSE updates
  const mergedSteps: StepResult[] = (run.steps ?? []).map((s) => {
    const live = liveState.steps[s.id];
    return live ? { ...s, ...live } : s;
  });

  const isTerminal = ['completed', 'partial', 'failed'].includes(run.status);
  const isRunning = run.status === 'running';
  const isAwaitingApproval = run.status === 'awaiting_approval';
  const isPlanning = run.status === 'planning' || run.status === 'created';
  const hasPartial = run.status === 'partial';

  // Which agent cards to show (derived from workflow config)
  const agentNames = Array.from(
    new Set(['planner', ...(run.steps?.length ? ['executor', 'validator', 'writer'] : [])]),
  );

  return (
    <div className="max-w-4xl mx-auto space-y-6">
      {/* Header */}
      <div className="flex flex-wrap items-center gap-3">
        <div className="flex-1 min-w-0">
          <h1 className="text-xl font-bold text-gray-900 dark:text-white truncate">
            {workflowLabel(run.workflow_id)}
          </h1>
          <p className="text-xs text-gray-400 mt-0.5">
            {run.id.slice(0, 8)} · {formatDate(run.created_at)}
          </p>
        </div>
        <StatusBadge status={run.status} className="text-sm px-3 py-1" />
      </div>

      {/* ── PLANNING spinner ───────────────────────────────────────────────── */}
      {isPlanning && (
        <div className="flex flex-col items-center gap-3 py-16">
          <Loader2 className="h-10 w-10 animate-spin text-blue-500" />
          <p className="text-gray-600 dark:text-gray-300">Planner is thinking…</p>
        </div>
      )}

      {/* ── AWAITING APPROVAL ─────────────────────────────────────────────── */}
      {isAwaitingApproval && editedPlan && (
        <section className="bg-white dark:bg-gray-800 rounded-xl border border-yellow-200 dark:border-yellow-700 p-6 space-y-4">
          <div className="flex items-start gap-3">
            <AlertTriangle className="h-5 w-5 text-yellow-500 mt-0.5 flex-shrink-0" />
            <div>
              <h2 className="font-semibold text-gray-900 dark:text-white">Review the plan</h2>
              <p className="text-sm text-gray-500 dark:text-gray-400">
                Edit, reorder, add, or remove steps before running.
              </p>
            </div>
          </div>

          <PlanEditor steps={editedPlan} onChange={setEditedPlan} />

          <button
            onClick={handleApprove}
            disabled={approving || editedPlan.length === 0}
            className="w-full flex items-center justify-center gap-2 rounded-lg bg-green-600 hover:bg-green-700 disabled:bg-green-300 dark:disabled:bg-green-900 text-white font-semibold py-2.5 transition-colors focus:outline-none focus:ring-2 focus:ring-green-400"
          >
            {approving ? <Loader2 className="h-4 w-4 animate-spin" /> : <CheckCircle className="h-4 w-4" />}
            {approving ? 'Starting…' : `Approve and Run (${editedPlan.length} steps)`}
          </button>
        </section>
      )}

      {/* ── RUNNING: live agent cards ──────────────────────────────────────── */}
      {isRunning && (
        <section className="space-y-4">
          <h2 className="text-sm font-semibold uppercase tracking-wide text-gray-500 dark:text-gray-400">
            Agents at work
          </h2>
          <div className="grid gap-3 sm:grid-cols-2 lg:grid-cols-3">
            {agentNames.map((name) => (
              <AgentCard
                key={name}
                agent={liveState.agentCards[name] ?? defaultCard(name)}
              />
            ))}
          </div>
        </section>
      )}

      {/* Step timeline — visible during running and after */}
      {(isRunning || isTerminal) && mergedSteps.length > 0 && (
        <section className="bg-white dark:bg-gray-800 rounded-xl border border-gray-200 dark:border-gray-700 p-5">
          <h2 className="text-sm font-semibold text-gray-700 dark:text-gray-300 mb-4">
            Step timeline
          </h2>
          <StepList
            steps={mergedSteps}
            onRetry={handleRetryStep}
            showRetry={isTerminal}
          />
        </section>
      )}

      {/* ── PARTIAL RESULTS BANNER ────────────────────────────────────────── */}
      {hasPartial && (
        <div className="flex items-start gap-3 rounded-lg border border-orange-200 bg-orange-50 dark:bg-orange-900/20 dark:border-orange-700 p-4">
          <AlertTriangle className="h-5 w-5 text-orange-500 flex-shrink-0 mt-0.5" />
          <div>
            <p className="font-medium text-orange-800 dark:text-orange-300">Partial results</p>
            <p className="text-sm text-orange-600 dark:text-orange-400 mt-0.5">
              Some steps failed after retries. Results below may be incomplete.
              Failed steps: {mergedSteps.filter((s) => s.status === 'failed').map((s) => s.id).join(', ')}.
            </p>
          </div>
        </div>
      )}

      {/* ── FAILED ────────────────────────────────────────────────────────── */}
      {run.status === 'failed' && (
        <div className="flex items-start gap-3 rounded-lg border border-red-200 bg-red-50 dark:bg-red-900/20 dark:border-red-700 p-4">
          <XCircle className="h-5 w-5 text-red-500 flex-shrink-0 mt-0.5" />
          <div className="flex-1">
            <p className="font-medium text-red-800 dark:text-red-300">Run failed</p>
            {run.error_message && (
              <p className="text-sm text-red-600 dark:text-red-400 mt-0.5">
                {friendlyError(run.error_message)}
              </p>
            )}
          </div>
          <button
            onClick={() => navigate('/')}
            className="text-sm text-red-600 dark:text-red-400 hover:underline flex-shrink-0"
          >
            New task
          </button>
        </div>
      )}

      {/* ── RESULTS ───────────────────────────────────────────────────────── */}
      {isTerminal && run.final_output && (
        <section className="bg-white dark:bg-gray-800 rounded-xl border border-gray-200 dark:border-gray-700 p-5">
          <h2 className="text-sm font-semibold text-gray-700 dark:text-gray-300 mb-4">Results</h2>
          <ResultTabs output={run.final_output} runId={run.id} />
        </section>
      )}

      {/* ── METRICS ───────────────────────────────────────────────────────── */}
      {isTerminal && run.metrics && (
        <section className="bg-white dark:bg-gray-800 rounded-xl border border-gray-200 dark:border-gray-700 overflow-hidden">
          <button
            onClick={() => setMetricsOpen((o) => !o)}
            className="w-full flex items-center justify-between px-5 py-3 text-sm font-semibold text-gray-700 dark:text-gray-300 hover:bg-gray-50 dark:hover:bg-gray-700/40 transition-colors"
          >
            <span>Metrics</span>
            {metricsOpen ? <ChevronUp className="h-4 w-4" /> : <ChevronDown className="h-4 w-4" />}
          </button>
          {metricsOpen && (
            <div className="p-5 border-t border-gray-100 dark:border-gray-700">
              <MetricsPanel metrics={run.metrics} />
            </div>
          )}
        </section>
      )}

      {/* ── FOLLOW-UP CHAT ────────────────────────────────────────────────── */}
      {isTerminal && run.final_output && (
        <section className="bg-white dark:bg-gray-800 rounded-xl border border-gray-200 dark:border-gray-700 p-5">
          <h2 className="text-sm font-semibold text-gray-700 dark:text-gray-300 mb-3">
            Refine results
          </h2>
          <div className="flex gap-2">
            <input
              type="text"
              placeholder="e.g. Make the cover letter shorter and more direct"
              value={followupText}
              onChange={(e) => setFollowupText(e.target.value)}
              onKeyDown={(e) => e.key === 'Enter' && handleFollowup()}
              disabled={sendingFollowup}
              className="flex-1 rounded-lg border border-gray-300 dark:border-gray-600 px-3 py-2 text-sm bg-white dark:bg-gray-700 dark:text-white focus:outline-none focus:ring-2 focus:ring-blue-400 disabled:opacity-50"
              aria-label="Follow-up instruction"
            />
            <button
              onClick={handleFollowup}
              disabled={sendingFollowup || !followupText.trim()}
              className="flex items-center gap-1.5 rounded-lg bg-blue-600 hover:bg-blue-700 disabled:bg-blue-300 dark:disabled:bg-blue-900 text-white px-4 py-2 text-sm font-medium transition-colors"
              aria-label="Send follow-up"
            >
              {sendingFollowup ? (
                <Loader2 className="h-4 w-4 animate-spin" />
              ) : (
                <Send className="h-4 w-4" />
              )}
            </button>
          </div>
        </section>
      )}
    </div>
  );
}
