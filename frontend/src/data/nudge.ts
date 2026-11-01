import { apiFetch } from './api';

export const NUDGES = [
  { kind: 'thinking', label: 'Thinking of you' },
  { kind: 'miss', label: 'Miss you' },
  { kind: 'hug', label: 'Sending a hug' },
  { kind: 'cheer', label: "You've got this" },
] as const;

export type NudgeKind = (typeof NUDGES)[number]['kind'];

/** Pushes a preset nudge to the partner. Returns false if the server could not be reached or refused. */
export async function sendNudge(kind: NudgeKind): Promise<boolean> {
  try {
    const res = await apiFetch('/v1/nudge', {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({ kind }),
    });
    return res.ok;
  } catch {
    return false;
  }
}
