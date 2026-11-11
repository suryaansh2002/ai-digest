import { describe, expect, it } from 'vitest';
import { CATALOG } from '../src/game/catalog';
import { SHEET_COLS, floorFrame, wallFrame } from '../src/game/themes';

describe('wall and floor themes', () => {
  it('draws the wooden parquet floor from its own block of the room sheet', () => {
    expect(floorFrame('floor_wood', 0, 0)).toBe(13 * SHEET_COLS + 11);
    expect(floorFrame('floor_wood', 4, 3)).toBe(14 * SHEET_COLS + 12);
    expect(floorFrame('floor_wood', 0, 0)).not.toBe(floorFrame('floor_default', 0, 0));
  });

  it('gives every wall and floor in the catalogue a drawing of its own', () => {
    for (const entry of CATALOG.filter((e) => e.kind === 'floor' && e.key !== 'floor_default'))
      expect(floorFrame(entry.key, 0, 0), entry.key).not.toBe(floorFrame('floor_default', 0, 0));
    for (const entry of CATALOG.filter((e) => e.kind === 'wall' && e.key !== 'wall_default'))
      expect(wallFrame(entry.key, 0, 1, 5), entry.key).not.toBe(wallFrame('wall_default', 0, 1, 5));
  });

  it('falls back to the default for a key this app does not know', () => {
    expect(floorFrame('floor_from_the_future', 0, 0)).toBe(floorFrame('floor_default', 0, 0));
  });
});
