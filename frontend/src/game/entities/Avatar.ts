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

  setVisible(v: boolean) {
    this.sprite.setVisible(v);
    this.ring.setVisible(v);
    this.label.setVisible(v);
  }

  /** Call after changing x/y/dir/anim. Depth = feet y, so avatars sort behind/in front of furniture. */
  refresh(force = false) {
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
    };
  }
}
