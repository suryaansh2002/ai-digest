import { describe, expect, it } from 'vitest';
import { mulberry32, sceneRandom } from '../src/lib/testSeed';

describe('a fixed seed for the pet simulation in browser tests', () => {
  it('gives the same sequence for the same seed, different ones for different seeds, all in [0, 1)', () => {
    const a = mulberry32(1),
      b = mulberry32(1),
      c = mulberry32(2);
    const first = Array.from({ length: 50 }, a),
      again = Array.from({ length: 50 }, b),
      other = Array.from({ length: 50 }, c);
    expect(first).toEqual(again);
    expect(first).not.toEqual(other);
    for (const value of first) expect(value >= 0 && value < 1).toBe(true);
    expect(new Set(first).size).toBeGreaterThan(45);
  });

  it('is used only on the development server and only for a real number', () => {
    const seeded = sceneRandom(7, true);
    expect(seeded()).toBe(mulberry32(7)());
    expect(sceneRandom(7, false)).toBe(Math.random); // a production build ignores the page
    expect(sceneRandom(undefined, true)).toBe(Math.random);
    expect(sceneRandom('7', true)).toBe(Math.random);
    expect(sceneRandom(Number.NaN, true)).toBe(Math.random);
  });
});
