// Memory match: the pure rules. The server hands both players the same integer seed for a round, and
// the board is built from it with integer-only arithmetic, so both phones deal exactly the same cards.
// Changing makeBoard changes every board: tests/memory-match.test.ts pins a known board to catch that.

export const PAIRS = 8;
export const CARDS = PAIRS * 2;

/** One entry per face, in the order they are numbered on the board. The art lives in MemoryMatch.tsx. */
export const FACE_NAMES = ['heart', 'star', 'moon', 'sun', 'leaf', 'drop', 'bolt', 'mushroom'] as const;
export type FaceName = (typeof FACE_NAMES)[number];

/** Small, fast, well-known 32-bit generator (mulberry32). Math.imul keeps every step in 32-bit integers. */
export function seededRandom(seed: number): () => number {
  let a = seed >>> 0;
  return () => {
    a = (a + 0x6d2b79f5) >>> 0;
    let t = a;
    t = Math.imul(t ^ (t >>> 15), t | 1);
    t ^= t + Math.imul(t ^ (t >>> 7), t | 61);
    return ((t ^ (t >>> 14)) >>> 0) / 4294967296;
  };
}

/** The face number (0 to PAIRS - 1) at each of the 16 positions: every face twice, shuffled by the seed. */
export function makeBoard(seed: number): number[] {
  const random = seededRandom(seed);
  const board = Array.from({ length: CARDS }, (_, i) => i % PAIRS);
  for (let i = board.length - 1; i > 0; i--) {
    const j = Math.floor(random() * (i + 1));
    [board[i], board[j]] = [board[j], board[i]];
  }
  return board;
}

export type Game = {
  board: number[];
  /** Positions turned up and not yet resolved: at most two. Two entries means a mismatch is on show. */
  flipped: number[];
  matched: boolean[];
  /** A move is turning over a pair of cards. */
  moves: number;
};

export const newGame = (seed: number): Game => ({
  board: makeBoard(seed),
  flipped: [],
  matched: Array<boolean>(CARDS).fill(false),
  moves: 0,
});

/** Turns a card over. Taps on matched cards, the card already up, or while a mismatch is showing do nothing. */
export function flip(game: Game, index: number): Game {
  if (index < 0 || index >= CARDS || game.matched[index] || game.flipped.includes(index) || game.flipped.length >= 2) return game;
  const flipped = [...game.flipped, index];
  if (flipped.length === 1) return { ...game, flipped };
  const [first, second] = flipped;
  if (game.board[first] === game.board[second]) {
    const matched = game.matched.slice();
    matched[first] = matched[second] = true;
    return { ...game, flipped: [], matched, moves: game.moves + 1 };
  }
  return { ...game, flipped, moves: game.moves + 1 };
}

/** True while two cards that do not match are face up, waiting to be turned back. */
export const showingMismatch = (game: Game) => game.flipped.length === 2;

/** Turns a shown mismatch back over. */
export const settle = (game: Game): Game => (showingMismatch(game) ? { ...game, flipped: [] } : game);

export const pairsFound = (game: Game) => game.matched.filter(Boolean).length / 2;
export const isDone = (game: Game) => game.matched.every(Boolean);

/** The score is the number of moves: fewer is better, and the best possible is PAIRS. */
export const scoreOf = (game: Game) => game.moves;
