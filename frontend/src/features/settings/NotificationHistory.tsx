import { useEffect, useMemo, useState } from 'react';
import { useSession } from '../../data/session';
import {
  HISTORY_PAGE,
  describeHistory,
  groupByDay,
  loadHistory,
  type HistoryRow,
} from '../../data/notificationHistory';
import { dateInTz, dayLabel } from '../../lib/date';
import { OFFLINE_HINT, useOnline } from '../../lib/online';
import { NudgeIcon } from '../room/NudgeIcon';

/** Every nudge and notification you sent or received, newest first and grouped by day. */
export function NotificationHistory({ onClose }: { onClose: () => void }) {
  const { profile, room, members } = useSession();
  const online = useOnline((s) => s.online);
  const [rows, setRows] = useState<HistoryRow[]>([]);
  const [state, setState] = useState<'loading' | 'ready' | 'error'>('loading');
  const [more, setMore] = useState(false);
  const [loadingMore, setLoadingMore] = useState(false);

  const [attempt, setAttempt] = useState(0);
  useEffect(() => {
    let live = true;
    loadHistory().then(
      (first) => {
        if (!live) return;
        setRows(first);
        setMore(first.length === HISTORY_PAGE);
        setState('ready');
      },
      () => live && setState('error'),
    );
    return () => {
      live = false;
    };
  }, [attempt]);

  async function showOlder() {
    if (!rows.length || loadingMore) return;
    setLoadingMore(true);
    try {
      const older = await loadHistory(rows[rows.length - 1].created_at);
      setRows((current) => [
        ...current,
        ...older.filter((o) => !current.some((c) => c.id === o.id)),
      ]);
      setMore(older.length === HISTORY_PAGE);
    } catch {
      setState('error');
    } finally {
      setLoadingMore(false);
    }
  }

  const me = profile?.id ?? '';
  const partnerName = members.find((m) => m.id !== me)?.display_name ?? 'your partner';
  const tz = room?.timezone ?? 'UTC';
  const groups = useMemo(
    () =>
      groupByDay(
        rows.map((row) => describeHistory(row, me, partnerName)),
        (iso) => dateInTz(tz, new Date(iso)),
      ),
    [rows, me, partnerName, tz],
  );
  const today = dateInTz(tz);

  return (
    <div
      className="h-full overflow-y-auto p-4"
      style={{
        paddingTop: 'calc(env(safe-area-inset-top) + 16px)',
        paddingBottom: 'calc(env(safe-area-inset-bottom) + 16px)',
      }}
    >
      <div className="mx-auto max-w-2xl space-y-3">
        <div className="flex items-center justify-between">
          <h1 className="font-pixel text-xl">Notification history</h1>
          <button className="pixel-btn" onClick={onClose}>
            Back
          </button>
        </div>
        <p className="text-sm">
          Nudges and notifications you sent or received. Your photos are never in them, only the
          words.
        </p>

        {state === 'loading' && (
          <p role="status" className="pixel-panel p-4 text-sm">
            Loading your history…
          </p>
        )}
        {state === 'error' && (
          <div role="alert" className="pixel-panel space-y-2 p-4 text-sm">
            <p>
              {online ? "Couldn't load your history." : 'You are offline, so history cannot load.'}
            </p>
            <button
              className="pixel-btn"
              onClick={() => {
                setState('loading');
                setAttempt((n) => n + 1);
              }}
              disabled={!online}
              title={!online ? OFFLINE_HINT : undefined}
            >
              Try again
            </button>
          </div>
        )}
        {state === 'ready' && rows.length === 0 && (
          <div className="pixel-panel space-y-1 p-4 text-sm">
            <p className="font-pixel text-base">Nothing here yet</p>
            <p>
              Send {partnerName} a nudge from the Room tab, and messages like “{partnerName} posted
              today’s photo” will show up here too.
            </p>
          </div>
        )}

        {state !== 'loading' &&
          groups.map((group) => (
            <section key={group.day} aria-label={dayLabel(group.day, today)} className="space-y-2">
              <h2 className="font-pixel text-sm opacity-70">{dayLabel(group.day, today)}</h2>
              <ul className="space-y-2">
                {group.entries.map((entry) => (
                  <li
                    key={entry.id}
                    className={`pixel-panel flex gap-3 p-3 text-sm ${
                      entry.direction === 'sent'
                        ? 'border-l-8 border-l-berry'
                        : 'border-l-8 border-l-sky'
                    }`}
                  >
                    <span
                      className="flex h-8 w-8 shrink-0 items-center justify-center text-xl"
                      aria-hidden
                    >
                      {entry.nudge ? <NudgeIcon kind={entry.nudge} /> : entry.symbol}
                    </span>
                    <div className="min-w-0 flex-1 space-y-0.5">
                      <p className="flex flex-wrap items-baseline justify-between gap-x-2">
                        <span className="font-pixel text-xs uppercase opacity-70">
                          {entry.direction === 'sent' ? 'Sent' : 'Received'} · {entry.label}
                        </span>
                        <time dateTime={entry.at} className="text-xs opacity-70">
                          {new Date(entry.at).toLocaleTimeString([], {
                            hour: 'numeric',
                            minute: '2-digit',
                            timeZone: tz,
                          })}
                        </time>
                      </p>
                      <p className="font-semibold">{entry.heading}</p>
                      <p className="text-xs opacity-80">{entry.detail}</p>
                      {entry.note && (
                        <p
                          className={`text-xs ${entry.problem ? 'text-berry-strong' : 'opacity-80'}`}
                        >
                          {entry.note}
                        </p>
                      )}
                    </div>
                  </li>
                ))}
              </ul>
            </section>
          ))}

        {state === 'ready' && more && (
          <button
            className="pixel-btn w-full"
            onClick={() => void showOlder()}
            disabled={loadingMore || !online}
            title={!online ? OFFLINE_HINT : undefined}
          >
            {loadingMore ? 'Loading…' : 'Show older'}
          </button>
        )}
      </div>
    </div>
  );
}
