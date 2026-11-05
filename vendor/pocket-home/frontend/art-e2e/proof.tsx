import Phaser from 'phaser';
import { createRoot } from 'react-dom/client';
import { CatalogIcon } from '../src/ui/SpriteIcon';
import { CATALOG_BY_KEY, type CatalogEntry } from '../src/game/catalog';
import { loadItemSheets } from '../src/game/itemSheets';
import { FurnitureLayer, registerItemFrames } from '../src/game/entities/FurnitureLayer';
import type { Item } from '../src/data/items';

// Reuse the actual shop definitions after Phase 3 catalogue integration.
const definitions: Record<string, CatalogEntry> = Object.fromEntries(
  ['sofa_cream', 'kitchen_fridge', 'counter_microwave', 'bathroom_bath'].map((key) => [
    key,
    CATALOG_BY_KEY[key],
  ]),
);

declare global {
  interface Window {
    artProof: {
      snapshot: () => Array<{
        texture: string;
        frame: string | number;
        ghost: boolean;
        visible: boolean;
        width: number;
        height: number;
      }>;
    };
  }
}

createRoot(document.getElementById('icons')!).render(
  <>
    {Object.values(definitions).map((entry) => (
      <div key={entry.key}>
        <CatalogIcon entry={entry} box={64} />
        <span>{entry.name}</span>
      </div>
    ))}
  </>,
);

class ArtProof extends Phaser.Scene {
  preload() {
    loadItemSheets(this);
  }
  create() {
    for (let y = 0; y < 12; y++) {
      for (let x = 0; x < 16; x++) {
        this.add
          .rectangle(x * 16 + 8, y * 16 + 8, 16, 16, y < 3 ? 0xd8b89a : 0xe4d4ba)
          .setStrokeStyle(1, 0xc6b59c)
          .setDepth(-1000);
      }
    }
    registerItemFrames(this, Object.values(definitions));
    const layer = new FurnitureLayer(this, definitions);
    const placements: Item[] = [
      ['sofa_cream', 9, 4],
      ['kitchen_fridge', 2, 4],
      ['counter_microwave', 5, 4],
      ['bathroom_bath', 8, 8],
    ].map(([key, x, y], index) => ({
      id: `proof-${index}`,
      room_id: 'proof-house',
      area_id: 'proof-area',
      item_key: String(key),
      is_placed: true,
      tile_x: Number(x),
      tile_y: Number(y),
      flipped: false,
    }));
    layer.sync(placements);
    document.getElementById('old-ghost')!.onclick = () => layer.showGhost('sofa_cream', 2, 9, true);
    document.getElementById('new-ghost')!.onclick = () =>
      layer.showGhost('kitchen_fridge', 2, 9, true);
    document.getElementById('hide-ghost')!.onclick = () => layer.hideGhost();
    window.artProof = {
      snapshot: () =>
        this.children.list
          .filter(
            (object): object is Phaser.GameObjects.Image =>
              object instanceof Phaser.GameObjects.Image,
          )
          .map((image) => ({
            texture: image.texture.key,
            frame: image.frame.name,
            ghost: Boolean(image.getData('key')),
            visible: image.visible,
            width: image.width,
            height: image.height,
          })),
    };
    document.querySelectorAll('button').forEach((button) => {
      button.disabled = false;
    });
    document.getElementById('status')!.textContent =
      'Ready: legacy and prepared artwork use the same renderers.';
    this.events.once('shutdown', () => layer.destroy());
  }
}

new Phaser.Game({
  type: Phaser.CANVAS,
  width: 256,
  height: 192,
  parent: 'room',
  pixelArt: true,
  roundPixels: true,
  audio: { noAudio: true },
  scene: ArtProof,
});
