import { describe, expect, it, vi } from 'vitest';
import type Phaser from 'phaser';
import { FurniturePoseLayer } from '../src/game/entities/FurniturePoseLayer';
import { furnitureGeometry } from '../src/game/furnitureSpots';
import { makeItem } from './fixtures/data';

class Drawing {
  depth = 0;
  visible = true;
  destroy = vi.fn();
  setPosition() {
    return this;
  }
  setStrokeStyle() {
    return this;
  }
  setOrigin() {
    return this;
  }
  setFlipX() {
    return this;
  }
  setDepth(depth: number) {
    this.depth = depth;
    return this;
  }
  setVisible(visible: boolean) {
    this.visible = visible;
    return this;
  }
}
describe('furniture foreground and destination drawing', () => {
  it('keeps the approach marker above lower-room furniture and occupied foregrounds', () => {
    const circles: Drawing[] = [],
      images: Drawing[] = [],
      frames = new Set<string>();
    const texture = {
      has: (key: string) => frames.has(key),
      add: (key: string) => frames.add(key),
    };
    const scene = {
      add: {
        circle: () => {
          const drawing = new Drawing();
          circles.push(drawing);
          return drawing;
        },
        image: () => {
          const drawing = new Drawing();
          images.push(drawing);
          return drawing;
        },
      },
      textures: { get: () => texture },
    } as unknown as Phaser.Scene;
    const item = makeItem({ item_key: 'bed_double_blue', tile_x: 4, tile_y: 8 });
    const geometry = furnitureGeometry(item)!;
    const layer = new FurniturePoseLayer(scene);
    layer.sync([item], new Set([item.id]), false, { item: item.id, spot: 'A' });
    expect(images.length).toBeGreaterThan(0);
    expect(circles[0].visible).toBe(true);
    expect(circles[0].depth).toBeGreaterThan(geometry.y + geometry.height);
    for (const image of images) expect(circles[0].depth).toBeGreaterThan(image.depth);
    const initialImages = images.length,
      initialFrames = frames.size;
    for (let n = 0; n < 12; n++) layer.sync([item], new Set([item.id]), false);
    expect(circles[0].visible).toBe(false);
    expect(images).toHaveLength(initialImages);
    expect(frames.size).toBe(initialFrames);
    layer.sync([], new Set(), false);
    expect(images.every((drawing) => drawing.destroy.mock.calls.length === 1)).toBe(true);
    layer.destroy();
    expect(circles[0].destroy).toHaveBeenCalledTimes(1);
  });
});
