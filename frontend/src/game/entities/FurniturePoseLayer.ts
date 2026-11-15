import type Phaser from 'phaser';
import type { Item } from '../../data/items';
import { CATALOG_BY_KEY } from '../catalog';
import { resolveOwnedItemPose } from '../itemPose';
import { furnitureGeometry } from '../furnitureSpots';

/** One foreground group per occupied item, never one mask per avatar or frame. */
export class FurniturePoseLayer {
  private foreground = new Map<string, { signature: string; images: Phaser.GameObjects.Image[] }>();
  private hints = new Map<string, Phaser.GameObjects.Arc>();
  private destination: Phaser.GameObjects.Arc | null = null;
  constructor(private scene: Phaser.Scene) {}
  sync(
    items: Item[],
    occupied: Set<string>,
    hints: boolean,
    approach?: { item: string; spot: string },
  ) {
    this.destination?.setVisible(false);
    const current = new Set(items.map((i) => i.id));
    for (const [id, group] of this.foreground)
      if (!occupied.has(id) || !current.has(id)) {
        group.images.forEach((i) => i.destroy());
        this.foreground.delete(id);
      }
    for (const [id, hint] of this.hints)
      if (!current.has(id)) {
        hint.destroy();
        this.hints.delete(id);
      }
    for (const item of items) {
      const geometry = furnitureGeometry(item);
      if (!geometry) {
        this.hints.get(item.id)?.destroy();
        this.hints.delete(item.id);
        continue;
      }
      const selected =
        approach?.item === item.id
          ? geometry.spots.find((spot) => spot.id === approach.spot)
          : null;
      if (selected) {
        this.destination ??= this.scene.add.circle(0, 0, 4).setStrokeStyle(1, 0x86d7b1);
        this.destination
          .setPosition(selected.x, selected.y)
          .setDepth(geometry.y + geometry.height + 11)
          .setVisible(true);
      }
      if (hints && !occupied.has(item.id)) {
        let hint = this.hints.get(item.id);
        if (!hint) {
          hint = this.scene.add.circle(0, 0, 1.5, 0xffd86b).setStrokeStyle(1, 0x3a2e4f);
          this.hints.set(item.id, hint);
        }
        hint
          .setPosition(geometry.x + geometry.width / 2, geometry.y + geometry.height - 2)
          .setDepth(geometry.y + geometry.height + 2)
          .setVisible(true);
      } else this.hints.get(item.id)?.setVisible(false);
      if (!occupied.has(item.id)) continue;
      if (this.foreground.get(item.id)?.signature === geometry.fingerprint) continue;
      this.foreground.get(item.id)?.images.forEach((i) => i.destroy());
      const pose = resolveOwnedItemPose(CATALOG_BY_KEY[item.item_key], item),
        images: Phaser.GameObjects.Image[] = [];
      geometry.view.foreground.forEach(([x, y, w, h], index) => {
        const name = `rest_${item.item_key}_${pose.rotation}_${index}`;
        const texture = this.scene.textures.get(pose.spriteSheet);
        if (!texture.has(name)) texture.add(name, 0, pose.sprite.x + x, pose.sprite.y + y, w, h);
        const dx = item.flipped ? geometry.width - x - w : x;
        images.push(
          this.scene.add
            .image(geometry.x + dx, geometry.y + y, pose.spriteSheet, name)
            .setOrigin(0)
            .setFlipX(item.flipped)
            .setDepth(geometry.y + geometry.height + 10),
        );
      });
      this.foreground.set(item.id, { signature: geometry.fingerprint, images });
    }
    if (!hints) for (const hint of this.hints.values()) hint.setVisible(false);
  }
  destroy() {
    this.destination?.destroy();
    this.destination = null;
    for (const group of this.foreground.values()) group.images.forEach((i) => i.destroy());
    for (const hint of this.hints.values()) hint.destroy();
    this.foreground.clear();
    this.hints.clear();
  }
}
