import { apiFetch } from './api';

export type NudgeGroup = 'Affection' | 'Support' | 'Through the day';

// Keep in step with `NUDGES` in backend/pocket_home/services/notify.py: the server owns the wording.
export const NUDGES = [
  { kind: 'thinking', label: 'Thinking of you', group: 'Affection' },
  { kind: 'miss', label: 'Miss you', group: 'Affection' },
  { kind: 'hug', label: 'Hug', group: 'Affection' },
  { kind: 'kiss', label: 'Kiss', group: 'Affection' },
  { kind: 'love', label: 'Love you', group: 'Affection' },
  { kind: 'cheer', label: "You've got this", group: 'Support' },
  { kind: 'water', label: 'Drink some water', group: 'Support' },
  { kind: 'photo', label: 'No photo yet?', group: 'Through the day' },
  { kind: 'morning', label: 'Good morning', group: 'Through the day' },
  { kind: 'night', label: 'Goodnight', group: 'Through the day' },
] as const;

export type NudgeKind = (typeof NUDGES)[number]['kind'];

export const NUDGE_GROUPS: NudgeGroup[] = ['Affection', 'Support', 'Through the day'];

const RECENT_KEY = 'pocket-home.recent-nudges';
const RECENT_MAX = 3;

/** The last few nudges this person sent, newest first. Only a convenience: storage may be unavailable. */
export function recentNudges(): NudgeKind[] {
  try {
    const raw: unknown = JSON.parse(localStorage.getItem(RECENT_KEY) ?? '[]');
    if (!Array.isArray(raw)) return [];
    return raw.filter((k): k is NudgeKind => NUDGES.some((n) => n.kind === k)).slice(0, RECENT_MAX);
  } catch {
    return [];
  }
}

export function rememberNudge(kind: NudgeKind): void {
  try {
    const next = [kind, ...recentNudges().filter((k) => k !== kind)].slice(0, RECENT_MAX);
    localStorage.setItem(RECENT_KEY, JSON.stringify(next));
  } catch {
    // Nothing to do: recents are optional.
  }
}

/** Pushes a preset nudge to the partner. Returns false if the server could not be reached or refused. */
export async function sendNudge(kind: NudgeKind): Promise<boolean> {
  try {
    const res = await apiFetch('/v1/nudge', {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({ kind }),
    });
    if (res.ok) rememberNudge(kind);
    return res.ok;
  } catch {
    return false;
  }
}
