import { test, expect, itemsOf, roomOf } from './helpers';

test('selling a stored piece back pays the shared wallet and removes it for both people', async ({
  home,
}) => {
  const a = home.a.page;
  const b = home.b.page;
  await expect.poll(async () => (await itemsOf(b)).length).toBe(4);
  await home.arrange({ action: 'wallet', coins: 100 });
  await expect.poll(async () => (await roomOf(a))?.coins).toBe(100);

  // Buy a stool (15 coins); both phones see the spend and the new piece.
  await a.getByRole('button', { name: 'Shop', exact: true }).click();
  await a
    .getByRole('listitem')
    .filter({ hasText: 'Round stool' })
    .getByRole('button', { name: 'Buy' })
    .click();
  await expect.poll(async () => (await roomOf(b))?.coins).toBe(85);
  await expect.poll(async () => (await itemsOf(b)).length).toBe(5);

  // The free starter pieces are never worth coins: no Sell button for them, only for the stool.
  await a.getByRole('button', { name: 'Room', exact: true }).click();
  await a.getByRole('button', { name: 'Edit room' }).click();
  await a.getByRole('button', { name: 'Inventory', exact: true }).click();
  await expect(a.getByRole('button', { name: 'Sell Round stool for 15 coins' })).toBeVisible();
  await expect(a.getByRole('button', { name: /^Sell / })).toHaveCount(1);

  // It asks first; keeping it changes nothing.
  await a.getByRole('button', { name: 'Sell Round stool for 15 coins' }).click();
  await a.getByRole('button', { name: 'Keep it' }).click();
  expect(await itemsOf(a)).toHaveLength(5);

  // Selling pays the full price within the first week, and the other person sees it go.
  await a.getByRole('button', { name: 'Sell Round stool for 15 coins' }).click();
  await a.getByRole('alertdialog').getByRole('button', { name: 'Sell' }).click();
  await expect.poll(async () => (await roomOf(a))?.coins).toBe(100);
  await expect.poll(async () => (await roomOf(b))?.coins).toBe(100);
  await expect.poll(async () => (await itemsOf(a)).length).toBe(4);
  await expect.poll(async () => (await itemsOf(b)).length).toBe(4);
  await expect(a.getByText('Sold Round stool for 15 coins.')).toBeVisible();
});
