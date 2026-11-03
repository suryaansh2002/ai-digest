import type { Page } from '@playwright/test';
import { expect, roomOf, test } from './helpers';
import { PAIRS, makeBoard } from '../src/game/memoryMatch';

const card = (page: Page, index: number) =>
  page.getByRole('button', { name: new RegExp(`^Card ${index + 1}\\b`) });

async function openMemoryMatch(page: Page, action: 'Start' | 'Play') {
  await page.getByRole('button', { name: 'Games', exact: true }).click();
  const entry = page.getByRole('listitem').filter({ hasText: 'Memory match' });
  const started = page.waitForResponse(
    (r) => r.url().includes('/rpc/start_game') && r.request().method() === 'POST',
  );
  await entry.getByRole('button', { name: action }).click();
  return ((await (await started).json()) as { seed: number }).seed;
}

/** Plays the pairs from the server's seed, after `mistakes` deliberate wrong guesses. */
async function play(page: Page, seed: number, mistakes: number) {
  const board = makeBoard(seed);
  const other = board.findIndex((face) => face !== board[0]);
  for (let i = 0; i < mistakes; i++) {
    await card(page, 0).click();
    await card(page, other).click();
    await expect(card(page, 0)).toHaveAccessibleName(/face down/); // the wrong pair turns back
  }
  for (let face = 0; face < PAIRS; face++) {
    const at = board.flatMap((f, i) => (f === face ? [i] : []));
    await card(page, at[0]).click();
    await card(page, at[1]).click();
  }
}

test('two people play the same memory board on their own time and the house is paid', async ({
  home,
}) => {
  const a = home.a.page;
  const b = home.b.page;
  const nameA = home.a.credentials.name;
  const nameB = home.b.credentials.name;
  const wallet = async (page: Page) => (await roomOf(page))?.coins;
  const start = (await wallet(a)) as number;

  // A plays a perfect game: eight moves.
  const seed = await openMemoryMatch(a, 'Start');
  await expect(a.getByTestId('mm-moves')).toHaveText('0');
  await play(a, seed, 0);
  await expect(a.getByTestId('game-score')).toHaveText(String(PAIRS));
  await expect(a.getByText('+5 coins for the house.')).toBeVisible();
  await expect(a.getByText(`Waiting for ${nameB} to play.`)).toBeVisible();
  await expect.poll(() => wallet(b)).toBe(start + 5); // the shared wallet moves live on the other phone

  // B sees A is waiting, gets the very same board, and plays it with three wrong guesses first.
  await b.getByRole('button', { name: 'Games', exact: true }).click();
  const entryB = b.getByRole('listitem').filter({ hasText: 'Memory match' });
  await expect(entryB.getByText(`${nameA} played. Beat their score`)).toBeVisible();
  const startedB = b.waitForResponse((r) => r.url().includes('/rpc/start_game'));
  await entryB.getByRole('button', { name: 'Play' }).click();
  expect(((await (await startedB).json()) as { seed: number }).seed).toBe(seed);
  await play(b, seed, 3);
  await expect(b.getByTestId('game-score')).toHaveText(String(PAIRS + 3));
  await expect(b.getByText('+5 coins for the house.')).toBeVisible();
  await expect(b.getByText(`${nameA} won this round.`)).toBeVisible();
  await expect.poll(() => wallet(a)).toBe(start + 10);

  // Back on A's screen: the round is finished and the record shows who is ahead.
  await a.getByRole('button', { name: 'Back to games' }).click();
  const entryA = a.getByRole('listitem').filter({ hasText: 'Memory match' });
  await expect(entryA.getByText(new RegExp(`You 1 - 0 ${nameB}`))).toBeVisible();
  await expect(entryA.getByText(/Your best: 8\./)).toBeVisible();
  await expect(entryA.getByText('Start a round')).toBeVisible();
  await expect(a.getByTestId('game-coins')).toContainText('Game coins today: 5 of 20');
  await b.getByRole('button', { name: 'Back to games' }).click();
  await expect(b.getByTestId('game-coins')).toContainText('Game coins today: 5 of 20');
  await expect(entryB.getByText(new RegExp(`You 0 - 1 ${nameA}`))).toBeVisible();
});
