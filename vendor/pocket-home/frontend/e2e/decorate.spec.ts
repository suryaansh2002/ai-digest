import { expect, test } from '@playwright/test';
import { adminSqlForRoom, debug, itemsOf, pair, roomOf, tileScreen } from './helpers';

const stamp = Date.now() + 1;

test('shop, decorate and live sync', async ({ browser }) => {
  const { a, b } = await pair(browser, stamp);
  await expect.poll(async () => (await itemsOf(a)).length, { timeout: 15_000 }).toBe(4); // starter pieces
  await expect.poll(async () => (await itemsOf(b)).length, { timeout: 15_000 }).toBe(4);
  expect((await roomOf(a))!.coins).toBe(200); // new rooms start with 200
  // The rest of this test is written around 100 coins (a 130-coin bed must be too expensive).
  await adminSqlForRoom((await roomOf(a))!.id as string, "update rooms set coins = 100 where id = '{room}'");
  await expect.poll(async () => (await roomOf(a))!.coins, { timeout: 10_000 }).toBe(100);

  // --- shop: too expensive is disabled, a cheap one buys and deducts coins atomically
  await a.getByRole('button', { name: 'Shop' }).click();
  await expect(a.getByRole('button', { name: 'Not enough coins' }).first()).toBeDisabled(); // 130-coin bed
  const stoolCard = a.locator('li', { hasText: 'Round stool' });
  await stoolCard.getByRole('button', { name: 'Buy' }).click();
  await expect.poll(async () => (await roomOf(a))!.coins).toBe(85);
  await expect.poll(async () => (await roomOf(b))!.coins, { timeout: 10_000 }).toBe(85); // partner's HUD too
  await expect.poll(async () => (await itemsOf(a)).length).toBe(5);
  await expect.poll(async () => (await itemsOf(b)).length, { timeout: 10_000 }).toBe(5);

  // --- place it from the inventory; invalid spots (on the sofa) are refused, valid ones work
  await a.getByRole('button', { name: 'Room' }).click();
  await a.getByRole('button', { name: 'Edit room' }).click();
  await a.getByRole('button', { name: 'Inventory' }).click();
  await a.getByRole('button', { name: /Round stool/ }).click();
  const sofa = await tileScreen(a, { x: 10, y: 5 }); // starter sofa covers (9..11, 5..6)
  await a.mouse.click(sofa.x, sofa.y);
  await expect(a.getByRole('button', { name: 'Place item' })).toBeDisabled();
  await expect(a.getByText("That spot's taken.")).toBeVisible();
  const wallSpot = await tileScreen(a, { x: 5, y: 1 });
  await a.mouse.click(wallSpot.x, wallSpot.y);
  await expect(a.getByRole('button', { name: 'Place item' })).toBeDisabled(); // floor item on the wall
  const free = await tileScreen(a, { x: 3, y: 9 });
  await a.mouse.click(free.x, free.y);
  await expect(a.getByRole('button', { name: 'Place item' })).toBeEnabled();
  await a.getByRole('button', { name: 'Place item' }).click();
  await expect
    .poll(async () => (await itemsOf(b)).find((i) => i.item_key === 'stool'), { timeout: 10_000 })
    .toMatchObject({ is_placed: true, tile_x: 3, tile_y: 9 });

  // --- select + drag to move; partner sees the move
  const from = await tileScreen(a, { x: 3, y: 9 });
  await a.mouse.click(from.x, from.y);
  await expect(a.getByRole('button', { name: 'Flip' })).toBeVisible();
  const to = await tileScreen(a, { x: 12, y: 9 });
  await a.mouse.move(from.x, from.y);
  await a.mouse.down();
  await a.mouse.move((from.x + to.x) / 2, to.y, { steps: 5 });
  await a.mouse.move(to.x, to.y, { steps: 5 });
  await a.mouse.up();
  await expect
    .poll(async () => (await itemsOf(b)).find((i) => i.item_key === 'stool'), { timeout: 10_000 })
    .toMatchObject({ tile_x: 12, tile_y: 9 });

  // --- flip, then store it away
  await a.getByRole('button', { name: 'Flip' }).click();
  await expect.poll(async () => (await itemsOf(b)).find((i) => i.item_key === 'stool')?.flipped, { timeout: 10_000 }).toBe(true);
  await a.getByRole('button', { name: 'Store' }).click();
  await expect
    .poll(async () => (await itemsOf(b)).find((i) => i.item_key === 'stool'), { timeout: 10_000 })
    .toMatchObject({ is_placed: false, tile_x: null });

  // --- walls change for both
  await a.getByRole('button', { name: 'Done' }).click();
  await a.getByRole('button', { name: 'Shop' }).click();
  await a.getByRole('tab', { name: 'Walls' }).click();
  await a.locator('li', { hasText: 'Mint wall' }).getByRole('button', { name: 'Use' }).click();
  await expect.poll(async () => (await roomOf(b))!.wall_key, { timeout: 10_000 }).toBe('wall_mint');

  // --- walking: furniture blocks. Tapping the starter bed (2..4, 4..5) goes nowhere.
  await a.getByRole('button', { name: 'Room' }).click();
  await a.locator('canvas').waitFor();
  await a.waitForTimeout(500);
  const before = (await debug(a))!.mine;
  const bed = await tileScreen(a, { x: 3, y: 4 });
  await a.mouse.click(bed.x, bed.y);
  await a.waitForTimeout(600);
  const after = (await debug(a))!.mine;
  expect(Math.hypot(after.x - before.x, after.y - before.y)).toBeLessThan(1);
  // ...but a free tile still works.
  const open = await tileScreen(a, { x: 6, y: 11 });
  await a.mouse.click(open.x, open.y);
  await expect.poll(async () => (await debug(a))!.mine.anim).toBe('run');

  await a.screenshot({ path: 'e2e/decorated-a.png' });
});
