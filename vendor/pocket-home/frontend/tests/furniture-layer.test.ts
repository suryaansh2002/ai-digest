import { describe, expect, it, vi } from 'vitest';
import type Phaser from 'phaser';
import { FurnitureLayer, registerItemFrames } from '../src/game/entities/FurnitureLayer';
import { CATALOG_BY_KEY, type CatalogEntry } from '../src/game/catalog';
import { preparedSprite } from '../src/game/itemSheets';
import { makeItem } from './fixtures/data';

const fridge: CatalogEntry = {
  key: 'kitchen_fridge',
  name: 'Cream fridge',
  kind: 'furniture',
  price: 140,
  purchasable: true,
  placement: 'floor',
  footprint: { w: 2, h: 2 },
  blocksWalking: true,
  ...preparedSprite('kitchen_fridge'),
};
const definitions = { sofa_cream: CATALOG_BY_KEY.sofa_cream, kitchen_fridge: fridge };

function sceneFixture(catalog: Record<string, CatalogEntry> = definitions) {
  const textures = new Map<string, Map<string, { w: number; h: number }>>([
    ['interiors', new Map()],
    ['room_furniture', new Map()],
    ['furniture_facings', new Map()],
  ]);
  const addFrame = vi.fn((sheet: string, frame: string, w: number, h: number) =>
    textures.get(sheet)!.set(frame, { w, h }),
  );
  class ObjectFixture {
    x = 0;
    y = 0;
    width = 0;
    height = 0;
    depth = 0;
    visible = true;
    flipped = false;
    destroyed = false;
    texture = '';
    frame = '';
    data = new Map<string, unknown>();
    setOrigin() {
      return this;
    }
    setStrokeStyle() {
      return this;
    }
    setFillStyle() {
      return this;
    }
    setAlpha() {
      return this;
    }
    setTint() {
      return this;
    }
    setPosition(x: number, y: number) {
      this.x = x;
      this.y = y;
      return this;
    }
    setSize(w: number, h: number) {
      this.width = w;
      this.height = h;
      return this;
    }
    setDepth(n: number) {
      this.depth = n;
      return this;
    }
    setVisible(n: boolean) {
      this.visible = n;
      return this;
    }
    setFlipX(n: boolean) {
      this.flipped = n;
      return this;
    }
    setData(key: string, value: unknown) {
      this.data.set(key, value);
      return this;
    }
    getData(key: string) {
      return this.data.get(key);
    }
    setTexture(sheet: string, frame: string) {
      const bounds = textures.get(sheet)?.get(frame);
      if (!bounds) throw new Error(`Frame not registered on this sheet: ${sheet}/${frame}`);
      this.texture = sheet;
      this.frame = frame;
      this.width = bounds.w;
      this.height = bounds.h;
      return this;
    }
    destroy() {
      this.destroyed = true;
    }
  }
  const images: ObjectFixture[] = [];
  const rectangles: ObjectFixture[] = [];
  const scene = {
    textures: {
      get: (sheet: string) => ({
        has: (frame: string) => textures.get(sheet)!.has(frame),
        add: (frame: string, _source: number, _x: number, _y: number, w: number, h: number) =>
          addFrame(sheet, frame, w, h),
      }),
    },
    add: {
      image: (_x: number, _y: number, sheet: string, frame: string) => {
        const object = new ObjectFixture().setTexture(sheet, frame);
        images.push(object);
        return object;
      },
      rectangle: () => {
        const object = new ObjectFixture();
        rectangles.push(object);
        return object;
      },
    },
  } as unknown as Phaser.Scene;
  registerItemFrames(scene, Object.values(catalog));
  return { scene, images, rectangles, addFrame };
}

describe('furniture across image sheets', () => {
  it('updates the same item and ghost across native angles, retaining independent flip and resolved selection/depth', () => {
    const definitions = { sofa_cozy_rose: CATALOG_BY_KEY.sofa_cozy_rose };
    const { scene, images, rectangles } = sceneFixture(definitions);
    const layer = new FurnitureLayer(scene, definitions);
    const item = makeItem({ item_key: 'sofa_cozy_rose', tile_x: 2, tile_y: 4, rotation: 0 });
    layer.sync([item]);
    layer.showGhost(item.item_key, 8, 4, true, false, 0);
    expect(images.map((image) => image.texture)).toEqual(['room_furniture', 'room_furniture']);
    const turned = { ...item, rotation: 90 as const, flipped: true };
    layer.sync([turned]);
    layer.select(turned);
    layer.showGhost(item.item_key, 8, 4, true, true, 90);
    expect(images).toHaveLength(2);
    for (const image of images) {
      expect([image.texture, image.frame, image.width, image.height, image.flipped]).toEqual([
        'furniture_facings',
        'item_sofa_cozy_rose@90',
        32,
        48,
        true,
      ]);
    }
    expect([images[0].x, images[0].y, images[0].depth]).toEqual([32, 112, 112]);
    expect([rectangles[0].width, rectangles[0].height]).toEqual([32, 48]);
    expect(layer.hit(40, 110)).toBe(item.id);
    layer.sync([{ ...turned, rotation: 180 }]);
    expect([images[0].width, images[0].height, images[0].depth]).toEqual([48, 32, 96]);
    layer.destroy();
    expect(images.every((image) => image.destroyed)).toBe(true);
  });
  it('layers new floor furniture above rugs/wall decor and hit-tests its tall picture', () => {
    const mixed = Object.fromEntries(
      ['kitchen_fridge', 'kitchen_cupboard', 'bathroom_mat'].map((key) => [
        key,
        CATALOG_BY_KEY[key],
      ]),
    );
    const { scene, images } = sceneFixture(mixed);
    const layer = new FurnitureLayer(scene, mixed);
    const fridgeItem = makeItem({ id: 'fridge', item_key: 'kitchen_fridge', tile_x: 2, tile_y: 4 });
    const wall = makeItem({ id: 'wall', item_key: 'kitchen_cupboard', tile_x: 2, tile_y: 2 });
    const rug = makeItem({ id: 'rug', item_key: 'bathroom_mat', tile_x: 2, tile_y: 4 });
    layer.sync([wall, rug, fridgeItem]);
    expect(images.map((image) => image.depth)).toEqual([-900, -500, 96]);
    expect(layer.hit(40, 42)).toBe('fridge'); // tall picture above its floor footprint
    expect(layer.hit(33, 34)).toBe('wall');
    expect(layer.hit(90, 90)).toBe('rug');
    layer.sync([{ ...fridgeItem, flipped: true }]);
    expect(images[2].flipped).toBe(true);
    expect(layer.hit(40, 42)).toBe('fridge');
    expect(images.slice(0, 2).every((image) => image.destroyed)).toBe(true);
    layer.destroy();
  });

  it('registers frames on their own texture and does not duplicate cached frames', () => {
    const fixture = sceneFixture();
    expect(fixture.addFrame.mock.calls.map((call) => call.slice(0, 2))).toEqual([
      ['interiors', 'item_sofa_cream'],
      ['room_furniture', 'item_kitchen_fridge'],
    ]);
    registerItemFrames(fixture.scene, Object.values(definitions));
    expect(fixture.addFrame).toHaveBeenCalledTimes(2);
  });

  it('switches both texture and frame when a placement ghost crosses sheets', () => {
    const { scene, images } = sceneFixture();
    const layer = new FurnitureLayer(scene, definitions);
    layer.showGhost('sofa_cream', 2, 4, true);
    const ghost = images[0];
    expect([ghost.texture, ghost.frame]).toEqual(['interiors', 'item_sofa_cream']);
    layer.showGhost('kitchen_fridge', 6, 4, false, true);
    expect([ghost.texture, ghost.frame, ghost.width, ghost.height]).toEqual([
      'room_furniture',
      'item_kitchen_fridge',
      fridge.sprite!.w,
      fridge.sprite!.h,
    ]);
    expect(ghost.flipped).toBe(true);
    layer.showGhost('sofa_cream', 2, 4, true);
    expect([ghost.texture, ghost.frame, ghost.width]).toEqual(['interiors', 'item_sofa_cream', 48]);
    expect(images).toHaveLength(1);
    layer.hideGhost();
    expect(ghost.visible).toBe(false);
  });

  it('keeps selection, hit testing, flip and cleanup working for new-sheet furniture', () => {
    const { scene, images, rectangles } = sceneFixture();
    const layer = new FurnitureLayer(scene, definitions);
    const item = makeItem({ item_key: 'kitchen_fridge', flipped: true });
    layer.sync([item]);
    expect(images[0].texture).toBe('room_furniture');
    expect(images[0].flipped).toBe(true);
    expect(layer.hit(images[0].x + 1, images[0].y - 1)).toBe(item.id);
    layer.select(item);
    expect([rectangles[0].width, rectangles[0].height, rectangles[0].visible]).toEqual([
      32,
      32,
      true,
    ]);
    layer.sync([{ ...item, is_placed: false }]);
    expect(images[0].destroyed).toBe(true);
    expect(layer.hit(34, 95)).toBeNull();
    layer.destroy();
    expect(rectangles.every((rectangle) => rectangle.destroyed)).toBe(true);
  });
});
