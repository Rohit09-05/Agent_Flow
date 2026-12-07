import { CheckCircle, XCircle, Loader2, Clock, SkipForward, RefreshCw } from 'lucide-react';
import type { StepResult } from '../types';

const STATUS_ICONS: Record<string, React.ReactNode> = {
  pending: <Clock className="h-4 w-4 text-gray-400" />,
  running: <Loader2 className="h-4 w-4 animate-spin text-blue-500" />,
  completed: <CheckCircle className="h-4 w-4 text-green-500" />,
  failed: <XCircle className="h-4 w-4 text-red-500" />,
  skipped: <SkipForward className="h-4 w-4 text-gray-400" />,
};

interface Props {
  steps: StepResult[];
  onRetry?: (stepId: string) => void;
  showRetry?: boolean;
}

export function StepList({ steps, onRetry, showRetry }: Props) {
  return (
    <ol className="relative border-l-2 border-gray-200 dark:border-gray-700 ml-2 space-y-4 pl-6">
      {steps.map((step) => (
        <li key={step.id} className="relative">
          {/* Timeline dot */}
          <span className="absolute -left-[27px] flex items-center justify-center w-5 h-5 rounded-full bg-white dark:bg-gray-900 ring-2 ring-gray-200 dark:ring-gray-700">
            {STATUS_ICONS[step.status] ?? STATUS_ICONS.pending}
          </span>

          <div className="rounded-lg border border-gray-100 dark:border-gray-700 bg-white dark:bg-gray-800 p-3">
            <div className="flex items-start justify-between gap-2">
              <div className="flex-1 min-w-0">
                <p className="text-sm font-medium text-gray-800 dark:text-gray-100">
                  {step.description}
                </p>
                {step.tool_hint && (
                  <span className="text-xs text-gray-400 dark:text-gray-500">
                    tool: {step.tool_hint}
                  </span>
                )}
              </div>

              <div className="flex items-center gap-2 flex-shrink-0">
                {step.retry_count > 0 && (
                  <span className="flex items-center gap-1 text-xs text-orange-500">
                    <RefreshCw className="h-3 w-3" />
                    {step.retry_count}
                  </span>
                )}
                {showRetry && step.status === 'failed' && onRetry && (
                  <button
                    onClick={() => onRetry(step.id)}
                    className="text-xs text-blue-600 dark:text-blue-400 hover:underline"
                  >
                    Retry
                  </button>
                )}
              </div>
            </div>

            {step.validator_verdict && !step.validator_verdict.passed && (
              <ul className="mt-2 space-y-1">
                {step.validator_verdict.issues.map((issue: string, i: number) => (
                  <li key={i} className="text-xs text-orange-600 dark:text-orange-400">
                    • {issue}
                  </li>
                ))}
              </ul>
            )}
          </div>
        </li>
      ))}
    </ol>
  );
}
