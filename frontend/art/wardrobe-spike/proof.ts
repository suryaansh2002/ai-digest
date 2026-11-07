import '@fontsource/pixelify-sans/400.css';
import Phaser from 'phaser';
import manifest from './generated/proof.generated.json' with { type: 'json' };
import { CHARACTERS, DIR_ORDER } from '../../src/game/characters';
import { Avatar, createAvatarAnims, spriteKey } from '../../src/game/entities/Avatar';
import { FurnitureLayer, registerItemFrames } from '../../src/game/entities/FurnitureLayer';
import { CATALOG_BY_KEY } from '../../src/game/catalog';
import { loadItemSheets } from '../../src/game/itemSheets';
import { floorFrame, wallFrame } from '../../src/game/themes';
import { ROOM_W, ROOM_H, TILE_SIZE, WALL_ROWS, WALK_SPEED } from '../../src/game/config';
import type { Anim, Dir } from '../../src/game/movement';
import type { Item } from '../../src/data/items';

const base = '/art/wardrobe-spike/generated/';
const looks = manifest.looks;
const model = {
  look: looks[0].id,
  legacy: 'char_01',
  action: 'idle' as Anim,
  direction: 'down' as Dir,
  playing: !matchMedia('(prefers-reduced-motion: reduce)').matches,
  moving: false,
  position: 'floor',
  labelSpace: false,
  frame: 0,
};
const keys = ['sofa_cozy_rose', 'coffee_table_cream', 'plant_monstera', 'rug_midnight_woven'];
const definitions = Object.fromEntries(keys.map((key) => [key, CATALOG_BY_KEY[key]]));

function element<T extends HTMLElement>(id: string): T {
  const node = document.getElementById(id);
  if (!node) throw new Error(`Missing proof control: ${id}`);
  return node as T;
}
function selectedLook() {
  const look = looks.find((look) => look.id === model.look);
  if (!look) throw new Error('Unknown review sample');
  return look;
}

type Snapshot = {
  look: string;
  legacy: string;
  action: Anim;
  direction: Dir;
  playing: boolean;
  moving: boolean;
  frame: number;
  frameCount: number;
  frameWidth: number;
  frameHeight: number;
  frameRate: number;
  x: number;
  y: number;
  feetY: number;
  depth: number;
  originX: number;
  originY: number;
  labelBottom: number;
  labelGap: number;
  zoom: number;
  textures: number;
  personHashes: string[];
  outfitHashes: string[];
  sofaDepth: number;
  disposed: boolean;
};
declare global {
  interface Window {
    wardrobeProof: {
      snapshot: () => Snapshot;
      dispose: () => void;
      resources: () => ReturnType<typeof resourceState>;
    };
  }
}

class WardrobeProof extends Phaser.Scene {
  private candidate!: Phaser.GameObjects.Sprite;
  private ring!: Phaser.GameObjects.Ellipse;
  private name!: Phaser.GameObjects.Text;
  private legacy!: Avatar;
  private furniture!: FurnitureLayer;
  private elapsed = 0;
  private worldX = 144;
  private worldY = 144;

  preload() {
    loadItemSheets(this);
    this.load.spritesheet('proof-room-builder', '/assets/limezu/room_builder.png', {
      frameWidth: TILE_SIZE,
      frameHeight: TILE_SIZE,
    });
    for (const [key, character] of Object.entries(CHARACTERS)) {
      for (const anim of ['idle', 'run'] as const) {
        this.load.spritesheet(
          spriteKey(key, anim),
          `/assets/limezu/characters/${character.file}_${anim === 'idle' ? 'idle_anim' : 'run'}.png`,
          { frameWidth: 16, frameHeight: 32 },
        );
      }
    }
    for (const look of looks) {
      for (const action of ['idle', 'run'] as const) {
        this.load.spritesheet(`${look.id}_${action}`, `${base}${look.actions[action].file}`, {
          frameWidth: manifest.frameWidth,
          frameHeight: manifest.frameHeight,
        });
      }
    }
  }
  create() {
    for (let y = 0; y < ROOM_H / TILE_SIZE; y++) {
      for (let x = 0; x < ROOM_W / TILE_SIZE; x++) {
        const frame =
          y < WALL_ROWS
            ? wallFrame('wall_default', x, y, WALL_ROWS)
            : floorFrame('floor_default', x, y);
        this.add
          .image(x * TILE_SIZE, y * TILE_SIZE, 'proof-room-builder', frame)
          .setOrigin(0)
          .setDepth(-1000);
      }
    }
    registerItemFrames(this, Object.values(definitions));
    this.furniture = new FurnitureLayer(this, definitions);
    const positions = [
      [9, 4],
      [10, 7],
      [3, 5],
      [4, 7],
    ];
    const items: Item[] = keys.map((key, i) => ({
      id: `wardrobe-${key}`,
      room_id: 'review',
      area_id: 'review',
      item_key: key,
      tile_x: positions[i][0],
      tile_y: positions[i][1],
      is_placed: true,
      flipped: false,
      rotation: 0,
    }));
    this.furniture.sync(items);
    createAvatarAnims(this);
    for (const look of looks) {
      for (const action of ['idle', 'run'] as const) {
        DIR_ORDER.forEach((direction, i) =>
          this.anims.create({
            key: `${look.id}_${action}_${direction}`,
            frames: this.anims.generateFrameNumbers(`${look.id}_${action}`, {
              start: i * manifest.framesPerDirection,
              end: (i + 1) * manifest.framesPerDirection - 1,
            }),
            frameRate: manifest.auditionFps[action],
            repeat: -1,
          }),
        );
      }
    }
    this.legacy = new Avatar(this, 80, 144, model.legacy, CHARACTERS[model.legacy].name, '#E8527A');
    this.ring = this.add.ellipse(144, 150, 18, 8, 0x7fd6b2, 0.55).setStrokeStyle(1, 0x7fd6b2);
    this.candidate = this.add.sprite(144, 152, `${model.look}_idle`).setOrigin(0.5, 1);
    this.name = this.add
      .text(144, 120, 'Bumblebee', {
        fontFamily: '"Pixelify Sans", monospace',
        fontSize: '6px',
        color: '#2A2145',
        backgroundColor: '#7FD6B2',
        padding: { x: 2, y: 0 },
        resolution: 2,
      })
      .setOrigin(0.5, 1)
      .setDepth(10000);
    this.apply();
    this.fit();
    this.scale.on('resize', this.fit, this);
    this.events.once('shutdown', () => {
      this.legacy.destroy();
      this.furniture.destroy();
    });
    element<HTMLFieldSetElement>('controls').disabled = false;
    element('status').textContent =
      'Ready: prepared characters, real room tiles and production furniture renderer.';
    window.wardrobeProof = { snapshot: () => this.snapshot(), dispose, resources: resourceState };
  }
  fit() {
    this.cameras.main
      .setZoom(Math.max(0.5, Math.min(this.scale.width / ROOM_W, this.scale.height / ROOM_H)))
      .centerOn(ROOM_W / 2, ROOM_H / 2)
      .setRoundPixels(true);
  }
  apply() {
    this.elapsed = 0;
    this.worldX = model.position === 'floor' ? 144 : 168;
    this.worldY = model.position === 'behind' ? 80 : model.position === 'front' ? 112 : 144;
    this.legacy.setIdentity(model.legacy, CHARACTERS[model.legacy].name, '#E8527A');
    this.name.setText(selectedLook().name.split(':')[0]);
    this.renderActors();
    element('selection').textContent =
      `${selectedLook().name}. Person choices: ${JSON.stringify(selectedLook().person)}. Outfit choices: ${JSON.stringify(selectedLook().outfit)}.`;
    element('pause').textContent = model.playing ? 'Pause' : 'Play';
    element<HTMLSelectElement>('frame').disabled = model.playing;
  }
  private renderActors() {
    this.candidate.play(`${model.look}_${model.action}_${model.direction}`, true);
    this.candidate
      .setPosition(Math.round(this.worldX), Math.round(this.worldY + 8))
      .setDepth(this.worldY);
    this.ring
      .setPosition(Math.round(this.worldX), Math.round(this.worldY + 6))
      .setDepth(this.worldY - 0.5);
    this.name.setPosition(
      Math.round(this.worldX),
      Math.round(this.worldY - (model.labelSpace ? 28 : 24)),
    );
    this.legacy.x = this.worldX - 64;
    this.legacy.y = this.worldY;
    this.legacy.dir = model.direction;
    this.legacy.anim = model.action;
    this.legacy.refresh();
    const sprites = this.children.list.filter(
      (node): node is Phaser.GameObjects.Sprite => node instanceof Phaser.GameObjects.Sprite,
    );
    for (const sprite of sprites) {
      if (model.playing) sprite.anims.resume();
      else {
        sprite.anims.pause();
        sprite.setFrame(
          DIR_ORDER.indexOf(model.direction) * (sprite === this.candidate ? 4 : 6) +
            (sprite === this.candidate ? model.frame : 0),
        );
      }
    }
  }
  update(_time: number, dt: number) {
    if (!this.candidate) return;
    if (model.moving && model.playing) {
      this.elapsed += Math.min(dt, 100) / 1000;
      const distance = (this.elapsed * WALK_SPEED) % 256;
      this.worldX = 64 + (distance <= 128 ? distance : 256 - distance);
      model.direction = distance <= 128 ? 'right' : 'left';
      element<HTMLSelectElement>('direction').value = model.direction;
    }
    this.renderActors();
  }
  snapshot(): Snapshot {
    const action = selectedLook().actions[model.action];
    const bounds = action.frameBounds[Number(this.candidate.frame.name)];
    const visibleTop = this.candidate.y - 32 + bounds[1];
    return {
      look: model.look,
      legacy: model.legacy,
      action: model.action,
      direction: model.direction,
      playing: model.playing,
      moving: model.moving,
      frame: Number(this.candidate.frame.name),
      frameCount: this.candidate.anims.currentAnim!.frames.length,
      frameWidth: this.candidate.frame.width,
      frameHeight: this.candidate.frame.height,
      frameRate: this.candidate.anims.currentAnim!.frameRate,
      x: this.worldX,
      y: this.worldY,
      feetY: this.candidate.y,
      depth: this.candidate.depth,
      originX: this.candidate.originX,
      originY: this.candidate.originY,
      labelBottom: this.name.getBounds().bottom,
      labelGap: visibleTop - this.name.y,
      zoom: this.cameras.main.zoom,
      textures: this.textures.getTextureKeys().length,
      personHashes: ['body', 'eyes', 'hair'].map(
        (key) => action.layerRgbaHashes[key as keyof typeof action.layerRgbaHashes],
      ),
      outfitHashes: ['tops', 'bottoms', 'shoes'].map(
        (key) => action.layerRgbaHashes[key as keyof typeof action.layerRgbaHashes],
      ),
      sofaDepth: 96,
      disposed,
    };
  }
}

for (const look of looks) {
  element<HTMLSelectElement>('look').add(new Option(look.name, look.id));
  const card = document.createElement('div');
  card.className = 'card';
  const preview = document.createElement('div');
  preview.className = 'sample';
  preview.style.backgroundImage = `url(${base}${look.actions.idle.file})`;
  preview.style.backgroundPosition = '-384px 0';
  card.append(preview, document.createTextNode(look.name));
  element('samples').append(card);
}
for (const [key, character] of Object.entries(CHARACTERS))
  element<HTMLSelectElement>('legacy').add(new Option(character.name, key));
await document.fonts.load('6px "Pixelify Sans"');
const scene = new WardrobeProof();
const room = element('room');
let disposed = false;
const game = new Phaser.Game({
  type: Phaser.CANVAS,
  width: room.clientWidth,
  height: room.clientHeight,
  parent: room,
  pixelArt: true,
  roundPixels: true,
  antialias: false,
  audio: { noAudio: true },
  backgroundColor: '#2A2145',
  scene,
});
const observer = new ResizeObserver(() => {
  if (game.isBooted && !disposed) game.scale.resize(room.clientWidth, room.clientHeight);
});
observer.observe(room);
function dispose() {
  if (disposed) return;
  disposed = true;
  observer.disconnect();
  game.destroy(true);
  element<HTMLFieldSetElement>('controls').disabled = true;
  element('status').textContent = 'Disposed: renderer stopped.';
  window.removeEventListener('pagehide', dispose);
}
function resourceState() {
  const textureKeys = game.textures.getTextureKeys();
  const prepared = new Set(
    looks.flatMap((look) => ['idle', 'run'].map((action) => `${look.id}_${action}`)),
  );
  const pixelBytes = (keys: string[]) =>
    keys.reduce(
      (total, key) =>
        total +
        game.textures
          .get(key)
          .source.reduce((sum, source) => sum + source.width * source.height * 4, 0),
      0,
    );
  const preparedKeys = textureKeys.filter((key) => prepared.has(key));
  return {
    textureCount: textureKeys.length,
    preparedTextureCount: preparedKeys.length,
    preparedPixelBytes: pixelBytes(preparedKeys),
    totalSourcePixelBytes: pixelBytes(textureKeys),
    animationCount: [...Object.keys(CHARACTERS), ...looks.map((look) => look.id)]
      .flatMap((id) =>
        ['idle', 'run'].flatMap((action) =>
          DIR_ORDER.map((direction) => `${id}_${action}_${direction}`),
        ),
      )
      .filter((key) => game.anims.exists(key)).length,
    renderLoopRunning: game.loop.running,
    connectedCanvases: room.querySelectorAll('canvas').length,
  };
}
window.addEventListener('pagehide', dispose);
element<HTMLSelectElement>('frame').onchange = () => {
  model.frame = Number(element<HTMLSelectElement>('frame').value);
  scene.apply();
};
for (const id of ['look', 'legacy', 'action', 'direction', 'position']) {
  element<HTMLSelectElement>(id).onchange = () => {
    model.look = element<HTMLSelectElement>('look').value;
    model.legacy = element<HTMLSelectElement>('legacy').value;
    model.action = element<HTMLSelectElement>('action').value as Anim;
    model.direction = element<HTMLSelectElement>('direction').value as Dir;
    model.position = element<HTMLSelectElement>('position').value;
    model.moving = false;
    scene.apply();
  };
}
element<HTMLInputElement>('label-space').onchange = () => {
  model.labelSpace = element<HTMLInputElement>('label-space').checked;
  scene.apply();
};
element('pause').onclick = () => {
  model.playing = !model.playing;
  scene.apply();
};
element('move').onclick = () => {
  model.moving = true;
  model.playing = true;
  model.action = 'run';
  model.position = 'floor';
  element<HTMLSelectElement>('action').value = 'run';
  element<HTMLSelectElement>('position').value = 'floor';
  scene.apply();
};
