import { useAppStore } from '../store';

export function useToast() {
  const addToast = useAppStore((s) => s.addToast);
  return {
    toast: addToast,
    success: (msg: string) => addToast(msg, 'success'),
    error: (msg: string) => addToast(msg, 'error'),
    info: (msg: string) => addToast(msg, 'info'),
  };
}
