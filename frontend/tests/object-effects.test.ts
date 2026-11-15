import type Phaser from 'phaser';
import { describe, expect, it, vi } from 'vitest';
import { ObjectEffectsLayer } from '../src/game/entities/ObjectEffectsLayer';
import { lightGeometry } from '../src/game/objectGeometry';
import { LIGHT_OBJECTS } from '../src/game/lightObjects';
import { furnitureGeometry } from '../src/game/furnitureSpots';
import { makeItem } from './fixtures/data';
import review from '../art/interactive-objects-review.json';

class Drawing {
  destroy = vi.fn();
  clear = vi.fn(() => this);
  fillTriangle = vi.fn(() => this);
  fillRect = vi.fn(() => this);
  fillEllipse = vi.fn(() => this);
  fillCircle = vi.fn(() => this);
  fillStyle() {
    return this;
  }
  lineStyle() {
    return this;
  }
  strokeCircle() {
    return this;
  }
  setDepth() {
    return this;
  }
  setVisible() {
    return this;
  }
  setAlpha() {
    return this;
  }
}
const light = (patch = {}) =>
  makeItem({
    item_key: 'lamp_blue',
    rotation: 0,
    placement_version: 0,
    is_on: false,
    media_key: null,
    state_version: 0,
    ...patch,
  });
const opts = { active: true, reduced: false, hints: true };
function setup() {
  const graphics: Drawing[] = [];
  const scene = {
    add: {
      graphics: () => {
        const drawing = new Drawing();
        graphics.push(drawing);
        return drawing;
      },
    },
  };
  return { graphics, layer: new ObjectEffectsLayer(scene as unknown as Phaser.Scene) };
}

describe('reviewed light geometry and coverage', () => {
  it('adopts the approved per-lamp anchors, colours and radii without drift', () => {
    for (const [key, value] of Object.entries(review.lamps)) {
      expect(LIGHT_OBJECTS[key]).toMatchObject({
        anchor: value.anchor,
        radius: value.radius,
        color: Number.parseInt(value.colour.slice(1), 16),
      });
    }
  });
  it('covers all seven approved objects without offering seats or invented rotations', () => {
    expect(Object.keys(LIGHT_OBJECTS)).toHaveLength(7);
    for (const key of Object.keys(LIGHT_OBJECTS))
      for (const flipped of [false, true]) {
        const item = light({ item_key: key, flipped });
        expect(lightGeometry(item)).not.toBeNull();
        expect(furnitureGeometry(item)).toBeNull();
      }
    expect(lightGeometry(light({ rotation: 90 }))).toBeNull();
    expect(lightGeometry(light({ is_placed: false }))).toBeNull();
  });
  it('mirrors native anchors and follows placement without changing the footprint', () => {
    const normal = lightGeometry(light())!,
      flipped = lightGeometry(light({ flipped: true }))!;
    expect(flipped.x).toBe(normal.x - 1);
    expect(lightGeometry(light({ tile_x: 5 }))!.x - normal.x).toBe(48);
    expect(flipped.bottom).toBe(normal.bottom);
  });
});

describe('bounded object effects', () => {
  it('fades only after confirmed changes and stops drawing a steady lamp', () => {
    const { layer } = setup();
    layer.sync([light()], opts);
    expect(layer.debug().items[0].alpha).toBe(0);
    layer.sync([light({ is_on: true, state_version: 1 })], opts);
    expect(layer.debug().items[0].alpha).toBe(0);
    layer.update(100, { x: 0, y: 0 });
    layer.update(100, { x: 0, y: 0 });
    const entry = layer.debug().items[0];
    expect(entry.alpha).toBe(1);
    for (let n = 0; n < 20; n++) layer.update(100, { x: 0, y: 0 });
    expect(layer.debug().items[0].draws).toBe(entry.draws);
  });
  it('renders an extinguished firebox OFF and flames only ON', () => {
    const { layer, graphics } = setup();
    layer.sync([light({ item_key: 'fireplace' })], opts);
    expect(graphics[2].fillRect).toHaveBeenCalled();
    expect(graphics[2].fillTriangle).not.toHaveBeenCalled();
    layer.sync([light({ item_key: 'fireplace', is_on: true, state_version: 1 })], opts);
    expect(graphics[2].fillTriangle).toHaveBeenCalledTimes(3);
  });
  it('keeps reduced-motion/offline flames static and inactive views idle', () => {
    const { layer } = setup(),
      item = light({ item_key: 'fireplace', is_on: true });
    layer.sync([item], { ...opts, reduced: true });
    const before = layer.debug().items[0].draws;
    for (let n = 0; n < 20; n++) layer.update(100, { x: 0, y: 0 });
    expect(layer.debug().items[0].draws).toBe(before);
    layer.sync([item], { ...opts, active: false });
    const inactive = layer.debug();
    layer.update(100, { x: 0, y: 0 });
    expect(layer.debug()).toEqual(inactive);
  });
  it('has at most one nearby hint and none while editing', () => {
    const { layer } = setup(),
      item = light();
    layer.sync([item, light({ id: 'second', tile_x: 5 })], opts);
    const g = lightGeometry(item)!;
    layer.update(16, { x: g.x, y: g.bottom });
    expect(layer.debug().nearest).toBe(item.id);
    layer.sync([item], { ...opts, hints: false });
    layer.update(16, { x: g.x, y: g.bottom });
    expect(layer.debug().nearest).toBeNull();
  });
  it('reuses graphics across repeated switches and destroys removed items', () => {
    const { layer, graphics } = setup();
    const items = Object.keys(LIGHT_OBJECTS).map((key) => light({ id: key, item_key: key }));
    for (let n = 0; n < 40; n++)
      layer.sync(
        items.map((x) => ({ ...x, is_on: n % 2 === 0, state_version: n })),
        opts,
      );
    expect(graphics).toHaveLength(15);
    layer.sync([], opts);
    expect(layer.debug().count).toBe(0);
    expect(graphics.slice(1).every((g) => g.destroy.mock.calls.length === 1)).toBe(true);
    layer.destroy();
    expect(graphics[0].destroy).toHaveBeenCalledOnce();
  });
  it('never invents OFF overlays for old copies with unknown object state', () => {
    const { layer, graphics } = setup();
    layer.sync([makeItem({ item_key: 'fireplace' })], opts);
    expect(layer.debug().count).toBe(0);
    expect(graphics).toHaveLength(1);
  });
});
