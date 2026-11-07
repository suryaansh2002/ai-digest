import meta from './petsMeta.json';
import { TILE_SIZE } from './config';
import { isWalkable, pxToTile, tileCentre, type Tile } from './grid';
import { dirFromVector, stepToward, type Dir } from './movement';
import { findPath } from './pathfinding';

export type Rarity = 'common' | 'uncommon' | 'rare';

// Mirrors pet_species in backend/supabase/migrations/0002_seed.sql + 0009_dog.sql (a test keeps them in sync).
// Every row needs a sprite sheet in public/assets/pets (made by scripts/process_pets.py).
export const SPECIES: { key: string; name: string; rarity: Rarity; weight: number }[] = [
  { key: 'dog', name: 'Dog', rarity: 'common', weight: 22 },
  { key: 'fox', name: 'Fox', rarity: 'common', weight: 16 },
  { key: 'squirrel', name: 'Squirrel', rarity: 'common', weight: 12 },
  { key: 'frog', name: 'Frog', rarity: 'common', weight: 10 },
  { key: 'doe', name: 'Doe', rarity: 'common', weight: 10 },
  { key: 'owl', name: 'Owl', rarity: 'uncommon', weight: 10 },
  { key: 'fox_snow', name: 'Snow fox', rarity: 'uncommon', weight: 5 },
  { key: 'frog_blue', name: 'Blue frog', rarity: 'uncommon', weight: 5 },
  { key: 'squirrel_grey', name: 'Grey squirrel', rarity: 'uncommon', weight: 5 },
  { key: 'doe_golden', name: 'Golden doe', rarity: 'rare', weight: 2 },
  { key: 'owl_midnight', name: 'Midnight owl', rarity: 'rare', weight: 2 },
  { key: 'fox_shadow', name: 'Shadow fox', rarity: 'rare', weight: 1 },
];
export const speciesOf = (key: string) => SPECIES.find((s) => s.key === key);

type Meta = {
  frameW: number;
  frameH: number;
  counts: Record<string, number>;
  idleMs: number;
  runMs: number;
  /** Frame times for the sleep and play rows (every species has both). */
  sleepMs: number;
  playMs: number;
};
export const petMeta = meta as Record<string, Meta>;
export const petSheetUrl = (key: string) => `/assets/pets/${key}.png`;

export type PetDir = 'front' | 'left' | 'right' | 'back';
export type PetAnim = 'idle' | 'run';
export const PET_DIRS: PetDir[] = ['front', 'left', 'right', 'back'];
export const petDirOf = (d: Dir): PetDir =>
  ({ down: 'front', up: 'back', left: 'left', right: 'right' })[d] as PetDir;
/** Sheet row for an animation: idle_front, idle_left, idle_right, idle_back, run_front, ... */
export const petRow = (anim: PetAnim, dir: PetDir) =>
  (anim === 'idle' ? 0 : 4) + PET_DIRS.indexOf(dir);
/** The sheet's last two rows: curled up asleep (drawn facing left; flip it for right) and a playful bounce. */
export const SLEEP_ROW = 8;
export const PLAY_ROW = 9;

// --- hunger. The server applies the same decay when feeding (feed_pet in the migration).
export const DECAY_PER_HOUR = 4;
export function currentFullness(
  fullness: number,
  lastFedAt: string | number | Date,
  now: number = Date.now(),
): number {
  const hours = (now - new Date(lastFedAt).getTime()) / 3_600_000;
  return Math.max(0, fullness - Math.floor(Math.max(0, hours) * DECAY_PER_HOUR));
}
export type Mood = 'happy' | 'ok' | 'hungry';
export const moodFor = (fullness: number): Mood =>
  fullness >= 60 ? 'happy' : fullness >= 30 ? 'ok' : 'hungry';
// Pets never die or run away: low fullness only changes how they look.
export const MOOD_TEXT: Record<Mood, string> = { happy: 'Happy', ok: 'Fine', hungry: 'Hungry' };

// --- attention. Petting or playing makes a pet look loved for a while. It never decays into anything
// bad: there is no penalty for not giving it, and it has no effect on hunger or coins.
export const LOVED_HOURS = 2;
export function isLoved(
  lastPettedAt: string | null | undefined,
  now: number = Date.now(),
): boolean {
  if (!lastPettedAt) return false;
  const hours = (now - new Date(lastPettedAt).getTime()) / 3_600_000;
  return hours >= 0 && hours < LOVED_HOURS;
}

// --- wandering
export const PET_SPEED = 26; // px per second
export type PetSim = {
  id: string;
  x: number;
  y: number;
  dir: Dir;
  anim: PetAnim;
  sleeping: boolean;
  path: Tile[];
  wait: number; // seconds left standing still
  /** Seconds left of playing: bouncing on the spot after a pat or a catch, or because it feels loved. */
  play: number;
  /** Loved pets sometimes start a little game of their own while they wander. */
  playful: boolean;
  /** Holding a caught ball on the way back to the person who threw it. */
  carrying: boolean;
};

/** How long a pat or a catch keeps the pet playing. */
export const PLAY_AFTER_PAT_S = 1.2;
const OWN_GAME_CHANCE = 0.25; // per pause, for a loved pet

export const newPetSim = (id: string, at: Tile): PetSim => ({
  id,
  ...tileCentre(at),
  dir: 'down',
  anim: 'idle',
  sleeping: false,
  path: [],
  wait: 0.5,
  play: 0,
  playful: false,
  carrying: false,
});

/** Pick a random reachable floor tile within `radius` tiles. */
function pickTarget(p: PetSim, grid: number[][], rng: () => number, radius = 5): Tile[] | null {
  const here = pxToTile(p.x, p.y);
  for (let tries = 0; tries < 8; tries++) {
    const t = {
      x: here.x + Math.round((rng() * 2 - 1) * radius),
      y: here.y + Math.round((rng() * 2 - 1) * radius),
    };
    if ((t.x === here.x && t.y === here.y) || !isWalkable(grid, t.x, t.y)) continue;
    const path = findPath(grid, here, t);
    if (path && path.length > 1) return path.slice(1);
  }
  return null;
}

/** Advances one pet by `dt` seconds: walk, pause, idle, sometimes sleep. Mutates `p`. */
export function stepPet(p: PetSim, dt: number, grid: number[][], rng: () => number) {
  const here = pxToTile(p.x, p.y);
  if (!isWalkable(grid, here.x, here.y)) {
    // Furniture landed on us: hop to the nearest free tile.
    for (let r = 1; r < 12; r++)
      for (let dy = -r; dy <= r; dy++)
        for (let dx = -r; dx <= r; dx++)
          if (isWalkable(grid, here.x + dx, here.y + dy)) {
            Object.assign(p, tileCentre({ x: here.x + dx, y: here.y + dy }), {
              path: [],
              wait: 0.5,
              anim: 'idle',
            });
            return;
          }
    return;
  }
  // A pat pauses the current route; otherwise the walking branch erases play on its next frame.
  // Keep the route so fetching/wandering can resume when the brief reaction finishes.
  if (p.play > 0) {
    p.play = Math.max(0, p.play - dt);
    p.anim = 'idle';
    p.sleeping = false;
    return;
  }
  if (p.path.length) {
    const goal = tileCentre(p.path[0]);
    if (!isWalkable(grid, p.path[0].x, p.path[0].y)) {
      p.path = []; // our route got blocked
      return;
    }
    const step = PET_SPEED * dt;
    const nx = stepToward(p.x, goal.x, step);
    const ny = stepToward(p.y, goal.y, step);
    p.dir = dirFromVector(nx - p.x, ny - p.y, p.dir);
    p.x = nx;
    p.y = ny;
    p.anim = 'run';
    p.sleeping = false;
    p.play = 0;
    if (nx === goal.x && ny === goal.y) {
      p.path.shift();
      if (!p.path.length) p.wait = 2 + rng() * 4;
    }
    return;
  }
  p.anim = 'idle';
  // A pet holding a ball waits for its route back instead of wandering off or curling up.
  if (p.carrying) {
    p.sleeping = false;
    return;
  }
  p.wait -= dt;
  if (p.wait > 0) return;
  p.sleeping = false;
  if (p.playful && rng() < OWN_GAME_CHANCE) {
    p.play = 1.5 + rng() * 1.5; // a loved pet amuses itself
    p.wait = 0;
    return;
  }
  if (rng() < 0.2) {
    p.sleeping = true; // curl up for a while, on its side
    p.dir = rng() < 0.5 ? 'left' : 'right';
    p.wait = 8 + rng() * 8;
    return;
  }
  const path = pickTarget(p, grid, rng);
  if (path) p.path = path;
  else p.wait = 1 + rng() * 2;
}

/** Sends a pet after a thrown ball: wakes it and walks it to the tile. False if there is no way there. */
export function startChase(p: PetSim, grid: number[][], target: Tile): boolean {
  const here = pxToTile(p.x, p.y);
  if (here.x === target.x && here.y === target.y) {
    p.path = [];
    p.sleeping = false;
    p.carrying = false;
    return true;
  }
  const path = findPath(grid, here, target);
  if (!path || path.length < 2) return false;
  p.path = path.slice(1);
  p.sleeping = false;
  p.carrying = false;
  p.play = 0;
  p.wait = 0;
  return true;
}

/** Which player simulates the pets: the online user with the smaller id; alone, you do. */
export function isPetHost(myId: string, partnerId: string | null): boolean {
  return !partnerId || myId < partnerId;
}

export const PET_TILE = TILE_SIZE;
