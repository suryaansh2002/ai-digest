import { describe, expect, it } from 'vitest';
import { CATALOG } from '../src/game/catalog';
import { COLLECTIONS, collectionOf } from '../src/game/collections';

const pieces = CATALOG.filter(
  (entry) => entry.purchasable && (entry.kind === 'furniture' || entry.kind === 'decor'),
);

describe('which room each piece belongs in', () => {
  it('gives every purchasable piece of furniture and decor a room, so a new piece must choose one', () => {
    const missing = pieces.filter((entry) => collectionOf(entry.key) === undefined);
    expect(missing.map((entry) => entry.key)).toEqual([]);
  });

  it('uses every room, and the rooms hold only real pieces', () => {
    for (const room of COLLECTIONS)
      expect(
        pieces.filter((entry) => collectionOf(entry.key) === room).length,
        `${room} has pieces`,
      ).toBeGreaterThan(0);
    expect(collectionOf('not_a_piece')).toBeUndefined();
  });

  it.each([
    ['bed_double_olive', 'Bedroom'],
    ['bedroom_vase_blue', 'Bedroom'],
    ['rug_bedroom_round', 'Bedroom'],
    ['mirror_oval_silver', 'Bedroom'],
    ['kitchen_tripod_lamp', 'Kitchen'],
    ['dining_chair_oak', 'Kitchen'],
    ['counter_coffee', 'Kitchen'],
    ['bathroom_mat', 'Bathroom'],
    ['vanity_sink_oak', 'Bathroom'],
    ['mirror_bathroom_oval', 'Bathroom'],
    ['lamp_study_tall', 'Study'],
    ['bookshelf_a', 'Study'],
    ['desk_writing_oak', 'Study'],
    ['sofa_cozy_rose', 'Living room'],
    ['coffee_table_cream', 'Living room'],
    ['rug_blue_gold', 'Living room'],
    ['lamp_cream', 'Living room'],
    ['tv', 'Living room'],
    ['record_player', 'Living room'],
    ['piano', 'Living room'],
  ] as const)('puts %s in the %s', (key, room) => {
    expect(collectionOf(key)).toBe(room);
  });
});
