import Phaser from 'phaser';
import { TILE_SIZE } from '../config';
import { easeToward } from '../movement';
import { buildWalkGrid, isWalkable, tileCentre } from '../grid';
import {
  currentFullness,
  moodFor,
  newPetSim,
  petDirOf,
  petMeta,
  petRow,
  PET_DIRS,
  stepPet,
  type PetAnim,
  type PetSim,
} from '../pets';
import type { PetState, PetsPacket } from '../petsNet';
import type { Pet } from '../../data/pets';

const key = (species: string) => `pet_${species}`;

/** One Phaser animation per species / animation / direction. Frame counts differ per species. */
export function createPetAnims(scene: Phaser.Scene) {
  for (const [species, m] of Object.entries(petMeta)) {
    for (const anim of ['idle', 'run'] as const) {
      for (const dir of PET_DIRS) {
        const name = `${species}_${anim}_${dir}`;
        const n = m.counts[`${anim}_${dir}`] || 1;
        if (scene.anims.exists(name)) continue;
        const start = petRow(anim, dir) * 4;
        scene.anims.create({
          key: name,
          frames: scene.anims.generateFrameNumbers(key(species), { start, end: start + n - 1 }),
          frameRate: 1000 / (anim === 'idle' ? m.idleMs : m.runMs),
          repeat: -1,
        });
      }
    }
  }
}

type Entry = {
  pet: Pet;
  sim: PetSim;
  sprite: Phaser.GameObjects.Sprite;
  emote: Phaser.GameObjects.Text;
  target: PetState | null;
};

/** Pets wandering the room. The pet host simulates; the other client follows the host's broadcasts. */
export class PetsLayer {
  private entries = new Map<string, Entry>();
  private grid = buildWalkGrid();
  private lastRemoteAt = 0;
  private lastSentAt = 0;
  private moodTimer = 0;
  private visible = true;
  private remoteHost: string | null = null;
  private remoteTime = 0;

  constructor(
    private scene: Phaser.Scene,
    private rng: () => number = Math.random,
  ) {}

  setGrid(grid: number[][]) {
    this.grid = grid;
  }

  setVisible(visible: boolean) {
    this.visible = visible;
    for (const e of this.entries.values()) {
      e.sprite.setVisible(visible);
      e.emote.setVisible(visible);
    }
  }

  sync(pets: Pet[]) {
    const ids = new Set(pets.map((p) => p.id));
    for (const [id, e] of this.entries) {
      if (!ids.has(id)) {
        e.sprite.destroy();
        e.emote.destroy();
        this.entries.delete(id);
      }
    }
    for (const pet of pets) {
      const existing = this.entries.get(pet.id);
      if (existing) {
        existing.pet = pet;
        continue;
      }
      if (!petMeta[pet.species_key]) continue; // unknown species (older app version): skip
      const sim = newPetSim(pet.id, this.spawnTile());
      const sprite = this.scene.add.sprite(sim.x, sim.y, key(pet.species_key)).setOrigin(0.5, 1);
      const emote = this.scene.add
        .text(sim.x, sim.y, '', { fontSize: '8px', resolution: 3 })
        .setOrigin(0.5, 1)
        .setDepth(9500);
      this.entries.set(pet.id, { pet, sim, sprite, emote, target: null });
      sprite.setVisible(this.visible);
      emote.setVisible(this.visible);
    }
    this.refreshEmotes();
  }

  private spawnTile() {
    for (let i = 0; i < 40; i++) {
      const x = 2 + Math.floor(this.rng() * 12);
      const y = 5 + Math.floor(this.rng() * 6);
      if (isWalkable(this.grid, x, y)) return { x, y };
    }
    return { x: 7, y: 8 };
  }

  applyRemote(packet: PetsPacket) {
    if (this.remoteHost === packet.host && packet.t <= this.remoteTime) return;
    this.remoteHost = packet.host;
    this.remoteTime = packet.t;
    this.lastRemoteAt = Date.now();
    for (const s of packet.pets) {
      const e = this.entries.get(s.id);
      if (e) e.target = s;
    }
  }

  /** Advance one frame. `isHost`: we run the simulation; otherwise we follow the host (unless it goes quiet). */
  update(dtSeconds: number, isHost: boolean, myId: string, emit: (p: PetsPacket) => void) {
    const now = Date.now();
    const hosting = isHost || now - this.lastRemoteAt > 3000; // host isn't in the room view: run it ourselves
    for (const e of this.entries.values()) {
      if (hosting) {
        stepPet(e.sim, dtSeconds, this.grid, this.rng);
      } else if (e.target) {
        e.sim.x = easeToward(e.sim.x, e.target.x, dtSeconds, 8);
        e.sim.y = easeToward(e.sim.y, e.target.y, dtSeconds, 8);
        e.sim.dir = e.target.dir;
        e.sim.anim =
          Math.hypot(e.target.x - e.sim.x, e.target.y - e.sim.y) > 0.6 ? 'run' : e.target.anim;
        e.sim.sleeping = e.target.sleeping;
      }
      this.draw(e);
    }
    this.moodTimer += dtSeconds;
    if (this.moodTimer > 5) {
      this.moodTimer = 0;
      this.refreshEmotes();
    }
    if (hosting && isHost && this.entries.size && now - this.lastSentAt >= 500) {
      this.lastSentAt = now;
      emit({
        host: myId,
        t: now,
        pets: [...this.entries.values()].map((e) => ({
          id: e.sim.id,
          x: round(e.sim.x),
          y: round(e.sim.y),
          dir: e.sim.dir,
          anim: e.sim.anim as PetAnim,
          sleeping: e.sim.sleeping,
        })),
      });
    }
  }

  private draw(e: Entry) {
    const { sim, pet } = e;
    const anim = `${pet.species_key}_${sim.sleeping ? 'idle' : sim.anim}_${petDirOf(sim.sleeping ? 'down' : sim.dir)}`;
    if (e.sprite.anims.currentAnim?.key !== anim) e.sprite.play(anim, true);
    e.sprite.setPosition(Math.round(sim.x), Math.round(sim.y + TILE_SIZE / 2)).setDepth(sim.y);
    e.sprite.setAlpha(sim.sleeping ? 0.85 : 1);
    e.emote.setPosition(
      Math.round(sim.x),
      Math.round(sim.y + TILE_SIZE / 2 - petMeta[pet.species_key].frameH),
    );
  }

  private refreshEmotes() {
    const now = Date.now();
    for (const e of this.entries.values()) {
      const mood = moodFor(currentFullness(e.pet.fullness, e.pet.last_fed_at, now));
      e.emote.setText(e.sim.sleeping ? '💤' : mood === 'hungry' ? '🍖' : '');
    }
  }

  /** The pet under a world point (a little forgiving so small pets are easy to tap). */
  hit(wx: number, wy: number): string | null {
    if (!this.visible) return null;
    let best: { id: string; d: number } | null = null;
    for (const e of this.entries.values()) {
      const m = petMeta[e.pet.species_key];
      const cx = e.sim.x;
      const cy = e.sim.y + TILE_SIZE / 2 - m.frameH / 2;
      const d = Math.hypot(wx - cx, wy - cy);
      if (
        Math.abs(wx - cx) <= m.frameW / 2 + 4 &&
        Math.abs(wy - cy) <= m.frameH / 2 + 4 &&
        (!best || d < best.d)
      )
        best = { id: e.sim.id, d };
    }
    return best?.id ?? null;
  }

  debug() {
    return [...this.entries.values()].map((e) => ({
      id: e.sim.id,
      x: e.sim.x,
      y: e.sim.y,
      anim: e.sim.anim,
      sleeping: e.sim.sleeping,
      wait: e.sim.wait,
      sprite: [e.sprite.x, e.sprite.y],
    }));
  }

  destroy() {
    for (const e of this.entries.values()) {
      e.sprite.destroy();
      e.emote.destroy();
    }
    this.entries.clear();
  }
}

const round = (n: number) => Math.round(n * 10) / 10;
export { tileCentre };
