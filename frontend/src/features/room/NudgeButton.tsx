import { useState } from 'react';
import { NUDGES, sendNudge, type NudgeKind } from '../../data/nudge';
import { useOnline } from '../../lib/online';
import { playSound } from '../../lib/sound';
import { BottomSheet } from '../../ui/BottomSheet';
import { toast } from '../decorate/editStore';

/** A small menu of preset nudges that push to your partner. Needs the server; the rest of the room doesn't. */
export function NudgeButton({ partnerName }: { partnerName?: string }) {
  const online = useOnline((s) => s.online);
  const [open, setOpen] = useState(false);
  const [sending, setSending] = useState(false);

  async function send(kind: NudgeKind) {
    if (sending || !useOnline.getState().online) return;
    setSending(true);
    const ok = await sendNudge(kind);
    setSending(false);
    playSound(ok ? 'pop' : 'error');
    if (ok) {
      setOpen(false);
      toast(`Sent to ${partnerName ?? 'your partner'}`);
    } else {
      toast("Couldn't send that. Try again in a moment.");
    }
  }

  return (
    <>
      <button
        className="pixel-btn absolute bottom-3 left-3 z-10"
        disabled={!online}
        title={online ? undefined : "You're offline"}
        onClick={() => setOpen(true)}
      >
        Nudge
      </button>
      <BottomSheet open={open} title={`Nudge ${partnerName ?? 'your partner'}`} onClose={() => setOpen(false)}>
        <ul className="grid grid-cols-2 gap-2">
          {NUDGES.map((n) => (
            <li key={n.kind}>
              <button className="pixel-btn w-full" disabled={sending || !online} onClick={() => void send(n.kind)}>
                {n.label}
              </button>
            </li>
          ))}
        </ul>
        <p className="mt-3 text-xs opacity-70">They get a notification if they have turned notifications on.</p>
      </BottomSheet>
    </>
  );
}
