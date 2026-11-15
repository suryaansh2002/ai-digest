import type Phaser from 'phaser';
import type { Item } from '../../data/items';
import { validObjectState } from '../../data/objectContract';
import { lightGeometry, objectSpriteGeometry } from '../objectGeometry';
import { isUsableObject } from '../usableObjects';

type Geometry = NonNullable<ReturnType<typeof lightGeometry>>;
type Entry = {
  item: Item;
  geometry: Geometry;
  glow: Phaser.GameObjects.Graphics;
  detail: Phaser.GameObjects.Graphics;
  alpha: number;
  target: number;
  draws: number;
};

/** Two reusable graphics per known light and one static nearby hint; no emitters, textures or timers. */
export class ObjectEffectsLayer {
  private entries = new Map<string, Entry>();
  private hint: Phaser.GameObjects.Graphics;
  private hintItems: {
    item: { id: string };
    geometry: { left: number; top: number; bottom: number; width: number; x: number };
  }[] = [];
  private nearest: string | null = null;
  private elapsed = 0;
  private frame = 0;
  private reduced = false;
  private active = true;
  private hints = true;

  constructor(private scene: Phaser.Scene) {
    this.hint = scene.add.graphics().setDepth(9002);
  }
  sync(items: Item[], options: { active: boolean; reduced: boolean; hints: boolean }) {
    this.active = options.active;
    this.reduced = options.reduced;
    this.hints = options.hints;
    this.hintItems = items.flatMap((item) => {
      const box =
        isUsableObject(item.item_key) && validObjectState(item, true)
          ? objectSpriteGeometry(item)
          : null;
      if (!box) return [];
      const lamp = lightGeometry(item);
      return [{ item, geometry: { ...box, x: lamp?.x ?? box.left + box.width / 2 } }];
    });
    const ids = new Set<string>();
    for (const item of items) {
      if (!validObjectState(item, true)) continue; // Unknown old copies retain original art.
      const geometry = lightGeometry(item);
      if (!geometry) continue;
      ids.add(item.id);
      let entry = this.entries.get(item.id);
      if (!entry) {
        entry = {
          item,
          geometry,
          glow: this.scene.add.graphics().setDepth(-450),
          detail: this.scene.add.graphics(),
          alpha: item.is_on ? 1 : 0,
          target: item.is_on ? 1 : 0,
          draws: 0,
        };
        this.entries.set(item.id, entry);
      }
      entry.item = item;
      entry.geometry = geometry;
      entry.target = item.is_on ? 1 : 0;
      if (this.reduced || !this.active) entry.alpha = entry.target;
      entry.glow.setVisible(this.active);
      entry.detail.setVisible(this.active);
      this.paintGlow(entry);
      this.paintDetail(entry);
    }
    for (const [id, entry] of this.entries)
      if (!ids.has(id)) {
        entry.glow.destroy();
        entry.detail.destroy();
        this.entries.delete(id);
      }
    this.nearest = null;
    this.hint.clear();
  }
  private paintGlow(entry: Entry) {
    const { x, y, spec } = entry.geometry;
    entry.glow.clear();
    for (const [scale, alpha] of [
      [1, 0.11],
      [0.8, 0.16],
      [0.55, 0.24],
      [0.3, 0.32],
    ])
      entry.glow.fillStyle(spec.color, alpha).fillCircle(x, y, Math.round(spec.radius * scale));
    entry.glow.setAlpha(entry.alpha);
  }
  private paintDetail(entry: Entry) {
    const { left, top, bottom, x, y, spec } = entry.geometry;
    const g = entry.detail.clear().setDepth(bottom + 0.01);
    if (spec.kind === 'lamp') {
      g.fillStyle(spec.color, entry.alpha).fillEllipse(x, y, 5, 3);
    } else {
      // Extinguish the source's baked-in fire, then draw the reviewed flame in that firebox.
      const center = left + Math.floor(entry.geometry.width / 2);
      g.fillStyle(0x543845, 1).fillRect(center - 5, top + 26, 11, 10);
      g.fillStyle(0x805442, 1).fillRect(center - 4, top + 34, 9, 2);
      if (entry.item.is_on) {
        const phase = this.reduced ? 0 : this.frame % 2;
        g.fillStyle(0xdc9062, 1)
          .fillTriangle(center - 5, top + 34, center - 3, top + 28 - phase, center + 1, top + 34)
          .fillTriangle(center - 1, top + 34, center + 3, top + 26 + phase, center + 5, top + 34);
        g.fillStyle(0xffe1a0, 1).fillTriangle(
          center - 2,
          top + 34,
          center,
          top + 29,
          center + 2,
          top + 34,
        );
      }
    }
    entry.draws++;
  }
  update(deltaMs: number, viewer: { x: number; y: number }) {
    if (!this.active) return;
    this.elapsed += Math.min(deltaMs, 100);
    const frame = Math.floor(this.elapsed / 250) % 4;
    for (const entry of this.entries.values()) {
      if (entry.alpha !== entry.target) {
        const step = Math.min(deltaMs, 100) / 180;
        entry.alpha =
          entry.target > entry.alpha
            ? Math.min(entry.target, entry.alpha + step)
            : Math.max(entry.target, entry.alpha - step);
        entry.glow.setAlpha(entry.alpha);
        if (entry.geometry.spec.kind === 'lamp') this.paintDetail(entry);
      }
      if (
        !this.reduced &&
        frame !== this.frame &&
        entry.item.is_on &&
        entry.geometry.spec.kind === 'fireplace'
      )
        this.paintDetail(entry);
    }
    this.frame = frame;
    let nearest: (typeof this.hintItems)[number] | undefined,
      distance = 40;
    if (this.hints)
      for (const entry of this.hintItems) {
        const d = Math.hypot(viewer.x - entry.geometry.x, viewer.y - entry.geometry.bottom);
        if (d < distance) {
          distance = d;
          nearest = entry;
        }
      }
    if ((nearest?.item.id ?? null) !== this.nearest) {
      this.nearest = nearest?.item.id ?? null;
      this.hint.clear();
      if (nearest) {
        const x = nearest.geometry.left + nearest.geometry.width / 2,
          y = nearest.geometry.top - 5;
        this.hint.fillStyle(0x44314e, 0.85).fillCircle(x, y, 4);
        this.hint.lineStyle(1, 0xffe7bf, 1).strokeCircle(x, y, 2);
      }
    }
  }
  debug() {
    return {
      count: this.entries.size,
      nearest: this.nearest,
      active: this.active,
      reduced: this.reduced,
      items: [...this.entries].map(([id, entry]) => ({
        id,
        on: entry.item.is_on,
        alpha: entry.alpha,
        x: entry.geometry.x,
        y: entry.geometry.y,
        draws: entry.draws,
        stateVersion: entry.item.state_version,
      })),
    };
  }
  destroy() {
    for (const entry of this.entries.values()) {
      entry.glow.destroy();
      entry.detail.destroy();
    }
    this.entries.clear();
    this.hint.destroy();
    this.active = false;
  }
}
