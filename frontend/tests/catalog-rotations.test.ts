import { readFileSync } from 'node:fs';
import { describe, expect, it } from 'vitest';
import { rotationSeed } from '../scripts/catalog-rotations';
import { CATALOG, type CatalogEntry } from '../src/game/catalog';

const item: CatalogEntry = {
  key: 'test_table',
  kind: 'furniture',
  name: 'Table',
  price: 20,
  purchasable: true,
  placement: 'floor',
  footprint: { w: 2, h: 1 },
  sprite: { x: 0, y: 0, w: 32, h: 16 },
  facings: {
    90: { sprite: { x: 32, y: 0, w: 16, h: 32 } },
    270: { sprite: { x: 48, y: 0, w: 16, h: 32 } },
  },
};

describe('server facing capability generation', () => {
  it('publishes precisely the native views, in canonical order, without inventing the missing rear', () => {
    const sql = rotationSeed([item]);
    expect(sql).toContain("(''test_table'', array[0,90,270]::smallint[])");
    expect(sql).not.toContain('180');
    expect(sql).toContain("column_name='allowed_rotations'");
    expect(sql).toContain('execute');
  });

  it('does not activate angles for review-only art that is not registered for rendering', () => {
    // Only art that is registered with the catalogue (the sofas and the #90 adoption) opens an angle.
    for (const entry of CATALOG)
      expect(rotationSeed([entry])).toContain(
        `array[${['0', ...Object.keys(entry.facings ?? {})].join(',')}]::smallint[]`,
      );
    const generated = readFileSync(
      new URL('../../backend/supabase/seed_catalog.sql', import.meta.url),
      'utf8',
    );
    expect(generated).toContain(rotationSeed(CATALOG));
  });

  it('rejects unsafe keys, absent native art and non-placeable facing declarations before publishing SQL', () => {
    expect(() => rotationSeed([{ ...item, key: "bad'$rotation_seed$" }])).toThrow(
      'Invalid catalogue key',
    );
    expect(() => rotationSeed([{ ...item, placement: undefined }])).toThrow(
      'Non-placeable facings',
    );
    expect(() =>
      rotationSeed([{ ...item, facings: { 90: { sprite: { x: 99999, y: 0, w: 16, h: 16 } } } }]),
    ).toThrow('artwork');
    expect(() => rotationSeed([])).toThrow('empty');
  });
});
