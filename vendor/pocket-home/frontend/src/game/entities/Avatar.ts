import { inkFor } from '../../lib/colour';
import Phaser from 'phaser';
import { CHARACTERS, characterOrFallback, DIR_ORDER, FRAMES_PER_DIR } from '../characters';
import { TILE_SIZE } from '../config';
import type { Anim, Dir } from '../movement';

export const spriteKey = (character: string, anim: Anim) =>
  `${characterOrFallback(character)}_${anim}`;

/** Registers idle/run animations for every character, once. */
export function createAvatarAnims(scene: Phaser.Scene) {
  for (const character of Object.keys(CHARACTERS)) {
    for (const anim of ['idle', 'run'] as const) {
      DIR_ORDER.forEach((dir, i) => {
        const key = `${character}_${anim}_${dir}`;
        if (scene.anims.exists(key)) return;
        scene.anims.create({
          key,
          frames: scene.anims.generateFrameNumbers(spriteKey(character, anim), {
            start: i * FRAMES_PER_DIR,
            end: i * FRAMES_PER_DIR + FRAMES_PER_DIR - 1,
          }),
          frameRate: anim === 'run' ? 12 : 6,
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
    scene: Phaser.Scene,
    x: number,
    y: number,
    character: string,
    name: string,
    accent: string,
  ) {
    this.x = x;
    this.y = y;
    this.character = characterOrFallback(character);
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
    this.character = characterOrFallback(character);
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
    this.label.setPosition(Math.round(this.x), Math.round(this.y - 24));
    this.sprite.setDepth(this.y);
    this.ring.setDepth(this.y - 0.5);
    this.label.setDepth(10000);
  }

  destroy() {
    this.sprite.destroy();
    this.ring.destroy();
    this.label.destroy();
  }
}
