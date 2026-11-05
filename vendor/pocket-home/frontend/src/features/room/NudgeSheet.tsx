import { useMemo, useState } from 'react';
import { NUDGE_GROUPS, NUDGES, recentNudges, sendNudge, type NudgeKind } from '../../data/nudge';
import { useOnline } from '../../lib/online';
import { beginInteraction } from '../../lib/interaction';
import { BottomSheet } from '../../ui/BottomSheet';
import { toast } from '../decorate/editStore';
import { NudgeIcon } from './NudgeIcon';

/** A small menu of preset nudges that push to your partner. Needs the server; the rest of the room doesn't. */
export function NudgeSheet({
  open,
  onClose,
  partnerName,
}: {
  open: boolean;
  onClose: () => void;
  partnerName?: string;
}) {
  const online = useOnline((s) => s.online);
  const [sending, setSending] = useState(false);
  // Read when the sheet opens, so what you just sent shows up the next time.
  const recent = useMemo(() => (open ? recentNudges() : []), [open]);

  async function send(kind: NudgeKind) {
    if (sending || !useOnline.getState().online) return;
    setSending(true);
    const sound = beginInteraction();
    const ok = await sendNudge(kind);
    setSending(false);
    sound(ok ? 'nudge.send' : 'action.reject');
    if (ok) {
      onClose();
      toast(`Sent to ${partnerName ?? 'your partner'}`);
    } else {
      toast("Couldn't send that. Try again in a moment.");
    }
  }

  return (
    <BottomSheet open={open} title={`Nudge ${partnerName ?? 'your partner'}`} onClose={onClose}>
      <div className="grid gap-3">
        {recent.length > 0 && (
          <Section title="Recent" kinds={recent} disabled={sending || !online} onSend={send} />
        )}
        {NUDGE_GROUPS.map((group) => (
          <Section
            key={group}
            title={group}
            kinds={NUDGES.filter((n) => n.group === group).map((n) => n.kind)}
            disabled={sending || !online}
            onSend={send}
          />
        ))}
      </div>
      <p className="mt-3 text-xs opacity-70">
        They get a notification if they have turned notifications on.
      </p>
    </BottomSheet>
  );
}

function Section({
  title,
  kinds,
  disabled,
  onSend,
}: {
  title: string;
  kinds: readonly NudgeKind[];
  disabled: boolean;
  onSend: (kind: NudgeKind) => void;
}) {
  return (
    <section aria-label={title}>
      <h3 className="mb-1 font-pixel text-sm">{title}</h3>
      <ul className="grid grid-cols-2 gap-2">
        {kinds.map((kind) => {
          const nudge = NUDGES.find((n) => n.kind === kind)!;
          return (
            <li key={kind}>
              <button
                className="pixel-btn flex min-h-14 w-full items-center justify-center gap-2"
                disabled={disabled}
                onClick={() => onSend(kind)}
              >
                <NudgeIcon kind={kind} />
                <span>{nudge.label}</span>
              </button>
            </li>
          );
        })}
      </ul>
    </section>
  );
}
