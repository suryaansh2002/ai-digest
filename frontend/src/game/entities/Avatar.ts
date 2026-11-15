import { inkFor } from '../../lib/colour';
import Phaser from 'phaser';
import {
  characterKeys,
  characterOrFallback,
  characterLayout,
  characterFrames,
  DIR_ORDER,
} from '../characters';
import { TILE_SIZE } from '../config';
import type { Anim, Dir } from '../movement';
import {
  FURNITURE_POSE_TEXTURE,
  characterFurniturePose,
  furnitureAnimationFrame,
  type FurniturePoseTarget,
} from '../furniturePoseArt';
import { reducedMotion } from '../../lib/settings';

/** How long a wave bubble shows above someone (#112). */
export const WAVE_MS = 2000;

export const spriteKey = (character: string, anim: Anim) =>
  `${characterOrFallback(character)}_${anim}`;

function availableCharacter(scene: Phaser.Scene, key: string) {
  const character = characterOrFallback(key);
  return ['idle', 'run'].every((action) => scene.textures.exists(`${character}_${action}`))
    ? character
    : 'char_01';
}

/** Registers idle/run animations for every character, once. */
export function createAvatarAnims(scene: Phaser.Scene) {
  for (const character of characterKeys) {
    const layout = characterLayout(character);
    for (const anim of ['idle', 'run'] as const) {
      if (!scene.textures.exists(spriteKey(character, anim))) continue;
      DIR_ORDER.forEach((dir) => {
        const key = `${character}_${anim}_${dir}`;
        if (scene.anims.exists(key)) return;
        scene.anims.create({
          key,
          frames: scene.anims.generateFrameNumbers(
            spriteKey(character, anim),
            characterFrames(character, dir),
          ),
          frameRate: anim === 'run' ? layout.runFps : layout.idleFps,
          repeat: -1,
        });
      });
    }
  }
}

/** A character sprite with a coloured ring under its feet and a name label. x/y = centre of its tile. */
export class Avatar {
  x: number;
  y: number;
  dir: Dir = 'down';
  anim: Anim = 'idle';
  private sprite: Phaser.GameObjects.Sprite;
  private ring: Phaser.GameObjects.Ellipse;
  private label: Phaser.GameObjects.Text;
  private character: string;
  private poseSprite: Phaser.GameObjects.Image | null = null;
  private sleepMarker: Phaser.GameObjects.Text | null = null;
  private waveBubble: Phaser.GameObjects.Text | null = null;
  private waveUntil = 0;
  private furniture: {
    target: FurniturePoseTarget;
    phase: 'enter' | 'hold' | 'exit';
    since: number;
    from: { x: number; y: number };
  } | null = null;
  private visible = true;

  constructor(
    private readonly scene: Phaser.Scene,
    x: number,
    y: number,
    character: string,
    name: string,
    accent: string,
  ) {
    this.x = x;
    this.y = y;
    this.character = availableCharacter(scene, character);
    const ac = Phaser.Display.Color.HexStringToColor(accent).color;
    this.ring = scene.add.ellipse(x, y + 6, 18, 8, ac, 0.55).setStrokeStyle(1, ac);
    this.sprite = scene.add.sprite(x, y + 8, spriteKey(this.character, 'idle')).setOrigin(0.5, 1);
    this.label = scene.add
      .text(x, y - 24, name, {
        fontFamily: '"Pixelify Sans", monospace',
        fontSize: '6px',
        color: inkFor(accent),
        backgroundColor: accent,
        padding: { x: 2, y: 0 },
        resolution: 2,
      })
      .setOrigin(0.5, 1);
    this.refresh();
  }

  setIdentity(character: string, name: string, accent: string) {
    this.character = availableCharacter(this.scene, character);
    this.label.setText(name);
    const ac = Phaser.Display.Color.HexStringToColor(accent).color;
    this.ring.setFillStyle(ac, 0.55).setStrokeStyle(1, ac);
    this.label.setColor(inkFor(accent)).setBackgroundColor(accent);
    this.refresh(true);
  }

  /** A small 👋 above them for a moment. Static with reduced motion; the same for every character. */
  wave() {
    this.waveUntil = this.scene.time.now + WAVE_MS;
    this.waveBubble ??= this.scene.add
      .text(0, 0, '👋', { fontFamily: 'sans-serif', fontSize: '9px', resolution: 2 })
      .setOrigin(0.5, 1)
      .setDepth(10001);
    this.drawWave();
  }

  private drawWave() {
    const bubble = this.waveBubble;
    if (!bubble) return;
    const now = this.scene.time.now;
    if (now >= this.waveUntil || !this.visible) {
      bubble.destroy();
      this.waveBubble = null;
      return;
    }
    const bob = reducedMotion() ? 0 : Math.round(Math.sin(now / 130) * 2);
    bubble
      .setVisible(true)
      .setPosition(
        Math.round(this.x + 9),
        Math.round(this.y - characterLayout(this.character).labelOffset - 5 + bob),
      );
  }

  setVisible(v: boolean) {
    this.visible = v;
    if (this.furniture) {
      this.refresh();
      return;
    }
    this.sprite.setVisible(v);
    this.ring.setVisible(v);
    this.label.setVisible(v);
  }

  /** Call after changing x/y/dir/anim. Depth = feet y, so avatars sort behind/in front of furniture. */
  refresh(force = false) {
    this.drawWave();
    if (this.drawFurniturePose()) return;
    this.poseSprite?.setVisible(false);
    this.sleepMarker?.setVisible(false);
    this.sprite.setVisible(this.visible);
    this.ring.setVisible(this.visible);
    this.label.setVisible(this.visible);
    const animKey = `${this.character}_${this.anim}_${this.dir}`;
    if (force || this.sprite.anims.currentAnim?.key !== animKey) this.sprite.play(animKey, true);
    this.sprite.setPosition(Math.round(this.x), Math.round(this.y + TILE_SIZE / 2));
    this.ring.setPosition(Math.round(this.x), Math.round(this.y + 6));
    this.label.setPosition(
      Math.round(this.x),
      Math.round(this.y - characterLayout(this.character).labelOffset),
    );
    this.sprite.setDepth(this.y);
    this.ring.setDepth(this.y - 0.5);
    this.label.setDepth(10000);
  }

  destroy() {
    this.poseSprite?.destroy();
    this.sleepMarker?.destroy();
    this.waveBubble?.destroy();
    this.waveBubble = null;
    this.furniture = null;
    this.sprite.destroy();
    this.ring.destroy();
    this.label.destroy();
  }

  /** Read-only render evidence used by the development room hook. */
  debug() {
    return {
      x: this.x,
      y: this.y,
      anim: this.anim,
      dir: this.dir,
      character: this.character,
      texture: this.sprite.texture.key,
      frame: this.sprite.frame.name,
      frameWidth: this.sprite.frame.width,
      frameHeight: this.sprite.frame.height,
      feetY: this.sprite.y,
      originX: this.sprite.originX,
      originY: this.sprite.originY,
      depth: this.sprite.depth,
      labelY: this.label.y,
      name: this.label.text,
      waving: this.waveBubble !== null,
      furniture: this.furniture ? { ...this.furniture.target, phase: this.furniture.phase } : null,
    };
  }

  canUseFurniture(label: string) {
    return (
      this.scene.textures.exists(FURNITURE_POSE_TEXTURE) &&
      !!characterFurniturePose(this.character, label)
    );
  }
  setFurniturePose(target: FurniturePoseTarget | null, immediate = false) {
    if (!target) {
      if (this.furniture && !immediate && !reducedMotion() && this.furniture.phase !== 'exit') {
        this.furniture = { ...this.furniture, phase: 'exit', since: this.scene.time.now };
      } else if (immediate || reducedMotion()) this.furniture = null;
      this.refresh();
      return;
    }
    if (!this.canUseFurniture(target.label)) return;
    if (
      this.furniture &&
      this.furniture.phase !== 'exit' &&
      this.furniture.target.item === target.item &&
      this.furniture.target.spot === target.spot &&
      this.furniture.target.placement === target.placement
    )
      return;
    this.furniture = {
      target,
      phase: reducedMotion() ? 'hold' : 'enter',
      since: this.scene.time.now,
      from: { x: this.x, y: this.y + 8 },
    };
    this.refresh();
  }
  furniturePose() {
    return this.furniture?.target ?? null;
  }
  furnitureAnchored() {
    return this.furniture?.phase === 'hold';
  }
  private drawFurniturePose() {
    const state = this.furniture;
    if (!state) return false;
    let elapsed = Math.max(0, this.scene.time.now - state.since);
    if (!this.canUseFurniture(state.target.label)) {
      this.furniture = null;
      return false;
    }
    if (state.phase === 'exit' && (elapsed >= 240 || reducedMotion())) {
      this.furniture = null;
      return false;
    }
    if (state.phase === 'enter' && (elapsed >= 240 || reducedMotion())) {
      state.phase = 'hold';
      state.since = this.scene.time.now;
      elapsed = 0;
    }
    const frame = furnitureAnimationFrame(
      this.character,
      state.target.label,
      state.phase,
      elapsed,
      reducedMotion(),
    );
    if (!frame) {
      this.furniture = null;
      return false;
    }
    this.poseSprite ??= this.scene.add.image(0, 0, FURNITURE_POSE_TEXTURE).setOrigin(0);
    const t = state.phase === 'hold' ? 1 : Math.min(1, elapsed / 240);
    const x =
      state.phase === 'enter'
        ? Phaser.Math.Linear(state.from.x, state.target.x, t)
        : state.phase === 'exit'
          ? Phaser.Math.Linear(state.target.x, this.x, t)
          : state.target.x;
    const y =
      state.phase === 'enter'
        ? Phaser.Math.Linear(state.from.y, state.target.y, t)
        : state.phase === 'exit'
          ? Phaser.Math.Linear(state.target.y, this.y + 8, t)
          : state.target.y;
    const ox = state.target.flipped ? 47 - frame.origin[0] : frame.origin[0];
    const angle = state.target.angle ?? 0;
    this.sprite.setVisible(false);
    this.ring.setVisible(false);
    // A turned bed lies the figure along it: turn the cell about the head (its anchor) by a quarter.
    this.poseSprite
      .setVisible(this.visible)
      .setFrame(frame.frame)
      .setFlipX(state.target.flipped)
      .setOrigin(angle ? ox / 48 : 0, angle ? frame.origin[1] / 48 : 0)
      .setAngle(angle)
      .setPosition(
        angle ? Math.round(x) : Math.round(x - ox),
        angle ? Math.round(y) : Math.round(y - frame.origin[1]),
      )
      .setDepth(state.target.depth);
    this.label
      .setVisible(this.visible)
      .setPosition(
        Math.round(Phaser.Math.Clamp(x, this.label.width / 2 + 2, 254 - this.label.width / 2)),
        angle
          ? Math.round(y - 16 - (state.target.labelLift ?? 0))
          : Math.round(y - frame.origin[1] + frame.bounds[1] - 4 - (state.target.labelLift ?? 0)),
      )
      .setDepth(10000);
    if (state.target.action === 'sleep' && state.phase === 'hold') {
      this.sleepMarker ??= this.scene.add
        .text(0, 0, 'Zzz', {
          fontFamily: 'monospace',
          fontSize: '6px',
          color: '#3a2e4f',
          backgroundColor: '#f3eeff',
        })
        .setDepth(9999);
      this.sleepMarker
        .setVisible(this.visible)
        .setPosition(
          Math.round(
            Phaser.Math.Clamp(
              angle ? x + (angle === 90 ? 6 : -16) : x + (state.target.spot === 'B' ? 14 : -22),
              2,
              234,
            ),
          ),
          Math.round(
            (angle ? y - 12 : y - frame.origin[1] + frame.bounds[1] + 2) +
              (reducedMotion() ? 0 : Math.sin(elapsed / 700) * 1.5),
          ),
        );
    } else this.sleepMarker?.setVisible(false);
    return true;
  }
}
