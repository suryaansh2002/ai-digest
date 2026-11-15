import { describe, expect, it } from 'vitest';
import { filterActive, filterPieces, NO_FILTER } from '../src/game/catalogFilter';

const pieces = [
  { key: 'bed_double_olive', name: 'Olive double bed' },
  { key: 'bed_basic', name: 'Cozy bed' },
  { key: 'kitchen_fridge', name: 'Cream fridge' },
  { key: 'study_desk', name: 'Small oak desk' },
  { key: 'sofa_basic', name: 'Little sofa' },
];
const none = new Set<string>();

describe('filtering furniture and decor', () => {
  it('shows everything, in order, with no filter, and knows when a filter is on', () => {
    expect(filterPieces(pieces, NO_FILTER, none)).toEqual(pieces);
    expect(filterActive(NO_FILTER)).toBe(false);
    expect(filterActive({ ...NO_FILTER, query: '  ' })).toBe(false);
    expect(filterActive({ ...NO_FILTER, query: 'bed' })).toBe(true);
    expect(filterActive({ ...NO_FILTER, favouritesOnly: true })).toBe(true);
    expect(filterActive({ ...NO_FILTER, collection: 'Study' })).toBe(true);
  });

  it('keeps one room', () => {
    expect(
      filterPieces(pieces, { ...NO_FILTER, collection: 'Bedroom' }, none).map((p) => p.key),
    ).toEqual(['bed_double_olive', 'bed_basic']);
  });

  it('searches names without caring about case or surrounding spaces', () => {
    expect(filterPieces(pieces, { ...NO_FILTER, query: '  OAK ' }, none).map((p) => p.key)).toEqual(
      ['study_desk'],
    );
    expect(filterPieces(pieces, { ...NO_FILTER, query: 'bed' }, none)).toHaveLength(2);
    expect(filterPieces(pieces, { ...NO_FILTER, query: 'zzz' }, none)).toEqual([]);
  });

  it('keeps only favourites, and combines every part of the filter', () => {
    const stars = new Set(['bed_basic', 'sofa_basic']);
    expect(
      filterPieces(pieces, { ...NO_FILTER, favouritesOnly: true }, stars).map((p) => p.key),
    ).toEqual(['bed_basic', 'sofa_basic']);
    expect(
      filterPieces(
        pieces,
        { collection: 'Bedroom', query: 'cozy', favouritesOnly: true },
        stars,
      ).map((p) => p.key),
    ).toEqual(['bed_basic']);
    expect(
      filterPieces(pieces, { collection: 'Kitchen', query: '', favouritesOnly: true }, stars),
    ).toEqual([]);
  });

  it('never changes the list it is given', () => {
    const copy = structuredClone(pieces);
    filterPieces(pieces, { ...NO_FILTER, query: 'bed' }, none);
    expect(pieces).toEqual(copy);
  });
});
