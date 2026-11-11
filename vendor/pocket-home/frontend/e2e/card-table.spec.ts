import { test, expect, itemsOf, roomOf, tileScreen, ready } from './helpers';

test.use({ debugOverlay: false });

test('tapping a card table in the room opens Mini-games; the starter table and bare floor do not', async ({
  home,
}) => {
  const a = home.a.page;
  await home.arrange({ action: 'expansion', coins: 65 });
  await expect.poll(async () => (await roomOf(a))?.coins).toBe(65);
  await a.getByRole('button', { name: 'Shop', exact: true }).click();
  await a
    .getByRole('listitem')
    .filter({ hasText: 'Round cream table' })
    .getByRole('button', { name: 'Buy', exact: true })
    .click();
  await expect
    .poll(
      async () =>
        (await itemsOf(a)).filter((item) => item.item_key === 'dining_table_round').length,
    )
    .toBe(1);
  const table = (await itemsOf(a)).find((item) => item.item_key === 'dining_table_round')!;
  await a.getByRole('button', { name: 'Room', exact: true }).click();
  await a.getByRole('button', { name: 'Edit room' }).click();
  await a.getByRole('button', { name: 'Inventory', exact: true }).click();
  await a.getByRole('button', { name: /^Round cream table/ }).click();
  const spot = await tileScreen(a, { x: 11, y: 8 });
  await a.mouse.click(spot.x, spot.y);
  await a.getByRole('button', { name: 'Place item', exact: true }).click();
  await expect
    .poll(async () => (await itemsOf(a)).find((item) => item.id === table.id))
    .toMatchObject({ is_placed: true, tile_x: 11, tile_y: 8 });
  await a.getByRole('button', { name: 'Done', exact: true }).click();
  await ready(a);

  // Bare floor and the plain starter table: a tap walks, nothing opens.
  const floor = await tileScreen(a, { x: 4, y: 6 });
  await a.mouse.click(floor.x, floor.y);
  const starter = await tileScreen(a, { x: 7, y: 8 });
  await a.mouse.click(starter.x, starter.y);
  await expect(a.getByRole('dialog', { name: 'Mini-games' })).toHaveCount(0);

  // Any tile of the card table opens Mini-games, the same screen as the Games button.
  const covered = await tileScreen(a, { x: 12, y: 9 });
  await a.mouse.click(covered.x, covered.y);
  await expect(a.getByRole('dialog', { name: 'Mini-games' })).toBeVisible();
  await a.getByRole('button', { name: 'Close', exact: true }).last().click();
  await expect(a.getByRole('dialog', { name: 'Mini-games' })).toHaveCount(0);
});
