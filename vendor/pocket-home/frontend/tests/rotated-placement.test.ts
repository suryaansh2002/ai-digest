import { describe, expect, it } from 'vitest';
import { validatePlacement, blockedTiles, type PlacedItem } from '../src/game/placement';
import { CATALOG_BY_KEY } from '../src/game/catalog';
import { itemDragGrab } from '../src/game/itemPose';

const sofa = (id: string, x: number, y: number, rotation: 0 | 90 = 90): PlacedItem => ({
  id,
  key: 'sofa_cozy_rose',
  x,
  y,
  rotation,
});
describe('native rotated floor space', () => {
  it('uses the turned width and height at both room edges, keeping the same top-left anchor', () => {
    expect(validatePlacement([], sofa('a', 14, 4, 0)).ok).toBe(false);
    expect(validatePlacement([], sofa('a', 14, 4, 90))).toEqual({ ok: true });
    expect(validatePlacement([], sofa('a', 2, 10, 0))).toEqual({ ok: true });
    expect(validatePlacement([], sofa('a', 2, 10, 90)).ok).toBe(false);
  });
  it('resolves existing blockers as well as the candidate, including avatar clearance', () => {
    const stool = { key: 'stool', x: 4, y: 6 };
    expect(validatePlacement([sofa('a', 4, 4, 0)], stool).ok).toBe(true);
    expect(validatePlacement([sofa('a', 4, 4, 90)], stool).ok).toBe(false);
    expect(validatePlacement([], sofa('a', 4, 4, 90), [{ x: 5, y: 6 }])).toEqual({
      ok: false,
      reason: 'Someone is standing there.',
    });
    expect(validatePlacement([sofa('a', 4, 4, 90)], sofa('a', 4, 4, 0))).toEqual({ ok: true });
  });
  it('marks precisely the six occupied tiles in the turned orientation', () => {
    expect(blockedTiles([sofa('a', 4, 4)])).toEqual([
      { x: 4, y: 4 },
      { x: 5, y: 4 },
      { x: 4, y: 5 },
      { x: 5, y: 5 },
      { x: 4, y: 6 },
      { x: 5, y: 6 },
    ]);
  });
  it('rejects a rotation that seals the final path around other rotated furniture', () => {
    const blockers = [sofa('a', 7, 3), sofa('b', 7, 6)];
    expect(validatePlacement(blockers, sofa('c', 7, 9, 0))).toEqual({ ok: true });
    expect(validatePlacement(blockers, sofa('c', 7, 9, 90))).toEqual({
      ok: false,
      reason: 'That would block the way.',
    });
  });
  it('rejects malformed tile coordinates and unavailable artwork', () => {
    expect(validatePlacement([], { ...sofa('a', 2, 4), x: NaN }).ok).toBe(false);
    expect(validatePlacement([], { ...sofa('a', 2, 4), y: 4.5 }).ok).toBe(false);
    expect(validatePlacement([], { key: 'stool', x: 2, y: 4, rotation: 90 }).ok).toBe(false);
  });
  it('retains drag anchors on the turned picture and on tall artwork above its floor space', () => {
    const entry = CATALOG_BY_KEY.sofa_cozy_rose;
    expect(itemDragGrab(entry, 90, { x: 2, y: -2 })).toEqual({ x: 2, y: 0 });
    expect(itemDragGrab(entry, 90, { x: 1, y: 2 })).toEqual({ x: 1, y: 2 });
    expect(itemDragGrab(entry, 0, { x: 2, y: 1 })).toEqual({ x: 2, y: 1 });
    expect(itemDragGrab(CATALOG_BY_KEY.kitchen_fridge, 0, { x: 0, y: -2 })).toEqual({
      x: 0,
      y: -2,
    });
  });
});
