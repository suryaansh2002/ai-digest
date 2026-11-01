import Phaser from 'phaser';
import { CATALOG, CATALOG_BY_KEY } from '../catalog';
import { TILE_SIZE } from '../config';
import type { Item } from '../../data/items';

const SHEET = 'interiors';
const frameName = (key: string) => `item_${key}`;

/** Registers one frame per catalog sprite on the interiors sheet. */
export function registerItemFrames(scene: Phaser.Scene) {
  const tex = scene.textures.get(SHEET);
  for (const c of CATALOG) {
    if (c.sprite && !tex.has(frameName(c.key)))
      tex.add(frameName(c.key), 0, c.sprite.x, c.sprite.y, c.sprite.w, c.sprite.h);
  }
}

/** Where a sprite goes: centred on its footprint horizontally, bottom-aligned to the footprint. */
function spritePos(key: string, tx: number, ty: number) {
  const def = CATALOG_BY_KEY[key];
  const fp = def.footprint!;
  const s = def.sprite!;
  return { x: tx * TILE_SIZE + (fp.w * TILE_SIZE - s.w) / 2, y: (ty + fp.h) * TILE_SIZE };
}

// Depth: floor items sort by their bottom edge (so avatars walk behind/in front correctly);
// rugs sit under everything on the floor; wall items sit on the wall, under avatars.
function depthOf(key: string, ty: number) {
  const def = CATALOG_BY_KEY[key];
  if (def.placement === 'rug') return -500;
  if (def.placement === 'wall') return -900;
  return (ty + def.footprint!.h) * TILE_SIZE;
}

/** Draws placed items, the selection outline, and the placement ghost. */
export class FurnitureLayer {
  private sprites = new Map<string, Phaser.GameObjects.Image>();
  private outline: Phaser.GameObjects.Rectangle;
  private ghost: Phaser.GameObjects.Image | null = null;
  private ghostBox: Phaser.GameObjects.Rectangle;

  constructor(private scene: Phaser.Scene) {
    this.outline = scene.add
      .rectangle(0, 0, 1, 1)
      .setOrigin(0)
      .setStrokeStyle(1, 0xffffff)
      .setVisible(false)
      .setDepth(9000);
    this.ghostBox = scene.add.rectangle(0, 0, 1, 1).setOrigin(0).setVisible(false).setDepth(9001);
  }

  sync(items: Item[]) {
    const placed = items.filter(
      (i) =>
        i.is_placed && i.tile_x != null && i.tile_y != null && CATALOG_BY_KEY[i.item_key]?.sprite,
    );
    const ids = new Set(placed.map((i) => i.id));
    for (const [id, img] of this.sprites) {
      if (!ids.has(id)) {
        img.destroy();
        this.sprites.delete(id);
      }
    }
    for (const it of placed) {
      let img = this.sprites.get(it.id);
      if (!img) {
        img = this.scene.add.image(0, 0, SHEET, frameName(it.item_key)).setOrigin(0, 1);
        this.sprites.set(it.id, img);
      }
      const p = spritePos(it.item_key, it.tile_x!, it.tile_y!);
      img.setPosition(p.x, p.y).setFlipX(it.flipped).setDepth(depthOf(it.item_key, it.tile_y!));
      img.setData('item', it);
    }
  }

  /** Best placed item under a world point. Floor items beat wall items, which beat rugs. */
  hit(wx: number, wy: number): string | null {
    let best: { id: string; score: number } | null = null;
    for (const [id, img] of this.sprites) {
      const it = img.getData('item') as Item;
      const def = CATALOG_BY_KEY[it.item_key];
      const fp = def.footprint!;
      const inSprite =
        wx >= img.x && wx <= img.x + img.width && wy >= img.y - img.height && wy <= img.y;
      const inFoot =
        wx >= it.tile_x! * TILE_SIZE &&
        wx < (it.tile_x! + fp.w) * TILE_SIZE &&
        wy >= it.tile_y! * TILE_SIZE &&
        wy < (it.tile_y! + fp.h) * TILE_SIZE;
      if (!inSprite && !inFoot) continue;
      const score =
        (def.placement === 'floor' ? 10000 : def.placement === 'wall' ? 5000 : 0) + img.depth;
      if (!best || score > best.score) best = { id, score };
    }
    return best?.id ?? null;
  }

  select(item: Item | null) {
    if (!item || item.tile_x == null || item.tile_y == null) {
      this.outline.setVisible(false);
      return;
    }
    const fp = CATALOG_BY_KEY[item.item_key].footprint!;
    this.outline
      .setPosition(item.tile_x * TILE_SIZE, item.tile_y * TILE_SIZE)
      .setSize(fp.w * TILE_SIZE, fp.h * TILE_SIZE)
      .setVisible(true);
  }

  showGhost(key: string, x: number, y: number, ok: boolean, flipped = false) {
    const def = CATALOG_BY_KEY[key];
    if (!def?.sprite || !def.footprint) return;
    if (!this.ghost)
      this.ghost = this.scene.add
        .image(0, 0, SHEET, frameName(key))
        .setOrigin(0, 1)
        .setDepth(9000)
        .setAlpha(0.75);
    if (this.ghost.getData('key') !== key) {
      this.ghost.setFrame(frameName(key));
      this.ghost.setData('key', key);
    }
    const p = spritePos(key, x, y);
    const tint = ok ? 0x7fd6b2 : 0xff8fa3; // mint = valid, blush = invalid
    this.ghost.setPosition(p.x, p.y).setFlipX(flipped).setTint(tint).setVisible(true);
    this.ghostBox
      .setPosition(x * TILE_SIZE, y * TILE_SIZE)
      .setSize(def.footprint.w * TILE_SIZE, def.footprint.h * TILE_SIZE)
      .setStrokeStyle(1, tint)
      .setFillStyle(tint, 0.25)
      .setVisible(true);
  }

  hideGhost() {
    this.ghost?.setVisible(false);
    this.ghostBox.setVisible(false);
  }

  /** Hides the placed sprite while it's being dragged (the ghost stands in for it). */
  setHidden(id: string | null, hidden: boolean) {
    if (id) this.sprites.get(id)?.setVisible(!hidden);
  }

  destroy() {
    this.sprites.forEach((s) => s.destroy());
    this.sprites.clear();
    this.outline.destroy();
    this.ghost?.destroy();
    this.ghostBox.destroy();
  }
}
