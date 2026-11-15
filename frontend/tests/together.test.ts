import { describe, expect, it } from 'vitest';
import type { SeatClaim } from '../src/game/furnitureProtocol';
import { cosyResult, restingNow, togetherNow, type ActionOf } from '../src/game/together';

const claim = (over: Partial<SeatClaim> = {}): SeatClaim => ({
  item: 'sofa-1',
  spot: 'A',
  area: 'living',
  epoch: 'e1',
  placement: 'p1',
  connection: 'c-me',
  user: 'me',
  seq: 1,
  phase: 'posed',
  ...over,
});
const actions: Record<string, 'sit' | 'sleep'> = { 'sofa-1': 'sit', 'bed-1': 'sleep' };
const actionOf: ActionOf = (item, placement) =>
  placement === 'p1' ? (actions[item] ?? null) : null;

describe('resting', () => {
  it('is my own settled seat or bed, and nothing while I am only walking over', () => {
    expect(restingNow([claim()], 'me', actionOf)).toEqual({
      item: 'sofa-1',
      kind: 'sit',
      area: 'living',
    });
    expect(restingNow([claim({ item: 'bed-1' })], 'me', actionOf)?.kind).toBe('sleep');
    expect(restingNow([claim({ phase: 'approach' })], 'me', actionOf)).toBeNull();
    expect(restingNow([claim({ user: 'them' })], 'me', actionOf)).toBeNull();
  });

  it('is nothing if the piece has moved or changed since the claim', () => {
    expect(restingNow([claim({ placement: 'moved' })], 'me', actionOf)).toBeNull();
    expect(restingNow([claim({ item: 'gone' })], 'me', actionOf)).toBeNull();
  });
});

describe('together', () => {
  const mine = claim();
  const theirs = claim({ user: 'them', connection: 'c-them', spot: 'B' });

  it('needs two different people settled on the very same piece', () => {
    expect(togetherNow([mine, theirs], 'me', actionOf)).toEqual({
      item: 'sofa-1',
      kind: 'sit',
      area: 'living',
      partner: 'them',
    });
  });

  it('counts a shared bed too', () => {
    const both = [claim({ item: 'bed-1' }), claim({ item: 'bed-1', user: 'them', spot: 'B' })];
    expect(togetherNow(both, 'me', actionOf)?.kind).toBe('sleep');
  });

  it('is nothing alone, or while the other is still walking over, or on another piece', () => {
    expect(togetherNow([mine], 'me', actionOf)).toBeNull();
    expect(togetherNow([mine, { ...theirs, phase: 'approach' }], 'me', actionOf)).toBeNull();
    expect(togetherNow([mine, { ...theirs, item: 'bed-1' }], 'me', actionOf)).toBeNull();
    expect(togetherNow([mine, { ...theirs, area: 'kitchen' }], 'me', actionOf)).toBeNull();
    expect(togetherNow([mine, { ...theirs, placement: 'p2' }], 'me', actionOf)).toBeNull();
  });

  it('never counts a second tab of my own as my partner', () => {
    expect(
      togetherNow([mine, claim({ connection: 'c-me-2', spot: 'B' })], 'me', actionOf),
    ).toBeNull();
  });

  it('ends the moment either of us is no longer settled', () => {
    expect(togetherNow([theirs], 'me', actionOf)).toBeNull();
    expect(togetherNow([{ ...mine, phase: 'approach' }, theirs], 'me', actionOf)).toBeNull();
  });
});

describe('the server answer', () => {
  it('accepts every answer the function can give', () => {
    expect(
      cosyResult({ paid: 2, reason: 'paid', coins: 502, remaining: 2, claimed_today: 1 }),
    ).toEqual({
      paid: 2,
      reason: 'paid',
      coins: 502,
      remaining: 2,
    });
    for (const reason of ['no_partner', 'too_soon', 'daily_cap'])
      expect(cosyResult({ paid: 0, reason, remaining: 0 })?.paid).toBe(0);
  });

  it('refuses anything else, so a bad reply can never move the wallet', () => {
    for (const bad of [
      null,
      'paid',
      {},
      { paid: -1, reason: 'paid', remaining: 0 },
      { paid: 2, reason: 'bonus', remaining: 0 },
      { paid: 2, reason: 'paid', remaining: 'lots' },
      { paid: 2, reason: 'paid', remaining: 0, coins: 'rich' },
      { paid: Infinity, reason: 'paid', remaining: 0 },
    ])
      expect(cosyResult(bad)).toBeNull();
  });
});
