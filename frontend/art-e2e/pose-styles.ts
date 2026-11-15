import Phaser from 'phaser';
import '@fontsource/pixelify-sans/400.css';
import raw from '../../docs/issue-21/phase-2/proof.json';
import atlasUrl from '../../docs/issue-21/phase-2/poses.png?url';
import { poseName, sample, type PoseSequence, type PoseView } from '../art/pose-style-runtime';
import { CATALOG_BY_KEY, type Rotation } from '../src/game/catalog';
import { characterKeys, characterSheet, characterLayout } from '../src/game/characters';
import { Avatar, createAvatarAnims, spriteKey } from '../src/game/entities/Avatar';
import { FurnitureLayer, registerItemFrames } from '../src/game/entities/FurnitureLayer';
import { loadItemSheets } from '../src/game/itemSheets';
import { resolveItemPose } from '../src/game/itemPose';
import { floorFrame, wallFrame } from '../src/game/themes';
import type { Item } from '../src/data/items';

type View = PoseView & {
  id: string;
  key: string;
  rotation: number;
  width: number;
  height: number;
  capacity: number;
  allowed: boolean;
  spots: { id: string; x: number; y: number }[];
  foreground: number[][];
};
type Proof = {
  characters: Record<string, { name: string; family: string; poses: Record<string, PoseSequence> }>;
  views: View[];
};
const proof = raw as unknown as Proof;
const field = (id: string) => document.getElementById(id) as HTMLSelectElement;
const checked = (id: string) => (document.getElementById(id) as HTMLInputElement).checked;
const opposite = { up: 'down', down: 'up', left: 'right', right: 'left' } as const;
type Dir = keyof typeof opposite;
let tick = 0,
  playing = false,
  previous = 0;
let destroyed = false;

for (const [key, character] of Object.entries(proof.characters))
  for (const id of ['primary', 'partner']) {
    const option = document.createElement('option');
    option.value = key;
    option.textContent = character.name;
    field(id).append(option);
  }
field('partner').value = 'char_05';
(document.getElementById('reduce') as HTMLInputElement).checked = matchMedia(
  '(prefers-reduced-motion: reduce)',
).matches;
document
  .querySelectorAll<HTMLButtonElement | HTMLSelectElement>('button,select')
  .forEach((control) => {
    control.disabled = true;
  });

class StyleScene extends Phaser.Scene {
  constructor() {
    super({ key: 'pose-styles' });
  }
  private furniture!: FurnitureLayer;
  private actors: {
    avatar: Avatar;
    pose: Phaser.GameObjects.Image;
    label: Phaser.GameObjects.Text;
    key: string;
    visible: boolean;
  }[] = [];
  private overlays: Phaser.GameObjects.Image[] = [];
  private view!: View;
  private dx = 0;
  private dy = 0;
  private refreshes = 0;
  preload() {
    loadItemSheets(this);
    this.load.image('pose-style-atlas', atlasUrl);
    this.load.spritesheet('room_builder', '/assets/limezu/room_builder.png', {
      frameWidth: 16,
      frameHeight: 16,
    });
    for (const key of characterKeys)
      for (const action of ['idle', 'run'] as const) {
        const layout = characterLayout(key);
        this.load.spritesheet(spriteKey(key, action), characterSheet(key, action), {
          frameWidth: layout.width,
          frameHeight: layout.height,
        });
      }
  }
  create() {
    for (let y = 0; y < 12; y++)
      for (let x = 0; x < 16; x++)
        this.add
          .image(
            x * 16,
            y * 16,
            'room_builder',
            y < 3 ? wallFrame('wall_default', x, y, 3) : floorFrame('floor_default', x, y),
          )
          .setOrigin(0)
          .setDepth(-1000);
    registerItemFrames(this);
    createAvatarAnims(this);
    this.furniture = new FurnitureLayer(this);
    const texture = this.textures.get('pose-style-atlas');
    for (const character of Object.values(proof.characters))
      for (const sequence of Object.values(character.poses))
        for (const frames of [
          sequence.frames,
          sequence.entry,
          sequence.exit,
          sequence.standing,
          sequence.walking,
          sequence.approaching,
        ])
          for (const frame of frames) {
            const name = `${frame.x}:${frame.y}`;
            if (!texture.has(name)) texture.add(name, 0, frame.x, frame.y, 48, 48);
          }
    for (let i = 0; i < 2; i++)
      this.actors.push({
        avatar: new Avatar(this, 128, 128, 'char_01', i ? 'B' : 'A', i ? '#8cc8ff' : '#7fd6b2'),
        pose: this.add.image(0, 0, 'pose-style-atlas').setOrigin(0),
        label: this.add
          .text(0, 0, '', {
            fontFamily: 'monospace',
            fontSize: '6px',
            color: '#3a2e4f',
            backgroundColor: i ? '#8cc8ff' : '#7fd6b2',
            padding: { x: 2, y: 0 },
          })
          .setOrigin(0.5, 1)
          .setDepth(10000),
        key: '',
        visible: false,
      });
    this.configure();
    document
      .querySelectorAll<HTMLButtonElement | HTMLSelectElement>('button,select')
      .forEach((control) => {
        control.disabled = false;
      });
    this.configure();
    window.poseStyleProof = {
      set: (settings) => {
        for (const [key, value] of Object.entries(settings)) {
          if (key === 'tick') {
            tick = Number(value);
            continue;
          }
          const element = document.getElementById(key) as HTMLInputElement;
          if (element.type === 'checkbox') element.checked = Boolean(value);
          else element.value = String(value);
        }
        playing = false;
        this.configure();
      },
      snapshot: () => this.snapshot(),
      stand: () => {
        playing = false;
        tick = 0;
        field('mode').value = 'standing';
        this.draw();
      },
      shutdown: () => destroyProof(),
    };
    this.events.once('shutdown', () => {
      this.furniture.destroy();
      this.actors.forEach((a) => {
        a.avatar.destroy();
        a.pose.destroy();
        a.label.destroy();
      });
      this.overlays.forEach((o) => o.destroy());
    });
  }
  configure() {
    const key = field('item').value;
    if (key !== 'sofa_cozy_rose') field('rotation').value = '0';
    [...field('rotation').options].forEach((option) => {
      option.disabled = key !== 'sofa_cozy_rose' && option.value !== '0';
    });
    this.view = proof.views.find(
      (v) =>
        v.key === key &&
        v.rotation === Number(field('rotation').value) &&
        v.flipped === checked('flip'),
    )!;
    const item: Item = {
      id: 'pose-style-focus',
      room_id: 'review',
      area_id: 'review',
      item_key: key,
      is_placed: true,
      tile_x: 6,
      tile_y: 6,
      rotation: this.view.rotation as Rotation,
      flipped: this.view.flipped,
    };
    this.furniture.sync([item]);
    const pose = resolveItemPose(CATALOG_BY_KEY[key], this.view.rotation, this.view.flipped);
    this.dx = 96 + (pose.footprint.w * 16 - pose.sprite.w) / 2;
    this.dy = (6 + pose.footprint.h) * 16 - pose.sprite.h;
    this.overlays.forEach((o) => o.destroy());
    this.overlays = [];
    this.view.foreground.forEach(([x, y, w, h], i) => {
      const name = `pose-review-${this.view.id}-${i}`;
      const texture = this.textures.get(pose.spriteSheet);
      const sourceX = this.view.flipped ? this.view.width - x - w : x;
      if (!texture.has(name))
        texture.add(name, 0, pose.sprite.x + sourceX, pose.sprite.y + y, w, h);
      this.overlays.push(
        this.add
          .image(this.dx + x, this.dy + y, pose.spriteSheet, name)
          .setOrigin(0)
          .setFlipX(this.view.flipped)
          .setDepth(500),
      );
    });
    this.draw();
  }
  draw() {
    this.refreshes++;
    const visibility = this.view.spots.filter(
      (s) => field('occupancy').value === 'both' || field('occupancy').value === s.id,
    );
    let anchored = false;
    for (let i = 0; i < 2; i++) {
      const actor = this.actors[i],
        spot = visibility.find((s) => s.id === 'AB'[i]);
      actor.visible = !!spot;
      if (!spot) {
        actor.avatar.setVisible(false);
        actor.pose.setVisible(false);
        actor.label.setVisible(false);
        continue;
      }
      const key = field(i ? 'partner' : 'primary').value,
        character = proof.characters[key],
        sequence = character.poses[poseName(this.view, spot.id)];
      const state = sample(sequence, this.view, tick, field('mode').value, checked('reduce'));
      const px = this.dx + spot.x + state.offset[0],
        py = this.dy + spot.y + state.offset[1];
      const frame = state.frame;
      const native =
        state.phase === 'Standing' ||
        state.phase === 'Approach' ||
        state.phase === 'Walk away' ||
        (state.phase === 'Exit' &&
          frame.x === sequence.standing[0].x &&
          frame.y === sequence.standing[0].y);
      if (actor.key !== key) {
        actor.key = key;
        actor.avatar.setIdentity(key, character.name, i ? '#8cc8ff' : '#7fd6b2');
      }
      let dir = (this.view.facing ?? 'down') as Dir;
      if (state.phase === 'Approach') dir = opposite[dir];
      if (this.view.flipped && ['left', 'right'].includes(dir)) dir = opposite[dir];
      actor.avatar.x = px;
      actor.avatar.y = py - 8;
      actor.avatar.dir = dir;
      actor.avatar.anim = native && state.phase !== 'Standing' ? 'run' : 'idle';
      actor.avatar.refresh();
      actor.avatar.setVisible(native);
      actor.pose
        .setVisible(!native)
        .setFrame(`${frame.x}:${frame.y}`)
        .setFlipX(this.view.flipped)
        .setPosition(
          px - (this.view.flipped ? 47 - frame.origin[0] : frame.origin[0]),
          py - frame.origin[1],
        )
        .setDepth(200 + spot.y * 0.001);
      actor.label
        .setText(character.name)
        .setPosition(px, py - frame.origin[1] + frame.bounds[1] - 4)
        .setVisible(!native);
      anchored ||= state.anchored;
    }
    this.overlays.forEach((o) => o.setVisible(anchored));
    (document.getElementById('play') as HTMLButtonElement).disabled = checked('reduce');
    (document.getElementById('step') as HTMLButtonElement).disabled = checked('reduce');
    document.getElementById('status')!.textContent =
      `Frame ${tick} · ${this.phase()} · native art scale; ${this.view.capacity} spot(s)`;
  }
  private phase() {
    const seq = proof.characters[field('primary').value].poses.down;
    return sample(seq, this.view, tick, field('mode').value, checked('reduce')).phase;
  }
  snapshot() {
    return {
      phase: this.phase(),
      tick,
      view: this.view.id,
      refreshes: this.refreshes,
      textures: this.textures.getTextureKeys().length,
      children: this.children.length,
      actors: this.actors.map((a) => ({
        visible: a.visible,
        key: a.key,
        pose: a.pose.visible,
        poseFrame: a.pose.frame.name,
        poseX: a.pose.x,
        poseY: a.pose.y,
        labelY: a.label.y,
        standing: a.avatar.debug(),
      })),
    };
  }
  update(time: number) {
    if (!playing) return;
    const state = sample(
      proof.characters[field('primary').value].poses.down,
      this.view,
      tick,
      field('mode').value,
      false,
    );
    if (time - previous >= state.duration) {
      previous = time;
      tick = (tick + 1) % 420;
      this.draw();
    }
  }
}

const game = new Phaser.Game({
  type: Phaser.CANVAS,
  width: 256,
  height: 192,
  parent: 'room',
  pixelArt: true,
  roundPixels: true,
  audio: { noAudio: true },
  scene: StyleScene,
});
function destroyProof() {
  if (destroyed) return;
  destroyed = true;
  playing = false;
  game.destroy(true);
}
function currentScene() {
  return game.scene.getScene('pose-styles') as StyleScene;
}
for (const id of ['item', 'rotation', 'primary', 'partner', 'occupancy', 'flip'])
  document.getElementById(id)!.addEventListener('change', () => currentScene().configure());
for (const id of ['mode', 'reduce'])
  document.getElementById(id)!.addEventListener('change', () => {
    playing = false;
    tick = 0;
    currentScene().draw();
  });
document.getElementById('step')!.addEventListener('click', () => {
  playing = false;
  tick = (tick + 1) % 420;
  currentScene().draw();
});
document.getElementById('stand')!.addEventListener('click', () => window.poseStyleProof.stand());
document.getElementById('play')!.addEventListener('click', () => {
  if (!checked('reduce')) {
    playing = !playing;
    previous = currentScene().time.now;
  }
});
document.addEventListener('visibilitychange', () => {
  if (destroyed) return;
  playing = false;
  if (document.hidden) game.loop.sleep();
  else game.loop.wake();
});
window.addEventListener('pagehide', () => {
  destroyProof();
});

declare global {
  interface Window {
    poseStyleProof: {
      set: (settings: Record<string, string | number | boolean>) => void;
      snapshot: () => ReturnType<StyleScene['snapshot']>;
      stand: () => void;
      shutdown: () => void;
    };
  }
}
