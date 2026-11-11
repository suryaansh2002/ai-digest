import { useSettings } from '../lib/settings';
import { useOnline } from '../lib/online';
import { apiFetch } from './api';
import { useAreas } from './areas';
import { useLive } from './live';
import { useSession } from './session';

/** Presence takes a moment to sync after connecting; check again after this long before saying anything. */
export const ARRIVAL_DELAY_MS = 4000;
/** This tab tries at most this often. The server's one-hour cooldown is the real limit. */
export const ARRIVAL_MIN_GAP_MS = 10 * 60 * 1000;

let lastAttempt = Number.NEGATIVE_INFINITY;

/** Test helper: forget the last attempt. */
export function resetArrival() {
  lastAttempt = Number.NEGATIVE_INFINITY;
}

/** Asks the server to tell my partner I am here. Never throws: this must not disturb anything else. */
export async function announceArrival(areaId: string | null): Promise<void> {
  try {
    await apiFetch('/v1/presence/arrived', {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify(areaId ? { area_id: areaId } : {}),
    });
  } catch {
    /* offline or the server is asleep: the partner simply isn't told this time */
  }
}

/**
 * Schedules the arrival check for just after a connection. When it fires it says nothing unless I am still
 * here, the page is visible, I have not turned this off, I am online, I have a partner, that partner is not
 * online, and this tab has not tried in the last ten minutes. Returns a function that cancels it.
 */
export function scheduleArrival(
  isCurrent: () => boolean,
  now: () => number = Date.now,
): () => void {
  const timer = setTimeout(() => {
    if (!isCurrent()) return;
    if (!useSettings.getState().tellPartnerWhenHome) return;
    if (typeof document !== 'undefined' && document.visibilityState !== 'visible') return;
    if (!useOnline.getState().online) return;
    if (useSession.getState().members.length < 2) return; // nobody to tell yet
    if (useLive.getState().partner) return; // they are already here
    const at = now();
    if (at - lastAttempt < ARRIVAL_MIN_GAP_MS) return;
    lastAttempt = at;
    void announceArrival(useAreas.getState().activeAreaId);
  }, ARRIVAL_DELAY_MS);
  return () => clearTimeout(timer);
}
