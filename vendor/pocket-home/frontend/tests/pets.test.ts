import { readFileSync } from 'node:fs';
import { resolve } from 'node:path';
import { describe, expect, it } from 'vitest';
import { buildWalkGrid, isWalkable, pxToTile } from '../src/game/grid';
import {
  LOVED_HOURS,
  SPECIES,
  currentFullness,
  isLoved,
  isPetHost,
  moodFor,
  newPetSim,
  petDirOf,
  petMeta,
  petRow,
  PLAY_ROW,
  SLEEP_ROW,
  startChase,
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

describe('attention (petting and playing)', () => {
  const now = Date.parse('2026-11-03T12:00:00Z');
  const ago = (hours: number) => new Date(now - hours * 3_600_000).toISOString();

  it('a pet looks loved for two hours after being petted, then simply stops', () => {
    expect(LOVED_HOURS).toBe(2);
    expect(isLoved(ago(0), now)).toBe(true);
    expect(isLoved(ago(1.99), now)).toBe(true);
    expect(isLoved(ago(2), now)).toBe(false);
    expect(isLoved(ago(30), now)).toBe(false);
  });

  it('never petted, or a clock slightly behind the server, is not loved and never throws', () => {
    expect(isLoved(null, now)).toBe(false);
    expect(isLoved(undefined, now)).toBe(false);
    expect(isLoved(new Date(now + 60_000).toISOString(), now)).toBe(false);
  });
});

describe('chasing a thrown ball', () => {
  const grid = buildWalkGrid();
  const at = (x: number, y: number) => {
    const sim = newPetSim('p', { x, y });
    sim.path = [];
    return sim;
  };

  it('sends the pet along a path to the ball, waking it', () => {
    const sim = at(3, 8);
    sim.sleeping = true;
    sim.wait = 9;
    expect(startChase(sim, grid, { x: 8, y: 8 })).toBe(true);
    expect(sim.sleeping).toBe(false);
    expect(sim.wait).toBe(0);
    expect(sim.path.at(-1)).toEqual({ x: 8, y: 8 });
  });

  it('really arrives when the simulation runs', () => {
    const sim = at(3, 8);
    startChase(sim, grid, { x: 8, y: 8 });
    const rng = seeded(7);
    for (let i = 0; i < 60 * 12 && sim.path.length; i++) stepPet(sim, 1 / 60, grid, rng);
    expect(pxToTile(sim.x, sim.y)).toEqual({ x: 8, y: 8 });
  });

  it('a ball under the pet needs no walk, and one it cannot reach is refused without moving it', () => {
    const sim = at(5, 8);
    expect(startChase(sim, grid, { x: 5, y: 8 })).toBe(true);
    expect(sim.path).toEqual([]);
    const blocked = buildWalkGrid(16, 12, 4, [{ x: 8, y: 8 }]);
    const stuck = at(3, 8);
    expect(startChase(stuck, blocked, { x: 8, y: 8 })).toBe(false);
    expect(stuck.path).toEqual([]);
  });
});

describe('sleeping and playing', () => {
  const grid = buildWalkGrid();
  const still = (playful: boolean) => {
    const sim = newPetSim('p', { x: 8, y: 8 });
    sim.path = [];
    sim.wait = 0;
    sim.playful = playful;
    return sim;
  };

  it('curls up on its side, facing left or right', () => {
    const rng = seeded(11);
    const faced = new Set<string>();
    for (let i = 0; i < 4000; i++) {
      const sim = still(false);
      stepPet(sim, 0.05, grid, rng);
      if (sim.sleeping) faced.add(sim.dir);
    }
    expect([...faced].sort()).toEqual(['left', 'right']);
  });

  it('only starts a game of its own when it feels loved', () => {
    for (const playful of [false, true]) {
      const rng = seeded(5);
      let played = 0;
      for (let i = 0; i < 2000; i++) {
        const sim = still(playful);
        stepPet(sim, 0.05, grid, rng);
        if (sim.play > 0) played++;
      }
      if (playful) expect(played).toBeGreaterThan(100);
      else expect(played).toBe(0);
    }
  });

  it('stays where it is while playing, then carries on', () => {
    const sim = still(false);
    sim.play = 0.4;
    sim.wait = 5;
    const at = { x: sim.x, y: sim.y };
    stepPet(sim, 0.2, grid, seeded(1));
    expect(sim.play).toBeCloseTo(0.2);
    expect({ x: sim.x, y: sim.y }).toEqual(at);
    stepPet(sim, 0.5, grid, seeded(1));
    expect(sim.play).toBe(0);
  });

  it('stops playing when it sets off after a ball', () => {
    const sim = still(false);
    sim.play = 1;
    expect(startChase(sim, grid, { x: 11, y: 8 })).toBe(true);
    expect(sim.play).toBe(0);
    stepPet(sim, 0.05, grid, seeded(1));
    expect(sim.play).toBe(0);
  });

  it('a pat pauses an existing walk or fetch route instead of losing its play animation', () => {
    const sim = still(false);
    sim.path = [
      { x: 9, y: 8 },
      { x: 10, y: 8 },
    ];
    sim.play = 0.3;
    const at = { x: sim.x, y: sim.y };
    stepPet(sim, 0.1, grid, seeded(1));
    expect(sim.play).toBeCloseTo(0.2);
    expect({ x: sim.x, y: sim.y }).toEqual(at);
    expect(sim.anim).toBe('idle');
    expect(sim.path).toHaveLength(2);
    stepPet(sim, 0.3, grid, seeded(1));
    stepPet(sim, 0.1, grid, seeded(1));
    expect(sim.x).toBeGreaterThan(at.x);
    expect(sim.anim).toBe('run');
  });

  it('has sleep and play frames for every species, in the sheet', () => {
    for (const [species, m] of Object.entries(petMeta)) {
      expect(m.counts.sleep, species).toBe(4);
      expect(m.counts.play, species).toBe(4);
      expect(m.sleepMs, species).toBeGreaterThan(0);
      expect(m.playMs, species).toBeGreaterThan(0);
      // The PNG header holds the sheet's size: ten rows of four frames.
      const png = readFileSync(resolve(process.cwd(), `public/assets/pets/${species}.png`));
      expect(png.readUInt32BE(16), `${species} width`).toBe(m.frameW * 4);
      expect(png.readUInt32BE(20), `${species} height`).toBe(m.frameH * 10);
    }
    expect([SLEEP_ROW, PLAY_ROW]).toEqual([8, 9]);
  });
});

describe('a pet holding a ball', () => {
  it('stays put and never curls up or wanders while waiting for its route', () => {
    const p = newPetSim('p', { x: 6, y: 6 });
    p.carrying = true;
    p.wait = 0;
    const grid = buildWalkGrid();
    for (let i = 0; i < 200; i++) stepPet(p, 0.1, grid, () => 0);
    expect(p.sleeping).toBe(false);
    expect(p.path).toEqual([]);
  });

  it('a new chase puts the ball down', () => {
    const p = newPetSim('p', { x: 6, y: 6 });
    p.carrying = true;
    expect(startChase(p, buildWalkGrid(), { x: 9, y: 6 })).toBe(true);
    expect(p.carrying).toBe(false);
  });
});
