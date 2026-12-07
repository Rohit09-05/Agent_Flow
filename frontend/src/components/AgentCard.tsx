import { Loader2, CheckCircle, XCircle, Clock, Wrench } from 'lucide-react';
import type { AgentCardState } from '../types';

interface Props {
  agent: AgentCardState;
}

const AGENT_COLORS: Record<string, string> = {
  planner: 'border-indigo-200 dark:border-indigo-700',
  executor: 'border-blue-200 dark:border-blue-700',
  validator: 'border-green-200 dark:border-green-700',
  writer: 'border-purple-200 dark:border-purple-700',
  researcher: 'border-teal-200 dark:border-teal-700',
};

export function AgentCard({ agent }: Props) {
  const borderColor = AGENT_COLORS[agent.name] ?? 'border-gray-200 dark:border-gray-700';

  const statusIcon =
    agent.status === 'running' ? (
      <Loader2 className="h-4 w-4 animate-spin text-blue-500" />
    ) : agent.status === 'done' ? (
      <CheckCircle className="h-4 w-4 text-green-500" />
    ) : agent.status === 'error' ? (
      <XCircle className="h-4 w-4 text-red-500" />
    ) : (
      <Clock className="h-4 w-4 text-gray-400" />
    );

  return (
    <div
      className={`rounded-xl border-2 bg-white dark:bg-gray-800 p-4 ${borderColor} ${
        agent.status === 'running' ? 'shadow-md' : ''
      }`}
    >
      <div className="flex items-center justify-between mb-2">
        <span className="font-semibold capitalize text-gray-900 dark:text-white text-sm">
          {agent.name}
        </span>
        {statusIcon}
      </div>

      {agent.currentStep && (
        <p className="text-xs text-gray-500 dark:text-gray-400 truncate mb-2">
          {agent.currentStep}
        </p>
      )}

      <div className="flex gap-3 text-xs text-gray-500 dark:text-gray-400">
        {agent.toolCalls > 0 && (
          <span className="flex items-center gap-1">
            <Wrench className="h-3 w-3" />
            {agent.toolCalls} tools
          </span>
        )}
        {agent.retries > 0 && (
          <span className="text-orange-500">{agent.retries} retries</span>
        )}
      </div>

      {agent.validatorNotes.length > 0 && (
        <ul className="mt-2 space-y-1">
          {agent.validatorNotes.map((note, i) => (
            <li key={i} className="text-xs text-orange-600 dark:text-orange-400 truncate">
              • {note}
            </li>
          ))}
        </ul>
      )}
    </div>
  );
}
