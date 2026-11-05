import type { Item } from '../data/items';
import type { Verdict } from './placement';

let guard: ((item: Item) => Verdict) | null = null;
/** The live scene owns avatar positions; a UI save must use the same geometry as its ghost. */
export function registerPlacementGuard(check: (item: Item) => Verdict): () => void {
  guard = check;
  return () => {
    if (guard === check) guard = null;
  };
}
export function checkPlacement(item: Item): Verdict {
  return guard?.(item) ?? { ok: false, reason: 'Wait for the room to finish loading.' };
}
