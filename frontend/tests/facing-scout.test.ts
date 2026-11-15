import { readFileSync } from 'node:fs';
import { describe, expect, it } from 'vitest';
import scout from '../../docs/issue-3/scout-facing-candidates.json';
import recipe from '../art/room-furniture.json';
import production from '../art/furniture-facings.json';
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

  it('exports every scouted extra view with exactly the recorded crop and source', () => {
    for (const item of scout.items)
      for (const view of item.views.filter((v) => v.rotation !== 0)) {
        const row = production.items.find((r) => r.key === `${item.key}_${view.rotation}`);
        expect(row, `${item.key} ${view.rotation}`).toBeDefined();
        expect(row!.crop).toEqual(view.crop);
        expect(row!.source).toBe(item.source);
        expect(row!.file).toBe(item.file);
        expect(CATALOG_BY_KEY[item.key].facings?.[view.rotation as 90 | 180 | 270]).toBeDefined();
      }
  });

  it('only turns pictures that stay true when turned: flat rugs, the two cosy armchairs and the eight beds', () => {
    const turned = production.items.filter((row) => 'rotate' in row);
    const allowed = new Set([
      ...CATALOG.filter((entry) => entry.placement === 'rug').map((entry) => entry.key),
      'armchair_cozy_cream',
      'armchair_cozy_grey',
      ...CATALOG.filter((entry) => entry.key.startsWith('bed_')).map((entry) => entry.key),
    ]);
    expect(turned.length).toBeGreaterThan(0);
    for (const row of turned) {
      const key = row.key.replace(/_(90|180|270)$/, '');
      expect(allowed.has(key), `${row.key} must not be a turned picture`).toBe(true);
    }
    // A rug turns once, an armchair and a bed to each side, and never all the way round.
    expect(
      turned.filter((row) => row.key.startsWith('armchair_cozy_cream')).map((r) => r.rotate),
    ).toEqual([90, 270]);
    expect(turned.every((row) => [90, 270].includes(row.rotate as number))).toBe(true);
  });
});
