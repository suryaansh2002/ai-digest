import type { ReactNode } from 'react';
import { playInteractionSound } from '../../lib/sound';

/** One icon-over-label action in the room dock and the Edit toolbar. */
export function DockButton({
  icon,
  label,
  name,
  disabled,
  title,
  onClick,
  silent,
}: {
  icon: ReactNode;
  label: string;
  name: string;
  disabled?: boolean;
  title?: string;
  onClick: () => void;
  /** The action plays its own sound (or none): skip the generic panel click. */
  silent?: boolean;
}) {
  return (
    <button
      className="dock-btn"
      aria-label={name}
      disabled={disabled}
      title={title}
      onClick={() => {
        onClick();
        if (!silent) playInteractionSound('panel.change');
      }}
    >
      <span className="dock-icon" aria-hidden>
        {icon}
      </span>
      <span aria-hidden>{label}</span>
    </button>
  );
}
