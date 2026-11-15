import type Phaser from 'phaser';
import type { Item } from '../../data/items';
import { validObjectState } from '../../data/objectContract';
import { objectSpriteGeometry } from '../objectGeometry';
import { selectedMedia } from '../usableObjects';
import art from '../objectArt.generated.json' with { type: 'json' };

type Entry = {
  item: Item;
  image: Phaser.GameObjects.Image;
  alpha: number;
  target: number;
  note: number;
  remaining: number;
  frame: string;
};
/** One reusable image per media object; no animation registrations, textures or timers per item. */
export class MediaEffectsLayer {
  private entries = new Map<string, Entry>();
  private active = true;
  private reduced = false;
  private elapsed = 0;
  constructor(private scene: Phaser.Scene) {
    const texture = scene.textures.get('interactive_objects');
    for (const [name, r] of Object.entries(art.frames))
      if (!texture.has(name)) texture.add(name, 0, r.x, r.y, r.w, r.h);
  }
  sync(items: Item[], options: { active: boolean; reduced: boolean }) {
    this.active = options.active;
    this.reduced = options.reduced;
    const ids = new Set<string>();
    for (const item of items) {
      if (
        !['tv', 'record_player', 'piano'].includes(item.item_key) ||
        !validObjectState(item, true)
      )
        continue;
      const box = objectSpriteGeometry(item);
      if (!box) continue;
      ids.add(item.id);
      let entry = this.entries.get(item.id);
      if (!entry) {
        entry = {
          item,
          image: this.scene.add.image(0, 0, 'interactive_objects', item.item_key).setOrigin(0, 1),
          alpha: item.is_on ? 1 : 0,
          target: 0,
          note: 0,
          remaining: 0,
          frame: '',
        };
        this.entries.set(item.id, entry);
      }
      entry.item = item;
      entry.target = item.is_on ? 1 : 0;
      if (this.reduced || !this.active) {
        entry.alpha = entry.target;
        entry.remaining = 0;
      }
      entry.image
        .setPosition(box.left, box.bottom)
        .setFlipX(box.flipped)
        .setDepth(box.bottom + 0.02)
        .setVisible(this.active);
      this.paint(entry);
    }
    for (const [id, e] of this.entries)
      if (!ids.has(id)) {
        e.image.destroy();
        this.entries.delete(id);
      }
  }
  note(id: string, note: number) {
    const e = this.entries.get(id);
    if (
      !e ||
      !this.active ||
      e.item.item_key !== 'piano' ||
      !Number.isInteger(note) ||
      note < 0 ||
      note > 2
    )
      return;
    e.note = note;
    e.remaining = 400;
    this.paint(e);
  }
  private paint(e: Entry) {
    const phase = this.reduced ? 0 : Math.floor(this.elapsed / 250) % 4;
    const frame =
      e.item.item_key === 'piano'
        ? e.remaining > 0
          ? `piano_${e.note}`
          : 'piano'
        : e.item.is_on
          ? e.item.item_key === 'tv'
            ? `tv_${selectedMedia(e.item)}_${phase}`
            : `record_player_${phase}`
          : e.item.item_key;
    if (frame !== e.frame) {
      e.image.setFrame(frame);
      e.frame = frame;
    }
    e.image.setAlpha(e.item.item_key === 'piano' ? 1 : e.alpha);
  }
  update(delta: number) {
    if (!this.active) return;
    this.elapsed += Math.min(delta, 100);
    for (const e of this.entries.values()) {
      if (e.remaining) e.remaining = Math.max(0, e.remaining - Math.min(delta, 100));
      if (e.alpha !== e.target)
        e.alpha =
          e.target > e.alpha
            ? Math.min(e.target, e.alpha + Math.min(delta, 100) / 180)
            : Math.max(e.target, e.alpha - Math.min(delta, 100) / 180);
      this.paint(e);
    }
  }
  debug() {
    return {
      count: this.entries.size,
      active: this.active,
      reduced: this.reduced,
      items: [...this.entries].map(([id, e]) => ({
        id,
        key: e.item.item_key,
        frame: e.frame,
        alpha: e.alpha,
        remaining: e.remaining,
      })),
    };
  }
  destroy() {
    for (const e of this.entries.values()) e.image.destroy();
    this.entries.clear();
    this.active = false;
  }
}
