import { BarChart, Bar, XAxis, YAxis, Tooltip, ResponsiveContainer, Cell } from 'recharts';
import { formatCost, formatDuration, formatTokens } from '../utils/format';
import type { MetricsSummary } from '../types';

const AGENT_COLORS: Record<string, string> = {
  planner: '#6366f1',
  executor: '#3b82f6',
  validator: '#22c55e',
  writer: '#a855f7',
  researcher: '#14b8a6',
};

interface Props {
  metrics: MetricsSummary;
}

export function MetricsPanel({ metrics }: Props) {
  const agentData = Object.entries(metrics.per_agent).map(([name, m]) => ({
    name,
    tokens: m.tokens,
    calls: m.calls,
    cost: m.cost_usd,
  }));

  return (
    <div className="space-y-6">
      {/* Summary cards */}
      <div className="grid grid-cols-2 sm:grid-cols-3 lg:grid-cols-6 gap-3">
        {[
          { label: 'Tokens', value: formatTokens(metrics.total_tokens) },
          { label: 'Cost', value: formatCost(metrics.total_cost_usd) },
          { label: 'Time', value: formatDuration(metrics.total_latency_ms) },
          { label: 'LLM Calls', value: String(metrics.llm_calls) },
          { label: 'Retries', value: String(metrics.retries) },
          { label: 'Pass Rate', value: `${Math.round(metrics.validator_pass_rate * 100)}%` },
        ].map(({ label, value }) => (
          <div
            key={label}
            className="rounded-lg border border-gray-200 dark:border-gray-700 bg-white dark:bg-gray-800 p-3 text-center"
          >
            <p className="text-xs text-gray-500 dark:text-gray-400">{label}</p>
            <p className="mt-1 text-lg font-bold text-gray-900 dark:text-white">{value}</p>
          </div>
        ))}
      </div>

      {/* Per-agent chart */}
      {agentData.length > 0 && (
        <div>
          <h4 className="text-sm font-medium text-gray-700 dark:text-gray-300 mb-3">
            Tokens per agent
          </h4>
          <ResponsiveContainer width="100%" height={160}>
            <BarChart data={agentData} margin={{ top: 0, right: 0, left: -20, bottom: 0 }}>
              <XAxis dataKey="name" tick={{ fontSize: 11 }} />
              <YAxis tick={{ fontSize: 11 }} />
              <Tooltip
                formatter={(v: number) => [formatTokens(v), 'Tokens']}
                contentStyle={{ fontSize: 12 }}
              />
              <Bar dataKey="tokens" radius={[4, 4, 0, 0]}>
                {agentData.map((entry) => (
                  <Cell
                    key={entry.name}
                    fill={AGENT_COLORS[entry.name] ?? '#9ca3af'}
                  />
                ))}
              </Bar>
            </BarChart>
          </ResponsiveContainer>
        </div>
      )}
    </div>
  );
}
