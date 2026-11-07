import { describe, expect, it, vi } from 'vitest';
import type Phaser from 'phaser';
import { Avatar, createAvatarAnims } from '../src/game/entities/Avatar';

vi.mock('phaser', () => ({
  default: { Display: { Color: { HexStringToColor: () => ({ color: 0xe8527a }) } } },
}));

function sceneStub() {
  const animations = new Map<string, { key: string; frameRate: number }>();
  const node = () => {
    const object = {
      x: 0,
      y: 0,
      depth: 0,
      originX: 0,
      originY: 0,
      text: '',
      texture: { key: '' },
      frame: { name: 0, width: 16, height: 32 },
      anims: { currentAnim: null as { key: string } | null },
      setOrigin: vi.fn(function (x: number, y: number) {
        object.originX = x;
        object.originY = y;
        return object;
      }),
      setPosition: vi.fn(function (x: number, y: number) {
        object.x = x;
        object.y = y;
        return object;
      }),
      setDepth: vi.fn(function (depth: number) {
        object.depth = depth;
        return object;
      }),
      setText: vi.fn(function (text: string) {
        object.text = text;
        return object;
      }),
      setStrokeStyle: vi.fn(() => object),
      setFillStyle: vi.fn(() => object),
      setColor: vi.fn(() => object),
      setBackgroundColor: vi.fn(() => object),
      setVisible: vi.fn(() => object),
      destroy: vi.fn(),
      play: vi.fn(function (key: string) {
        object.anims.currentAnim = { key };
        return object;
      }),
    };
    return object;
  };
  const sprite = node();
  const ring = node();
  const label = node();
  const scene = {
    textures: { exists: vi.fn(() => true) },
    anims: {
      exists: (key: string) => animations.has(key),
      create: vi.fn((config: { key: string; frameRate: number }) =>
        animations.set(config.key, config),
      ),
      generateFrameNumbers: vi.fn(
        (_texture: string, range: { start: number; end: number }) => range,
      ),
    },
    add: { sprite: () => sprite, ellipse: () => ring, text: () => label },
  };
  return { scene: scene as unknown as Phaser.Scene, animations, sprite, ring, label };
}

describe('native avatar animation and identity changes', () => {
  it('falls back for a missing sheet without rewriting the requested profile key', () => {
    const { scene, animations } = sceneStub();
    vi.mocked(scene.textures.exists).mockImplementation((key) => key !== 'char_05_run');
    createAvatarAnims(scene);
    expect(animations.has('char_05_run_down')).toBe(false);
    const avatar = new Avatar(scene, 104, 152, 'char_05', 'Ada', '#E8527A');
    expect(avatar.debug().character).toBe('char_01');
    avatar.setIdentity('char_08', 'Noor', '#E8527A');
    expect(avatar.debug().character).toBe('char_08');
    avatar.setIdentity('char_05', 'Ada', '#E8527A');
    expect(avatar.debug().character).toBe('char_01');
  });
  it('registers bounded, correctly timed direction ranges exactly once', () => {
    const { scene, animations } = sceneStub();
    createAvatarAnims(scene);
    expect(animations.size).toBe(64);
    expect(animations.get('char_01_run_down')).toMatchObject({
      frameRate: 12,
      frames: { start: 18, end: 23 },
    });
    expect(animations.get('char_05_idle_up')).toMatchObject({
      frameRate: 4,
      frames: { start: 4, end: 7 },
    });
    expect(animations.get('char_08_run_down')).toMatchObject({
      frameRate: 8,
      frames: { start: 12, end: 15 },
    });
    createAvatarAnims(scene);
    expect(scene.anims.create).toHaveBeenCalledTimes(64);
  });

  it('preserves movement, facing and world feet when swapping families and cleans all objects', () => {
    const { scene, sprite, ring, label } = sceneStub();
    const avatar = new Avatar(scene, 104, 152, 'char_01', 'Ada', '#E8527A');
    avatar.dir = 'left';
    avatar.anim = 'run';
    avatar.x = 120;
    avatar.y = 160;
    avatar.setIdentity('char_08', 'Noor', '#7FD6B2');
    expect(sprite.play).toHaveBeenLastCalledWith('char_08_run_left', true);
    expect(avatar.debug()).toMatchObject({
      x: 120,
      y: 160,
      dir: 'left',
      anim: 'run',
      character: 'char_08',
      originX: 0.5,
      originY: 1,
      feetY: 168,
      depth: 160,
      labelY: 132,
      name: 'Noor',
    });
    expect(ring.setPosition).toHaveBeenLastCalledWith(120, 166);
    avatar.setIdentity('char_03', 'Chloe', '#E8527A');
    expect(sprite.play).toHaveBeenLastCalledWith('char_03_run_left', true);
    expect(avatar.debug()).toMatchObject({ feetY: 168, depth: 160, labelY: 136 });
    avatar.destroy();
    for (const object of [sprite, ring, label]) expect(object.destroy).toHaveBeenCalledOnce();
  });
});
