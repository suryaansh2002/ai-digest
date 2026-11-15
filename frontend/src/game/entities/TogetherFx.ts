import type Phaser from 'phaser';
import { reducedMotion } from '../../lib/settings';

/** A heart leaves every this many seconds while two people are on the same piece, a few at a time at most. */
export const HEART_EVERY_S = 1.1;
export const HEART_LIFE_S = 1.4;
export const MAX_HEARTS = 4;
const RISE_PX = 16;

type Heart = { sprite: Phaser.GameObjects.Text; age: number; x: number; y: number };

/**
 * Hearts floating up between two people on the same sofa or bed (#23). Cosmetic and bounded: at most MAX_HEARTS
 * exist at once, each is removed when its time is up, and with reduced motion there is one still heart that
 * simply appears and goes with the moment, instead of rising.
 */
export class TogetherFx {
  private hearts: Heart[] = [];
  private sinceLast = HEART_EVERY_S;
  private still: Phaser.GameObjects.Text | null = null;
  constructor(private scene: Phaser.Scene) {}

  /** `mid` is just above the point between the two of them, or null when there is nothing to show. */
  update(dt: number, mid: { x: number; y: number } | null) {
    if (!mid) {
      this.sinceLast = HEART_EVERY_S;
      this.removeStill();
    } else if (reducedMotion()) {
      this.still ??= this.make(mid.x, mid.y);
      this.still.setPosition(Math.round(mid.x), Math.round(mid.y));
    } else {
      this.removeStill();
      this.sinceLast += dt;
      if (this.sinceLast >= HEART_EVERY_S && this.hearts.length < MAX_HEARTS) {
        this.sinceLast = 0;
        const x = Math.round(mid.x + (this.hearts.length % 2 ? 3 : -3));
        this.hearts.push({ sprite: this.make(x, mid.y), age: 0, x, y: mid.y });
      }
    }
    for (const heart of [...this.hearts]) {
      heart.age += dt;
      if (heart.age >= HEART_LIFE_S) {
        heart.sprite.destroy();
        this.hearts.splice(this.hearts.indexOf(heart), 1);
        continue;
      }
      const progress = heart.age / HEART_LIFE_S;
      heart.sprite
        .setPosition(heart.x, Math.round(heart.y - RISE_PX * progress))
        .setAlpha(1 - progress);
    }
  }

  private make(x: number, y: number) {
    return this.scene.add
      .text(Math.round(x), Math.round(y), '❤️', { fontSize: '9px', resolution: 3 })
      .setOrigin(0.5, 1)
      .setDepth(9600);
  }

  private removeStill() {
    this.still?.destroy();
    this.still = null;
  }

  debug() {
    return { hearts: this.hearts.length + (this.still ? 1 : 0), still: !!this.still };
  }

  destroy() {
    this.removeStill();
    for (const heart of this.hearts) heart.sprite.destroy();
    this.hearts = [];
  }
}
