import { describe, expect, it } from 'vitest';
import { reactionFamily, reactionPose } from '../src/game/petReactions';
import { SPECIES } from '../src/game/pets';

const FAMILIES = ['dog', 'fox', 'squirrel', 'frog', 'doe', 'owl'];
const samples = Array.from({ length: 21 }, (_, i) => i / 20);

describe('species reactions', () => {
  it('give every species a family, and colour variants follow their base species', () => {
    for (const s of SPECIES) expect(FAMILIES).toContain(reactionFamily(s.key));
    expect(reactionFamily('fox_snow')).toBe('fox');
    expect(reactionFamily('frog_blue')).toBe('frog');
    expect(reactionFamily('owl_midnight')).toBe('owl');
    expect(reactionFamily('doe_golden')).toBe('doe');
    expect(reactionFamily('squirrel_grey')).toBe('squirrel');
    expect(reactionFamily('mystery_beast')).toBe('dog'); // a newer species an older app does not know
  });

  it('start and end at rest, so nothing jumps when a reaction begins or stops', () => {
    for (const f of FAMILIES)
      for (const t of [0, 1]) {
        const p = reactionPose(f, t);
        expect(p.lift).toBeCloseTo(0, 5);
        expect(p.dx).toBeCloseTo(0, 5);
        expect(p.angle).toBeCloseTo(0, 5);
        expect(p.scaleX).toBe(1);
        expect(p.scaleY).toBeCloseTo(1, 5);
      }
  });

  it('stay small and finite for every family at every moment', () => {
    for (const f of FAMILIES)
      for (const t of [...samples, -1, 2]) {
        const p = reactionPose(f, t);
        expect(p.lift).toBeGreaterThanOrEqual(0);
        expect(p.lift).toBeLessThanOrEqual(8);
        expect(Math.abs(p.dx)).toBeLessThanOrEqual(2);
        expect(Math.abs(p.angle)).toBeLessThanOrEqual(8);
        expect(p.scaleY).toBeGreaterThan(0.8);
        expect(p.scaleY).toBeLessThan(1.15);
      }
  });

  it('look different for each family', () => {
    const signature = (f: string) =>
      JSON.stringify(
        samples.map((t) => Object.values(reactionPose(f, t)).map((n) => n.toFixed(2))),
      );
    expect(new Set(FAMILIES.map(signature)).size).toBe(FAMILIES.length);
  });

  it('give the signature move of each family', () => {
    const peak = (f: string, key: 'lift' | 'dx' | 'angle') =>
      Math.max(...samples.map((t) => Math.abs(reactionPose(f, t)[key])));
    expect(peak('frog', 'lift')).toBeGreaterThan(peak('dog', 'lift')); // the big hop
    expect(peak('dog', 'dx')).toBeGreaterThan(1); // the wag
    expect(peak('owl', 'angle')).toBeGreaterThan(4); // the wing flutter
    expect(peak('doe', 'dx')).toBe(0);
    // The squirrel hops twice: lift touches ground in the middle.
    expect(reactionPose('squirrel', 0.5).lift).toBeCloseTo(0, 5);
    expect(reactionPose('squirrel', 0.25).lift).toBeGreaterThan(3);
    expect(reactionPose('squirrel', 0.75).lift).toBeGreaterThan(3);
  });
});
