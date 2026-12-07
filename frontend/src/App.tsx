import { BrowserRouter, Routes, Route, NavLink, useNavigate } from 'react-router-dom';
import { useEffect, useState } from 'react';
import { useQuery, useQueryClient } from '@tanstack/react-query';
import { Zap, Plus, Moon, Sun, Settings, Trash2, ChevronLeft, ChevronRight, Loader2 } from 'lucide-react';
import { SettingsDrawer } from './components/SettingsDrawer';
import { ToastContainer } from './components/Toast';
import { NewTaskPage } from './pages/NewTaskPage';
import { RunPage } from './pages/RunPage';
import { HistoryPage } from './pages/HistoryPage';
import { useAppStore } from './store';
import { fetchTasks, deleteTask } from './api/client';
import { workflowLabel, formatDate } from './utils/format';
import { StatusBadge } from './components/StatusBadge';
import type { RunSummary } from './types';

// ── Sidebar ───────────────────────────────────────────────────────────────────

function Sidebar({ collapsed, onToggle }: { collapsed: boolean; onToggle: () => void }) {
  const { darkMode, toggleDarkMode, setSettingsOpen } = useAppStore();
  const navigate = useNavigate();
  const queryClient = useQueryClient();
  const [deletingId, setDeletingId] = useState<string | null>(null);

  const { data: runs, isLoading } = useQuery<RunSummary[]>({
    queryKey: ['tasks'],
    queryFn: () => fetchTasks(100),
    refetchInterval: 30_000, // only refresh every 30s — active runs use SSE for updates
  });

  async function handleDelete(e: React.MouseEvent, runId: string) {
    e.preventDefault();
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

  return (
    <aside
      className={`
        flex flex-col h-screen sticky top-0 border-r border-gray-200 dark:border-gray-700
        bg-gray-50 dark:bg-gray-900 transition-all duration-200 shrink-0
        ${collapsed ? 'w-14' : 'w-64'}
      `}
    >
      {/* Logo + collapse */}
      <div className={`flex items-center h-14 px-3 border-b border-gray-200 dark:border-gray-700 ${collapsed ? 'justify-center' : 'justify-between'}`}>
        {!collapsed && (
          <button onClick={() => navigate('/')} className="flex items-center gap-2 font-bold text-gray-900 dark:text-white hover:opacity-80">
            <Zap className="h-5 w-5 text-blue-500 shrink-0" />
            <span className="text-sm">AgentFlow</span>
          </button>
        )}
        <button
          onClick={onToggle}
          className="p-1.5 rounded-lg text-gray-500 dark:text-gray-400 hover:bg-gray-200 dark:hover:bg-gray-700 transition-colors"
          aria-label="Toggle sidebar"
        >
          {collapsed ? <ChevronRight className="h-4 w-4" /> : <ChevronLeft className="h-4 w-4" />}
        </button>
      </div>

      {/* New Task button */}
      <div className={`px-2 py-3 border-b border-gray-200 dark:border-gray-700 ${collapsed ? 'flex justify-center' : ''}`}>
        <NavLink
          to="/"
          className={({ isActive }) => `
            flex items-center gap-2 rounded-lg px-3 py-2 text-sm font-medium transition-colors w-full
            ${isActive
              ? 'bg-blue-50 dark:bg-blue-900/30 text-blue-600 dark:text-blue-400'
              : 'text-gray-700 dark:text-gray-200 hover:bg-gray-200 dark:hover:bg-gray-700'
            }
            ${collapsed ? 'justify-center px-2' : ''}
          `}
        >
          <Plus className="h-4 w-4 shrink-0" />
          {!collapsed && <span>New Task</span>}
        </NavLink>
      </div>

      {/* History list */}
      {!collapsed && (
        <div className="flex-1 overflow-y-auto py-2">
          {!collapsed && (
            <p className="px-3 pb-1 text-xs font-semibold uppercase tracking-wide text-gray-400 dark:text-gray-500">
              Recent runs
            </p>
          )}
          {isLoading && (
            <div className="flex justify-center py-4">
              <Loader2 className="h-4 w-4 animate-spin text-gray-400" />
            </div>
          )}
          {(runs ?? []).length === 0 && !isLoading && (
            <p className="px-3 py-2 text-xs text-gray-400 dark:text-gray-500">No runs yet.</p>
          )}
          {(runs ?? []).map((run) => (
            <SidebarRunItem
              key={run.id}
              run={run}
              deleting={deletingId === run.id}
              onDelete={(e) => handleDelete(e, run.id)}
            />
          ))}
        </div>
      )}

      {/* Collapsed: just show icon history */}
      {collapsed && (
        <div className="flex-1 overflow-y-auto py-2 flex flex-col items-center gap-1">
          {(runs ?? []).slice(0, 10).map((run) => (
            <NavLink
              key={run.id}
              to={`/runs/${run.id}`}
              title={workflowLabel(run.workflow_id)}
              className={({ isActive }) =>
                `w-8 h-8 rounded-lg flex items-center justify-center text-xs font-mono transition-colors
                ${isActive ? 'bg-blue-100 dark:bg-blue-900/40 text-blue-600' : 'text-gray-500 hover:bg-gray-200 dark:hover:bg-gray-700'}`
              }
            >
              {run.id.slice(0, 2).toUpperCase()}
            </NavLink>
          ))}
        </div>
      )}

      {/* Bottom controls */}
      <div className={`border-t border-gray-200 dark:border-gray-700 p-2 flex ${collapsed ? 'flex-col items-center gap-1' : 'items-center justify-end gap-1'}`}>
        <NavLink
          to="/history"
          className={({ isActive }) =>
            `p-1.5 rounded-lg text-sm transition-colors ${isActive ? 'bg-blue-50 dark:bg-blue-900/30 text-blue-600' : 'text-gray-500 dark:text-gray-400 hover:bg-gray-200 dark:hover:bg-gray-700'}`
          }
          title="All history"
        >
          {/* reuse Trash2 icon as list icon */}
          <svg className="h-4 w-4" fill="none" viewBox="0 0 24 24" stroke="currentColor"><path strokeLinecap="round" strokeLinejoin="round" strokeWidth={2} d="M4 6h16M4 10h16M4 14h16M4 18h16" /></svg>
        </NavLink>
        <button
          onClick={() => setSettingsOpen(true)}
          className="p-1.5 rounded-lg text-gray-500 dark:text-gray-400 hover:bg-gray-200 dark:hover:bg-gray-700 transition-colors"
          aria-label="Settings"
        >
          <Settings className="h-4 w-4" />
        </button>
        <button
          onClick={toggleDarkMode}
          className="p-1.5 rounded-lg text-gray-500 dark:text-gray-400 hover:bg-gray-200 dark:hover:bg-gray-700 transition-colors"
          aria-label="Toggle dark mode"
        >
          {darkMode ? <Sun className="h-4 w-4" /> : <Moon className="h-4 w-4" />}
        </button>
      </div>
    </aside>
  );
}

function SidebarRunItem({
  run,
  deleting,
  onDelete,
}: {
  run: RunSummary;
  deleting: boolean;
  onDelete: (e: React.MouseEvent) => void;
}) {
  return (
    <NavLink
      to={`/runs/${run.id}`}
      className={({ isActive }) =>
        `group flex items-center gap-2 px-3 py-2 rounded-lg mx-1 transition-colors cursor-pointer
        ${isActive ? 'bg-blue-50 dark:bg-blue-900/30' : 'hover:bg-gray-200 dark:hover:bg-gray-700/50'}`
      }
    >
      <div className="flex-1 min-w-0">
        <p className="text-sm text-gray-800 dark:text-gray-100 truncate font-medium leading-tight">
          {workflowLabel(run.workflow_id)}
        </p>
        <div className="flex items-center gap-1.5 mt-0.5">
          <StatusBadge status={run.status} tiny />
          <span className="text-xs text-gray-400 dark:text-gray-500 truncate">
            {formatDate(run.created_at)}
          </span>
        </div>
      </div>
      <button
        onClick={onDelete}
        disabled={deleting}
        className="shrink-0 opacity-0 group-hover:opacity-100 p-1 rounded text-gray-400 hover:text-red-500 hover:bg-red-50 dark:hover:bg-red-900/20 transition-all disabled:opacity-40"
        title="Delete"
      >
        {deleting ? <Loader2 className="h-3 w-3 animate-spin" /> : <Trash2 className="h-3 w-3" />}
      </button>
    </NavLink>
  );
}

// ── App shell ─────────────────────────────────────────────────────────────────

function AppShell() {
  const darkMode = useAppStore((s) => s.darkMode);
  const [sidebarCollapsed, setSidebarCollapsed] = useState(false);

  useEffect(() => {
    document.documentElement.classList.toggle('dark', darkMode);
  }, [darkMode]);

  return (
    <div className="flex h-screen overflow-hidden bg-white dark:bg-gray-950">
      <Sidebar collapsed={sidebarCollapsed} onToggle={() => setSidebarCollapsed((c) => !c)} />
      <main className="flex-1 overflow-y-auto">
        <div className="max-w-5xl mx-auto px-6 py-8">
          <Routes>
            <Route path="/" element={<NewTaskPage />} />
            <Route path="/runs/:runId" element={<RunPage />} />
            <Route path="/history" element={<HistoryPage />} />
          </Routes>
        </div>
      </main>
      <SettingsDrawer />
      <ToastContainer />
    </div>
  );
}

export default function App() {
  return (
    <BrowserRouter>
      <AppShell />
    </BrowserRouter>
  );
}
