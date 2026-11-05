import type Phaser from 'phaser';
import { TILE_SIZE } from '../config';
import { dirFromVector, easeToward, type Dir } from '../movement';
import { buildWalkGrid, isWalkable, pxToTile, tileCentre, type Tile } from '../grid';
import { findPath } from '../pathfinding';
import { petBallTexture, petSparkleTexture } from './petBall';
import { petBallPose, type Point } from '../petBallMotion';
import { reducedMotion } from '../../lib/settings';
import {
  currentFullness,
  isLoved,
  moodFor,
  newPetSim,
  petDirOf,
  petMeta,
  petRow,
  PET_DIRS,
  PLAY_AFTER_PAT_S,
  PLAY_ROW,
  SLEEP_ROW,
  startChase,
  stepPet,
  type PetAnim,
  type PetSim,
} from '../pets';
import type { PetState, PetsPacket } from '../petsNet';
import type { Pet } from '../../data/pets';

const key = (species: string) => `pet_${species}`;

/** One Phaser animation per species / animation / direction, plus sleep and play. Frame counts differ per species. */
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
    for (const [anim, row, ms] of [
      ['sleep', SLEEP_ROW, m.sleepMs],
      ['play', PLAY_ROW, m.playMs],
    ] as const) {
      const name = `${species}_${anim}`;
      if (scene.anims.exists(name)) continue;
      scene.anims.create({
        key: name,
        frames: scene.anims.generateFrameNumbers(key(species), {
          start: row * 4,
          end: row * 4 + 3,
        }),
        frameRate: 1000 / ms,
        repeat: -1,
      });
    }
  }
}

type Entry = {
  pet: Pet;
  sim: PetSim;
  sprite: Phaser.GameObjects.Sprite;
  emote: Phaser.GameObjects.Text;
  target: PetState | null;
  /** Seconds left of a happy little hop. */
  joy: number;
  /** What is on screen now, so a frame is only changed when the pose does. */
  shown: string;
  facing: { dir: Dir; remaining: number } | null;
};

type Ball = {
  sprite: Phaser.GameObjects.Image;
  shadow: Phaser.GameObjects.Image;
  from: { x: number; y: number };
  reduce: boolean;
  tile: Tile;
  age: number;
  chased: boolean;
  onCatch?: () => void;
};

const BALL_LIFETIME_S = 12;
const JOY_S = 0.5;
const CATCH_PX = 9;
const HEART_S = 0.9;
const SPARKLE_S = 0.6;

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
  private balls = new Map<string, Ball>();
  private hearts = new Map<string, { sprite: Phaser.GameObjects.Text; age: number; y: number }>();
  private sparkles = new Map<
    string,
    { sprite: Phaser.GameObjects.Image; age: number; y: number }
  >();
  private readyBall: Phaser.GameObjects.Image | null = null;
  private readyAge = 0;

  constructor(
    private scene: Phaser.Scene,
    private rng: () => number = Math.random,
  ) {}

  setGrid(grid: number[][]) {
    this.grid = grid;
    for (const ball of this.balls.values()) ball.chased = false;
  }

  setVisible(visible: boolean) {
    this.visible = visible;
    for (const e of this.entries.values()) {
      e.sprite.setVisible(visible);
      e.emote.setVisible(visible);
    }
    for (const b of this.balls.values()) b.sprite.setVisible(visible);
    for (const b of this.balls.values()) b.shadow.setVisible(visible);
    if (!visible) {
      for (const id of this.hearts.keys()) this.removeHeart(id);
      for (const id of this.sparkles.keys()) this.removeSparkle(id);
      this.prepareThrow(null);
    }
  }

  /** One local ready cue, discarded immediately on cancel, editing or room changes. */
  prepareThrow(from: Point | null) {
    if (!from || !this.visible) {
      this.readyBall?.destroy();
      this.readyBall = null;
      this.readyAge = 0;
      return;
    }
    this.readyBall ??= this.scene.add.image(from.x, from.y, petBallTexture(this.scene));
    const lift = reducedMotion() ? 0 : Math.sin(Math.min(1, this.readyAge / 0.3) * Math.PI) * 2;
    this.readyBall
      .setPosition(Math.round(from.x + 7), Math.round(from.y - lift))
      .setDepth(from.y + 16);
  }

  has(petId: string): boolean {
    return this.entries.has(petId);
  }

  debugReadyBall() {
    return this.readyBall
      ? { x: this.readyBall.x, y: this.readyBall.y, visible: this.readyBall.visible }
      : null;
  }

  sync(pets: Pet[]) {
    const ids = new Set(pets.map((p) => p.id));
    for (const [id, e] of this.entries) {
      if (!ids.has(id)) {
        e.sprite.destroy();
        e.emote.destroy();
        this.entries.delete(id);
        this.removeBall(id);
        this.removeHeart(id);
        this.removeSparkle(id);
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
      this.entries.set(pet.id, {
        pet,
        sim,
        sprite,
        emote,
        target: null,
        joy: 0,
        shown: '',
        facing: null,
      });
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
    if (this.readyBall) this.readyAge += dtSeconds;
    const now = Date.now();
    const hosting = isHost || now - this.lastRemoteAt > 3000; // host isn't in the room view: run it ourselves
    for (const e of this.entries.values()) {
      e.sim.playful = isLoved(e.pet.last_petted_at, now);
      if (hosting) {
        stepPet(e.sim, dtSeconds, this.grid, this.rng);
      } else if (e.target) {
        e.sim.x = easeToward(e.sim.x, e.target.x, dtSeconds, 8);
        e.sim.y = easeToward(e.sim.y, e.target.y, dtSeconds, 8);
        e.sim.dir = e.target.dir;
        e.sim.anim =
          Math.hypot(e.target.x - e.sim.x, e.target.y - e.sim.y) > 0.6 ? 'run' : e.target.anim;
        e.sim.sleeping = e.target.sleeping;
        // Follow the host's game; a pat shown here keeps its own short timer.
        e.sim.play = e.target.playing
          ? Math.max(e.sim.play, 0.3)
          : Math.max(0, e.sim.play - dtSeconds);
      }
      if (e.joy > 0) e.joy = Math.max(0, e.joy - dtSeconds);
      if (e.facing) {
        e.facing.remaining -= dtSeconds;
        if (e.facing.remaining <= 0) e.facing = null;
      }
      this.draw(e);
    }
    this.updateBalls(dtSeconds, hosting);
    this.updateHearts(dtSeconds);
    this.updateSparkles(dtSeconds);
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
          playing: e.sim.play > 0,
        })),
      });
    }
  }

  private draw(e: Entry) {
    const { sim, pet } = e;
    const species = pet.species_key;
    const facing = e.facing && sim.play > 0 ? e.facing.dir : null;
    // Asleep: curled up on its side (the art faces left). Playing: the bounce. Otherwise idle or run.
    const pose =
      sim.sleeping && !facing
        ? 'sleep'
        : sim.play > 0
          ? 'play'
          : `${sim.anim}_${petDirOf(sim.dir)}`;
    const staticRow = facing
      ? petRow('idle', petDirOf(facing))
      : pose === 'sleep'
        ? SLEEP_ROW
        : pose === 'play'
          ? PLAY_ROW
          : null;
    // With reduced motion the sleeping and playing poses are held still on their first frame.
    const reaction = facing ? `pat_${petDirOf(facing)}_play` : pose;
    const shown = staticRow !== null && reducedMotion() ? `still_${reaction}` : reaction;
    if (e.shown !== shown) {
      e.shown = shown;
      if (shown.startsWith('still_') && staticRow !== null) {
        e.sprite.anims.stop();
        e.sprite.setFrame(staticRow * 4);
      } else {
        e.sprite.play(`${species}_${facing ? `idle_${petDirOf(facing)}` : pose}`, true);
      }
    }
    e.sprite.setFlipX(pose === 'sleep' && sim.dir === 'right');
    const nod =
      facing && !reducedMotion()
        ? Math.sin((1 - e.facing!.remaining / PLAY_AFTER_PAT_S) * Math.PI * 2) * 0.04
        : 0;
    e.sprite.setScale(1, 1 - nod);
    // A happy hop after a pat or a catch. With reduced motion the pet stays put and only the hearts show.
    const lift = e.joy > 0 && !reducedMotion() ? Math.sin((1 - e.joy / JOY_S) * Math.PI) * 5 : 0;
    e.sprite
      .setPosition(Math.round(sim.x), Math.round(sim.y + TILE_SIZE / 2 - lift))
      .setDepth(sim.y);
    e.emote.setPosition(
      Math.round(sim.x),
      Math.round(sim.y + TILE_SIZE / 2 - petMeta[pet.species_key].frameH),
    );
  }

  private refreshEmotes() {
    const now = Date.now();
    for (const e of this.entries.values()) {
      const mood = moodFor(currentFullness(e.pet.fullness, e.pet.last_fed_at, now));
      e.emote.setText(
        e.sim.sleeping
          ? '💤'
          : mood === 'hungry'
            ? '🍖'
            : isLoved(e.pet.last_petted_at, now)
              ? '💗'
              : '',
      );
    }
  }

  /** A pat: the pet wakes, hops, and hearts float up from it. False if that pet isn't here. */
  react(petId: string, from?: Point): boolean {
    const e = this.entries.get(petId);
    if (!e) return false;
    e.sim.sleeping = false;
    e.joy = JOY_S;
    e.sim.play = PLAY_AFTER_PAT_S;
    e.facing = from
      ? {
          dir: dirFromVector(from.x - e.sim.x, from.y - e.sim.y, e.sim.dir),
          remaining: PLAY_AFTER_PAT_S,
        }
      : null;
    this.removeSparkle(petId);
    this.showHeart(e);
    return true;
  }

  private showHeart(e: Entry) {
    this.removeHeart(e.pet.id);
    if (!this.visible) return;
    const x = Math.round(e.sim.x);
    const y = Math.round(e.sim.y + TILE_SIZE / 2 - petMeta[e.pet.species_key].frameH);
    const heart = this.scene.add
      .text(x, y, '❤️', { fontSize: '10px', resolution: 3 })
      .setOrigin(0.5, 1)
      .setDepth(9600);
    this.hearts.set(e.pet.id, { sprite: heart, age: 0, y });
  }

  private removeHeart(id: string) {
    this.hearts.get(id)?.sprite.destroy();
    this.hearts.delete(id);
  }

  private updateHearts(dt: number) {
    for (const [id, heart] of this.hearts) {
      heart.age += dt;
      if (heart.age >= HEART_S) this.removeHeart(id);
      else if (!reducedMotion()) {
        const progress = heart.age / HEART_S;
        heart.sprite.setPosition(heart.sprite.x, heart.y - 14 * progress).setAlpha(1 - progress);
      } else {
        heart.sprite.setPosition(heart.sprite.x, heart.y).setAlpha(1);
      }
    }
  }

  private caught(e: Entry) {
    e.sim.sleeping = false;
    e.sim.play = PLAY_AFTER_PAT_S;
    e.facing = null;
    e.joy = JOY_S;
    this.removeHeart(e.pet.id);
    this.removeSparkle(e.pet.id);
    if (!this.visible) return;
    const y = e.sim.y + TILE_SIZE / 2 - petMeta[e.pet.species_key].frameH;
    const sprite = this.scene.add.image(e.sim.x, y, petSparkleTexture(this.scene)).setDepth(9600);
    this.sparkles.set(e.pet.id, { sprite, age: 0, y });
  }

  private removeSparkle(id: string) {
    this.sparkles.get(id)?.sprite.destroy();
    this.sparkles.delete(id);
  }

  private updateSparkles(dt: number) {
    for (const [id, effect] of this.sparkles) {
      effect.age += dt;
      if (effect.age >= SPARKLE_S) this.removeSparkle(id);
      else if (!reducedMotion()) {
        const progress = effect.age / SPARKLE_S;
        effect.sprite.setPosition(effect.sprite.x, effect.y - progress * 6).setAlpha(1 - progress);
      } else {
        effect.sprite.setPosition(effect.sprite.x, effect.y).setAlpha(1);
      }
    }
  }

  /** Puts a ball on a tile for a pet to chase. Whichever phone is running the pets sends the pet after it. */
  addBall(
    petId: string,
    tile: Tile,
    onCatch?: () => void,
    from?: { x: number; y: number },
  ): boolean {
    const entry = this.entries.get(petId);
    if (
      !entry ||
      !isWalkable(this.grid, tile.x, tile.y) ||
      !findPath(this.grid, pxToTile(entry.sim.x, entry.sim.y), tile)
    )
      return false;
    this.removeBall(petId);
    const c = tileCentre(tile);
    const texture = petBallTexture(this.scene);
    const shadow = this.scene.add
      .image(c.x, c.y + 5, texture)
      .setScale(1, 0.3)
      .setTint(0x000000)
      .setAlpha(0.3)
      .setDepth(c.y)
      .setVisible(this.visible);
    const sprite = this.scene.add
      .image(c.x, c.y + 5, texture)
      .setOrigin(0.5, 1)
      .setDepth(c.y + 1)
      .setVisible(this.visible);
    const ball: Ball = {
      sprite,
      shadow,
      tile,
      age: 0,
      chased: false,
      onCatch,
      from: from ?? { x: entry.sim.x, y: entry.sim.y },
      reduce: reducedMotion(),
    };
    this.balls.set(petId, ball);
    this.drawBall(ball);
    return true;
  }

  private removeBall(petId: string) {
    this.balls.get(petId)?.sprite.destroy();
    this.balls.get(petId)?.shadow.destroy();
    this.balls.delete(petId);
  }

  private updateBalls(dt: number, hosting: boolean) {
    for (const [petId, ball] of [...this.balls]) {
      const e = this.entries.get(petId);
      ball.age += dt;
      if (!e || ball.age > BALL_LIFETIME_S || !isWalkable(this.grid, ball.tile.x, ball.tile.y)) {
        this.removeBall(petId);
        continue;
      }
      const visual = this.drawBall(ball);
      if (!visual.settled) continue;
      if (hosting && !ball.chased) {
        ball.chased = true;
        if (!startChase(e.sim, this.grid, ball.tile)) {
          this.removeBall(petId);
          continue;
        }
      }
      const c = tileCentre(ball.tile);
      if (Math.hypot(e.sim.x - c.x, e.sim.y - c.y) <= CATCH_PX) {
        if (this.visible) ball.onCatch?.();
        this.removeBall(petId); // caught: it is a good moment
        this.caught(e);
      }
    }
  }

  private drawBall(ball: Ball) {
    const pose = petBallPose(ball.from, ball.tile, ball.age, ball.reduce || reducedMotion());
    ball.sprite.setPosition(pose.x, pose.y).setDepth(pose.groundY + 1);
    ball.shadow
      .setPosition(pose.x, pose.groundY)
      .setScale(pose.shadowScale, pose.shadowScale * 0.3)
      .setDepth(pose.groundY - 1);
    return pose;
  }

  /** The middle of a pet's tappable area, in world pixels (used by browser tests). */
  centre(petId: string): { x: number; y: number } | null {
    const e = this.entries.get(petId);
    if (!e) return null;
    return { x: e.sim.x, y: e.sim.y + TILE_SIZE / 2 - petMeta[e.pet.species_key].frameH / 2 };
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
    return [...this.entries.values()].map((e) => {
      const ball = this.balls.get(e.sim.id);
      const pose = ball
        ? petBallPose(ball.from, ball.tile, ball.age, ball.reduce || reducedMotion())
        : null;
      return {
        id: e.sim.id,
        x: e.sim.x,
        y: e.sim.y,
        anim: e.sim.anim,
        sleeping: e.sim.sleeping,
        play: e.sim.play,
        pose: e.shown,
        wait: e.sim.wait,
        sprite: [e.sprite.x, e.sprite.y],
        joy: e.joy,
        centre: this.centre(e.sim.id),
        ball: !!ball,
        ballVisual:
          ball && pose
            ? {
                x: ball.sprite.x,
                y: ball.sprite.y,
                visible: ball.sprite.visible,
                texture: ball.sprite.texture.key,
                airborne: !pose.settled,
                phase: pose.phase,
              }
            : null,
        floatingHeart: this.hearts.has(e.sim.id),
        catchSparkle: this.sparkles.has(e.sim.id),
        facingPlayer: e.facing?.dir ?? null,
        emote: e.emote.text,
      };
    });
  }

  destroy() {
    for (const e of this.entries.values()) {
      e.sprite.destroy();
      e.emote.destroy();
    }
    this.entries.clear();
    for (const id of [...this.balls.keys()]) this.removeBall(id);
    for (const id of this.hearts.keys()) this.removeHeart(id);
    for (const id of this.sparkles.keys()) this.removeSparkle(id);
    this.prepareThrow(null);
  }
}

const round = (n: number) => Math.round(n * 10) / 10;
export { tileCentre };
