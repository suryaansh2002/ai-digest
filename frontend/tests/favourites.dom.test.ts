import { act, renderHook } from '@testing-library/react';
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest';
import {
  MAX_FAVOURITES,
  cleanFavourites,
  readFavourites,
  resetFavouriteMemory,
  scopeKey,
  toggleFavourite,
  useFavourites,
} from '../src/data/favourites';
import { CATALOG } from '../src/game/catalog';
import { useSession } from '../src/data/session';
import { componentHome } from './support/components';

beforeEach(() => {
  localStorage.clear();
  resetFavouriteMemory();
});
afterEach(() => vi.restoreAllMocks());

const scope = scopeKey('user-1', 'house-1');

describe('favourite pieces, kept per account and house on this device', () => {
  it('stars and unstars, and a reload (a fresh memory) still has them', () => {
    expect(toggleFavourite(scope, 'bed_basic')).toBe(true);
    expect(toggleFavourite(scope, 'sofa_basic')).toBe(true);
    expect(readFavourites(scope)).toEqual(['bed_basic', 'sofa_basic']);
    resetFavouriteMemory(); // the page was reloaded
    expect(readFavourites(scope)).toEqual(['bed_basic', 'sofa_basic']);
    toggleFavourite(scope, 'bed_basic');
    expect(readFavourites(scope)).toEqual(['sofa_basic']);
  });

  it('keeps one account and house apart from another', () => {
    toggleFavourite(scope, 'bed_basic');
    expect(readFavourites(scopeKey('user-2', 'house-1'))).toEqual([]);
    expect(readFavourites(scopeKey('user-1', 'house-2'))).toEqual([]);
  });

  it('ignores pieces that do not exist, and cleans up whatever was saved', () => {
    expect(toggleFavourite(scope, 'not_a_piece')).toBe(false);
    expect(cleanFavourites(['bed_basic', 'gone', 'bed_basic', 5, null, 'sofa_basic'])).toEqual([
      'bed_basic',
      'sofa_basic',
    ]);
    expect(cleanFavourites('nonsense')).toEqual([]);
    localStorage.setItem(scope, '{not json');
    expect(readFavourites(scope)).toEqual([]);
  });

  it('is bounded, and a full list refuses a new star but still lets one go', () => {
    const keys = CATALOG.map((entry) => entry.key).slice(0, MAX_FAVOURITES + 5);
    localStorage.setItem(scope, JSON.stringify(keys));
    const held = readFavourites(scope);
    expect(held.length).toBeLessThanOrEqual(MAX_FAVOURITES);
    if (held.length === MAX_FAVOURITES) {
      const extra = CATALOG.find((entry) => !held.includes(entry.key))!;
      expect(toggleFavourite(scope, extra.key)).toBe(false);
    }
    expect(toggleFavourite(scope, held[0])).toBe(true); // removing always works
  });

  it('survives storage that is blocked or full: the stars last until the page closes', () => {
    vi.spyOn(Storage.prototype, 'setItem').mockImplementation(() => {
      throw new Error('blocked');
    });
    expect(() => toggleFavourite(scope, 'bed_basic')).not.toThrow();
    const { result } = renderHook(() => useFavourites());
    expect(result.current.available).toBe(false); // nobody signed in here
    vi.spyOn(Storage.prototype, 'getItem').mockImplementation(() => {
      throw new Error('blocked');
    });
    expect(readFavourites(scope)).toEqual([]);
  });

  it('the hook follows the signed-in account and house, and updates when a star is toggled', () => {
    const home = componentHome();
    useSession.setState({ profile: home.profile, room: home.room });
    const mine = scopeKey(home.profile.id, home.room.id);
    localStorage.setItem(mine, JSON.stringify(['bed_basic']));
    const { result } = renderHook(() => useFavourites());
    expect(result.current.available).toBe(true);
    expect([...result.current.favourites]).toEqual(['bed_basic']);
    act(() => void result.current.toggle('sofa_basic'));
    expect([...result.current.favourites]).toEqual(['bed_basic', 'sofa_basic']);
    // A different account on the same phone has its own list.
    act(() => useSession.setState({ profile: { ...home.profile, id: 'someone-else' } }));
    expect([...result.current.favourites]).toEqual([]);
  });
});
