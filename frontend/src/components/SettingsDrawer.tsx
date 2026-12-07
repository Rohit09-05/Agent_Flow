import { X } from 'lucide-react';
import { useQuery } from '@tanstack/react-query';
import { fetchModelInfo } from '../api/client';
import { useAppStore } from '../store';

export function SettingsDrawer() {
  const { settingsOpen, setSettingsOpen } = useAppStore();
  const { data: model } = useQuery({ queryKey: ['model-info'], queryFn: fetchModelInfo });

  if (!settingsOpen) return null;

  return (
    <>
      {/* Backdrop */}
      <div
        className="fixed inset-0 z-40 bg-black/30"
        onClick={() => setSettingsOpen(false)}
        aria-hidden="true"
      />

      {/* Drawer */}
      <aside
        className="fixed right-0 top-0 z-50 h-full w-80 bg-white dark:bg-gray-900 shadow-xl border-l border-gray-200 dark:border-gray-700 overflow-y-auto"
        role="dialog"
        aria-label="Settings"
      >
        <div className="flex items-center justify-between px-4 py-3 border-b border-gray-200 dark:border-gray-700">
          <h2 className="font-semibold text-gray-900 dark:text-white">Settings</h2>
          <button
            onClick={() => setSettingsOpen(false)}
            className="text-gray-400 hover:text-gray-600 dark:hover:text-gray-200"
            aria-label="Close"
          >
            <X className="h-5 w-5" />
          </button>
        </div>

        <div className="p-4 space-y-5">
          {model && (
            <section>
              <h3 className="text-xs font-semibold uppercase tracking-wide text-gray-500 dark:text-gray-400 mb-2">
                LLM Configuration
              </h3>
              <dl className="space-y-2 text-sm">
                {[
                  ['Provider', model.provider],
                  ['Model', model.model],
                  ['Validator Model', model.validator_model],
                  ['Base URL', model.base_url],
                ].map(([label, value]) => (
                  <div key={label} className="flex justify-between gap-2">
                    <dt className="text-gray-500 dark:text-gray-400 flex-shrink-0">{label}</dt>
                    <dd className="text-gray-900 dark:text-white font-mono text-xs truncate max-w-[180px]">
                      {value}
                    </dd>
                  </div>
                ))}
              </dl>
              <p className="mt-3 text-xs text-gray-400">
                Change provider settings in <code>.env</code> and restart the backend.
              </p>
            </section>
          )}

          <section>
            <h3 className="text-xs font-semibold uppercase tracking-wide text-gray-500 dark:text-gray-400 mb-2">
              Keyboard shortcuts
            </h3>
            <dl className="space-y-1 text-xs text-gray-600 dark:text-gray-300">
              <div className="flex justify-between">
                <dt>Navigate plans</dt><dd><kbd className="font-mono">↑ ↓</kbd></dd>
              </div>
              <div className="flex justify-between">
                <dt>Edit step</dt><dd><kbd className="font-mono">Enter</kbd></dd>
              </div>
              <div className="flex justify-between">
                <dt>Cancel edit</dt><dd><kbd className="font-mono">Esc</kbd></dd>
              </div>
            </dl>
          </section>
        </div>
      </aside>
    </>
  );
}
