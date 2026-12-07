import { BriefcaseIcon, BookOpenIcon, MessageSquareIcon } from 'lucide-react';
import type { WorkflowInfo } from '../types';

const ICONS: Record<string, React.ReactNode> = {
  job_application: <BriefcaseIcon className="h-7 w-7 text-blue-500" />,
  research_report: <BookOpenIcon className="h-7 w-7 text-purple-500" />,
  interview_prep: <MessageSquareIcon className="h-7 w-7 text-teal-500" />,
};

const COLORS: Record<string, string> = {
  job_application: 'border-blue-200 hover:border-blue-400 dark:border-blue-800 dark:hover:border-blue-500',
  research_report: 'border-purple-200 hover:border-purple-400 dark:border-purple-800 dark:hover:border-purple-500',
  interview_prep: 'border-teal-200 hover:border-teal-400 dark:border-teal-800 dark:hover:border-teal-500',
};

const SELECTED_COLORS: Record<string, string> = {
  job_application: 'border-blue-500 bg-blue-50 dark:bg-blue-900/30',
  research_report: 'border-purple-500 bg-purple-50 dark:bg-purple-900/30',
  interview_prep: 'border-teal-500 bg-teal-50 dark:bg-teal-900/30',
};

interface Props {
  workflows: WorkflowInfo[];
  selected: string | null;
  onSelect: (id: string) => void;
}

export function WorkflowPicker({ workflows, selected, onSelect }: Props) {
  return (
    <div className="grid gap-4 sm:grid-cols-3">
      {workflows.map((wf) => {
        const isSelected = selected === wf.id;
        return (
          <button
            key={wf.id}
            type="button"
            onClick={() => onSelect(wf.id)}
            className={`flex flex-col items-start gap-3 rounded-xl border-2 p-5 text-left transition-all focus:outline-none focus:ring-2 focus:ring-offset-2 focus:ring-blue-400
              ${isSelected ? (SELECTED_COLORS[wf.id] ?? 'border-blue-500 bg-blue-50') : `bg-white dark:bg-gray-800 ${COLORS[wf.id] ?? 'border-gray-200 hover:border-gray-400'}`}
            `}
            aria-pressed={isSelected}
          >
            <span className="rounded-lg p-2 bg-gray-100 dark:bg-gray-700">
              {ICONS[wf.id] ?? <BriefcaseIcon className="h-7 w-7 text-gray-400" />}
            </span>
            <div>
              <h3 className="font-semibold text-gray-900 dark:text-white">{wf.name}</h3>
              <p className="mt-1 text-sm text-gray-500 dark:text-gray-400 line-clamp-3">
                {wf.description}
              </p>
            </div>
            <div className="mt-auto flex flex-wrap gap-1">
              {wf.agents_used.map((a) => (
                <span
                  key={a}
                  className="rounded px-1.5 py-0.5 text-xs bg-gray-100 dark:bg-gray-700 text-gray-600 dark:text-gray-300"
                >
                  {a}
                </span>
              ))}
            </div>
          </button>
        );
      })}
    </div>
  );
}
