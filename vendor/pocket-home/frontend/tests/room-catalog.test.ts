import { readFileSync } from 'node:fs';
import { describe, expect, it } from 'vitest';
import { CATALOG, CATALOG_BY_KEY } from '../src/game/catalog';
import { ROOM_COLS, ROOM_ROWS, TILE_SIZE, WALL_ROWS } from '../src/game/config';
import { preparedSprite, type PreparedArtKey } from '../src/game/itemSheets';
import art from '../src/game/roomArt.generated.json';
import { blockedTiles, validatePlacement } from '../src/game/placement';
import { priceBand } from '../src/game/economy';

type Proposal = {
  key: PreparedArtKey;
  name?: string;
  label: string;
  proposed_price?: number;
  proposed_footprint: [number, number];
  placement: 'floor' | 'wall' | 'rug';
};
const selected = ['manifest.json', 'expanded.json'].flatMap((file) => {
  const review = JSON.parse(
    readFileSync(new URL(`../../docs/issue-2/${file}`, import.meta.url), 'utf8'),
  ) as { groups: Array<{ items: Proposal[] }> };
  return review.groups.flatMap((group) => group.items).filter((item) => item.proposed_price);
});

describe('selected room catalogue additions', () => {
  it('publishes every selected picture within the economy bands, with no starter grants', () => {
    expect(selected).toHaveLength(113);
    expect(CATALOG).toHaveLength(167); // Includes the three approved interactive media objects (#22)
    expect(new Set(selected.map((item) => item.key))).toEqual(new Set(Object.keys(art.frames)));
    for (const item of selected) {
      const entry = CATALOG_BY_KEY[item.key];
      expect(entry, item.key).toMatchObject({
        key: item.key,
        name: item.name ?? item.label,
        price: Math.max(item.proposed_price!, priceBand(entry)![0]),
        purchasable: true,
        placement: item.placement,
        blocksWalking: item.placement === 'floor',
        ...preparedSprite(item.key),
      });
      expect(Number.isSafeInteger(entry.price), item.key).toBe(true);
      expect(entry.price, item.key).toBeGreaterThan(0);
      expect(entry.starter, item.key).toBeUndefined();
      expect(entry.foodValue, item.key).toBeUndefined();
      if (entry.placement !== 'floor') expect(entry.kind, item.key).toBe('decor');
      expect(['furniture', 'decor'], item.key).toContain(entry.kind);
    }
    expect(CATALOG.filter((entry) => entry.starter).map((entry) => entry.key)).toEqual([
      'bed_basic',
      'sofa_basic',
      'table_basic',
      'plant_basic',
    ]);
  });

  it('fits every new picture within its footprint and the wall band above floor items', () => {
    const corrections: Partial<Record<PreparedArtKey, [number, number]>> = {
      bathroom_bath: [5, 2],
      rug_midnight_woven: [5, 3],
      kitchen_cupboard_olive: [2, 2],
      kitchen_cupboard_cream: [2, 2],
    };
    for (const item of selected) {
      const entry = CATALOG_BY_KEY[item.key];
      const fp = entry.footprint!;
      const sprite = entry.sprite!;
      const [w, h] = corrections[item.key] ?? item.proposed_footprint;
      expect(fp, item.key).toEqual({ w, h });
      expect(sprite.w, item.key).toBeLessThanOrEqual(w * TILE_SIZE);
      expect(sprite.h, item.key).toBeLessThanOrEqual(
        (h + (entry.placement === 'floor' ? WALL_ROWS : 0)) * TILE_SIZE,
      );
      const y = entry.placement === 'wall' ? 0 : WALL_ROWS;
      expect(validatePlacement([], { key: item.key, x: 0, y }), item.key).toEqual({ ok: true });
      expect(validatePlacement([], { key: item.key, x: ROOM_COLS - w, y }), item.key).toEqual({
        ok: true,
      });
      expect(validatePlacement([], { key: item.key, x: ROOM_COLS - w + 1, y }).ok, item.key).toBe(
        false,
      );
    }
  });

  it('keeps blocking appliances, walkable rugs and wall storage on their intended layers', () => {
    const fridge = { id: 'fridge', key: 'kitchen_fridge', x: 3, y: 7 };
    expect(blockedTiles([fridge])).toHaveLength(4);
    expect(validatePlacement([], fridge, [{ x: 3, y: 7 }])).toMatchObject({ ok: false });
    const rug = { id: 'rug', key: 'rug_midnight_woven', x: 2, y: 6 };
    expect(blockedTiles([rug])).toEqual([]);
    expect(validatePlacement([rug], fridge)).toEqual({ ok: true });
    expect(validatePlacement([], { key: 'kitchen_cupboard_olive', x: 0, y: 1 })).toEqual({
      ok: true,
    });
    expect(validatePlacement([], { key: 'kitchen_cupboard_olive', x: 0, y: 2 }).ok).toBe(false);
    expect(validatePlacement([], { key: 'bathroom_bath', x: 11, y: ROOM_ROWS - 2 })).toEqual({
      ok: true,
    });
    expect(validatePlacement([], { key: 'bathroom_bath', x: 12, y: ROOM_ROWS - 2 }).ok).toBe(false);
  });
});
