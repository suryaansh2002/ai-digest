import { useMemo } from 'react';
import { create } from 'zustand';
import { CATALOG_BY_KEY } from '../game/catalog';
import { useSession } from './session';

/** The most favourites kept per account and house: a bound, not a limit anyone is expected to meet. */
export const MAX_FAVOURITES = 200;
const PREFIX = 'pocket.favourites.v1:';

/**
 * Favourite furniture and decor (#116): personal to the account, kept on this device in `localStorage` (a
 * convenience, not important data, like the other per-device preferences) under a key that includes the account
 * and the house. Another account on the same phone never sees them. Nothing here can fail loudly.
 */
export const scopeKey = (userId: string, houseId: string) => `${PREFIX}${userId}:${houseId}`;

/** Pieces that no longer exist in the catalogue are dropped, duplicates removed and the list bounded. */
export function cleanFavourites(value: unknown): string[] {
  if (!Array.isArray(value)) return [];
  const seen = new Set<string>();
  for (const item of value)
    if (typeof item === 'string' && CATALOG_BY_KEY[item] && seen.size < MAX_FAVOURITES)
      seen.add(item);
  return [...seen];
}

export function readFavourites(scope: string): string[] {
  try {
    return cleanFavourites(JSON.parse(localStorage.getItem(scope) ?? '[]'));
  } catch {
    return [];
  }
}
function writeFavourites(scope: string, keys: string[]) {
  try {
    localStorage.setItem(scope, JSON.stringify(keys));
  } catch {
    /* private window, full storage or blocked site data: the stars just last until the page closes */
  }
}

type State = { byScope: Record<string, string[]> };
export const useFavouriteStore = create<State>(() => ({ byScope: {} }));

/** Stars or unstars a piece. Returns false (and changes nothing) when the list is full. */
export function toggleFavourite(scope: string, key: string): boolean {
  if (!CATALOG_BY_KEY[key]) return false;
  const current = useFavouriteStore.getState().byScope[scope] ?? readFavourites(scope);
  const has = current.includes(key);
  if (!has && current.length >= MAX_FAVOURITES) return false;
  const next = has ? current.filter((k) => k !== key) : [...current, key];
  writeFavourites(scope, next);
  useFavouriteStore.setState((s) => ({ byScope: { ...s.byScope, [scope]: next } }));
  return true;
}

/** Test helper: forget what is held in memory (the saved copy is untouched). */
export function resetFavouriteMemory() {
  useFavouriteStore.setState({ byScope: {} });
}

/** The signed-in account's favourites for this house, and a way to change them. */
export function useFavourites() {
  const userId = useSession((s) => s.profile?.id);
  const houseId = useSession((s) => s.room?.id);
  const scope = userId && houseId ? scopeKey(userId, houseId) : null;
  const held = useFavouriteStore((s) => (scope ? s.byScope[scope] : undefined));
  const keys = useMemo(() => held ?? (scope ? readFavourites(scope) : []), [held, scope]);
  const set = useMemo(() => new Set(keys), [keys]);
  return {
    favourites: set,
    toggle: (key: string) => (scope ? toggleFavourite(scope, key) : false),
    available: scope !== null,
  };
}
