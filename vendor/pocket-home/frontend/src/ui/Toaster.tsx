import { useToast } from '../features/decorate/editStore';

/** One global toast, shown at the top of the screen below the status bar. */
export function Toaster() {
  const message = useToast((s) => s.message);
  if (!message) return null;
  return (
    <p
      className="pixel-panel pointer-events-none fixed left-1/2 z-[60] max-w-[90%] -translate-x-1/2 px-3 py-2 text-sm"
      style={{ top: 'calc(env(safe-area-inset-top) + 56px)' }}
      role="status"
    >
      {message}
    </p>
  );
}
