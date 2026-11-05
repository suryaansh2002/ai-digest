import { describe, expect, it } from 'vitest';
import { EXAMPLE_LAYOUTS } from '../art-e2e/layouts';
import { CATALOG_BY_KEY } from '../src/game/catalog';
import { ROOM_H, ROOM_W, TILE_SIZE } from '../src/game/config';
import { validatePlacement, type PlacedItem } from '../src/game/placement';

describe('furnished review layouts', () => {
  it.each(EXAMPLE_LAYOUTS)(
    '$key has valid, connected placements with no clipped images',
    (layout) => {
      const placed: PlacedItem[] = [];
      for (const piece of layout.pieces) {
        const candidate = { id: `${layout.key}-${placed.length}`, ...piece };
        expect(validatePlacement(placed, candidate, [layout.avatar]), piece.key).toEqual({
          ok: true,
        });
        const def = CATALOG_BY_KEY[piece.key];
        const sprite = def.sprite!,
          fp = def.footprint!;
        const left = piece.x * TILE_SIZE + (fp.w * TILE_SIZE - sprite.w) / 2;
        const bottom = (piece.y + fp.h) * TILE_SIZE;
        expect(left, piece.key).toBeGreaterThanOrEqual(0);
        expect(left + sprite.w, piece.key).toBeLessThanOrEqual(ROOM_W);
        expect(bottom - sprite.h, piece.key).toBeGreaterThanOrEqual(0);
        expect(bottom, piece.key).toBeLessThanOrEqual(ROOM_H);
        placed.push(candidate);
      }
    },
  );
});
