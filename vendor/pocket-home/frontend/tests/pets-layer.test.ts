import type Phaser from 'phaser';
import { beforeEach, describe, expect, it, vi } from 'vitest';
import { PetsLayer } from '../src/game/entities/PetsLayer';
import { buildWalkGrid, tileCentre } from '../src/game/grid';
import { useSettings } from '../src/lib/settings';
import { makePet } from './fixtures/data';

/** Drawing boundary only: pet simulation, routing and lifecycle run as production code. */
function fixture() {
  class Drawing {
    x = 0;
    y = 0;
    visible = true;
    destroyed = false;
    text = '';
    texture = { key: '' };
    alpha = 1;
    anims = { stop: vi.fn() };
    setOrigin() {
      return this;
    }
    setDepth() {
      return this;
    }
    setAlpha(alpha: number) {
      this.alpha = alpha;
      return this;
    }
    setScale() {
      return this;
    }
    setTint() {
      return this;
    }
    setFlipX() {
      return this;
    }
    setFrame() {
      return this;
    }
    play() {
      return this;
    }
    setText(text: string) {
      this.text = text;
      return this;
    }
    setVisible(visible: boolean) {
      this.visible = visible;
      return this;
    }
    setPosition(x: number, y: number) {
      this.x = x;
      this.y = y;
      return this;
    }
    destroy() {
      this.destroyed = true;
    }
  }
  const texts: Drawing[] = [];
  const images: Drawing[] = [];
  const textures = new Set<string>();
  const scene = {
    textures: {
      exists: (key: string) => textures.has(key),
      generate: (key: string) => textures.add(key),
    },
    add: {
      sprite: (x: number, y: number) => new Drawing().setPosition(x, y),
      image: (x: number, y: number, key: string) => {
        const image = new Drawing().setPosition(x, y);
        image.texture.key = key;
        images.push(image);
        return image;
      },
      text: (x: number, y: number, text: string) => {
        const drawing = new Drawing().setPosition(x, y).setText(text);
        texts.push(drawing);
        return drawing;
      },
    },
    tweens: { add: vi.fn() },
    time: { delayedCall: vi.fn() },
  } as unknown as Phaser.Scene;
  const layer = new PetsLayer(scene, () => 0.5);
  const pet = makePet();
  layer.sync([pet]);
  const tick = (dt: number, hosting = true) => layer.update(dt, hosting, 'me', () => undefined);
  return { layer, pet, texts, images, tick };
}

beforeEach(() => useSettings.setState({ motion: 'full' }));

describe('pet effects stay inside their room and resource bounds', () => {
  it('removes floating hearts on leaving the living room', () => {
    const { layer, pet, texts } = fixture();
    layer.react(pet.id);
    const heart = texts.at(-1)!;
    expect(heart.destroyed).toBe(false);
    layer.setVisible(false);
    expect(heart.destroyed).toBe(true);
    layer.destroy();
  });

  it('bounds repeated pats to one floating heart per pet and releases it on destroy', () => {
    const { layer, pet, texts } = fixture();
    for (let i = 0; i < 30; i++) layer.react(pet.id);
    // One mood label plus one transient heart, irrespective of tap count.
    expect(texts.filter((text) => !text.destroyed)).toHaveLength(2);
    layer.destroy();
    expect(texts.every((text) => text.destroyed)).toBe(true);
  });

  it('rejects blocked and unreachable ball destinations', () => {
    const { layer, pet } = fixture();
    expect(layer.addBall(pet.id, { x: 0, y: 0 })).toBe(false);
    const barrier = Array.from({ length: 12 }, (_, y) => ({ x: 5, y }));
    layer.setGrid(buildWalkGrid(16, 12, 3, barrier));
    expect(layer.addBall(pet.id, { x: 2, y: 6 })).toBe(false);
    expect(layer.debug()[0].ball).toBe(false);
    layer.destroy();
  });

  it('animates the ball in flight, lands before catching, and releases both drawings', () => {
    const { layer, pet, tick, images } = fixture();
    const tile = { x: 2, y: 6 };
    const from = { x: 160, y: 120 };
    const caught = vi.fn();
    layer.addBall(pet.id, tile, caught, from);
    const ball = images.at(-1)!;
    expect([ball.x, ball.y]).toEqual([from.x, from.y]);
    tick(0.15);
    expect(layer.debug()[0].ballVisual?.airborne).toBe(true);
    expect(ball.x).toBeGreaterThan(tileCentre(tile).x);
    expect(ball.x).toBeLessThan(from.x);
    expect(caught).not.toHaveBeenCalled();
    for (let i = 0; i < 120 && layer.debug()[0].ball; i++) tick(0.05);
    expect(caught).toHaveBeenCalledTimes(1);
    expect(images.slice(0, 2).every((image) => image.destroyed)).toBe(true);
    expect(layer.debug()[0].catchSparkle).toBe(true);
    expect(layer.debug()[0].floatingHeart).toBe(false);
    tick(0.7);
    expect(images.every((image) => image.destroyed)).toBe(true);
    layer.destroy();
  });

  it('bounds the ready cue to one image and clears it on cancellation or leaving the room', () => {
    const { layer, images } = fixture();
    for (let i = 0; i < 20; i++) layer.prepareThrow({ x: 100 + i, y: 100 });
    expect(images).toHaveLength(1);
    expect(layer.debugReadyBall()).toMatchObject({ x: 126, visible: true });
    layer.prepareThrow(null);
    expect(images[0].destroyed).toBe(true);
    layer.prepareThrow({ x: 100, y: 100 });
    layer.setVisible(false);
    expect(layer.debugReadyBall()).toBeNull();
    expect(images.every((image) => image.destroyed)).toBe(true);
    layer.destroy();
  });

  it('faces the person during a pat, then releases the temporary facing', () => {
    const { layer, pet, tick } = fixture();
    const before = layer.debug()[0];
    layer.react(pet.id, { x: before.x - 50, y: before.y });
    tick(0.1);
    expect(layer.debug()[0]).toMatchObject({ facingPlayer: 'left', pose: 'pat_left_play' });
    expect(layer.debug()[0].x).toBe(before.x);
    tick(1.3);
    expect(layer.debug()[0].facingPlayer).toBeNull();
    layer.destroy();
  });

  it('cleans a catch sparkle on room hiding and on pet removal', () => {
    useSettings.setState({ motion: 'reduce' });
    const { layer, pet, tick, images } = fixture();
    const at = layer.debug()[0];
    const tile = { x: Math.floor(at.x / 16), y: Math.floor(at.y / 16) };
    layer.addBall(pet.id, tile);
    tick(0.01);
    expect(layer.debug()[0].catchSparkle).toBe(true);
    layer.setVisible(false);
    expect(layer.debug()[0].catchSparkle).toBe(false);
    layer.setVisible(true);
    layer.addBall(pet.id, tile);
    tick(0.01);
    layer.sync([]);
    expect(images.every((image) => image.destroyed)).toBe(true);
    layer.destroy();
  });

  it('removes a ball whose destination becomes blocked by furniture', () => {
    const { layer, pet, tick, images } = fixture();
    const tile = { x: 2, y: 6 };
    layer.addBall(pet.id, tile);
    layer.setGrid(buildWalkGrid(16, 12, 3, [tile]));
    tick(0.05);
    expect(layer.debug()[0].ball).toBe(false);
    expect(images.every((image) => image.destroyed)).toBe(true);
    layer.destroy();
  });

  it('replacing a throw releases the old ball and shadow instead of accumulating drawings', () => {
    const { layer, pet, images } = fixture();
    layer.addBall(pet.id, { x: 2, y: 6 });
    layer.addBall(pet.id, { x: 3, y: 6 });
    expect(images.filter((image) => !image.destroyed)).toHaveLength(2);
    layer.destroy();
    expect(images.every((image) => image.destroyed)).toBe(true);
  });

  it('expires hearts and removes them when the pet leaves', () => {
    const { layer, pet, tick, texts } = fixture();
    layer.react(pet.id);
    tick(1);
    expect(texts.at(-1)?.destroyed).toBe(true);
    layer.react(pet.id);
    layer.sync([]);
    expect(texts.every((text) => text.destroyed)).toBe(true);
    layer.destroy();
  });

  it('keeps valid partner balls simulated while hidden, without a local retrieve sound', () => {
    const { layer, pet, tick } = fixture();
    layer.setVisible(false);
    const caught = vi.fn();
    const position = layer.debug()[0];
    const tile = { x: Math.floor(position.x / 16), y: Math.floor(position.y / 16) };
    expect(layer.addBall(pet.id, tile, caught)).toBe(true);
    for (let i = 0; i < 20; i++) tick(0.05);
    expect(layer.debug()[0].ball).toBe(false);
    expect(caught).not.toHaveBeenCalled();
    layer.destroy();
  });

  it('expires and releases a ball if no host reaches it', () => {
    const { layer, pet, tick, images, texts } = fixture();
    layer.addBall(pet.id, { x: 2, y: 6 });
    tick(13);
    expect(layer.debug()[0].ball).toBe(false);
    layer.destroy();
    expect([...images, ...texts].every((drawing) => drawing.destroyed)).toBe(true);
  });

  it('draws a consistent ball at its destination when reduced motion is selected', () => {
    useSettings.setState({ motion: 'reduce' });
    const { layer, pet, images } = fixture();
    const tile = { x: 2, y: 6 };
    layer.addBall(pet.id, tile);
    expect(images).toHaveLength(2); // shadow and ball, independent of emoji fonts
    const centre = tileCentre(tile);
    expect(images.at(-1)?.x).toBe(centre.x);
    layer.destroy();
  });
});
