import { readFileSync } from 'node:fs';
import { resolve } from 'node:path';
import { describe, expect, it } from 'vitest';
import { buildWalkGrid, isWalkable, pxToTile } from '../src/game/grid';
import {
  SPECIES,
  currentFullness,
  isPetHost,
  moodFor,
  newPetSim,
  petDirOf,
  petMeta,
  petRow,
  stepPet,
} from '../src/game/pets';

// small deterministic random numbers so the simulation test is repeatable
function seeded(seed: number) {
  return () => {
    seed = (seed * 1664525 + 1013904223) % 4294967296;
    return seed / 4294967296;
  };
}

describe('species', () => {
  it('matches the database seed (keys, rarities, weights)', () => {
    // 0002 seeded the species; 0009 re-upserts them all (later file wins per key).
    const byKey = new Map<string, { key: string; rarity: string; weight: number }>();
    for (const f of ['0002_seed.sql', '0009_dog.sql']) {
      const sql = readFileSync(
        resolve(process.cwd(), `../backend/supabase/migrations/${f}`),
        'utf8',
      );
      for (const m of sql.matchAll(
        /\('(\w+)',\s*'([^']+)',\s*'(\w+)',\s*(\d+),\s*(?:true|false)\)/g,
      ))
        byKey.set(m[1], { key: m[1], rarity: m[3], weight: Number(m[4]) });
    }
    const rows = [...byKey.values()];
    expect(rows.length).toBe(SPECIES.length);
    for (const s of SPECIES)
      expect(
        rows.find((r) => r.key === s.key),
        s.key,
      ).toMatchObject({ rarity: s.rarity, weight: s.weight });
  });
  it('has weights of about 70 / 25 / 5 and a sprite sheet for every species', () => {
    const total = (r: string) =>
      SPECIES.filter((s) => s.rarity === r).reduce((n, s) => n + s.weight, 0);
    expect([total('common'), total('uncommon'), total('rare')]).toEqual([70, 25, 5]);
    for (const s of SPECIES) {
      expect(petMeta[s.key], s.key).toBeTruthy();
      expect(petMeta[s.key].counts.idle_front).toBeGreaterThan(0);
      expect(petMeta[s.key].counts.run_left).toBeGreaterThan(0);
    }
  });
});

describe('hunger', () => {
  const fed = new Date('2026-10-29T00:00:00Z').getTime();
  it('loses 4 points per full hour and never goes below 0', () => {
    expect(currentFullness(100, fed, fed)).toBe(100);
    expect(currentFullness(100, fed, fed + 3_600_000)).toBe(96);
    expect(currentFullness(100, fed, fed + 10 * 3_600_000)).toBe(60);
    expect(currentFullness(100, fed, fed + 100 * 3_600_000)).toBe(0);
  });
  it('loses one point every 15 minutes (floor of 4 per hour) and ignores a future timestamp', () => {
    expect(currentFullness(50, fed, fed + 14 * 60_000)).toBe(50);
    expect(currentFullness(50, fed, fed + 15 * 60_000)).toBe(49);
    expect(currentFullness(50, fed, fed + 29 * 60_000)).toBe(49);
    expect(currentFullness(50, fed + 5000, fed)).toBe(50);
  });
  it('moves from happy to hungry (pets never die)', () => {
    expect([moodFor(100), moodFor(59), moodFor(29), moodFor(0)]).toEqual([
      'happy',
      'ok',
      'hungry',
      'hungry',
    ]);
  });
});

describe('wandering', () => {
  it('only ever stands on walkable tiles, moves, and sometimes sleeps', () => {
    const blocked = [
      { x: 5, y: 5 },
      { x: 5, y: 6 },
      { x: 6, y: 5 },
      { x: 9, y: 8 },
      { x: 10, y: 8 },
    ];
    const grid = buildWalkGrid(16, 12, 3, blocked);
    const rng = seeded(42);
    const pet = newPetSim('p', { x: 4, y: 4 });
    let moved = 0;
    let slept = 0;
    let last = { x: pet.x, y: pet.y };
    for (let i = 0; i < 6000; i++) {
      stepPet(pet, 0.05, grid, rng);
      const t = pxToTile(pet.x, pet.y);
      expect(isWalkable(grid, t.x, t.y), `tile ${t.x},${t.y}`).toBe(true);
      if (pet.x !== last.x || pet.y !== last.y) moved++;
      if (pet.sleeping) slept++;
      last = { x: pet.x, y: pet.y };
    }
    expect(moved).toBeGreaterThan(200);
    expect(slept).toBeGreaterThan(0);
  });
  it('hops off a tile when furniture lands on it', () => {
    const pet = newPetSim('p', { x: 6, y: 6 });
    const grid = buildWalkGrid(16, 12, 3, [{ x: 6, y: 6 }]);
    stepPet(pet, 0.05, grid, seeded(1));
    const t = pxToTile(pet.x, pet.y);
    expect(isWalkable(grid, t.x, t.y)).toBe(true);
  });
  it('drops a route that gets blocked mid-walk', () => {
    const pet = newPetSim('p', { x: 4, y: 4 });
    pet.wait = 0;
    pet.path = [
      { x: 5, y: 4 },
      { x: 6, y: 4 },
    ];
    const grid = buildWalkGrid(16, 12, 3, [{ x: 5, y: 4 }]);
    stepPet(pet, 0.05, grid, seeded(2));
    expect(pet.path).toEqual([]);
  });
});

describe('helpers', () => {
  it('maps directions and sheet rows', () => {
    expect([petDirOf('down'), petDirOf('up'), petDirOf('left'), petDirOf('right')]).toEqual([
      'front',
      'back',
      'left',
      'right',
    ]);
    expect(petRow('idle', 'front')).toBe(0);
    expect(petRow('run', 'back')).toBe(7);
  });
  it('picks the smaller user id as pet host; alone you are the host', () => {
    expect(isPetHost('a', 'b')).toBe(true);
    expect(isPetHost('b', 'a')).toBe(false);
    expect(isPetHost('b', null)).toBe(true);
  });
});
