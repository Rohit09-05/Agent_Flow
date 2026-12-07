/**
 * Zustand global store.
 * Keeps: dark mode toggle, settings drawer state, toast queue.
 * Run data lives in TanStack Query caches — not here.
 */

import { create } from 'zustand';
import { persist } from 'zustand/middleware';

export interface Toast {
  id: string;
  message: string;
  type: 'success' | 'error' | 'info';
}

interface AppState {
  darkMode: boolean;
  toggleDarkMode: () => void;

  settingsOpen: boolean;
  setSettingsOpen: (open: boolean) => void;

  toasts: Toast[];
  addToast: (message: string, type?: Toast['type']) => void;
  removeToast: (id: string) => void;
}

export const useAppStore = create<AppState>()(
  persist(
    (set) => ({
      darkMode: false,
      toggleDarkMode: () => set((s) => ({ darkMode: !s.darkMode })),

      settingsOpen: false,
      setSettingsOpen: (open) => set({ settingsOpen: open }),

      toasts: [],
      addToast: (message, type = 'info') =>
        set((s) => ({
          toasts: [
            ...s.toasts,
            { id: `${Date.now()}-${Math.random()}`, message, type },
          ],
        })),
      removeToast: (id) =>
        set((s) => ({ toasts: s.toasts.filter((t) => t.id !== id) })),
    }),
    { name: 'agentflow-settings', partialize: (s) => ({ darkMode: s.darkMode }) },
  ),
);
