import { Link } from 'react-router-dom';
import { Zap, History, Plus, Moon, Sun, Settings } from 'lucide-react';
import { useAppStore } from '../store';

export function Navbar() {
  const { darkMode, toggleDarkMode, setSettingsOpen } = useAppStore();

  return (
    <header className="sticky top-0 z-40 bg-white dark:bg-gray-900 border-b border-gray-200 dark:border-gray-700 shadow-sm">
      <div className="max-w-7xl mx-auto flex items-center justify-between px-4 h-14">
        {/* Logo */}
        <Link to="/" className="flex items-center gap-2 font-bold text-gray-900 dark:text-white hover:opacity-80">
          <Zap className="h-5 w-5 text-blue-500" />
          <span>AgentFlow</span>
        </Link>

        {/* Nav links */}
        <nav className="flex items-center gap-2">
          <Link
            to="/"
            className="flex items-center gap-1.5 rounded-lg px-3 py-1.5 text-sm font-medium text-gray-700 dark:text-gray-200 hover:bg-gray-100 dark:hover:bg-gray-800 transition-colors"
          >
            <Plus className="h-4 w-4" />
            New Task
          </Link>
          <Link
            to="/history"
            className="flex items-center gap-1.5 rounded-lg px-3 py-1.5 text-sm font-medium text-gray-700 dark:text-gray-200 hover:bg-gray-100 dark:hover:bg-gray-800 transition-colors"
          >
            <History className="h-4 w-4" />
            History
          </Link>

          <div className="w-px h-5 bg-gray-200 dark:bg-gray-700 mx-1" />

          <button
            onClick={() => setSettingsOpen(true)}
            className="rounded-lg p-1.5 text-gray-500 dark:text-gray-400 hover:bg-gray-100 dark:hover:bg-gray-800 transition-colors"
            aria-label="Settings"
          >
            <Settings className="h-4 w-4" />
          </button>

          <button
            onClick={toggleDarkMode}
            className="rounded-lg p-1.5 text-gray-500 dark:text-gray-400 hover:bg-gray-100 dark:hover:bg-gray-800 transition-colors"
            aria-label="Toggle dark mode"
          >
            {darkMode ? <Sun className="h-4 w-4" /> : <Moon className="h-4 w-4" />}
          </button>
        </nav>
      </div>
    </header>
  );
}
