import { useRegisterSW } from 'virtual:pwa-register/react';

export function UpdateBanner() {
  const {
    needRefresh: [needRefresh],
    updateServiceWorker,
  } = useRegisterSW();
  if (!needRefresh) return null;
  return (
    <button
      className="pixel-btn fixed left-1/2 z-50 -translate-x-1/2"
      style={{ top: 'calc(env(safe-area-inset-top) + 8px)' }}
      onClick={() => updateServiceWorker(true)}
    >
      Update available. Tap to refresh.
    </button>
  );
}
