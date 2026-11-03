import { readFileSync } from 'node:fs';
import { resolve } from 'node:path';
import { describe, expect, it } from 'vitest';
import { VALID_WORDS } from '../src/data/validWords';
import {
  MAX_GUESSES,
  SCORE_MISS,
  WORD_LENGTH,
  describeScore,
  isLetter,
  keyStates,
  loadValidWords,
} from '../src/game/wordGuess';

const backend = (path: string) =>
  readFileSync(resolve(process.cwd(), '../backend/supabase', path), 'utf8');
const answers = backend('data/word_answers.txt').split('\n').filter(Boolean);
const valid = VALID_WORDS.split(' ');

describe('the rules in numbers', () => {
  it('is five letters and six guesses, and a miss scores worse than any win', () => {
    expect(WORD_LENGTH).toBe(5);
    expect(MAX_GUESSES).toBe(6);
    expect(SCORE_MISS).toBe(7);
  });

  it('recognises letter keys only', () => {
    expect(isLetter('a')).toBe(true);
    expect(isLetter('Z')).toBe(true);
    for (const key of ['1', ' ', 'Enter', 'ab', '', 'é', '-']) expect(isLetter(key)).toBe(false);
  });
});

describe('what the keyboard shows', () => {
  it('keeps the best thing learned about each letter', () => {
    const states = keyStates([
      { guess: 'crane', pattern: 'xyxxg' },
      { guess: 'slate', pattern: 'xxgxg' },
      { guess: 'cacao', pattern: 'ggxxx' },
    ]);
    expect(states.c).toBe('g'); // yellow once, then green
    expect(states.r).toBe('y');
    expect(states.a).toBe('g');
    expect(states.s).toBe('x');
    expect(states.e).toBe('g');
    expect(states.z).toBeUndefined();
  });

  it('never lets a later grey undo a green or yellow', () => {
    expect(keyStates([{ guess: 'aaaaa', pattern: 'gxxxx' }]).a).toBe('g');
    expect(
      keyStates([
        { guess: 'eerie', pattern: 'yxxxx' },
        { guess: 'eeeee', pattern: 'xxxxx' },
      ]).e,
    ).toBe('y');
  });
});

describe('describing a score', () => {
  it.each([
    [null, null],
    [1, 'got it in 1 guess'],
    [4, 'got it in 4 guesses'],
    [6, 'got it in 6 guesses'],
    [7, 'ran out of guesses'],
  ])('%s is %j', (score, text) => {
    expect(describeScore(score)).toBe(text);
  });
});

describe('the answer and guess lists', () => {
  it('has a few hundred answers: five lowercase letters, no repeats, no blanks', () => {
    expect(answers.length).toBeGreaterThanOrEqual(500);
    expect(answers.every((w) => /^[a-z]{5}$/.test(w))).toBe(true);
    expect(new Set(answers).size).toBe(answers.length);
  });

  it('keeps the database answers identical to the answers file, in the same order', () => {
    const sql = backend('migrations/0019_word_guess.sql');
    const inserted = /string_to_array\('([a-z ]+)', ' '\)/.exec(sql)?.[1];
    expect(inserted?.split(' ')).toEqual(answers);
  });

  it('accepts every answer as a guess, so the secret word can always be typed', () => {
    const set = new Set(valid);
    expect(answers.filter((w) => !set.has(w))).toEqual([]);
  });

  it('is sorted, unique, five lowercase letters, and big enough to be fair', () => {
    expect(valid.length).toBeGreaterThan(10_000);
    expect(new Set(valid).size).toBe(valid.length);
    expect(valid.every((w) => /^[a-z]{5}$/.test(w))).toBe(true);
    expect([...valid].sort()).toEqual(valid);
  });

  it('covers everyday words, including plurals and modern words the old dictionary lacks', async () => {
    const accepts = await loadValidWords();
    for (const word of ['house', 'books', 'cakes', 'shoes', 'pizza', 'email', 'sushi', 'ABOUT'])
      expect(accepts(word)).toBe(true);
    for (const word of ['xxxxx', 'zzzzz', 'qwert', 'abcde', '']) expect(accepts(word)).toBe(false);
  });
});
