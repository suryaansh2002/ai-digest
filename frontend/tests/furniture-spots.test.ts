import { describe, it, expect } from 'vitest';
import { CATALOG } from '../src/game/catalog';
import {
  furnitureGeometry,
  furnitureFingerprint,
  transformFootprintPoint,
} from '../src/game/furnitureSpots';
import { resolveOwnedItemPose, supportedRotations } from '../src/game/itemPose';
import { characterFurniturePose } from '../src/game/furniturePoseArt';
import { characterKeys } from '../src/game/characters';
import type { Item } from '../src/data/items';
const item = (key: string): Item => ({
  id: 'item',
  room_id: 'house',
  area_id: 'room',
  item_key: key,
  is_placed: true,
  tile_x: 4,
  tile_y: 5,
  flipped: false,
  rotation: 0,
  placement_version: 1,
});
describe('approved furniture geometry', () => {
  it('only explicit seats/beds receive capabilities and leaves Games tables intact', () => {
    expect(
      CATALOG.filter((e) => e.interaction?.type === 'sit' || e.interaction?.type === 'sleep'),
    ).toHaveLength(26);
    for (const key of [
      'kitchen_counter',
      'bathroom_toilet',
      'bathroom_bath',
      'lamp_study_tall',
      'table_basic',
      'dining_table_oak',
    ])
      expect(furnitureGeometry(item(key))).toBeNull();
  });
  it('accounts for every native view: every turn and flip of every seat and bed can be used', () => {
    let allowed = 0,
      disabled = 0;
    for (const entry of CATALOG.filter(
      (c) => c.interaction?.type === 'sit' || c.interaction?.type === 'sleep',
    ))
      for (const rotation of supportedRotations(entry))
        for (const flipped of [false, true]) {
          const placed = { ...item(entry.key), rotation, flipped };
          const geometry = furnitureGeometry(placed);
          if (!geometry) {
            disabled++;
            continue;
          }
          allowed++;
          expect(new Set(geometry.spots.map((s) => s.id)).size).toBe(geometry.spots.length);
          for (const spot of geometry.spots) {
            for (const key of characterKeys)
              expect(characterFurniturePose(key, spot.pose)).not.toBeNull();
            const fp = resolveOwnedItemPose(entry, placed).footprint;
            for (const approach of spot.approaches)
              expect(
                approach.x < 4 ||
                  approach.x >= 4 + fp.w ||
                  approach.y < 5 ||
                  approach.y >= 5 + fp.h,
              ).toBe(true);
          }
        }
    expect({ allowed, disabled }).toEqual({ allowed: 116, disabled: 0 });
  });
  it('mirrors each stable spot and its exterior approach, including native side views', () => {
    for (const rotation of [0, 90, 180, 270] as const) {
      const unflipped = furnitureGeometry({ ...item('sofa_cozy_rose'), rotation })!;
      const flipped = furnitureGeometry({ ...item('sofa_cozy_rose'), rotation, flipped: true })!;
      const fp = resolveOwnedItemPose(
        CATALOG.find((c) => c.key === 'sofa_cozy_rose')!,
        { ...item('sofa_cozy_rose'), rotation },
      ).footprint;
      for (const a of unflipped.spots) {
        const b = flipped.spots.find((s) => s.id === a.id)!;
        expect(a.x + b.x).toBeCloseTo(2 * unflipped.x + unflipped.width - 1);
        expect(a.y).toBe(b.y);
        expect(a.approaches[0].x + b.approaches[0].x).toBe(8 + fp.w - 1);
        expect(a.approaches[0].y).toBe(b.approaches[0].y);
      }
    }
  });
  it('transforms exterior offsets without weakening bounded item-tile validation', () => {
    expect(transformFootprintPoint({ x: 1, y: 2 }, 3, 2, 90)).toEqual({ x: -1, y: 1 });
    expect(transformFootprintPoint({ x: -1, y: 0 }, 3, 2, 270, true)).toEqual({ x: 1, y: 3 });
    expect(() => transformFootprintPoint({ x: NaN, y: 0 }, 3, 2, 0)).toThrow();
  });
  it('invalidates reservations for every relevant placement mutation', () => {
    const original = item('sofa_cozy_rose');
    for (const patch of [
      { rotation: 90 as const },
      { flipped: true },
      { tile_x: 5 },
      { area_id: 'bedroom' },
      { is_placed: false },
      { placement_version: 2 },
    ])
      expect(furnitureFingerprint({ ...original, ...patch })).not.toBe(
        furnitureFingerprint(original),
      );
    expect(furnitureGeometry({ ...original, is_placed: false })).toBeNull();
  });
});
