import { useEffect, useRef } from 'react';
import { resetAudioFeedback } from '../../lib/sound';

/** Keep keyboard focus within this room-list visit and return it on dismissal. */
export function useRoomDialog(onClose: () => void) {
  const dialog = useRef<HTMLDivElement>(null);
  useEffect(() => {
    const panel = dialog.current;
    if (!panel) return;
    const previous = document.activeElement;
    panel.querySelector<HTMLElement>('[data-sheet-close]')?.focus();
    const onKey = (event: KeyboardEvent) => {
      if (event.key === 'Escape') {
        event.preventDefault();
        resetAudioFeedback();
        onClose();
        return;
      }
      if (event.key !== 'Tab') return;
      const buttons = [
        ...panel.querySelectorAll<HTMLElement>(
          'button:not(:disabled), input:not(:disabled), select:not(:disabled), textarea:not(:disabled), [tabindex="0"]',
        ),
      ].filter((element) => element.tabIndex >= 0);
      const first = buttons[0],
        last = buttons.at(-1);
      if (!first || !last) return;
      if (
        !panel.contains(document.activeElement) ||
        (event.shiftKey ? document.activeElement === first : document.activeElement === last)
      ) {
        event.preventDefault();
        (event.shiftKey ? last : first).focus();
      }
    };
    // Rename/Add replace the focused button. Catch the next Tab even if the
    // browser temporarily returned focus to body when that control disappeared.
    document.addEventListener('keydown', onKey);
    return () => {
      document.removeEventListener('keydown', onKey);
      if (previous instanceof HTMLElement && previous.isConnected) previous.focus();
    };
  }, [onClose]);
  return dialog;
}
