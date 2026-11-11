import { test, expect, itemsOf, roomOf, tileScreen, debug, ready } from './helpers';

test('purchases, placement constraints, decorating and themes sync to the partner', async ({
  home,
}) => {
  const a = home.a.page;
  const b = home.b.page;
  await expect.poll(async () => (await itemsOf(b)).length).toBe(4);
  await home.arrange({ action: 'wallet', coins: 100 });
  await expect.poll(async () => (await roomOf(a))?.coins).toBe(100);
  await a.getByRole('button', { name: 'Shop', exact: true }).click();
  await expect(a.getByRole('button', { name: 'Not enough coins' }).first()).toBeDisabled();
  await a
    .getByRole('listitem')
    .filter({ hasText: 'Round stool' })
    .getByRole('button', { name: 'Buy' })
    .click();
  await expect.poll(async () => (await roomOf(b))?.coins).toBe(85);
  await expect.poll(async () => (await itemsOf(b)).length).toBe(5);
  await a.getByRole('button', { name: 'Room', exact: true }).click();
  await a.getByRole('button', { name: 'Edit room' }).click();
  await a.getByRole('button', { name: 'Inventory', exact: true }).click();
  await a.getByRole('button', { name: /^Round stool/ }).click();
  const blocked = await tileScreen(a, { x: 10, y: 5 });
  await a.mouse.click(blocked.x, blocked.y);
  await expect(a.getByRole('button', { name: 'Place item' })).toBeDisabled();
  await expect(a.getByText("That spot's taken.")).toBeVisible();
  const free = await tileScreen(a, { x: 3, y: 9 });
  await a.mouse.click(free.x, free.y);
  await a.getByRole('button', { name: 'Place item' }).click();
  await expect
    .poll(async () => (await itemsOf(b)).find((item) => item.item_key === 'stool'))
    .toMatchObject({ is_placed: true, tile_x: 3, tile_y: 9 });
  await a.mouse.click(free.x, free.y);
  await expect(a.getByRole('button', { name: 'Flip' })).toBeVisible();
  const moved = await tileScreen(a, { x: 12, y: 9 });
  await a.mouse.move(free.x, free.y);
  await a.mouse.down();
  await a.mouse.move(moved.x, moved.y, { steps: 10 });
  await a.mouse.up();
  await expect
    .poll(async () => (await itemsOf(b)).find((item) => item.item_key === 'stool'))
    .toMatchObject({ tile_x: 12, tile_y: 9 });
  await a.getByRole('button', { name: 'Flip' }).click();
  await expect
    .poll(async () => (await itemsOf(b)).find((item) => item.item_key === 'stool')?.flipped)
    .toBe(true);
  await a.getByRole('button', { name: 'Store', exact: true }).click();
  await expect
    .poll(async () => (await itemsOf(b)).find((item) => item.item_key === 'stool'))
    .toMatchObject({ is_placed: false, tile_x: null });
  await a.getByRole('button', { name: 'Done', exact: true }).click();
  await a.getByRole('button', { name: 'Shop', exact: true }).click();
  await a.getByRole('tab', { name: 'Walls' }).click();
  await a
    .getByRole('listitem')
    .filter({ hasText: 'Mint wall' })
    .getByRole('button', { name: 'Use' })
    .click();
  await expect.poll(async () => (await roomOf(b))?.wall_key).toBe('wall_mint');
  await a.getByRole('button', { name: 'Room', exact: true }).click();
  await ready(a);
  const before = (await debug(a))!.mine;
  const bed = await tileScreen(a, { x: 3, y: 4 });
  await a.mouse.click(bed.x, bed.y);
  await a.evaluate(
    () =>
      new Promise<void>((resolve) =>
        requestAnimationFrame(() => requestAnimationFrame(() => resolve())),
      ),
  );
  const after = (await debug(a))!.mine;
  expect(Math.hypot(after.x - before.x, after.y - before.y)).toBeLessThan(1);
});
