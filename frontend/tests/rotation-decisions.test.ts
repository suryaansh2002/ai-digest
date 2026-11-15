import { describe, expect, it } from 'vitest';
import { CATALOG } from '../src/game/catalog';
import { supportedRotations } from '../src/game/itemPose';
import {
  FRONT_ONLY_KEYS,
  ROUND_KEYS,
  rotationNote,
  rotationNoteText,
} from '../src/game/rotationDecisions';

const placeable = CATALOG.filter((entry) => entry.placement);
const turns = (key: string) =>
  supportedRotations(CATALOG.find((entry) => entry.key === key)!).length > 1;

describe('every piece either turns or has a recorded reason', () => {
  it('lists exactly the floor pieces that cannot turn, so a new Shop item must be decided', () => {
    const cannotTurn = placeable
      .filter((entry) => entry.placement === 'floor' && !turns(entry.key))
      .map((entry) => entry.key)
      .sort();
    expect([...ROUND_KEYS, ...FRONT_ONLY_KEYS].sort()).toEqual(cannotTurn);
  });

  it('never records a decision twice, or for a piece that already turns', () => {
    const all = [...ROUND_KEYS, ...FRONT_ONLY_KEYS];
    expect(new Set(all).size).toBe(all.length);
    for (const key of all) expect(turns(key), `${key} turns, so drop its note`).toBe(false);
  });

  it('never lets a wall piece turn, since turning a wall hanging makes no sense', () => {
    for (const entry of placeable.filter((e) => e.placement === 'wall'))
      expect(supportedRotations(entry), entry.key).toEqual([0]);
  });

  it('gives every piece that cannot turn a player-readable reason, and turnable ones none', () => {
    for (const entry of placeable) {
      const note = rotationNote(entry);
      if (turns(entry.key)) expect(note, entry.key).toBeUndefined();
      else {
        expect(note, entry.key).toBeDefined();
        expect(rotationNoteText(note!), entry.key).toMatch(/^[A-Z].+\.$/);
      }
    }
  });

  it('only calls a piece round if it really is: round tables, plants, lamps, vases and stools', () => {
    for (const key of ROUND_KEYS)
      expect(key, key).toMatch(/plant|lamp|globe|vase|stool|round|tripod/);
  });
});
