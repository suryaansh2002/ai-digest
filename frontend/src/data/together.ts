import { create } from 'zustand';
import { useSettings } from '../lib/settings';
import { useOnline } from '../lib/online';
import { furnitureGeometry } from '../game/furnitureSpots';
import {
  cosyResult,
  restingNow,
  togetherNow,
  type ActionOf,
  type CosyResult,
  type Resting,
  type Together,
} from '../game/together';
import { apiFetch } from './api';
import { useFurniturePoses } from './furniturePoses';
import { useItems } from './items';
import { useSession } from './session';
import { supabase } from './supabase';

/** How long the two of you stay on the same piece before a cosy-time reward is claimed. */
export const COSY_MS = 30_000;
/** If the server says that came too soon (its own spacing is a little longer), ask again shortly. */
export const COSY_RETRY_MS = 5_000;

/** Development builds only: lets a browser test shorten the wait. Production always uses COSY_MS. */
function cosyMs(): number {
  if (!import.meta.env.DEV || typeof window === 'undefined') return COSY_MS;
  const override = (window as unknown as { __POCKET_COSY_MS__?: unknown }).__POCKET_COSY_MS__;
  return typeof override === 'number' && override > 0 ? override : COSY_MS;
}

/** What I am doing on furniture right now, and whether my partner is on the very same piece (see game/together). */
export const useTogether = create<{ resting: Resting | null; together: Together | null }>(() => ({
  resting: null,
  together: null,
}));

/** Asks the server for one cosy-time reward. Null if it could not be asked or the answer made no sense. */
export async function claimCosyTime(house: string): Promise<CosyResult | null> {
  try {
    const { data, error } = await supabase.rpc('claim_cosy_time', { p_room: house });
    return error ? null : cosyResult(data);
  } catch {
    return null;
  }
}

/** Asks the server to tell my partner I went to bed. Never throws: this must not disturb anything else. */
export async function announceAsleep(): Promise<void> {
  try {
    await apiFetch('/v1/presence/asleep', { method: 'POST' });
  } catch {
    /* offline or the server is asleep: the partner simply isn't told this time */
  }
}

const actionOf: ActionOf = (itemId, placement) => {
  const item = useItems.getState().items.find((candidate) => candidate.id === itemId);
  const geometry = item ? furnitureGeometry(item) : null;
  return geometry && geometry.fingerprint === placement ? geometry.action : null;
};
const sameResting = (a: Resting | null, b: Resting | null) =>
  a === b || (!!a && !!b && a.item === b.item && a.kind === b.kind && a.area === b.area);
const sameTogether = (a: Together | null, b: Together | null) =>
  a === b || (!!a && !!b && sameResting(a, b) && a.partner === b.partner);

/**
 * Follows my own and my partner's settled seats and beds for one house connection:
 * - publishes whether I am resting and whether we are together (hearts, the sleep screen read this);
 * - once we have stayed together for a while, claims the capped cosy-time reward from the server (which decides
 *   everything: the amount, the daily cap and the spacing; this only asks politely, and stops for the day when told
 *   the day's allowance is used up);
 * - when I go to sleep, asks the server to send the goodnight notification, if I have not turned it off.
 * Returns a function that stops it.
 */
export function startTogether(options: {
  user: string;
  house: string;
  current: () => boolean;
}): () => void {
  let stopped = false;
  let timer: ReturnType<typeof setTimeout> | undefined;
  let inFlight = false;
  let togetherKey: string | null = null;
  let previous: Resting | null = null;
  let exhaustedOn: string | null = null;
  const today = () => new Date().toDateString();
  const alive = () => !stopped && options.current();
  const clear = () => {
    clearTimeout(timer);
    timer = undefined;
  };
  const schedule = (ms: number) => {
    clear();
    timer = setTimeout(() => void attempt(), ms);
  };

  async function attempt() {
    timer = undefined;
    if (!alive() || !useTogether.getState().together || inFlight) return;
    if (!useOnline.getState().online) return schedule(cosyMs());
    inFlight = true;
    const result = await claimCosyTime(options.house).finally(() => {
      inFlight = false;
    });
    if (!alive()) return;
    if (result?.paid && result.coins !== undefined) {
      const coins = result.coins;
      useSession.setState((s) =>
        s.room && s.room.id === options.house ? { room: { ...s.room, coins } } : s,
      );
    }
    if (result && (result.reason === 'daily_cap' || result.reason === 'no_partner')) {
      exhaustedOn = today();
      return;
    }
    if (useTogether.getState().together)
      schedule(result?.reason === 'too_soon' ? COSY_RETRY_MS : cosyMs());
  }

  function evaluate() {
    if (!alive()) return;
    const claims = useFurniturePoses.getState().claims;
    const resting = restingNow(claims, options.user, actionOf);
    const together = togetherNow(claims, options.user, actionOf);
    const shown = useTogether.getState();
    if (!sameResting(shown.resting, resting) || !sameTogether(shown.together, together))
      useTogether.setState({ resting, together });
    if (
      resting?.kind === 'sleep' &&
      previous?.kind !== 'sleep' &&
      useSettings.getState().tellPartnerWhenSleeping &&
      useOnline.getState().online &&
      useSession.getState().members.length > 1
    )
      void announceAsleep();
    previous = resting;
    const key = together ? `${together.item}:${together.partner}` : null;
    if (key !== togetherKey) {
      togetherKey = key;
      clear();
      if (together && exhaustedOn !== today()) schedule(cosyMs());
    }
  }

  const offPoses = useFurniturePoses.subscribe(evaluate);
  const offItems = useItems.subscribe(evaluate);
  evaluate();
  return () => {
    if (stopped) return;
    stopped = true;
    clear();
    offPoses();
    offItems();
    useTogether.setState({ resting: null, together: null });
  };
}
