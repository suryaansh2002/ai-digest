// Word guess: the parts that run on the phone. The word itself, and how each guess is scored, live in the
// database (word_guess in migration 0019) so the answer never reaches a phone.

export const WORD_LENGTH = 5;
export const MAX_GUESSES = 6;

/** g = right letter, right place; y = right letter, wrong place; x = not in the word. */
export type Mark = 'g' | 'y' | 'x';

export const isLetter = (key: string) => /^[a-zA-Z]$/.test(key);

/** What a letter's key on the on-screen keyboard shows: the best thing learned about it so far. */
export function keyStates(guesses: { guess: string; pattern: string }[]): Record<string, Mark> {
  const rank: Record<Mark, number> = { x: 0, y: 1, g: 2 };
  const out: Record<string, Mark> = {};
  for (const { guess, pattern } of guesses)
    [...guess].forEach((letter, i) => {
      const mark = pattern[i] as Mark;
      if (!(letter in out) || rank[mark] > rank[out[letter]]) out[letter] = mark;
    });
  return out;
}

let valid: Set<string> | null = null;
/** Loads the list of words accepted as guesses. It is a separate chunk, fetched only when the game opens. */
export async function loadValidWords(): Promise<(word: string) => boolean> {
  if (!valid) valid = new Set((await import('../data/validWords')).VALID_WORDS.split(' '));
  const words = valid;
  return (word) => words.has(word.toLowerCase());
}

export const SCORE_MISS = MAX_GUESSES + 1;

/** "Solved in 3", "Missed", or null while still playing, from a score the database recorded. */
export function describeScore(score: number | null): string | null {
  if (score === null) return null;
  return score >= SCORE_MISS ? 'ran out of guesses' : score === 1 ? 'got it in 1 guess' : `got it in ${score} guesses`;
}
