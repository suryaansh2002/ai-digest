import { describe, expect, it } from 'vitest';
import {
  CARDS,
  PAIRS,
  flip,
  isDone,
  makeBoard,
  newGame,
  pairsFound,
  scoreOf,
  seededRandom,
  settle,
  showingMismatch,
  type Game,
} from '../src/game/memoryMatch';

/** Positions of the two cards showing each face on this board. */
function pairsOf(board: number[]): [number, number][] {
  return Array.from({ length: PAIRS }, (_, face) => {
    const at = board.flatMap((f, i) => (f === face ? [i] : []));
    return [at[0], at[1]];
  });
}
/** Two positions that show different faces. */
const mismatchOf = (board: number[]): [number, number] => [
  0,
  board.findIndex((f) => f !== board[0]),
];

function solvePerfectly(game: Game): Game {
  return pairsOf(game.board).reduce((g, [a, b]) => flip(flip(g, a), b), game);
}

describe('the shared board', () => {
  it('deals every face exactly twice', () => {
    for (const seed of [1, 2, 99, 4242, 2_147_483_646]) {
      const board = makeBoard(seed);
      expect(board).toHaveLength(CARDS);
      for (let face = 0; face < PAIRS; face++)
        expect(board.filter((f) => f === face)).toHaveLength(2);
    }
  });

  it('is the same for the same seed, so both players get comparable rounds', () => {
    expect(makeBoard(4242)).toEqual(makeBoard(4242));
    expect(newGame(4242).board).toEqual(makeBoard(4242));
  });

  it('differs between seeds', () => {
    const boards = new Set(Array.from({ length: 50 }, (_, i) => makeBoard(i + 1).join(',')));
    expect(boards.size).toBeGreaterThan(45);
  });

  // If this fails, the dealing changed: boards in rounds that are already open would no longer match
  // between the two phones. Only change it deliberately.
  it('deals the same cards on every device (pinned boards)', () => {
    expect(makeBoard(1)).toEqual([4, 5, 1, 6, 5, 2, 0, 7, 1, 6, 3, 3, 4, 7, 0, 2]);
    expect(makeBoard(42)).toEqual([4, 7, 0, 7, 4, 1, 3, 6, 2, 5, 5, 2, 0, 3, 6, 1]);
    expect(makeBoard(4242)).toEqual([1, 0, 5, 7, 3, 4, 6, 1, 2, 2, 3, 7, 6, 5, 4, 0]);
    expect(makeBoard(2_147_483_646)).toEqual([2, 0, 6, 4, 5, 3, 3, 1, 1, 0, 2, 7, 4, 6, 5, 7]);
  });

  it('shuffles fairly: every face lands in every position about equally often', () => {
    const counts = Array.from({ length: CARDS }, () => Array<number>(PAIRS).fill(0));
    const runs = 4000;
    for (let seed = 1; seed <= runs; seed++)
      makeBoard(seed).forEach((face, pos) => counts[pos][face]++);
    const expected = runs / PAIRS;
    for (const row of counts)
      for (const n of row) expect(Math.abs(n - expected)).toBeLessThan(expected * 0.3);
  });

  it('produces numbers in [0, 1) from a generator that repeats for a seed', () => {
    const a = seededRandom(7);
    const b = seededRandom(7);
    for (let i = 0; i < 100; i++) {
      const x = a();
      expect(x).toBeGreaterThanOrEqual(0);
      expect(x).toBeLessThan(1);
      expect(b()).toBe(x);
    }
  });
});

describe('playing', () => {
  it('counts a move only when a pair of cards has been turned', () => {
    const g = newGame(4242);
    const one = flip(g, 0);
    expect(one.moves).toBe(0);
    expect(one.flipped).toEqual([0]);
    const [a, b] = mismatchOf(g.board);
    expect(flip(flip(g, a), b).moves).toBe(1);
  });

  it('keeps a matching pair face up and lets you carry on', () => {
    const g = newGame(4242);
    const [a, b] = pairsOf(g.board)[0];
    const after = flip(flip(g, a), b);
    expect(after.matched[a] && after.matched[b]).toBe(true);
    expect(after.flipped).toEqual([]);
    expect(showingMismatch(after)).toBe(false);
    expect(pairsFound(after)).toBe(1);
  });

  it('shows a wrong pair until it is turned back, and ignores taps meanwhile', () => {
    const g = newGame(4242);
    const [a, b] = mismatchOf(g.board);
    const wrong = flip(flip(g, a), b);
    expect(showingMismatch(wrong)).toBe(true);
    expect(wrong.flipped).toEqual([a, b]);
    const third = [...wrong.board.keys()].find((i) => i !== a && i !== b)!;
    expect(flip(wrong, third)).toBe(wrong);
    const back = settle(wrong);
    expect(back.flipped).toEqual([]);
    expect(back.moves).toBe(1);
    expect(settle(back)).toBe(back);
  });

  it('ignores a repeat tap on the card already up, matched cards and positions off the board', () => {
    const g = newGame(4242);
    const one = flip(g, 3);
    expect(flip(one, 3)).toBe(one);
    const [a, b] = pairsOf(g.board)[0];
    const matched = flip(flip(g, a), b);
    expect(flip(matched, a)).toBe(matched);
    expect(flip(g, -1)).toBe(g);
    expect(flip(g, CARDS)).toBe(g);
  });

  it('scores a perfect game as the minimum number of moves', () => {
    const done = solvePerfectly(newGame(4242));
    expect(isDone(done)).toBe(true);
    expect(pairsFound(done)).toBe(PAIRS);
    expect(scoreOf(done)).toBe(PAIRS);
  });

  it('counts every extra attempt against the score', () => {
    let g = newGame(4242);
    const [a, b] = mismatchOf(g.board);
    for (let i = 0; i < 3; i++) g = settle(flip(flip(g, a), b));
    const done = solvePerfectly(g);
    expect(isDone(done)).toBe(true);
    expect(scoreOf(done)).toBe(PAIRS + 3);
  });

  it('is not done until every card is matched', () => {
    expect(isDone(newGame(4242))).toBe(false);
    const [a, b] = pairsOf(newGame(4242).board)[0];
    expect(isDone(flip(flip(newGame(4242), a), b))).toBe(false);
  });
});
