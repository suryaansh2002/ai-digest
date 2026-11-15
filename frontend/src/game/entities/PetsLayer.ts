import type Phaser from 'phaser';
import { TILE_SIZE } from '../config';
import { dirFromVector, easeToward, type Dir } from '../movement';
import { buildWalkGrid, isWalkable, pxToTile, tileCentre, type Tile } from '../grid';
import { findPath } from '../pathfinding';
import { petBallTexture, petSparkleTexture } from './petBall';
import { petBallPose, type Point } from '../petBallMotion';
import { reactionPose } from '../petReactions';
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
  /** Where the thrower is now (null when they are not here); the pet carries the ball back to them. */
  returnTo?: () => Point | null;
};

/** A caught ball held by a pet. The host plans the way back; the other phone only draws it. */
type Carry = {
  sprite: Phaser.GameObjects.Image;
  returnTo?: () => Point | null;
  left: number;
  retarget: number;
  goal: Tile | null;
  /** Where the pet is really headed: the goal, or a free tile beside it when the goal is blocked. */
  dest: Tile | null;
  age: number;
};

const NO_REACTION = { lift: 0, dx: 0, scaleX: 1, scaleY: 1, angle: 0 };
const BALL_LIFETIME_S = 12;
const CARRY_MAX_S = 10;
const CARRY_RETARGET_S = 1;
// Host state goes out every 500ms: a carry shorter than that could pass between two packets and never show on the
// partner's phone (or, with the thrower right beside the ball, begin and end in the same frame on this one).
const MIN_CARRY_S = 1;
const RELEASE_PX = 10;
const DROP_S = 0.4;
const JOY_S = 0.5;
const CATCH_PX = 9;
// A welcome (#112): the nearest idle pet walks up to someone who has just arrived, then does its pat reaction.
const GREET_MAX_S = 8;
const GREET_REACH_PX = 24;
const GREET_RETARGET_S = 1;
const GREET_COOLDOWN_MS = 60_000;
const GREET_PENDING_MS = 1500;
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
  private carries = new Map<string, Carry>();
  /** Why each pet's last carry ended (read by tests and the development room hook). */
  private carryEnds = new Map<string, string>();
  /** The pet walking to a new arrival (host only), and a request that waits a moment for the host to take it. */
  private greeting: {
    petId: string;
    returnTo: () => Point | null;
    left: number;
    retarget: number;
    goal: Tile | null;
  } | null = null;
  private pendingGreeting: { by: string; returnTo: () => Point | null; expires: number } | null =
    null;
  private lastGreeted = new Map<string, number>();
  /** Called on the host when a greeting reaches the person, so the scene can show the same moment on the other phone. */
  onGreeted: ((petId: string, point: Point) => void) | null = null;
  private drops = new Map<string, { sprite: Phaser.GameObjects.Image; age: number }>();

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
    for (const c of this.carries.values()) c.sprite.setVisible(visible);
    for (const d of this.drops.values()) d.sprite.setVisible(visible);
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
        this.endCarry(id, false);
        if (this.greeting?.petId === id) this.greeting = null;
        this.removeDrop(id);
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

  /** Seconds this client has run the pet simulation. Only read by the development room hook. */
  simulatedSeconds = 0;

  /** Advance one frame. `isHost`: we run the simulation; otherwise we follow the host (unless it goes quiet). */
  update(dtSeconds: number, isHost: boolean, myId: string, emit: (p: PetsPacket) => void) {
    if (this.readyBall) this.readyAge += dtSeconds;
    const now = Date.now();
    const hosting = isHost || now - this.lastRemoteAt > 3000; // host isn't in the room view: run it ourselves
    if (hosting) this.simulatedSeconds += dtSeconds;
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
        e.sim.carrying = !!e.target.carrying;
      }
      if (e.joy > 0) e.joy = Math.max(0, e.joy - dtSeconds);
      if (e.facing) {
        e.facing.remaining -= dtSeconds;
        if (e.facing.remaining <= 0) e.facing = null;
      }
      this.draw(e);
    }
    this.updateBalls(dtSeconds, hosting);
    this.updateCarries(dtSeconds, hosting);
    this.updateGreeting(dtSeconds, hosting, now);
    this.updateDrops(dtSeconds);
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
          carrying: e.sim.carrying,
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
    // A happy reaction after a pat or a catch, in its species' own style. With reduced motion the pet stays
    // put and only the hearts show.
    const react =
      e.joy > 0 && !reducedMotion() ? reactionPose(species, 1 - e.joy / JOY_S) : NO_REACTION;
    e.sprite
      .setScale(react.scaleX, (1 - nod) * react.scaleY)
      .setAngle(react.angle)
      .setPosition(Math.round(sim.x + react.dx), Math.round(sim.y + TILE_SIZE / 2 - react.lift))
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
    returnTo?: () => Point | null,
  ): boolean {
    const entry = this.entries.get(petId);
    if (
      !entry ||
      !isWalkable(this.grid, tile.x, tile.y) ||
      !findPath(this.grid, pxToTile(entry.sim.x, entry.sim.y), tile)
    )
      return false;
    this.removeBall(petId);
    this.endCarry(petId, false); // a new throw replaces whatever it was carrying
    this.removeDrop(petId);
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
      returnTo,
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
        this.catchBall(petId, ball, e);
        if (hosting) this.startCarry(e, ball.returnTo);
      }
    }
  }

  /** A ball reached its pet: the thrower's reward fires, the ball is gone and the pet is pleased. */
  private catchBall(petId: string, ball: Ball, e: Entry) {
    if (this.visible) ball.onCatch?.();
    this.removeBall(petId);
    this.caught(e);
  }

  /** The host's pet picks the caught ball up and takes it back to the thrower. */
  private startCarry(e: Entry, returnTo?: () => Point | null) {
    if (!returnTo || !returnTo()) return; // nobody to bring it to: it just ends here
    this.endCarry(e.sim.id, false);
    e.sim.carrying = true;
    this.carries.set(e.sim.id, {
      sprite: this.newCarrySprite(),
      returnTo,
      left: CARRY_MAX_S,
      retarget: 0,
      goal: null,
      dest: null,
      age: 0,
    });
  }

  private newCarrySprite() {
    return this.scene.add
      .image(0, 0, petBallTexture(this.scene))
      .setOrigin(0.5, 1)
      .setVisible(this.visible);
  }

  /** Ends a carry. `release`: the pet puts the ball down (it hops, then goes); otherwise it just vanishes. */
  private endCarry(petId: string, release: boolean) {
    const carry = this.carries.get(petId);
    const e = this.entries.get(petId);
    if (e) e.sim.carrying = false;
    if (!carry) return;
    if (release) this.carryEnds.set(petId, 'released');
    if (release && e && this.visible) {
      this.removeDrop(petId);
      carry.sprite.setPosition(carry.sprite.x, Math.round(e.sim.y + TILE_SIZE / 2));
      this.drops.set(petId, { sprite: carry.sprite.setDepth(e.sim.y + 1), age: 0 });
    } else carry.sprite.destroy();
    this.carries.delete(petId);
  }

  private removeDrop(petId: string) {
    this.drops.get(petId)?.sprite.destroy();
    this.drops.delete(petId);
  }

  private updateDrops(dt: number) {
    for (const [id, drop] of this.drops) {
      drop.age += dt;
      if (drop.age >= DROP_S) this.removeDrop(id);
    }
  }

  /**
   * Someone has just arrived and is standing at `returnTo()`: ask for a pet to walk up to them. Both phones ask
   * (the arriver and the partner who hears about it) but only the pet host acts, so there is one greeting. A
   * second request from the same person within a minute is ignored. The request lapses if no host takes it.
   */
  requestGreeting(by: string, returnTo: () => Point | null, now = Date.now()) {
    if (now - (this.lastGreeted.get(by) ?? Number.NEGATIVE_INFINITY) < GREET_COOLDOWN_MS) return;
    this.pendingGreeting = { by, returnTo, expires: now + GREET_PENDING_MS };
  }

  private updateGreeting(dt: number, hosting: boolean, now: number) {
    const pending = this.pendingGreeting;
    if (pending) {
      if (now > pending.expires) this.pendingGreeting = null;
      else if (hosting) {
        this.pendingGreeting = null;
        this.beginGreeting(pending, now);
      }
    }
    const g = this.greeting;
    if (!g) return;
    const e = this.entries.get(g.petId);
    const point = g.returnTo();
    g.left -= dt;
    // Anything else wins: a thrown ball, a pat, a carried ball, a nap, the arriver leaving, or running too long.
    if (
      !hosting ||
      !e ||
      !point ||
      g.left <= 0 ||
      this.balls.has(g.petId) ||
      e.sim.carrying ||
      e.sim.sleeping ||
      e.sim.play > 0
    ) {
      this.greeting = null;
      return;
    }
    if (Math.hypot(e.sim.x - point.x, e.sim.y - point.y) <= GREET_REACH_PX) {
      e.sim.path = [];
      this.greeting = null;
      this.react(g.petId, point); // joy, a heart, and it faces them
      this.onGreeted?.(g.petId, point);
      return;
    }
    g.retarget -= dt;
    const goal = pxToTile(point.x, point.y);
    const moved = !g.goal || g.goal.x !== goal.x || g.goal.y !== goal.y;
    if ((moved && g.retarget <= 0) || !e.sim.path.length) {
      g.retarget = GREET_RETARGET_S;
      g.goal = goal;
      const path = this.pathNear(pxToTile(e.sim.x, e.sim.y), goal);
      if (!path) {
        this.greeting = null;
        return;
      }
      e.sim.path = path;
      e.sim.wait = 0;
    }
  }

  private beginGreeting(request: { by: string; returnTo: () => Point | null }, now: number) {
    const point = request.returnTo();
    if (!point || this.greeting) return;
    let best: Entry | null = null;
    for (const e of this.entries.values()) {
      if (e.sim.sleeping || e.sim.play > 0 || e.sim.carrying || this.balls.has(e.sim.id)) continue;
      const d = Math.hypot(e.sim.x - point.x, e.sim.y - point.y);
      if (!best || d < Math.hypot(best.sim.x - point.x, best.sim.y - point.y)) best = e;
    }
    if (!best) return; // nobody is free: no greeting, and the minute is not spent
    this.lastGreeted.set(request.by, now);
    this.greeting = {
      petId: best.sim.id,
      returnTo: request.returnTo,
      left: GREET_MAX_S,
      retarget: 0,
      goal: null,
    };
  }

  private updateCarries(dt: number, hosting: boolean) {
    for (const e of this.entries.values()) {
      const id = e.sim.id;
      let carry = this.carries.get(id);
      if (e.sim.carrying && !carry) {
        // The host says this pet is carrying: its ball was caught, so ours is done. The host can say so
        // before our own check notices, so a ball still here gets the full catch (reward and delight).
        const ball = this.balls.get(id);
        if (ball) this.catchBall(id, ball, e);
        carry = {
          sprite: this.newCarrySprite(),
          left: CARRY_MAX_S,
          retarget: 0,
          goal: null,
          dest: null,
          age: 0,
        };
        this.carries.set(id, carry);
      } else if (!e.sim.carrying && carry) {
        this.endCarry(id, true); // the host put it down
        continue;
      }
      if (!carry) continue;
      if (hosting) {
        // A carry we did not start (we just became the host) cannot be planned: drop it quietly.
        if (!carry.returnTo || !this.planCarry(e, carry, dt)) {
          this.endCarry(id, false);
          continue;
        }
        if (!this.carries.has(id)) continue;
      }
      carry.age += dt;
      const bob = reducedMotion() ? 0 : Math.round(Math.sin(carry.age * 10));
      const head = e.sprite.y - petMeta[e.pet.species_key].frameH + 4;
      carry.sprite.setPosition(Math.round(e.sim.x), head + bob).setDepth(e.sprite.depth + 1);
    }
  }

  /** Host only. False if the ball should simply be dropped (nobody to bring it to, or no way there). */
  private planCarry(e: Entry, carry: Carry, dt: number): boolean {
    carry.left -= dt;
    carry.retarget -= dt;
    const id = e.sim.id;
    if (carry.left <= 0) return this.carryFailed(id, 'timeout');
    const point = carry.returnTo!();
    if (!point) return this.carryFailed(id, 'no-thrower');
    const goal = pxToTile(point.x, point.y);
    const here = pxToTile(e.sim.x, e.sim.y);
    const sameGoal = carry.goal?.x === goal.x && carry.goal?.y === goal.y;
    const stop = sameGoal && carry.dest ? carry.dest : goal;
    const c = tileCentre(stop);
    if (
      here.x === stop.x &&
      here.y === stop.y &&
      Math.hypot(e.sim.x - c.x, e.sim.y - c.y) <= RELEASE_PX
    ) {
      // Arrived: keep holding the ball until both phones have had time to show it, then put it down.
      if (carry.age >= MIN_CARRY_S) this.endCarry(e.sim.id, true);
      return true;
    }
    const moved = !carry.goal || carry.goal.x !== goal.x || carry.goal.y !== goal.y;
    if ((moved && carry.retarget <= 0) || (!e.sim.path.length && e.sim.play <= 0)) {
      carry.retarget = CARRY_RETARGET_S;
      carry.goal = goal;
      carry.dest = goal;
      if (here.x === goal.x && here.y === goal.y) {
        e.sim.path = [{ ...goal }];
        return true;
      }
      const path = this.pathNear(here, goal);
      if (!path) return this.carryFailed(id, 'no-path');
      e.sim.path = path;
      carry.dest = path[path.length - 1];
    }
    return true;
  }

  private carryFailed(petId: string, why: string) {
    this.carryEnds.set(petId, why);
    return false;
  }

  /** A route to the thrower's tile, or failing that to a free tile right beside it. Null if there is none. */
  private pathNear(here: Tile, goal: Tile): Tile[] | null {
    const around = [
      goal,
      ...[-1, 0, 1].flatMap((dx) =>
        [-1, 0, 1].filter((dy) => dx || dy).map((dy) => ({ x: goal.x + dx, y: goal.y + dy })),
      ),
    ];
    for (const to of around) {
      if (!isWalkable(this.grid, to.x, to.y)) continue;
      const path = findPath(this.grid, here, to);
      if (path && path.length >= 2) return path.slice(1);
    }
    return null;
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
        carrying: e.sim.carrying,
        greeting: this.greeting?.petId === e.sim.id,
        carryEnd: this.carryEnds.get(e.sim.id) ?? null,
        carryVisual: this.carries.has(e.sim.id)
          ? { x: this.carries.get(e.sim.id)!.sprite.x, y: this.carries.get(e.sim.id)!.sprite.y }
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
    for (const id of [...this.carries.keys()]) this.endCarry(id, false);
    for (const id of [...this.drops.keys()]) this.removeDrop(id);
    for (const id of this.hearts.keys()) this.removeHeart(id);
    for (const id of this.sparkles.keys()) this.removeSparkle(id);
    this.greeting = null;
    this.pendingGreeting = null;
    this.onGreeted = null;
    this.prepareThrow(null);
  }
}

const round = (n: number) => Math.round(n * 10) / 10;
export { tileCentre };
