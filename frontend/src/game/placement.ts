import { ROOM_COLS, ROOM_ROWS, WALL_ROWS } from './config';
import { CATALOG_BY_KEY } from './catalog';
import { buildWalkGrid, isWalkable, type Tile } from './grid';
import { itemRotation, resolveItemPose } from './itemPose';
import type { Rotation } from './catalog';

export type PlacedItem = { id: string; key: string; x: number; y: number; rotation?: Rotation };
export type Candidate = { id?: string; key: string; x: number; y: number; rotation?: Rotation };
export type Verdict = { ok: true } | { ok: false; reason: string };

const rectsOverlap = (a: Tile & { w: number; h: number }, b: Tile & { w: number; h: number }) =>
  a.x < b.x + b.w && b.x < a.x + a.w && a.y < b.y + b.h && b.y < a.y + a.h;

/** The tiles an item covers at its saved turn. */
export function rectOf(p: { key: string; x: number; y: number; rotation?: Rotation }) {
  const def = CATALOG_BY_KEY[p.key];
  const fp = resolveItemPose(def, itemRotation(p)).footprint;
  return { x: p.x, y: p.y, w: fp.w, h: fp.h };
}

/** Tiles that avatars can't walk through (floor items that block walking). */
export function blockedTiles(items: PlacedItem[]): Tile[] {
  const out: Tile[] = [];
  for (const it of items) {
    const def = CATALOG_BY_KEY[it.key];
    if (def?.placement !== 'floor' || !def.blocksWalking) continue;
    const r = rectOf(it);
    for (let dy = 0; dy < r.h; dy++)
      for (let dx = 0; dx < r.w; dx++) out.push({ x: r.x + dx, y: r.y + dy });
  }
  return out;
}

/** True if every walkable floor tile can reach every other (no sealed-off pockets). */
export function floorIsConnected(grid: number[][]): boolean {
  let start: Tile | null = null;
  let total = 0;
  for (let y = 0; y < grid.length; y++)
    for (let x = 0; x < grid[0].length; x++)
      if (grid[y][x] === 0) {
        total++;
        start ??= { x, y };
      }
  if (!start) return true;
  const seen = new Set([`${start.x},${start.y}`]);
  const stack = [start];
  while (stack.length) {
    const t = stack.pop()!;
    for (const [dx, dy] of [
      [1, 0],
      [-1, 0],
      [0, 1],
      [0, -1],
    ]) {
      const nx = t.x + dx;
      const ny = t.y + dy;
      const k = `${nx},${ny}`;
      if (!seen.has(k) && isWalkable(grid, nx, ny)) {
        seen.add(k);
        stack.push({ x: nx, y: ny });
      }
    }
  }
  return seen.size === total;
}

/**
 * Can `cand` go there? Checks bounds, wall-vs-floor, overlaps, avatars standing there,
 * and that the floor stays connected so nobody can be trapped.
 * `items` are all currently placed items (the one being moved is excluded by id).
 */
export function validatePlacement(
  items: PlacedItem[],
  cand: Candidate,
  avatars: Tile[] = [],
): Verdict {
  const def = CATALOG_BY_KEY[cand.key];
  if (!def?.placement || !def.footprint) return { ok: false, reason: "This item can't be placed." };
  if (!Number.isInteger(cand.x) || !Number.isInteger(cand.y))
    return { ok: false, reason: 'Choose a whole tile.' };
  let rect: ReturnType<typeof rectOf>;
  try {
    rect = rectOf(cand);
  } catch {
    return { ok: false, reason: 'This furniture direction is unavailable.' };
  }
  const minY = def.placement === 'wall' ? 0 : WALL_ROWS;
  const maxY = def.placement === 'wall' ? WALL_ROWS : ROOM_ROWS;
  if (rect.x < 0 || rect.x + rect.w > ROOM_COLS || rect.y < minY || rect.y + rect.h > maxY) {
    return {
      ok: false,
      reason: def.placement === 'wall' ? 'Wall items go on the wall.' : 'Keep it on the floor.',
    };
  }

  const others = items.filter((i) => i.id !== cand.id);
  for (const o of others) {
    const od = CATALOG_BY_KEY[o.key];
    // Same layer can't overlap: floor with floor, wall with wall, rug with rug.
    if (od?.placement === def.placement && rectsOverlap(rect, rectOf(o))) {
      return { ok: false, reason: "That spot's taken." };
    }
  }

  if (def.placement === 'floor' && def.blocksWalking) {
    for (const a of avatars) {
      if (rectsOverlap(rect, { x: a.x, y: a.y, w: 1, h: 1 }))
        return { ok: false, reason: 'Someone is standing there.' };
    }
    const grid = buildWalkGrid(
      ROOM_COLS,
      ROOM_ROWS,
      WALL_ROWS,
      blockedTiles([
        ...others,
        { id: 'cand', key: cand.key, x: cand.x, y: cand.y, rotation: cand.rotation },
      ]),
    );
    if (!floorIsConnected(grid)) return { ok: false, reason: 'That would block the way.' };
  }
  return { ok: true };
}
