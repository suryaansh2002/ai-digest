import { describe, expect, it } from 'vitest';
import { CATALOG } from '../src/game/catalog';
import { launchAt } from '../src/game/interactions';
import type { PlacedItem } from '../src/game/placement';

const table = (id: string, x: number, y: number, key = 'dining_table_oak'): PlacedItem => ({
  id,
  key,
  x,
  y,
});

describe('which furniture opens something when tapped', () => {
  it('only the sit-down tables open Mini-games, and nothing else', () => {
    const launching = CATALOG.filter((c) => c.interaction?.type === 'launch').map((c) => c.key);
    expect(launching.sort()).toEqual([
      'dining_table_oak',
      'dining_table_round',
      'dining_table_rustic',
    ]);
    for (const c of CATALOG.filter((c) => c.interaction?.type === 'launch')) {
      expect(c.interaction).toEqual({ type: 'launch', target: 'games' });
      expect(c.kind, c.key).toBe('furniture');
      expect(c.placement, c.key).toBe('floor');
      expect(c.purchasable, c.key).toBe(true);
    }
    // The starter table in every house stays plain.
    expect(CATALOG.find((c) => c.key === 'table_basic')?.interaction).toBeUndefined();
  });

  it('opens Games for a tap on any tile the table covers', () => {
    const items = [table('a', 4, 6)]; // 3 by 2 tiles: x 4..6, y 6..7
    for (const [x, y] of [
      [4, 6],
      [6, 6],
      [4, 7],
      [6, 7],
    ])
      expect(launchAt(items, { x, y }), `${x},${y}`).toBe('games');
  });

  it('ignores taps just outside the table', () => {
    const items = [table('a', 4, 6)];
    for (const [x, y] of [
      [3, 6],
      [7, 6],
      [4, 5],
      [4, 8],
    ])
      expect(launchAt(items, { x, y }), `${x},${y}`).toBeNull();
  });

  it('ignores furniture that has no interaction, even under the tap', () => {
    expect(launchAt([table('a', 4, 6, 'table_basic')], { x: 4, y: 6 })).toBeNull();
    expect(launchAt([], { x: 4, y: 6 })).toBeNull();
  });
  it('never launches games for sitting or sleeping furniture', () => {
    for (const entry of CATALOG.filter((c) => c.interaction && c.interaction.type !== 'launch'))
      expect(launchAt([table('seat', 4, 6, entry.key)], { x: 4, y: 6 }), entry.key).toBeNull();
  });

  it('finds the table among other furniture, and uses the round table size', () => {
    const items = [table('sofa', 1, 6, 'table_basic'), table('round', 9, 6, 'dining_table_round')];
    expect(launchAt(items, { x: 10, y: 7 })).toBe('games'); // round: 2 by 2 tiles
    expect(launchAt(items, { x: 11, y: 7 })).toBeNull();
    expect(launchAt(items, { x: 1, y: 6 })).toBeNull();
  });
});
