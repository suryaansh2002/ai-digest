import { NUDGES, type NudgeKind } from './nudge';
import { supabase } from './supabase';

export type HistoryStatus = 'sent' | 'failed' | 'no_subscription';

/** A row of notification_history (migration 0022): what was sent to whom, in words. */
export type HistoryRow = {
  id: string;
  created_at: string;
  recipient_id: string;
  sender_id: string | null;
  kind: string;
  key: string | null;
  title: string;
  body: string;
  status: HistoryStatus;
};

export const HISTORY_PAGE = 30;

/** One page of history, newest first. Only rows the person sent or received can be read (row-level security). */
export async function loadHistory(before?: string): Promise<HistoryRow[]> {
  let query = supabase
    .from('notification_history')
    .select('id,created_at,recipient_id,sender_id,kind,key,title,body,status')
    .order('created_at', { ascending: false })
    .limit(HISTORY_PAGE);
  if (before) query = query.lt('created_at', before);
  const { data, error } = await query;
  if (error) throw error;
  return (data ?? []) as HistoryRow[];
}

export type HistoryEntry = {
  id: string;
  at: string;
  direction: 'sent' | 'received';
  /** A nudge shows its pixel icon; anything else shows this small symbol. */
  nudge: NudgeKind | null;
  symbol: string;
  /** What kind of message, as a short label ("Nudge", "Photo", "Reminder"...). */
  label: string;
  heading: string;
  /** Who it went to or came from, and what happened to it. */
  detail: string;
  note: string | null;
  problem: boolean;
};

const KINDS: Record<string, { label: string; symbol: string }> = {
  nudge: { label: 'Nudge', symbol: '💌' },
  'quest-posted': { label: 'Photo', symbol: '📷' },
  'daily-reminder': { label: 'Reminder', symbol: '⏰' },
  'pet-hungry': { label: 'Pet', symbol: '🍖' },
  fun: { label: 'Surprise', symbol: '✨' },
  'game-turn': { label: 'Game', symbol: '🎲' },
};

const isNudgeKind = (key: string | null): key is NudgeKind => NUDGES.some((n) => n.kind === key);

/** Turns a stored row into what the screen says, from the point of view of `me`. */
export function describeHistory(row: HistoryRow, me: string, partnerName: string): HistoryEntry {
  const sent = row.sender_id === me;
  const kind = KINDS[row.kind] ?? { label: 'Message', symbol: '🔔' };
  const nudge = row.kind === 'nudge' && isNudgeKind(row.key) ? row.key : null;
  const label = nudge ? NUDGES.find((n) => n.kind === nudge)!.label : null;
  const base = { id: row.id, at: row.created_at, nudge, symbol: kind.symbol, label: kind.label };
  if (!sent) {
    // Something that came to you: the message itself is the heading.
    const from = row.sender_id ? partnerName : 'Pocket Home';
    return {
      ...base,
      direction: 'received',
      heading: row.kind === 'nudge' || !row.title ? row.body : row.title,
      detail: row.kind === 'nudge' || !row.title ? `From ${from}` : `${row.body} · From ${from}`,
      note: null,
      problem: false,
    };
  }
  const note =
    row.status === 'sent'
      ? 'Delivered to their phone'
      : row.status === 'no_subscription'
        ? `${partnerName} has notifications off, so it didn't buzz. They can still see it here.`
        : "Couldn't be delivered to their phone. They can still see it here.";
  return {
    ...base,
    direction: 'sent',
    heading: label ? `You sent “${label}”` : `You sent a ${kind.label.toLowerCase()} message`,
    detail: `To ${partnerName}`,
    note,
    problem: row.status !== 'sent',
  };
}

/** Groups entries by the day (in the house's time zone), keeping their order. */
export function groupByDay(
  entries: HistoryEntry[],
  dayOf: (iso: string) => string,
): { day: string; entries: HistoryEntry[] }[] {
  const groups: { day: string; entries: HistoryEntry[] }[] = [];
  for (const entry of entries) {
    const day = dayOf(entry.at);
    const last = groups[groups.length - 1];
    if (last && last.day === day) last.entries.push(entry);
    else groups.push({ day, entries: [entry] });
  }
  return groups;
}
