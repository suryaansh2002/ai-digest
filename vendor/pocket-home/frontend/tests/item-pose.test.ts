import { describe, expect, it } from 'vitest';
import { CATALOG, CATALOG_BY_KEY, type CatalogEntry, type Rotation } from '../src/game/catalog';
import { itemSheetKey } from '../src/game/itemSheets';
import {
  nextItemRotation,
  resolveItemPose,
  supportedRotations,
  transformItemTile,
} from '../src/game/itemPose';

const sofa: CatalogEntry = {
  key: 'pose-test',
  kind: 'furniture',
  name: 'Test sofa',
  price: 0,
  purchasable: false,
  placement: 'floor',
  footprint: { w: 3, h: 2 },
  sprite: { x: 16, y: 32, w: 48, h: 32 },
  facings: {
    90: { sprite: { x: 192, y: 16, w: 32, h: 48 } },
    180: { sprite: { x: 80, y: 32, w: 48, h: 32 } },
    270: { sprite: { x: 144, y: 16, w: 32, h: 48 } },
  },
};

describe('shared item pose foundation', () => {
  it('preserves every existing placeable entry at zero, including independent flip', () => {
    for (const entry of CATALOG.filter((c) => c.placement)) {
      for (const flipped of [false, true]) {
        const pose = resolveItemPose(entry, 0, flipped);
        expect(pose).toEqual({
          rotation: 0,
          flipped,
          sprite: entry.sprite,
          spriteSheet: itemSheetKey(entry),
          footprint: entry.footprint,
        });
      }
    }
  });
  it('registers exactly the pieces with genuine extra views for native turning', () => {
    const expected: Record<string, Rotation[]> = {
      sofa_cozy_grey: [0, 90, 180, 270],
      sofa_cozy_rose: [0, 90, 180, 270],
      dining_chair_oak: [0, 90, 180, 270],
      dining_chair_cream: [0, 90, 180, 270],
      dining_table_oak: [0, 90],
      dining_table_rustic: [0, 90],
      bookshelf_oak_wide: [0, 180],
      bookshelf_oak_low: [0, 180],
      bookshelf_oak_narrow: [0, 180],
      cabinet_display_cream: [0, 180],
      kitchen_cookbook_hutch: [0, 180],
      desk_writing_oak: [0, 180],
      desk_writing_cream: [0, 180],
      armchair_cozy_cream: [0, 90, 270],
      armchair_cozy_grey: [0, 90, 270],
    };
    // Every bed turns to both sides (#108): the bedroom pieces are seen from above, so a quarter turn stays true.
    for (const key of [
      'bed_basic',
      'bed_cream',
      'bed_red',
      'bed_tall_cream',
      'bed_tall_blue',
      'bed_double_blue',
      'bed_double_olive',
      'bed_single_grey',
    ])
      expected[key] = [0, 90, 270];
    // Every rug turns once, to its other orientation.
    for (const entry of CATALOG.filter((e) => e.placement === 'rug')) expected[entry.key] = [0, 90];
    const entries = CATALOG.filter((entry) => supportedRotations(entry).length > 1);
    expect(entries.map((entry) => entry.key).sort()).toEqual(Object.keys(expected).sort());
    for (const entry of entries)
      expect(supportedRotations(entry), entry.key).toEqual(expected[entry.key]);
  });

  it('turns a table to its other orientation with the footprint swapped, and a shelf to its rear view', () => {
    const table = CATALOG_BY_KEY.dining_table_oak;
    expect(resolveItemPose(table, 90).footprint).toEqual({ w: 2, h: 3 });
    expect(resolveItemPose(table, 90).sprite).not.toEqual(resolveItemPose(table, 0).sprite);
    const shelf = CATALOG_BY_KEY.bookshelf_oak_wide;
    expect(resolveItemPose(shelf, 180).footprint).toEqual(shelf.footprint);
    expect(resolveItemPose(shelf, 180).spriteSheet).toBe('furniture_facings');
    expect(() => resolveItemPose(shelf, 90)).toThrow('unsupported rotation');
  });

  it('cycles native views and wraps to base without mutating catalogue metadata', () => {
    const before = structuredClone(sofa);
    let angle: Rotation = 0;
    const visited = Array.from({ length: 4 }, () => (angle = nextItemRotation(sofa, angle)));
    expect(visited).toEqual([90, 180, 270, 0]);
    expect(sofa).toEqual(before);
    expect(nextItemRotation({ ...sofa, facings: undefined }, 0)).toBe(0);
  });

  it('skips absent native views instead of inventing art', () => {
    const partial = { ...sofa, facings: { 180: sofa.facings![180] } };
    expect(supportedRotations(partial)).toEqual([0, 180]);
    expect(nextItemRotation(partial, 0)).toBe(180);
    expect(nextItemRotation(partial, 180)).toBe(0);
    expect(() => resolveItemPose(partial, 90)).toThrow('unsupported rotation');
  });

  it.each([
    [0, 3, 2],
    [90, 2, 3],
    [180, 3, 2],
    [270, 2, 3],
  ])('resolves angle %i to its native picture and %ix%i floor space', (rotation, w, h) => {
    for (const flipped of [false, true]) {
      const pose = resolveItemPose(sofa, rotation, flipped);
      expect(pose.footprint).toEqual({ w, h });
      expect(pose.sprite).toEqual(
        rotation === 0 ? sofa.sprite : sofa.facings![rotation as Exclude<Rotation, 0>]!.sprite,
      );
      expect(pose.flipped).toBe(flipped);
    }
  });

  it('inherits the base sheet, supports explicit alternate sheets, and returns independent values', () => {
    const entry: CatalogEntry = {
      ...sofa,
      spriteSheet: 'room_furniture',
      facings: { ...sofa.facings, 180: { ...sofa.facings![180]!, spriteSheet: 'interiors' } },
    };
    expect(resolveItemPose(entry, 90).spriteSheet).toBe('room_furniture');
    expect(resolveItemPose(entry, 180).spriteSheet).toBe('interiors');
    const pose = resolveItemPose(entry, 0);
    pose.sprite.x = 99;
    pose.footprint.w = 99;
    expect(entry.sprite!.x).toBe(16);
    expect(entry.footprint!.w).toBe(3);
  });

  it.each([undefined, null, '90', -90, 45, 360, NaN, Infinity])(
    'rejects invalid modern rotation %s',
    (angle) => {
      expect(() => resolveItemPose(sofa, angle)).toThrow('unsupported rotation');
      expect(() => nextItemRotation(sofa, angle)).toThrow('unsupported rotation');
    },
  );

  it('rejects malformed metadata rather than guessing a different pose', () => {
    expect(() =>
      supportedRotations({
        ...sofa,
        facings: { 45: { sprite: sofa.sprite } },
      } as unknown as CatalogEntry),
    ).toThrow('unsupported facing');
    expect(() => supportedRotations({ ...sofa, facings: { 90: undefined } })).toThrow(
      'missing artwork',
    );
    expect(() => resolveItemPose({ ...sofa, footprint: { w: 0, h: 2 } }, 0)).toThrow('footprint');
    expect(() => resolveItemPose({ ...sofa, placement: undefined }, 0)).toThrow('placeable');
    expect(() => resolveItemPose({ ...sofa, sprite: undefined }, 0)).toThrow('artwork');
    expect(() =>
      resolveItemPose({ ...sofa, spriteSheet: 'toString' } as unknown as CatalogEntry, 0),
    ).toThrow('unknown artwork sheet');
    expect(() => resolveItemPose({ ...sofa, sprite: { x: 250, y: 0, w: 48, h: 32 } }, 0)).toThrow(
      'artwork',
    );
    expect(() => resolveItemPose(sofa, 0, 'false' as unknown as boolean)).toThrow('boolean');
  });

  it('turns clockwise before flipping: the base top-left tile has explicit expected corners', () => {
    const expected = [
      [0, 0],
      [1, 0],
      [2, 1],
      [0, 2],
    ];
    const mirrored = [
      [2, 0],
      [0, 0],
      [0, 1],
      [1, 2],
    ];
    ([0, 90, 180, 270] as const).forEach((angle, i) => {
      expect(transformItemTile(sofa, { x: 0, y: 0 }, angle)).toEqual({
        x: expected[i][0],
        y: expected[i][1],
      });
      expect(transformItemTile(sofa, { x: 0, y: 0 }, angle, true)).toEqual({
        x: mirrored[i][0],
        y: mirrored[i][1],
      });
    });
  });

  it('maps every base tile bijectively into the turned rectangle for non-square and square items', () => {
    for (const footprint of [
      { w: 3, h: 2 },
      { w: 2, h: 1 },
      { w: 1, h: 1 },
    ]) {
      const entry = { ...sofa, footprint };
      for (const angle of supportedRotations(entry))
        for (const flip of [false, true]) {
          const { w, h } = resolveItemPose(entry, angle, flip).footprint;
          const targets = new Set<string>();
          for (let y = 0; y < footprint.h; y++)
            for (let x = 0; x < footprint.w; x++) {
              const t = transformItemTile(entry, { x, y }, angle, flip);
              expect(t.x).toBeGreaterThanOrEqual(0);
              expect(t.y).toBeGreaterThanOrEqual(0);
              expect(t.x).toBeLessThan(w);
              expect(t.y).toBeLessThan(h);
              targets.add(`${t.x},${t.y}`);
            }
          expect(targets.size).toBe(w * h);
        }
    }
  });

  it.each([
    { x: -1, y: 0 },
    { x: 3, y: 0 },
    { x: 0, y: 2 },
    { x: 0.5, y: 1 },
  ])('rejects tile offsets outside the item: %s', (tile) => {
    expect(() => transformItemTile(sofa, tile, 90)).toThrow('tile offset');
  });
});
