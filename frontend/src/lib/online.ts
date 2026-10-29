import { create } from 'zustand';

/** Whether the browser thinks it has a connection. Actions that need the network are disabled when false. */
export const useOnline = create<{ online: boolean }>(() => ({ online: typeof navigator === 'undefined' ? true : navigator.onLine }));

if (typeof window !== 'undefined') {
  window.addEventListener('online', () => useOnline.setState({ online: true }));
  window.addEventListener('offline', () => useOnline.setState({ online: false }));
}

export const OFFLINE_HINT = "You're offline";
