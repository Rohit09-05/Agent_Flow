import { statusBg } from '../utils/format';

interface Props {
  status: string;
  className?: string;
  tiny?: boolean;
}

export function StatusBadge({ status, className = '', tiny = false }: Props) {
  if (tiny) {
    // Dot-only version for sidebar
    const dotColor: Record<string, string> = {
      completed: 'bg-green-500',
      running: 'bg-blue-500 animate-pulse',
      planning: 'bg-yellow-400 animate-pulse',
      awaiting_approval: 'bg-orange-400',
      failed: 'bg-red-500',
      partial: 'bg-orange-500',
      created: 'bg-gray-400',
    };
    return (
      <span
        className={`inline-block h-1.5 w-1.5 rounded-full shrink-0 ${dotColor[status] ?? 'bg-gray-400'} ${className}`}
        title={status.replace(/_/g, ' ')}
      />
    );
  }
  const label = status.replace(/_/g, ' ');
  return (
    <span
      className={`inline-flex items-center rounded-full px-2.5 py-0.5 text-xs font-medium ${statusBg(status)} ${className}`}
    >
      {label}
    </span>
  );
}
