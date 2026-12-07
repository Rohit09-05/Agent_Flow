/**
 * HistoryPage: paginated, searchable table of all runs with delete support.
 */
import { useState } from 'react';
import { useNavigate } from 'react-router-dom';
import { useQuery, useQueryClient } from '@tanstack/react-query';
import { Loader2, Search, ArrowRight, Trash2 } from 'lucide-react';
import { fetchTasks, deleteTask, deleteAllTasks } from '../api/client';
import { StatusBadge } from '../components/StatusBadge';
import { formatDate, formatCost, formatDuration, workflowLabel } from '../utils/format';
import type { RunSummary } from '../types';

export function HistoryPage() {
  const navigate = useNavigate();
  const queryClient = useQueryClient();
  const [search, setSearch] = useState('');
  const [deletingId, setDeletingId] = useState<string | null>(null);
  const [clearingAll, setClearingAll] = useState(false);
  const [confirmClearAll, setConfirmClearAll] = useState(false);

  const { data: runs, isLoading, error, refetch } = useQuery<RunSummary[]>({
    queryKey: ['tasks'],
    queryFn: () => fetchTasks(100),
    staleTime: 10_000,
  });

  const filtered = (runs ?? []).filter((r) => {
    const q = search.toLowerCase();
    return (
      !q ||
      r.id.includes(q) ||
      r.workflow_id.includes(q) ||
      r.status.includes(q)
    );
  });

  async function handleDeleteOne(e: React.MouseEvent, runId: string) {
    e.stopPropagation();
    setDeletingId(runId);
    try {
      await deleteTask(runId);
      queryClient.setQueryData<RunSummary[]>(['tasks'], (old) =>
        (old ?? []).filter((r) => r.id !== runId),
      );
    } finally {
      setDeletingId(null);
    }
  }

  async function handleClearAll() {
    setClearingAll(true);
    setConfirmClearAll(false);
    try {
      await deleteAllTasks();
      queryClient.setQueryData(['tasks'], []);
    } finally {
      setClearingAll(false);
    }
  }

  return (
    <div className="max-w-5xl mx-auto space-y-6">
      {/* Header */}
      <div className="flex flex-wrap items-center justify-between gap-4">
        <h1 className="text-2xl font-bold text-gray-900 dark:text-white">History</h1>
        <div className="flex items-center gap-3">
          <div className="relative">
            <Search className="absolute left-3 top-1/2 -translate-y-1/2 h-4 w-4 text-gray-400" />
            <input
              type="search"
              placeholder="Search by ID, workflow, status…"
              value={search}
              onChange={(e) => setSearch(e.target.value)}
              className="pl-9 pr-3 py-2 rounded-lg border border-gray-300 dark:border-gray-600 bg-white dark:bg-gray-800 text-sm text-gray-900 dark:text-white focus:outline-none focus:ring-2 focus:ring-blue-400 w-72"
              aria-label="Search runs"
            />
          </div>

          {/* Clear all button */}
          {runs && runs.length > 0 && (
            confirmClearAll ? (
              <div className="flex items-center gap-2">
                <span className="text-sm text-gray-600 dark:text-gray-300">Clear all runs?</span>
                <button
                  onClick={handleClearAll}
                  disabled={clearingAll}
                  className="px-3 py-1.5 text-sm rounded-lg bg-red-600 text-white hover:bg-red-700 disabled:opacity-50 flex items-center gap-1"
                >
                  {clearingAll ? <Loader2 className="h-3 w-3 animate-spin" /> : null}
                  Confirm
                </button>
                <button
                  onClick={() => setConfirmClearAll(false)}
                  className="px-3 py-1.5 text-sm rounded-lg border border-gray-300 dark:border-gray-600 text-gray-700 dark:text-gray-300 hover:bg-gray-100 dark:hover:bg-gray-700"
                >
                  Cancel
                </button>
              </div>
            ) : (
              <button
                onClick={() => setConfirmClearAll(true)}
                className="flex items-center gap-1.5 px-3 py-1.5 text-sm rounded-lg border border-red-300 dark:border-red-700 text-red-600 dark:text-red-400 hover:bg-red-50 dark:hover:bg-red-900/20 transition-colors"
              >
                <Trash2 className="h-3.5 w-3.5" />
                Clear all
              </button>
            )
          )}
        </div>
      </div>

      {isLoading && (
        <div className="flex justify-center py-16">
          <Loader2 className="h-8 w-8 animate-spin text-blue-500" />
        </div>
      )}

      {error && (
        <div className="rounded-lg border border-red-200 bg-red-50 dark:bg-red-900/20 p-6 text-center">
          <p className="text-red-700 dark:text-red-400 mb-3">Failed to load history.</p>
          <button
            onClick={() => refetch()}
            className="text-sm text-blue-600 dark:text-blue-400 hover:underline"
          >
            Retry
          </button>
        </div>
      )}

      {!isLoading && !error && filtered.length === 0 && (
        <div className="rounded-lg border border-dashed border-gray-300 dark:border-gray-600 p-12 text-center">
          <p className="text-gray-500 dark:text-gray-400">
            {search ? 'No runs match your search.' : 'No runs yet. Create a new task to get started.'}
          </p>
        </div>
      )}

      {filtered.length > 0 && (
        <div className="bg-white dark:bg-gray-800 rounded-xl border border-gray-200 dark:border-gray-700 overflow-hidden">
          <table className="min-w-full divide-y divide-gray-100 dark:divide-gray-700">
            <thead className="bg-gray-50 dark:bg-gray-700/40">
              <tr>
                {['Run', 'Workflow', 'Status', 'Created', 'Cost', 'Time', '', ''].map((h, i) => (
                  <th
                    key={i}
                    className="px-4 py-3 text-left text-xs font-semibold uppercase tracking-wide text-gray-500 dark:text-gray-400"
                  >
                    {h}
                  </th>
                ))}
              </tr>
            </thead>
            <tbody className="divide-y divide-gray-100 dark:divide-gray-700">
              {filtered.map((run) => (
                <RunRow
                  key={run.id}
                  run={run}
                  deleting={deletingId === run.id}
                  onClick={() => navigate(`/runs/${run.id}`)}
                  onDelete={(e) => handleDeleteOne(e, run.id)}
                />
              ))}
            </tbody>
          </table>
        </div>
      )}

      {runs && (
        <p className="text-xs text-gray-400 text-right">
          Showing {filtered.length} of {runs.length} runs
        </p>
      )}
    </div>
  );
}

function RunRow({
  run,
  deleting,
  onClick,
  onDelete,
}: {
  run: RunSummary;
  deleting: boolean;
  onClick: () => void;
  onDelete: (e: React.MouseEvent) => void;
}) {
  return (
    <tr
      onClick={onClick}
      className="cursor-pointer hover:bg-gray-50 dark:hover:bg-gray-700/30 transition-colors"
    >
      <td className="px-4 py-3">
        <span className="font-mono text-xs text-gray-500 dark:text-gray-400">
          {run.id.slice(0, 8)}
        </span>
      </td>
      <td className="px-4 py-3 text-sm text-gray-700 dark:text-gray-200">
        {workflowLabel(run.workflow_id)}
      </td>
      <td className="px-4 py-3">
        <StatusBadge status={run.status} />
      </td>
      <td className="px-4 py-3 text-xs text-gray-500 dark:text-gray-400 whitespace-nowrap">
        {formatDate(run.created_at)}
      </td>
      <td className="px-4 py-3 text-xs text-gray-500 dark:text-gray-400">
        {run.metrics ? formatCost(run.metrics.total_cost_usd) : '—'}
      </td>
      <td className="px-4 py-3 text-xs text-gray-500 dark:text-gray-400">
        {run.metrics ? formatDuration(run.metrics.total_latency_ms) : '—'}
      </td>
      <td className="px-4 py-3 text-right">
        <ArrowRight className="h-4 w-4 text-gray-400 inline" />
      </td>
      <td className="px-4 py-3 text-right">
        <button
          onClick={onDelete}
          disabled={deleting}
          title="Delete run"
          className="p-1 rounded hover:bg-red-50 dark:hover:bg-red-900/20 text-gray-400 hover:text-red-500 transition-colors disabled:opacity-40"
        >
          {deleting
            ? <Loader2 className="h-3.5 w-3.5 animate-spin" />
            : <Trash2 className="h-3.5 w-3.5" />
          }
        </button>
      </td>
    </tr>
  );
}
