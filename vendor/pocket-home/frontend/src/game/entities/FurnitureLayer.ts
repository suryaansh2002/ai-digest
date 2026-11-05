import type Phaser from 'phaser';
import { CATALOG, CATALOG_BY_KEY, type CatalogEntry, type Rotation } from '../catalog';
import { itemSheetKey } from '../itemSheets';
import { TILE_SIZE } from '../config';
import type { Item } from '../../data/items';
import {
  resolveItemPose,
  resolveOwnedItemPose,
  supportedRotations,
  type ItemPose,
} from '../itemPose';

export const itemFrameName = (key: string, rotation: Rotation = 0) =>
  rotation === 0 ? `item_${key}` : `item_${key}@${rotation}`;

/** Register frames on their own sheets; repeated registration keeps cached frames. */
export function registerItemFrames(
  scene: Phaser.Scene,
  entries: readonly CatalogEntry[] = CATALOG,
) {
  for (const c of entries) {
    if (!c.sprite) continue;
    for (const rotation of c.placement ? supportedRotations(c) : ([0] as const)) {
      const pose = c.placement
        ? resolveItemPose(c, rotation)
        : { sprite: c.sprite, spriteSheet: itemSheetKey(c) };
      const tex = scene.textures.get(pose.spriteSheet);
      const frame = itemFrameName(c.key, rotation);
      const s = pose.sprite;
      if (!tex.has(frame)) tex.add(frame, 0, s.x, s.y, s.w, s.h);
    }
  }
}

/** Where a sprite goes: centred on its footprint horizontally, bottom-aligned to the footprint. */
function spritePos(pose: ItemPose, tx: number, ty: number) {
  const fp = pose.footprint;
  const s = pose.sprite;
  return { x: tx * TILE_SIZE + (fp.w * TILE_SIZE - s.w) / 2, y: (ty + fp.h) * TILE_SIZE };
}

// Depth: floor items sort by their bottom edge (so avatars walk behind/in front correctly);
// rugs sit under everything on the floor; wall items sit on the wall, under avatars.
function depthOf(def: CatalogEntry, pose: ItemPose, ty: number) {
  if (def.placement === 'rug') return -500;
  if (def.placement === 'wall') return -900;
  return (ty + pose.footprint.h) * TILE_SIZE;
}

/** Draws placed items, the selection outline, and the placement ghost. */
export class FurnitureLayer {
  private sprites = new Map<string, Phaser.GameObjects.Image>();
  private outline: Phaser.GameObjects.Rectangle;
  private ghost: Phaser.GameObjects.Image | null = null;
  private ghostBox: Phaser.GameObjects.Rectangle;

  constructor(
    private scene: Phaser.Scene,
    private readonly catalog: Readonly<Record<string, CatalogEntry>> = CATALOG_BY_KEY,
  ) {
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
        i.is_placed && i.tile_x != null && i.tile_y != null && this.catalog[i.item_key]?.sprite,
    );
    const ids = new Set(placed.map((i) => i.id));
    for (const [id, img] of this.sprites) {
      if (!ids.has(id)) {
        img.destroy();
        this.sprites.delete(id);
      }
    }
    for (const it of placed) {
      const def = this.catalog[it.item_key];
      const pose = resolveOwnedItemPose(def, it);
      let img = this.sprites.get(it.id);
      if (!img) {
        img = this.scene.add
          .image(0, 0, pose.spriteSheet, itemFrameName(it.item_key, pose.rotation))
          .setOrigin(0, 1);
        this.sprites.set(it.id, img);
      }
      img.setTexture(pose.spriteSheet, itemFrameName(it.item_key, pose.rotation));
      const p = spritePos(pose, it.tile_x!, it.tile_y!);
      img
        .setPosition(p.x, p.y)
        .setFlipX(pose.flipped)
        .setDepth(depthOf(def, pose, it.tile_y!));
      img.setData('item', it);
    }
  }

  /** Best placed item under a world point. Floor items beat wall items, which beat rugs. */
  hit(wx: number, wy: number): string | null {
    let best: { id: string; score: number } | null = null;
    for (const [id, img] of this.sprites) {
      const it = img.getData('item') as Item;
      const def = this.catalog[it.item_key];
      const fp = resolveOwnedItemPose(def, it).footprint;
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
    const fp = resolveOwnedItemPose(this.catalog[item.item_key], item).footprint;
    this.outline
      .setPosition(item.tile_x * TILE_SIZE, item.tile_y * TILE_SIZE)
      .setSize(fp.w * TILE_SIZE, fp.h * TILE_SIZE)
      .setVisible(true);
  }

  showGhost(
    key: string,
    x: number,
    y: number,
    ok: boolean,
    flipped = false,
    rotation: Rotation = 0,
  ) {
    const def = this.catalog[key];
    if (!def?.sprite || !def.footprint) return;
    const pose = resolveItemPose(def, rotation, flipped);
    if (!this.ghost)
      this.ghost = this.scene.add
        .image(0, 0, pose.spriteSheet, itemFrameName(key, rotation))
        .setOrigin(0, 1)
        .setDepth(9000)
        .setAlpha(0.75);
    this.ghost.setTexture(pose.spriteSheet, itemFrameName(key, rotation));
    this.ghost.setData('key', key);
    const p = spritePos(pose, x, y);
    const tint = ok ? 0x7fd6b2 : 0xff8fa3; // mint = valid, blush = invalid
    this.ghost.setPosition(p.x, p.y).setFlipX(flipped).setTint(tint).setVisible(true);
    this.ghostBox
      .setPosition(x * TILE_SIZE, y * TILE_SIZE)
      .setSize(pose.footprint.w * TILE_SIZE, pose.footprint.h * TILE_SIZE)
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
