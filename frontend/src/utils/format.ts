/** Shared formatting helpers. */

export function formatDuration(ms: number): string {
  if (ms < 1000) return `${Math.round(ms)}ms`;
  if (ms < 60_000) return `${(ms / 1000).toFixed(1)}s`;
  const mins = Math.floor(ms / 60_000);
  const secs = Math.round((ms % 60_000) / 1000);
  return `${mins}m ${secs}s`;
}

export function formatCost(usd: number): string {
  if (usd < 0.001) return `$${(usd * 1000).toFixed(3)}m`;
  return `$${usd.toFixed(4)}`;
}

export function formatTokens(n: number): string {
  if (n >= 1_000_000) return `${(n / 1_000_000).toFixed(1)}M`;
  if (n >= 1_000) return `${(n / 1_000).toFixed(1)}k`;
  return String(n);
}

export function formatDate(iso: string): string {
  return new Date(iso).toLocaleString(undefined, {
    month: 'short',
    day: 'numeric',
    hour: '2-digit',
    minute: '2-digit',
  });
}

export function workflowLabel(id: string): string {
  const map: Record<string, string> = {
    job_application: 'Job Application',
    research_report: 'Research Report',
    interview_prep: 'Interview Prep',
  };
  return map[id] ?? id.replace(/_/g, ' ');
}

export function statusColor(status: string): string {
  const map: Record<string, string> = {
    created: 'text-gray-500',
    planning: 'text-blue-500',
    awaiting_approval: 'text-yellow-500',
    running: 'text-blue-600',
    completed: 'text-green-600',
    failed: 'text-red-600',
    partial: 'text-orange-500',
  };
  return map[status] ?? 'text-gray-500';
}

export function statusBg(status: string): string {
  const map: Record<string, string> = {
    created: 'bg-gray-100 text-gray-700',
    planning: 'bg-blue-100 text-blue-700',
    awaiting_approval: 'bg-yellow-100 text-yellow-700',
    running: 'bg-blue-100 text-blue-700',
    completed: 'bg-green-100 text-green-700',
    failed: 'bg-red-100 text-red-700',
    partial: 'bg-orange-100 text-orange-700',
  };
  return map[status] ?? 'bg-gray-100 text-gray-700';
}
