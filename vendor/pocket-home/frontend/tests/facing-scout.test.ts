import { readFileSync } from 'node:fs';
import { describe, expect, it } from 'vitest';
import scout from '../../docs/issue-3/scout-facing-candidates.json';
import recipe from '../art/room-furniture.json';
import { CATALOG, CATALOG_BY_KEY } from '../src/game/catalog';

describe('native facing scouting integrity', () => {
  it('proposes views for existing items without silently replacing their base crop or footprint', () => {
    expect(new Set(scout.items.map((item) => item.key)).size).toBe(scout.items.length);
    for (const item of scout.items) {
      const current = CATALOG_BY_KEY[item.key];
      expect(current, item.key).toBeDefined();
      expect(item.base_footprint).toEqual(current.footprint);
      const existing = recipe.items.find((row) => row.key === item.key);
      expect(item.views[0].rotation).toBe(0);
      expect(item.views[0].crop).toEqual(
        existing?.crop ?? [
          current.sprite!.x,
          current.sprite!.y,
          current.sprite!.w,
          current.sprite!.h,
        ],
      );
      expect(new Set(item.views.map((view) => view.rotation)).size).toBe(item.views.length);
      for (const view of item.views) {
        expect([0, 90, 180, 270]).toContain(view.rotation);
        expect(view.crop).toHaveLength(4);
        expect(view.crop.every(Number.isInteger)).toBe(true);
        expect(view.crop[2]).toBeGreaterThan(0);
        expect(view.crop[3]).toBeGreaterThan(0);
      }
    }
  });

  it('accounts for every current placeable item, including the remaining gaps', () => {
    const csv = readFileSync(
      new URL('../../docs/issue-3/facing-coverage.csv', import.meta.url),
      'utf8',
    );
    const keys = csv
      .trim()
      .split('\n')
      .slice(1)
      .map((line) => line.match(/^"([^"]+)"/)![1]);
    expect(keys.sort()).toEqual(
      CATALOG.filter((entry) => entry.placement)
        .map((entry) => entry.key)
        .sort(),
    );
    expect(csv).toContain('no matching extra native view verified');
    expect(csv).toContain('no separate Flip drawing needed');
  });
});
