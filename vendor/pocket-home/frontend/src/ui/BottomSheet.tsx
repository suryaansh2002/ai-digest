import type { ReactNode } from 'react';
import { resetAudioScope } from '../lib/sound';

/** Slides up from the bottom of its (relative) parent. Tap the dim area or the close button to dismiss. */
export function BottomSheet({
  open,
  title,
  onClose,
  children,
}: {
  open: boolean;
  title: string;
  onClose: () => void;
  children: ReactNode;
}) {
  if (!open) return null;
  // Dismissal invalidates work from this sheet immediately. Successful actions may close
  // their own sheet after sounding; do not cancel that confirmation on a generic rerender.
  const dismiss = () => {
    resetAudioScope();
    onClose();
  };
  return (
    <div
      className="absolute inset-0 z-30 flex items-end"
      role="dialog"
      aria-modal="true"
      aria-label={title}
    >
      <button className="absolute inset-0 bg-dusk/60" aria-label="Close" onClick={dismiss} />
      <div
        className="pixel-panel relative max-h-[70%] w-full overflow-y-auto p-4"
        style={{ paddingBottom: 'calc(env(safe-area-inset-bottom) + 16px)' }}
      >
        <div className="mb-3 flex items-center justify-between">
          <h2 className="font-pixel text-xl">{title}</h2>
          <button className="pixel-btn" onClick={dismiss}>
            Close
          </button>
        </div>
        {children}
      </div>
    </div>
  );
}
