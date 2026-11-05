import Phaser from 'phaser';
import { createRoot } from 'react-dom/client';
import '@fontsource/pixelify-sans/400.css';
import { CATALOG_BY_KEY } from '../src/game/catalog';
import { ROOM_COLS, ROOM_H, ROOM_ROWS, ROOM_W, TILE_SIZE, WALL_ROWS } from '../src/game/config';
import { CHARACTERS, characterKeys } from '../src/game/characters';
import { Avatar, createAvatarAnims, spriteKey } from '../src/game/entities/Avatar';
import { FurnitureLayer, registerItemFrames } from '../src/game/entities/FurnitureLayer';
import { loadItemSheets } from '../src/game/itemSheets';
import art from '../src/game/roomArt.generated.json';
import { floorFrame, wallFrame } from '../src/game/themes';
import { CatalogIcon } from '../src/ui/SpriteIcon';
import type { Item } from '../src/data/items';
import { EXAMPLE_LAYOUTS, type ExampleLayout } from './layouts';

declare global {
  interface Window {
    layoutProof: {
      key: string;
      snapshot: () => Array<{
        key: string;
        texture: string;
        frame: string | number;
        width: number;
        height: number;
        depth: number;
        flipped: boolean;
      }>;
      frames: () => Array<{ key: string; texture: string; width: number; height: number }>;
    };
  }
}

createRoot(document.getElementById('gallery')!).render(
  <>
    {Object.keys(art.frames).map((key) => {
      const entry = CATALOG_BY_KEY[key];
      return (
        <div className="entry" data-key={key} key={key}>
          <CatalogIcon entry={entry} box={80} />
          <span>{entry.name}</span>
          <span>{entry.price} coins</span>
        </div>
      );
    })}
  </>,
);

class LayoutProof extends Phaser.Scene {
  private furniture!: FurnitureLayer;
  private avatar: Avatar | null = null;
  private tiles: Phaser.GameObjects.Image[] = [];

  preload() {
    loadItemSheets(this);
    this.load.spritesheet('room_builder', '/assets/limezu/room_builder.png', {
      frameWidth: TILE_SIZE,
      frameHeight: TILE_SIZE,
    });
    for (const key of characterKeys) {
      for (const anim of ['idle', 'run'] as const) {
        const file = CHARACTERS[key].file;
        this.load.spritesheet(
          spriteKey(key, anim),
          `/assets/limezu/characters/${file}_${anim === 'idle' ? 'idle_anim' : 'run'}.png`,
          { frameWidth: 16, frameHeight: 32 },
        );
      }
    }
  }

  create() {
    registerItemFrames(this);
    createAvatarAnims(this);
    this.furniture = new FurnitureLayer(this);
    const choices = document.getElementById('choices')!;
    for (const layout of EXAMPLE_LAYOUTS) {
      const button = document.createElement('button');
      button.textContent = layout.title;
      button.onclick = () => this.showLayout(layout);
      choices.append(button);
    }
    this.showLayout(EXAMPLE_LAYOUTS[0]);
    document.getElementById('status')!.textContent = 'Ready: all selected frames registered.';
    this.events.once('shutdown', () => {
      this.furniture.destroy();
      this.avatar?.destroy();
    });
  }

  private showLayout(layout: ExampleLayout) {
    this.tiles.forEach((tile) => tile.destroy());
    this.tiles = [];
    for (let y = 0; y < ROOM_ROWS; y++) {
      for (let x = 0; x < ROOM_COLS; x++) {
        const frame =
          y < WALL_ROWS ? wallFrame(layout.wall, x, y, WALL_ROWS) : floorFrame(layout.floor, x, y);
        this.tiles.push(
          this.add
            .image(x * TILE_SIZE, y * TILE_SIZE, 'room_builder', frame)
            .setOrigin(0)
            .setDepth(-1000),
        );
      }
    }
    const items: Item[] = layout.pieces.map((piece, index) => ({
      id: `${layout.key}-${index}`,
      room_id: 'review-house',
      area_id: 'review-area',
      item_key: piece.key,
      tile_x: piece.x,
      tile_y: piece.y,
      is_placed: true,
      flipped: piece.flipped ?? false,
    }));
    this.furniture.sync(items);
    this.avatar?.destroy();
    this.avatar = new Avatar(
      this,
      (layout.avatar.x + 0.5) * TILE_SIZE,
      (layout.avatar.y + 0.5) * TILE_SIZE,
      characterKeys[0],
      'Scale',
      '#7fd6b2',
    );
    this.anims.pauseAll();
    document.getElementById('title')!.textContent = layout.title;
    document.getElementById('theme')!.textContent =
      `${layout.wall} + ${layout.floor} — illustrative pairing, not a saved room theme`;
    document.getElementById('legend')!.textContent = layout.pieces
      .map((piece) => CATALOG_BY_KEY[piece.key].name)
      .join(' · ');
    window.layoutProof = {
      key: layout.key,
      snapshot: () =>
        this.children.list
          .filter(
            (object): object is Phaser.GameObjects.Image =>
              object instanceof Phaser.GameObjects.Image && Boolean(object.getData('item')),
          )
          .map((image) => ({
            key: (image.getData('item') as Item).item_key,
            texture: image.texture.key,
            frame: image.frame.name,
            width: image.width,
            height: image.height,
            depth: image.depth,
            flipped: image.flipX,
          })),
      frames: () =>
        Object.keys(art.frames).map((key) => {
          const entry = CATALOG_BY_KEY[key],
            texture = entry.spriteSheet ?? 'interiors';
          const frame = this.textures.getFrame(texture, `item_${key}`);
          return { key, texture, width: frame.width, height: frame.height };
        }),
    };
  }
}

new Phaser.Game({
  type: Phaser.CANVAS,
  width: ROOM_W,
  height: ROOM_H,
  parent: 'room',
  pixelArt: true,
  roundPixels: true,
  audio: { noAudio: true },
  scene: LayoutProof,
});
