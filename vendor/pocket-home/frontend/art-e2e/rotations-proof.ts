import Phaser from 'phaser';
import { CATALOG_BY_KEY, type Rotation } from '../src/game/catalog';
import { loadItemSheets } from '../src/game/itemSheets';
import { FurnitureLayer, registerItemFrames } from '../src/game/entities/FurnitureLayer';
import { resolveOwnedItemPose } from '../src/game/itemPose';
import type { Item } from '../src/data/items';

const keys = ['sofa_cozy_rose', 'sofa_cozy_grey'];
const definitions = Object.fromEntries(keys.map((key) => [key, CATALOG_BY_KEY[key]]));
const focus: Item = {
  id: 'focus',
  room_id: 'proof',
  area_id: 'area',
  item_key: keys[0],
  tile_x: 6,
  tile_y: 15,
  is_placed: true,
  flipped: false,
  rotation: 0,
};
declare global {
  interface Window {
    rotationProof: {
      turn: (rotation: Rotation, flipped: boolean) => void;
      snapshot: () => {
        images: {
          id: string;
          texture: string;
          frame: string | number;
          width: number;
          height: number;
          x: number;
          y: number;
          depth: number;
          flip: boolean;
          angle: number;
        }[];
        selection: { x: number; y: number; w: number; h: number };
      };
    };
  }
}
class RotationProof extends Phaser.Scene {
  preload() {
    loadItemSheets(this);
  }
  create() {
    registerItemFrames(this, Object.values(definitions));
    for (let y = 0; y < 21; y++)
      for (let x = 0; x < 40; x++)
        this.add
          .rectangle(x * 16 + 8, y * 16 + 8, 16, 16, (x + y) % 2 ? 0xe4d4ba : 0xf0e3cd)
          .setDepth(-1000);
    const items: Item[] = [];
    keys.forEach((key, row) =>
      ([0, 90, 180, 270] as const).forEach((rotation, column) => {
        for (const flipped of [false, true]) {
          const x = (column * 2 + Number(flipped)) * 5 + 1,
            y = row * 6 + 3;
          const item = {
            ...focus,
            id: `${key}-${rotation}-${flipped}`,
            item_key: key,
            tile_x: x,
            tile_y: y,
            rotation,
            flipped,
          };
          items.push(item);
          const pose = resolveOwnedItemPose(definitions[key], item);
          this.add
            .rectangle(x * 16, y * 16, pose.footprint.w * 16, pose.footprint.h * 16, 0x8cc8ff, 0.2)
            .setOrigin(0)
            .setStrokeStyle(1, 0x43679b)
            .setDepth(-500);
          this.add
            .text(x * 16, row * 96 + 16, `${rotation}°${flipped ? ' flip' : ''}`, {
              fontFamily: 'sans-serif',
              fontSize: '10px',
              color: '#2a2145',
            })
            .setDepth(9000);
        }
      }),
    );
    const layer = new FurnitureLayer(this, definitions);
    const turn = (rotation: Rotation, flipped: boolean) => {
      focus.rotation = rotation;
      focus.flipped = flipped;
      layer.sync([...items, focus]);
      layer.select(focus);
      layer.showGhost(focus.item_key, 13, 15, true, flipped, rotation);
    };
    turn(0, false);
    window.rotationProof = {
      turn,
      snapshot: () => {
        const outline = this.children.list.find(
          (node): node is Phaser.GameObjects.Rectangle =>
            node instanceof Phaser.GameObjects.Rectangle && node.depth === 9000,
        )!;
        return {
          images: this.children.list
            .filter(
              (node): node is Phaser.GameObjects.Image => node instanceof Phaser.GameObjects.Image,
            )
            .map((image) => ({
              id: (image.getData('item') as Item | undefined)?.id ?? 'ghost',
              texture: image.texture.key,
              frame: image.frame.name,
              width: image.width,
              height: image.height,
              x: image.x,
              y: image.y,
              depth: image.depth,
              flip: image.flipX,
              angle: image.angle,
            })),
          selection: { x: outline.x, y: outline.y, w: outline.width, h: outline.height },
        };
      },
    };
    document.getElementById('status')!.textContent =
      'Ready: native views, flip, selection and ghost';
    this.events.once('shutdown', () => layer.destroy());
  }
}
new Phaser.Game({
  type: Phaser.CANVAS,
  width: 640,
  height: 336,
  parent: 'room',
  pixelArt: true,
  roundPixels: true,
  audio: { noAudio: true },
  scene: RotationProof,
});
