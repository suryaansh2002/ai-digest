import { describe, expect, it, vi } from 'vitest';
import type Phaser from 'phaser';
import { Avatar, createAvatarAnims } from '../src/game/entities/Avatar';
import { FURNITURE_POSE_TEXTURE, type FurniturePoseTarget } from '../src/game/furniturePoseArt';
import { useSettings } from '../src/lib/settings';

vi.mock('phaser', () => ({
  default: {
    Display: { Color: { HexStringToColor: () => ({ color: 0xe8527a }) } },
    Math: {
      Linear: (a: number, b: number, t: number) => a + (b - a) * t,
      Clamp: (n: number, min: number, max: number) => Math.max(min, Math.min(max, n)),
    },
  },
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
      angle: 0,
      text: '',
      width: 20,
      visible: true,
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
      setVisible: vi.fn((visible: boolean) => {
        object.visible = visible;
        return object;
      }),
      setFrame: vi.fn((frame: number) => {
        object.frame = { name: frame, width: 48, height: 48 };
        return object;
      }),
      setFlipX: vi.fn(() => object),
      setAngle: vi.fn(function (angle: number) {
        object.angle = angle;
        return object;
      }),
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
  const images: ReturnType<typeof node>[] = [];
  let textCount = 0;
  const scene = {
    time: { now: 0 },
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
    add: {
      sprite: () => sprite,
      ellipse: () => ring,
      text: () => (textCount++ === 0 ? label : node()),
      image: () => {
        const image = node();
        images.push(image);
        return image;
      },
    },
  };
  return { scene: scene as unknown as Phaser.Scene, animations, sprite, ring, label, images };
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

describe('furniture pose priority and cleanup', () => {
  const target: FurniturePoseTarget = {
    item: 'sofa',
    placement: 'v1',
    spot: 'A',
    label: 'down',
    action: 'sit',
    x: 128,
    y: 104,
    depth: 120,
    flipped: false,
  };
  function create() {
    useSettings.setState({ motion: 'full' });
    const stub = sceneStub();
    const avatar = new Avatar(stub.scene, 104, 152, 'char_05', 'Ari', '#7FD6B2');
    return { ...stub, avatar };
  }
  it('keeps a valid pose through idle/run refreshes without moving the logical walking position', () => {
    const { avatar, scene, images, sprite, ring } = create();
    avatar.setFurniturePose(target);
    Object.assign(scene.time, { now: 300 });
    avatar.anim = 'run';
    avatar.refresh();
    expect(avatar.debug().furniture?.phase).toBe('hold');
    expect(avatar.debug()).toMatchObject({ x: 104, y: 152 });
    expect(images).toHaveLength(1);
    expect(sprite.visible).toBe(false);
    expect(ring.visible).toBe(false);
    expect(images[0].visible).toBe(true);
  });
  it('restores normal sprites, rings and labels after exit, and immediately on movement cancellation', () => {
    const { avatar, scene, sprite, ring, label } = create();
    avatar.setFurniturePose(target);
    Object.assign(scene.time, { now: 300 });
    avatar.refresh();
    avatar.setFurniturePose(null);
    Object.assign(scene.time, { now: 550 });
    avatar.refresh();
    expect(avatar.debug().furniture).toBeNull();
    expect(sprite.visible && ring.visible && label.visible).toBe(true);
    expect(avatar.debug().labelY).toBe(124);
    avatar.setFurniturePose(target);
    avatar.setFurniturePose(null, true);
    expect(avatar.debug().furniture).toBeNull();
    expect(sprite.visible).toBe(true);
  });
  it('turns a lying figure about its head on a turned bed, and puts the cell back for the next pose', () => {
    const { avatar, scene, images } = create();
    avatar.setFurniturePose({ ...target, label: 'sleep-full', action: 'sleep', angle: 90 });
    Object.assign(scene.time, { now: 300 });
    avatar.refresh();
    const sprite = images[0] as unknown as {
      angle: number;
      originX: number;
      originY: number;
      x: number;
      y: number;
    };
    expect(sprite.angle).toBe(90);
    // The anchor (the head) stays on the spot: the cell turns about it instead of about its corner.
    expect(sprite.originX).toBeGreaterThan(0);
    expect(sprite.originY).toBeGreaterThan(0);
    expect([sprite.x, sprite.y]).toEqual([target.x, target.y]);
    avatar.setFurniturePose(null, true);
    avatar.setFurniturePose(target);
    Object.assign(scene.time, { now: 600 });
    avatar.refresh();
    expect(sprite.angle).toBe(0);
    expect([sprite.originX, sprite.originY]).toEqual([0, 0]);
  });
  it('never allocates a new pose sprite for each interaction or appearance change', () => {
    const { avatar, images } = create();
    for (let i = 0; i < 50; i++) {
      avatar.setFurniturePose(target);
      avatar.setIdentity(i % 2 ? 'char_01' : 'char_05', 'Name', '#7FD6B2');
      avatar.setFurniturePose(null, true);
    }
    expect(images).toHaveLength(1);
    avatar.destroy();
    expect(images[0].destroy).toHaveBeenCalledOnce();
  });
  it('keeps a standing avatar visible when the pose texture is missing', () => {
    const { avatar, scene, sprite } = create();
    vi.mocked(scene.textures.exists).mockImplementation((key) => key !== FURNITURE_POSE_TEXTURE);
    avatar.setFurniturePose(target);
    expect(avatar.debug().furniture).toBeNull();
    expect(sprite.visible).toBe(true);
  });
});

describe('a wave over an avatar (#112)', () => {
  function create() {
    useSettings.setState({ motion: 'full' });
    const stub = sceneStub();
    const avatar = new Avatar(stub.scene, 104, 152, 'char_05', 'Ari', '#7FD6B2');
    return { ...stub, avatar };
  }

  it('shows one 👋 for two seconds, then removes it, and never stacks them', () => {
    const { avatar, scene } = create();
    const add = vi.spyOn(scene.add, 'text');
    avatar.wave();
    avatar.wave();
    avatar.wave();
    expect(add).toHaveBeenCalledTimes(1); // one bubble however many waves
    expect(avatar.debug().waving).toBe(true);
    Object.assign(scene.time, { now: 1999 });
    avatar.refresh();
    expect(avatar.debug().waving).toBe(true);
    Object.assign(scene.time, { now: 2001 });
    avatar.refresh();
    expect(avatar.debug().waving).toBe(false);
  });

  it('bobs with full motion and holds still with reduced motion', () => {
    const positions = (motion: 'full' | 'reduce') => {
      const { avatar, scene } = create();
      useSettings.setState({ motion });
      const added: { y: number }[] = [];
      const real = scene.add.text;
      vi.spyOn(scene.add, 'text').mockImplementation((...args) => {
        const t = (real as (...a: unknown[]) => { y: number })(...args);
        added.push(t);
        return t as never;
      });
      avatar.wave();
      const ys = new Set<number>();
      for (const now of [0, 200, 400, 600, 800]) {
        Object.assign(scene.time, { now });
        avatar.refresh();
        ys.add(added.at(-1)!.y);
      }
      return ys.size;
    };
    expect(positions('full')).toBeGreaterThan(1);
    expect(positions('reduce')).toBe(1);
  });

  it('is removed when the avatar is hidden or destroyed', () => {
    const { avatar } = create();
    avatar.wave();
    avatar.setVisible(false);
    avatar.refresh();
    expect(avatar.debug().waving).toBe(false);
    avatar.wave();
    avatar.destroy();
  });
});
