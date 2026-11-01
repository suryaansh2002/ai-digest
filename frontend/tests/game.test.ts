import { describe, expect, it } from 'vitest';
import { buildWalkGrid, isWalkable, pxToTile, tileCentre } from '../src/game/grid';
import { findPath } from '../src/game/pathfinding';
import {
  dirFromVector,
  easeToward,
  isNewerPacket,
  shouldSendMove,
  stepToward,
} from '../src/game/movement';

describe('grid', () => {
  it('blocks the wall band and out-of-bounds, allows floor', () => {
    const g = buildWalkGrid(16, 12, 3);
    expect(isWalkable(g, 5, 2)).toBe(false);
    expect(isWalkable(g, 5, 3)).toBe(true);
    expect(isWalkable(g, -1, 5)).toBe(false);
    expect(isWalkable(g, 16, 5)).toBe(false);
    expect(isWalkable(g, 5, 12)).toBe(false);
  });
  it('blocks furniture tiles', () => {
    const g = buildWalkGrid(16, 12, 3, [{ x: 4, y: 5 }]);
    expect(isWalkable(g, 4, 5)).toBe(false);
  });
  it('converts between tiles and pixels', () => {
    expect(tileCentre({ x: 2, y: 4 })).toEqual({ x: 40, y: 72 });
    expect(pxToTile(40, 72)).toEqual({ x: 2, y: 4 });
    expect(pxToTile(47.9, 79.9)).toEqual({ x: 2, y: 4 });
  });
});

describe('pathfinding', () => {
  it('finds a path around an obstacle', () => {
    const g = buildWalkGrid(6, 6, 0, [
      { x: 2, y: 0 },
      { x: 2, y: 1 },
      { x: 2, y: 2 },
    ]);
    const p = findPath(g, { x: 0, y: 0 }, { x: 4, y: 0 })!;
    expect(p[0]).toEqual({ x: 0, y: 0 });
    expect(p[p.length - 1]).toEqual({ x: 4, y: 0 });
    expect(p.every((t) => isWalkable(g, t.x, t.y))).toBe(true);
  });
  it('returns null when the target is blocked or sealed off', () => {
    const wall = [0, 1, 2, 3, 4, 5].map((y) => ({ x: 2, y }));
    const g = buildWalkGrid(6, 6, 0, wall);
    expect(findPath(g, { x: 0, y: 0 }, { x: 4, y: 0 })).toBeNull();
    expect(findPath(g, { x: 0, y: 0 }, { x: 2, y: 3 })).toBeNull();
  });
  it('never steps diagonally', () => {
    const g = buildWalkGrid(5, 5, 0);
    const p = findPath(g, { x: 0, y: 0 }, { x: 4, y: 4 })!;
    for (let i = 1; i < p.length; i++) {
      expect(Math.abs(p[i].x - p[i - 1].x) + Math.abs(p[i].y - p[i - 1].y)).toBe(1);
    }
  });
});

describe('movement helpers', () => {
  it('picks a facing direction', () => {
    expect(dirFromVector(1, 0, 'down')).toBe('right');
    expect(dirFromVector(-1, 0.2, 'down')).toBe('left');
    expect(dirFromVector(0, -1, 'down')).toBe('up');
    expect(dirFromVector(0, 0, 'left')).toBe('left');
  });
  it('steps without overshooting', () => {
    expect(stepToward(0, 10, 3)).toBe(3);
    expect(stepToward(9, 10, 3)).toBe(10);
    expect(stepToward(10, 0, 4)).toBe(6);
  });
  it('eases toward a target and never overshoots', () => {
    const v = easeToward(0, 10, 0.016);
    expect(v).toBeGreaterThan(0);
    expect(v).toBeLessThan(10);
    expect(easeToward(0, 10, 5)).toBe(10);
  });
  it('rate-limits move packets and skips unchanged ones', () => {
    const a = { x: 1, y: 1, dir: 'down' as const, anim: 'idle' as const };
    expect(shouldSendMove(null, a, 1000, 0)).toBe(true);
    expect(shouldSendMove(a, { ...a, x: 2 }, 1050, 1000)).toBe(false); // too soon
    expect(shouldSendMove(a, { ...a, x: 2 }, 1100, 1000)).toBe(true);
    expect(shouldSendMove(a, a, 2000, 1000)).toBe(false); // unchanged
  });
  it('drops out-of-order packets', () => {
    expect(isNewerPacket(100, 99)).toBe(false);
    expect(isNewerPacket(100, 100)).toBe(false);
    expect(isNewerPacket(100, 101)).toBe(true);
  });
});
