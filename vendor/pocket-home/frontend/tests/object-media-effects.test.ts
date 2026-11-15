import { expect, it, vi } from 'vitest';
import type Phaser from 'phaser';
import { MediaEffectsLayer } from '../src/game/entities/MediaEffectsLayer';
import { makeItem } from './fixtures/data';
import { CATALOG_BY_KEY } from '../src/game/catalog';
import { supportedRotations } from '../src/game/itemPose';
const object = (key: string, patch = {}) =>
  makeItem({
    item_key: key,
    rotation: 0,
    placement_version: 0,
    is_on: true,
    media_key: null,
    state_version: 0,
    ...patch,
  });
function setup() {
  const images: { destroy: ReturnType<typeof vi.fn>; setFrame: ReturnType<typeof vi.fn> }[] = [];
  const scene = {
    textures: { get: () => ({ has: () => true, add: vi.fn() }) },
    add: {
      image: () => {
        const img = {
          setOrigin: vi.fn().mockReturnThis(),
          setPosition: vi.fn().mockReturnThis(),
          setDepth: vi.fn().mockReturnThis(),
          setFlipX: vi.fn().mockReturnThis(),
          setVisible: vi.fn().mockReturnThis(),
          setFrame: vi.fn().mockReturnThis(),
          setAlpha: vi.fn().mockReturnThis(),
          destroy: vi.fn(),
        };
        images.push(img);
        return img;
      },
    },
  };
  return { layer: new MediaEffectsLayer(scene as unknown as Phaser.Scene), images };
}
it('has the three approved prices, footprints and only native front/flip support', () => {
  for (const [key, price, w] of [
    ['tv', 120, 2],
    ['record_player', 90, 2],
    ['piano', 160, 3],
  ] as const) {
    const c = CATALOG_BY_KEY[key];
    expect(c.price).toBe(price);
    expect(c.footprint).toEqual({ w, h: 2 });
    expect(supportedRotations(c)).toEqual([0]);
    expect(c.starter).toBeUndefined();
  }
});
it('uses the saved channel, static reduced-motion frame and short local piano feedback', () => {
  const { layer } = setup();
  layer.sync(
    [object('tv', { media_key: 'scenery' }), object('piano', { id: 'piano', is_on: false })],
    { active: true, reduced: false },
  );
  expect(layer.debug().items[0].frame).toBe('tv_scenery_0');
  for (let n = 0; n < 3; n++) layer.update(100);
  expect(layer.debug().items[0].frame).toBe('tv_scenery_1');
  layer.note('piano', 2);
  expect(layer.debug().items[1].frame).toBe('piano_2');
  for (let n = 0; n < 4; n++) layer.update(100);
  expect(layer.debug().items[1].frame).toBe('piano');
  layer.sync([object('tv', { media_key: 'programme' })], { active: true, reduced: true });
  layer.update(1000);
  expect(layer.debug().items[0].frame).toBe('tv_programme_0');
});
it('keeps image allocation bounded and tears down removed/hidden objects', () => {
  const { layer, images } = setup();
  for (let n = 0; n < 40; n++)
    layer.sync([object('record_player', { is_on: n % 2 === 0, flipped: n % 2 === 0 })], {
      active: true,
      reduced: false,
    });
  expect(images).toHaveLength(1);
  layer.sync([object('record_player')], { active: false, reduced: false });
  const state = layer.debug();
  layer.update(300);
  expect(layer.debug()).toEqual(state);
  layer.sync([], { active: true, reduced: false });
  expect(images[0].destroy).toHaveBeenCalledOnce();
  expect(layer.debug().count).toBe(0);
});
