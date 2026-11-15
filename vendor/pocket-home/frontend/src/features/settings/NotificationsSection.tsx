import { useEffect, useState } from 'react';
import { disablePush, enablePush, getPushState, type PushState } from '../../lib/push';
import { useSession } from '../../data/session';
import { OFFLINE_HINT, useOnline } from '../../lib/online';
import {
  setTellPartnerWhenHome,
  setTellPartnerWhenSleeping,
  useSettings,
} from '../../lib/settings';

const COPY: Record<Exclude<PushState, 'off' | 'on'>, string> = {
  unavailable: 'Notifications are not set up on this server yet.',
  unsupported: "This browser can't show notifications.",
  'needs-install':
    'On iPhone, notifications only work in the installed app. Add Pocket Home to your home screen (see below), open it from there, then come back here.',
  denied:
    'Notifications are blocked for this app. Allow them in your device settings, then reopen this page.',
};

export function NotificationsSection({ onHistory }: { onHistory?: () => void }) {
  const online = useOnline((s) => s.online);
  const tellPartner = useSettings((s) => s.tellPartnerWhenHome);
  const tellSleeping = useSettings((s) => s.tellPartnerWhenSleeping);
  const partnerName = useSession(
    (s) => s.members.find((m) => m.id !== s.profile?.id)?.display_name,
  );
  const [state, setState] = useState<PushState | null>(null);
  const [busy, setBusy] = useState(false);
  const [msg, setMsg] = useState<string | null>(null);

  useEffect(() => {
    let live = true;
    void getPushState().then((s) => live && setState(s));
    return () => {
      live = false;
    };
  }, []);

  async function toggle() {
    setBusy(true);
    setMsg(null);
    try {
      if (state === 'on') await disablePush();
      else await enablePush();
    } catch (e) {
      setMsg(e instanceof Error ? e.message : 'Something went wrong.');
    }
    setState(await getPushState());
    setBusy(false);
  }

  const canToggle = state === 'on' || state === 'off';
  return (
    <section className="pixel-panel space-y-2 p-4 text-sm" aria-label="Notifications">
      <h2 className="font-pixel text-lg">Notifications</h2>
      {state && !canToggle && <p>{COPY[state]}</p>}
      {canToggle && (
        <>
          <p>
            Get a nudge when your partner posts their photo, and a reminder if you haven't posted
            yet today.
          </p>
          <button
            className="pixel-btn w-full"
            onClick={() => void toggle()}
            disabled={busy || !online}
            title={!online ? OFFLINE_HINT : undefined}
          >
            {state === 'on' ? 'Turn notifications off' : 'Turn notifications on'}
          </button>
          <p className="text-xs">
            Status: {state === 'on' ? 'on for this device' : 'off'}. iPhone delivery is best-effort.
          </p>
        </>
      )}
      <label className="flex min-h-11 items-center justify-between gap-3">
        <span>
          Tell {partnerName ?? 'my partner'} when I come home
          <span className="block text-xs opacity-80">
            A notification when you open the app and they are away, at most once an hour.
          </span>
        </span>
        <input
          type="checkbox"
          role="switch"
          checked={tellPartner}
          className="h-6 w-6 shrink-0 accent-berry-strong"
          onChange={(e) => setTellPartnerWhenHome(e.target.checked)}
        />
      </label>
      <label className="flex min-h-11 items-center justify-between gap-3">
        <span>
          Tell {partnerName ?? 'my partner'} when I go to bed
          <span className="block text-xs opacity-80">
            A goodnight notification when you go to sleep in a bed, at most once every few hours.
          </span>
        </span>
        <input
          type="checkbox"
          role="switch"
          checked={tellSleeping}
          className="h-6 w-6 shrink-0 accent-berry-strong"
          onChange={(e) => setTellPartnerWhenSleeping(e.target.checked)}
        />
      </label>
      {onHistory && (
        <button className="pixel-btn w-full" onClick={onHistory}>
          Notification history
        </button>
      )}
      {msg && (
        <p role="alert" className="text-berry-strong">
          {msg}
        </p>
      )}
    </section>
  );
}
