import type Phaser from 'phaser';
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest';
import { PetsLayer } from '../src/game/entities/PetsLayer';
import { buildWalkGrid, pxToTile, tileCentre } from '../src/game/grid';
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
    setAngle() {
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

describe('a pet carries a caught ball back to the thrower', () => {
  const tile = { x: 2, y: 6 };
  const from = { x: 160, y: 120 };
  /** Throws and runs until the pet has the ball. `thrower` is where the thrower stands (null: not here). */
  function carrying(thrower: { current: { x: number; y: number } | null }) {
    const f = fixture();
    f.layer.addBall(f.pet.id, tile, undefined, from, () => thrower.current);
    for (let i = 0; i < 200 && !f.layer.debug()[0].carrying; i++) f.tick(0.05);
    return f;
  }
  const spot = tileCentre({ x: 12, y: 8 });

  it('keeps a carry on show for at least a second even when the thrower stands where the pet is', () => {
    // The host sends state every 500ms: a shorter carry could pass between packets and never show on the
    // other phone, or begin and end inside one frame here.
    const who = { current: spot as { x: number; y: number } | null };
    const f = carrying(who);
    const here = f.layer.debug()[0];
    who.current = { x: here.x, y: here.y }; // the thrower is right on the pet: nothing left to walk
    expect(here).toMatchObject({ carrying: true });
    for (let i = 0; i < 18; i++) f.tick(0.05); // 0.9 seconds
    expect(f.layer.debug()[0]).toMatchObject({ carrying: true });
    expect(f.layer.debug()[0].carryVisual).not.toBeNull();
    for (let i = 0; i < 20 && f.layer.debug()[0].carrying; i++) f.tick(0.05);
    expect(f.layer.debug()[0]).toMatchObject({ carrying: false, carryEnd: 'released' });
  });

  it('picks the ball up on the catch, walks to the thrower and puts it down there', () => {
    const f = carrying({ current: spot });
    expect(f.layer.debug()[0]).toMatchObject({ carrying: true, ball: false });
    expect(f.layer.debug()[0].carryVisual).not.toBeNull();
    for (let i = 0; i < 600 && f.layer.debug()[0].carrying; i++) f.tick(0.05);
    const pet = f.layer.debug()[0];
    expect(pet.carrying).toBe(false);
    expect(pet.carryVisual).toBeNull();
    expect(Math.hypot(pet.x - spot.x, pet.y - spot.y)).toBeLessThanOrEqual(10);
    // The put-down ball is shown briefly, then removed.
    f.tick(0.5);
    expect(f.images.filter((i) => !i.destroyed && i.texture.key === 'pet_play_ball')).toHaveLength(
      0,
    );
    f.layer.destroy();
  });

  it('follows a thrower who moves while the ball is carried', () => {
    const where = { current: spot as { x: number; y: number } | null };
    const f = carrying(where);
    where.current = tileCentre({ x: 3, y: 9 });
    for (let i = 0; i < 900 && f.layer.debug()[0].carrying; i++) f.tick(0.05);
    const pet = f.layer.debug()[0];
    expect(pet.carrying).toBe(false);
    expect(Math.hypot(pet.x - where.current.x, pet.y - where.current.y)).toBeLessThanOrEqual(10);
    f.layer.destroy();
  });

  it('drops the ball at once when the thrower is no longer in the room', () => {
    const where = { current: spot as { x: number; y: number } | null };
    const f = carrying(where);
    where.current = null;
    f.tick(0.05);
    expect(f.layer.debug()[0]).toMatchObject({ carrying: false, carryVisual: null });
    expect(f.images.filter((i) => !i.destroyed && i.texture.key === 'pet_play_ball')).toHaveLength(
      0,
    );
    f.layer.destroy();
  });

  it('gives up after ten seconds if the thrower cannot be reached', () => {
    const where = { current: spot as { x: number; y: number } | null };
    const f = carrying(where);
    const barrier = Array.from({ length: 12 }, (_, y) => ({ x: 8, y }));
    f.layer.setGrid(buildWalkGrid(16, 12, 3, barrier));
    for (let i = 0; i < 400 && f.layer.debug()[0].carrying; i++) f.tick(0.05);
    expect(f.layer.debug()[0].carrying).toBe(false);
    f.layer.destroy();
  });

  it('carries nothing when it was not told who threw (an older caller)', () => {
    const f = fixture();
    f.layer.addBall(f.pet.id, tile, undefined, from);
    for (let i = 0; i < 200 && f.layer.debug()[0].ball; i++) f.tick(0.05);
    expect(f.layer.debug()[0].carrying).toBe(false);
    f.layer.destroy();
  });

  it('a new throw replaces the carried ball, and leaving the room hides it', () => {
    const f = carrying({ current: spot });
    f.layer.addBall(f.pet.id, { x: 4, y: 7 }, undefined, from, () => spot);
    expect(f.layer.debug()[0]).toMatchObject({ carrying: false, carryVisual: null, ball: true });
    f.layer.destroy();
    expect(f.images.every((i) => i.destroyed)).toBe(true);
  });

  it('shows the host’s carry on the other phone and clears it when the host puts it down', () => {
    const f = fixture();
    const base = f.layer.debug()[0];
    const packet = (carrying: boolean, t: number) => ({
      host: 'a',
      t,
      pets: [
        {
          id: f.pet.id,
          x: base.x,
          y: base.y,
          dir: 'down' as const,
          anim: 'idle' as const,
          sleeping: false,
          carrying,
        },
      ],
    });
    f.layer.applyRemote(packet(true, 1));
    f.tick(0.1, false);
    expect(f.layer.debug()[0].carrying).toBe(true);
    expect(f.layer.debug()[0].carryVisual).not.toBeNull();
    f.layer.applyRemote(packet(false, 2));
    f.tick(0.1, false);
    expect(f.layer.debug()[0].carryVisual).toBeNull();
    // Becoming host mid-carry cannot continue it: dropped, never stuck.
    f.layer.applyRemote(packet(true, 3));
    f.tick(0.1, false);
    f.tick(0.1, true);
    expect(f.layer.debug()[0]).toMatchObject({ carrying: false, carryVisual: null });
    f.layer.destroy();
  });

  it('bounds repeated throw and catch cycles to the pet’s own drawings', () => {
    const f = carrying({ current: spot });
    for (let n = 0; n < 5; n++) {
      f.layer.addBall(f.pet.id, tile, undefined, from, () => spot);
      for (let i = 0; i < 600 && !f.layer.debug()[0].carrying; i++) f.tick(0.05);
    }
    expect(
      f.images.filter((i) => !i.destroyed && i.texture.key === 'pet_play_ball').length,
    ).toBeLessThanOrEqual(2);
    f.layer.destroy();
  });
});

describe('the other phone treats the host’s carry as the catch', () => {
  it('rewards the thrower and shows the catch even if the host reports it first', () => {
    const f = fixture();
    const base = f.layer.debug()[0];
    const caught = vi.fn();
    f.layer.addBall(f.pet.id, { x: 2, y: 6 }, caught, { x: 160, y: 120 });
    f.layer.applyRemote({
      host: 'a',
      t: 1,
      pets: [
        {
          id: f.pet.id,
          x: base.x,
          y: base.y,
          dir: 'down',
          anim: 'idle',
          sleeping: false,
          carrying: true,
        },
      ],
    });
    f.tick(0.1, false);
    expect(caught).toHaveBeenCalledTimes(1);
    expect(f.layer.debug()[0]).toMatchObject({ ball: false, catchSparkle: true, carrying: true });
    f.layer.destroy();
  });
});

describe('carry fallbacks are explained and robust', () => {
  const from = { x: 160, y: 120 };
  it('brings the ball to a free tile beside a thrower standing on a blocked tile', () => {
    const f = fixture();
    const blocked = { x: 12, y: 8 };
    f.layer.setGrid(buildWalkGrid(16, 12, 3, [blocked]));
    const thrower = tileCentre(blocked);
    f.layer.addBall(f.pet.id, { x: 2, y: 6 }, undefined, from, () => thrower);
    for (let i = 0; i < 200 && !f.layer.debug()[0].carrying; i++) f.tick(0.05);
    expect(f.layer.debug()[0].carrying).toBe(true);
    for (let i = 0; i < 900 && f.layer.debug()[0].carrying; i++) f.tick(0.05);
    const pet = f.layer.debug()[0];
    expect(pet.carryEnd).toBe('released');
    const tile = pxToTile(pet.x, pet.y);
    expect(Math.max(Math.abs(tile.x - blocked.x), Math.abs(tile.y - blocked.y))).toBe(1);
    f.layer.destroy();
  });

  it('records why a carry ended without being put down', () => {
    const f = fixture();
    const where = { current: tileCentre({ x: 12, y: 8 }) as { x: number; y: number } | null };
    f.layer.addBall(f.pet.id, { x: 2, y: 6 }, undefined, from, () => where.current);
    for (let i = 0; i < 200 && !f.layer.debug()[0].carrying; i++) f.tick(0.05);
    where.current = null;
    f.tick(0.05);
    expect(f.layer.debug()[0].carryEnd).toBe('no-thrower');
    f.layer.destroy();
  });
});

describe('a pet welcomes someone who has just arrived (#112)', () => {
  const arriver = tileCentre({ x: 12, y: 8 });
  const where = (point: { x: number; y: number } | null = arriver) => ({ current: point });
  function welcome(point = where()) {
    const f = fixture();
    f.layer.requestGreeting('partner', () => point.current);
    f.tick(0.05); // the host picks it up
    return { ...f, point };
  }
  const run = (f: ReturnType<typeof fixture>, seconds: number, hosting = true) => {
    for (let i = 0; i < seconds * 20 && f.layer.debug()[0].greeting; i++) f.tick(0.05, hosting);
  };

  beforeEach(() => {
    vi.useFakeTimers({ toFake: ['Date'] });
    vi.setSystemTime(new Date('2026-11-13T12:00:00Z'));
  });
  afterEach(() => vi.useRealTimers());

  it('walks up to them, then does its pat reaction facing them', () => {
    const f = welcome();
    expect(f.layer.debug()[0].greeting).toBe(true);
    run(f, 20);
    const pet = f.layer.debug()[0];
    expect(pet.greeting).toBe(false);
    expect(Math.hypot(pet.x - arriver.x, pet.y - arriver.y)).toBeLessThanOrEqual(24);
    expect(pet.floatingHeart).toBe(true);
    expect(pet.facingPlayer).not.toBeNull();
    f.layer.destroy();
  });

  /** A phone that is not the host has just heard from the real host, so it does not run the pets itself. */
  const follower = (f: ReturnType<typeof fixture>) =>
    f.layer.applyRemote({
      host: 'host',
      t: Date.now(),
      pets: [{ id: f.pet.id, x: 100, y: 100, dir: 'down', anim: 'idle', sleeping: false }],
    });

  it('tells the scene when it reaches them, so the other phone shows the same reaction', () => {
    const f = welcome();
    const reached = vi.fn();
    f.layer.onGreeted = reached;
    run(f, 20);
    expect(reached).toHaveBeenCalledTimes(1);
    expect(reached).toHaveBeenCalledWith(f.pet.id, arriver);
    f.layer.destroy();
  });

  it('is only acted on by the pet host, and a request nobody takes lapses', () => {
    const f = fixture();
    follower(f);
    f.layer.requestGreeting('partner', () => arriver);
    f.tick(0.05, false);
    expect(f.layer.debug()[0].greeting).toBe(false);
    vi.setSystemTime(Date.now() + 5000);
    f.tick(0.05, true);
    expect(f.layer.debug()[0].greeting).toBe(false); // too late: it lapsed
    f.layer.destroy();
  });

  it('drops the walk harmlessly if this phone stops being the host', () => {
    const f = welcome();
    expect(f.layer.debug()[0].greeting).toBe(true);
    follower(f);
    f.tick(0.05, false);
    expect(f.layer.debug()[0].greeting).toBe(false);
    f.layer.destroy();
  });

  it('sends only the nearest free pet', () => {
    const f = fixture();
    const far = makePet({ id: 'far', name: 'Far' });
    f.layer.sync([f.pet, far]);
    f.layer.requestGreeting('partner', () => arriver);
    f.tick(0.05);
    expect(f.layer.debug().filter((p) => p.greeting)).toHaveLength(1);
    f.layer.destroy();
  });

  it.each([
    [
      'a ball is thrown',
      (f: ReturnType<typeof fixture>) => f.layer.addBall(f.pet.id, { x: 2, y: 6 }),
    ],
    ['it is patted', (f: ReturnType<typeof fixture>) => f.layer.react(f.pet.id)],
    ['the pet is removed', (f: ReturnType<typeof fixture>) => f.layer.sync([])],
  ])('stops at once when %s', (_name, interrupt) => {
    const f = welcome();
    interrupt(f);
    f.tick(0.05);
    expect(f.layer.debug().some((p) => p.greeting)).toBe(false);
    f.layer.destroy();
  });

  it('stops when the arriver leaves, and never runs longer than eight seconds', () => {
    const left = welcome();
    left.point.current = null;
    left.tick(0.05);
    expect(left.layer.debug()[0].greeting).toBe(false);
    const slow = welcome();
    slow.tick(9);
    expect(slow.layer.debug()[0].greeting).toBe(false);
    left.layer.destroy();
    slow.layer.destroy();
  });

  it('does not use up the minute when no pet is free', () => {
    const f = fixture();
    f.layer.react(f.pet.id); // playing: not free
    f.layer.requestGreeting('partner', () => arriver);
    f.tick(0.05);
    expect(f.layer.debug()[0].greeting).toBe(false);
    for (let i = 0; i < 40; i++) f.tick(0.05); // the play ends
    f.layer.requestGreeting('partner', () => arriver);
    f.tick(0.05);
    expect(f.layer.debug()[0].greeting).toBe(true);
    f.layer.destroy();
  });

  it('is not repeated for the same person within a minute', () => {
    const f = welcome();
    run(f, 20); // greeted
    for (let i = 0; i < 40; i++) f.tick(0.05); // the reaction ends
    f.layer.requestGreeting('partner', () => arriver);
    f.tick(0.05);
    expect(f.layer.debug()[0].greeting).toBe(false);
    vi.setSystemTime(Date.now() + 61_000);
    // They are now across the room (the pet is already beside where they were, so it would arrive at once).
    f.layer.requestGreeting('partner', () => tileCentre({ x: 2, y: 6 }));
    f.tick(0.05);
    expect(f.layer.debug()[0].greeting).toBe(true);
    f.layer.destroy();
  });
});
