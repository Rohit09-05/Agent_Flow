/**
 * ResultTabs: renders final_output sections as tabs.
 * Uses react-markdown with raw HTML disabled.
 * Includes copy and download buttons per section.
 */
import { useState } from 'react';
import ReactMarkdown from 'react-markdown';
import { Copy, Download, Check } from 'lucide-react';
import { exportTaskUrl } from '../api/client';

interface Props {
  output: Record<string, string>;
  runId: string;
}

function CopyButton({ text }: { text: string }) {
  const [copied, setCopied] = useState(false);
  const copy = async () => {
    await navigator.clipboard.writeText(text);
    setCopied(true);
    setTimeout(() => setCopied(false), 2000);
  };
  return (
    <button
      onClick={copy}
      className="flex items-center gap-1 text-xs text-gray-500 dark:text-gray-400 hover:text-gray-700 dark:hover:text-gray-200"
      aria-label="Copy to clipboard"
    >
      {copied ? <Check className="h-3.5 w-3.5 text-green-500" /> : <Copy className="h-3.5 w-3.5" />}
      {copied ? 'Copied' : 'Copy'}
    </button>
  );
}

export function ResultTabs({ output, runId }: Props) {
  const sections = Object.entries(output).filter(([, v]) => v?.trim());
  const [activeTab, setActiveTab] = useState(sections[0]?.[0] ?? '');

  if (sections.length === 0) {
    return <p className="text-sm text-gray-500 dark:text-gray-400">No output available.</p>;
  }

  const activeContent = output[activeTab] ?? '';

  const tabLabel = (key: string) =>
    key.replace(/_/g, ' ').replace(/\b\w/g, (c) => c.toUpperCase());

  return (
    <div>
      {/* Tab bar */}
      <div className="flex gap-1 border-b border-gray-200 dark:border-gray-700 mb-4 overflow-x-auto">
        {sections.map(([key]) => (
          <button
            key={key}
            onClick={() => setActiveTab(key)}
            className={`px-4 py-2 text-sm font-medium whitespace-nowrap border-b-2 transition-colors focus:outline-none focus:ring-2 focus:ring-blue-400 rounded-t
              ${activeTab === key
                ? 'border-blue-500 text-blue-600 dark:text-blue-400'
                : 'border-transparent text-gray-500 dark:text-gray-400 hover:text-gray-700 dark:hover:text-gray-200'
              }`}
          >
            {tabLabel(key)}
          </button>
        ))}
      </div>

      {/* Content */}
      <div className="relative">
        <div className="flex justify-between items-center mb-3">
          <h3 className="font-semibold text-gray-800 dark:text-gray-100 capitalize">
            {tabLabel(activeTab)}
          </h3>
          <div className="flex gap-3">
            <CopyButton text={activeContent} />
            <a
              href={exportTaskUrl(runId, 'md')}
              download
              className="flex items-center gap-1 text-xs text-gray-500 dark:text-gray-400 hover:text-gray-700 dark:hover:text-gray-200"
            >
              <Download className="h-3.5 w-3.5" />
              Download
            </a>
          </div>
        </div>

        <div className="prose prose-sm dark:prose-invert max-w-none rounded-lg border border-gray-100 dark:border-gray-700 bg-gray-50 dark:bg-gray-900/40 p-4 overflow-auto max-h-[60vh]">
          <ReactMarkdown
            disallowedElements={['html', 'script', 'style']}
            unwrapDisallowed
          >
            {activeContent}
          </ReactMarkdown>
        </div>
      </div>
    </div>
  );
}
