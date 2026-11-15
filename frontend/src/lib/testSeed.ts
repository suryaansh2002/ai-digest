/**
 * Browser tests can fix the pet simulation's randomness so a pet does not decide to nap or play at a different
 * moment on every run. Only the development server (where the browser tests run) honours it: a production build
 * always uses Math.random, whatever is on the page.
 */
export function mulberry32(seed: number): () => number {
  let state = seed >>> 0;
  return () => {
    state = (state + 0x6d2b79f5) >>> 0;
    let t = state;
    t = Math.imul(t ^ (t >>> 15), t | 1);
    t ^= t + Math.imul(t ^ (t >>> 7), t | 61);
    return ((t ^ (t >>> 14)) >>> 0) / 4294967296;
  };
}

export function sceneRandom(
  seed: unknown = (globalThis as { __POCKET_SEED__?: unknown }).__POCKET_SEED__,
  development: boolean = import.meta.env.DEV,
): () => number {
  return development && typeof seed === 'number' && Number.isFinite(seed)
    ? mulberry32(seed)
    : Math.random;
}
