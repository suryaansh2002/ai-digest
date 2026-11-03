import { readFileSync } from 'node:fs';
import { resolve } from 'node:path';
import type { Page } from '@playwright/test';
import { expect, roomOf, test } from './helpers';

const answers = readFileSync(
  resolve(process.cwd(), '../backend/supabase/data/word_answers.txt'),
  'utf8',
)
  .split('\n')
  .filter(Boolean);

async function openGame(page: Page, name: string, action: 'Start' | 'Play' | 'View') {
  await page.getByRole('button', { name: 'Games', exact: true }).click();
  await page
    .getByRole('listitem')
    .filter({ hasText: name })
    .getByRole('button', { name: action })
    .click();
}
const square = (page: Page, n: number) =>
  page.getByRole('button', { name: new RegExp(`^Square ${n}\\b`) });
const status = (page: Page) => page.getByTestId('ttt-status');

test('two people play tic-tac-toe on their own time and the house is paid', async ({ home }) => {
  const a = home.a.page;
  const b = home.b.page;
  const nameA = home.a.credentials.name;
  const wallet = async (page: Page) => (await roomOf(page))?.coins as number;
  const start = await wallet(a);

  // Ada starts: she is X and moves first.
  await openGame(a, 'Tic-tac-toe', 'Start');
  await expect(status(a)).toHaveText('Your turn. You are X.');
  await square(a, 5).click();
  await expect(square(a, 5)).toHaveAccessibleName('Square 5: X');
  await expect(status(a)).toHaveText(
    'Waiting for ' + home.b.credentials.name + ' to move. You are X.',
  );

  // Bo sees it is his turn, with her move already on the board, and cannot play out of turn later.
  await openGame(b, 'Tic-tac-toe', 'Play');
  await expect(status(b)).toHaveText('Your turn. You are O.');
  await expect(square(b, 5)).toHaveAccessibleName('Square 5: X');
  await expect(square(b, 5)).toBeDisabled(); // taken
  await square(b, 1).click();
  await expect(status(b)).toContainText('Waiting for ' + nameA);
  await expect(square(b, 2)).toBeDisabled(); // not his turn

  // Moves arrive live on the other phone, and play continues to Ada's win on the anti-diagonal (3, 5, 7).
  await expect(square(a, 1)).toHaveAccessibleName('Square 1: O');
  await expect(status(a)).toHaveText('Your turn. You are X.');
  await square(a, 3).click();
  await expect(square(b, 3)).toHaveAccessibleName('Square 3: X');
  await square(b, 2).click();
  await expect(square(a, 2)).toHaveAccessibleName('Square 2: O');
  await square(a, 7).click();

  await expect(status(a)).toHaveText('You won!');
  await expect(status(b)).toHaveText(`${nameA} won.`);
  for (const n of [3, 5, 7]) await expect(square(b, n)).toHaveClass(/bg-butter/);
  await expect.poll(() => wallet(b)).toBe(start + 10); // both are paid the flat reward, once each
  await expect.poll(() => wallet(a)).toBe(start + 10);

  // A rematch starts a new board without going back to the list.
  await b.getByRole('button', { name: 'Play again' }).click();
  await expect(status(b)).toHaveText('Your turn. You are X.');
  await expect(b.getByRole('button', { name: /^Square \d, empty$/ })).toHaveCount(9);
  await b.getByRole('button', { name: 'Back to games' }).click();
  const entry = b.getByRole('listitem').filter({ hasText: 'Tic-tac-toe' });
  await expect(entry.getByText(/You 0 - 1 /)).toBeVisible();
});

test('two people guess the same secret word, scored by the server, and compare', async ({
  home,
}) => {
  const a = home.a.page;
  const b = home.b.page;
  const nameA = home.a.credentials.name;
  const nameB = home.b.credentials.name;
  const wallet = async (page: Page) => (await roomOf(page))?.coins as number;
  const start = await wallet(a);

  await openGame(a, 'Word guess', 'Start');
  await expect(a.getByRole('grid', { name: 'Your guesses' })).toBeVisible();
  // A known seed lets the test work out the word from the answers file; the app never shows it.
  const seed = 777;
  await home.arrange({ action: 'word-seed', seed });
  const answer = answers[seed % answers.length];

  // Not a word, and too short: nothing is sent.
  await a.keyboard.type('qwert');
  await a.keyboard.press('Enter');
  await expect(a.getByTestId('word-message')).toHaveText("That's not in the word list.");
  for (let i = 0; i < 5; i++) await a.keyboard.press('Backspace');
  await a.keyboard.type('abc');
  await a.keyboard.press('Enter');
  await expect(a.getByTestId('word-message')).toHaveText('Not enough letters.');
  for (let i = 0; i < 3; i++) await a.keyboard.press('Backspace');

  // Ada solves it on the first guess.
  await a.keyboard.type(answer);
  await a.keyboard.press('Enter');
  await expect(a.getByTestId('word-result')).toContainText('You got it in 1!');
  await expect(a.getByTestId('word-result')).toContainText(`The word was ${answer}.`);
  await expect.poll(() => wallet(a)).toBe(start + 5);

  // Bo sees Ada has played, and gets the same word: one wrong guess (scored by the server), then it.
  await openGame(b, 'Word guess', 'Play');
  await expect(b.getByRole('grid', { name: 'Your guesses' })).toBeVisible();
  const wrong = answers.find((w) => w !== answer && ![...w].every((ch, i) => ch === answer[i]))!;
  await b.keyboard.type(wrong);
  await b.keyboard.press('Enter');
  await expect(
    b
      .getByRole('gridcell', { name: /, (correct|in the word, elsewhere|not in the word)$/ })
      .first(),
  ).toBeVisible();
  await b.keyboard.type(answer);
  await b.keyboard.press('Enter');
  await expect(b.getByTestId('word-result')).toContainText('You got it in 2!');
  await expect(b.getByTestId('word-result')).toContainText(
    `${nameA} got it in 1 guess. ${nameA} wins the round.`,
  );
  await expect.poll(() => wallet(b)).toBe(start + 10);

  // The result reaches Ada live: Bo's score and the winner.
  await expect(a.getByTestId('word-result')).toContainText(
    `${nameB} got it in 2 guesses. You win the round!`,
  );
  await a.getByRole('button', { name: 'New word' }).click();
  await expect(a.getByRole('grid', { name: 'Your guesses' })).toBeVisible();
  await expect(a.getByTestId('word-result')).toHaveCount(0);
});
