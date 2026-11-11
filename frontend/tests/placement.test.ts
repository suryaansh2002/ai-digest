import { describe, expect, it } from 'vitest';
import { CATALOG, CATALOG_BY_KEY } from '../src/game/catalog';
import { ROOM_ROWS, WALL_ROWS } from '../src/game/config';
import { itemSheet } from '../src/game/itemSheets';
import { buildWalkGrid } from '../src/game/grid';
import {
  blockedTiles,
  floorIsConnected,
  validatePlacement,
  type PlacedItem,
} from '../src/game/placement';

const item = (id: string, key: string, x: number, y: number): PlacedItem => ({ id, key, x, y });

describe('catalog', () => {
  it('has unique keys and sensible placeables', () => {
    expect(new Set(CATALOG.map((c) => c.key)).size).toBe(CATALOG.length);
    for (const c of CATALOG.filter((c) => c.placement)) {
      expect(c.footprint, c.key).toBeTruthy();
      expect(c.sprite, c.key).toBeTruthy();
      expect(c.footprint!.w).toBeGreaterThan(0);
      expect(c.footprint!.h).toBeGreaterThan(0);
      expect(c.blocksWalking === true, c.key).toBe(c.placement === 'floor');
    }
  });
  it('keeps sprites inside their own image sheet', () => {
    for (const c of CATALOG.filter((c) => c.sprite)) {
      const s = c.sprite!;
      const sheet = itemSheet(c);
      expect(s.x, c.key).toBeGreaterThanOrEqual(0);
      expect(s.y, c.key).toBeGreaterThanOrEqual(0);
      expect(s.x + s.w, c.key).toBeLessThanOrEqual(sheet.width);
      expect(s.y + s.h, c.key).toBeLessThanOrEqual(sheet.height);
    }
  });
  it('starter pieces are valid, do not overlap, and are for sale in the Shop (free only in a new house)', () => {
    const starters = CATALOG.filter((c) => c.starter);
    expect(starters.length).toBeGreaterThan(0);
    const placed: PlacedItem[] = [];
    for (const c of starters) {
      expect(c.price).toBeGreaterThan(0);
      expect(c.purchasable, c.key).toBe(true);
      const cand = { id: c.key, key: c.key, x: c.starter!.x, y: c.starter!.y };
      expect(validatePlacement(placed, cand), c.key).toEqual({ ok: true });
      placed.push(item(c.key, c.key, cand.x, cand.y));
    }
  });
  it('food has a fullness value', () => {
    for (const c of CATALOG.filter((c) => c.kind === 'food'))
      expect(c.foodValue).toBeGreaterThan(0);
  });
});

describe('placement rules', () => {
  it('rejects out of bounds and wrong zone', () => {
    expect(validatePlacement([], { key: 'sofa_cream', x: 14, y: 5 }).ok).toBe(false); // runs off the right edge
    expect(validatePlacement([], { key: 'sofa_cream', x: 0, y: ROOM_ROWS - 1 }).ok).toBe(false); // runs off the bottom
    expect(validatePlacement([], { key: 'sofa_cream', x: 2, y: 1 }).ok).toBe(false); // floor item in the wall band
    expect(validatePlacement([], { key: 'art_sunset', x: 2, y: 4 }).ok).toBe(false); // wall item on the floor
    expect(validatePlacement([], { key: 'art_sunset', x: 2, y: 0 }).ok).toBe(true);
    expect(validatePlacement([], { key: 'window_curtain', x: 2, y: 2 }).ok).toBe(false); // 2 tall, too low
    expect(validatePlacement([], { key: 'window_curtain', x: 2, y: 1 }).ok).toBe(true);
  });
  it('rejects overlap within a layer but allows furniture on a rug', () => {
    const items = [item('a', 'sofa_cream', 4, 5), item('r', 'rug_red_gold', 2, 4)];
    expect(validatePlacement(items, { key: 'table_oak', x: 5, y: 6 }).ok).toBe(false); // on the sofa
    expect(validatePlacement(items, { key: 'table_oak', x: 8, y: 5 }).ok).toBe(true);
    expect(validatePlacement(items, { key: 'rug_small_blue', x: 3, y: 5 }).ok).toBe(false); // rug on rug
    expect(validatePlacement(items, { key: 'rug_small_blue', x: 10, y: 9 }).ok).toBe(true);
  });
  it('lets the item being moved overlap its own old spot', () => {
    const items = [item('a', 'sofa_cream', 4, 5)];
    expect(validatePlacement(items, { id: 'a', key: 'sofa_cream', x: 5, y: 5 }).ok).toBe(true);
  });
  it('wall items and floor items do not conflict', () => {
    const items = [item('w', 'art_sunset', 4, 0)];
    expect(validatePlacement(items, { key: 'art_sunset', x: 5, y: 0 }).ok).toBe(false);
    expect(validatePlacement(items, { key: 'sofa_cream', x: 4, y: 3 }).ok).toBe(true);
  });
  it('never blocks a tile with an avatar on it', () => {
    expect(validatePlacement([], { key: 'stool', x: 5, y: 5 }, [{ x: 5, y: 5 }])).toMatchObject({
      ok: false,
    });
    expect(validatePlacement([], { key: 'rug_small_blue', x: 5, y: 5 }, [{ x: 5, y: 5 }]).ok).toBe(
      true,
    );
  });
  it('refuses to seal off part of the floor', () => {
    // A column of tall furniture across the whole room splits it in two.
    const wall: PlacedItem[] = [];
    for (let y = WALL_ROWS; y < ROOM_ROWS - 1; y += 1) wall.push(item(`s${y}`, 'stool', 8, y));
    const last = validatePlacement(wall, { key: 'stool', x: 8, y: ROOM_ROWS - 1 });
    expect(last).toMatchObject({ ok: false, reason: 'That would block the way.' });
  });
  it('detects sealed pockets in a grid', () => {
    expect(floorIsConnected(buildWalkGrid())).toBe(true);
    const blocked = [
      { x: 4, y: 3 },
      { x: 6, y: 3 },
      { x: 5, y: 4 },
    ]; // pocket at (5,3)
    expect(floorIsConnected(buildWalkGrid(16, 12, 3, blocked))).toBe(false);
  });
  it('rugs and wall items do not block walking', () => {
    expect(blockedTiles([item('r', 'rug_red_gold', 2, 4), item('w', 'art_sunset', 2, 0)])).toEqual(
      [],
    );
    expect(blockedTiles([item('s', 'sofa_cream', 2, 4)]).length).toBe(
      CATALOG_BY_KEY.sofa_cream.footprint!.w * CATALOG_BY_KEY.sofa_cream.footprint!.h,
    );
  });
});
