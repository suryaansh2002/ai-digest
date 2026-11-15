import type { ReactNode, Ref } from 'react';
import { resetAudioFeedback } from '../lib/sound';

/** Slides up from the bottom of its (relative) parent. Tap the dim area or the close button to dismiss. */
export function BottomSheet({
  open,
  title,
  onClose,
  children,
  containerRef,
  maxHeight,
  preserveFurniture = false,
}: {
  open: boolean;
  title: string;
  onClose: () => void;
  children: ReactNode;
  containerRef?: Ref<HTMLDivElement>;
  maxHeight?: string;
  preserveFurniture?: boolean;
}) {
  if (!open) return null;
  // Cancel this sheet's short feedback; explicit music belongs to the room lifecycle.
  const dismiss = () => {
    resetAudioFeedback();
    onClose();
  };
  return (
    <div
      ref={containerRef}
      className="absolute inset-0 z-30 flex items-end"
      role="dialog"
      aria-modal="true"
      aria-label={title}
      data-preserve-furniture={preserveFurniture ? '' : undefined}
    >
      <button
        className="absolute inset-0 bg-dusk/60"
        aria-label="Close"
        tabIndex={-1}
        onClick={dismiss}
      />
      <div
        className="pixel-panel relative max-h-[70%] w-full overflow-y-auto p-4"
        style={{ paddingBottom: 'calc(env(safe-area-inset-bottom) + 16px)', maxHeight }}
      >
        <div className="mb-3 flex items-center justify-between">
          <h2 className="font-pixel text-xl">{title}</h2>
          <button className="pixel-btn" data-sheet-close onClick={dismiss}>
            Close
          </button>
        </div>
        {children}
      </div>
    </div>
  );
}
