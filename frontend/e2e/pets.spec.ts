import { expect, test } from '@playwright/test';
import { adminSqlForRoom, adminToken, debug, itemsOf, pair, petsDebug, petsOf, roomOf } from './helpers';

const stamp = Date.now() + 3;
test.skip(!adminToken(), 'needs ../.env.admin to fast-forward the egg timer');

test('eggs, hatching, pets in the room, feeding', async ({ browser }) => {
  const { a, b } = await pair(browser, stamp);
  await expect.poll(async () => (await itemsOf(a)).length, { timeout: 15_000 }).toBe(4);
  const roomId = (await roomOf(a))!.id as string;
  // Admin SQL below only ever touches THIS test's own room (see adminSqlForRoom).
  const sql = (q: string) => adminSqlForRoom(roomId, q);

  // --- buy an egg: 50 coins (200 start), appears in both Nurseries with a countdown, can't hatch yet
  await a.getByRole('button', { name: 'Shop' }).click();
  await a.getByRole('tab', { name: 'Eggs' }).click();
  await a.locator('li', { hasText: 'Forest egg' }).getByRole('button', { name: 'Buy' }).click();
  await expect.poll(async () => (await roomOf(a))!.coins).toBe(150);
  await a.getByRole('button', { name: 'Pets' }).click();
  await b.getByRole('button', { name: 'Pets' }).click();
  await expect(a.getByText(/Hatches in \d+:\d\d/)).toBeVisible();
  await expect(b.getByText(/Hatches in \d+:\d\d/)).toBeVisible({ timeout: 10_000 });
  await expect(a.getByRole('button', { name: 'Hatch' })).toBeDisabled();

  // --- fast-forward the timer (30 minutes in real life), then hatch: the server picks the species
  await sql("update eggs set hatches_at = now() - interval '1 minute' where room_id = '{room}'");
  await expect(b.getByText('Ready to hatch!')).toBeVisible({ timeout: 10_000 }); // realtime update reached the partner
  await expect(a.getByRole('button', { name: 'Hatch' })).toBeEnabled({ timeout: 10_000 });
  await a.getByRole('button', { name: 'Hatch' }).click();
  const reveal = a.getByRole('dialog', { name: 'New pet' });
  await expect(reveal).toBeVisible();
  await expect(reveal.getByText(/^(common|uncommon|rare)$/)).toBeVisible();
  await reveal.getByRole('button', { name: 'Great' }).click();
  await expect(b.getByText(/A new pet hatched/)).toBeVisible({ timeout: 10_000 }); // partner toast
  await expect.poll(async () => (await petsOf(b)).length, { timeout: 10_000 }).toBe(1);
  expect((await petsOf(a))[0].fullness).toBe(100);

  // --- the pet lives in both rooms, wanders, and stays roughly in the same place on both screens
  await a.getByRole('button', { name: 'Room' }).click();
  await b.getByRole('button', { name: 'Room' }).click();
  await expect.poll(async () => (await petsDebug(a)).length, { timeout: 15_000 }).toBe(1);
  await expect.poll(async () => (await petsDebug(b)).length, { timeout: 15_000 }).toBe(1);
  const start = (await petsDebug(a))[0];
  await expect
    .poll(async () => {
      const [pa, pb] = [(await petsDebug(a))[0], (await petsDebug(b))[0]];
      return Math.hypot(pa.x - start.x, pa.y - start.y) > 8 && Math.hypot(pa.x - pb.x, pa.y - pb.y) < 24;
    }, { timeout: 40_000, intervals: [500] })
    .toBe(true);

  // --- tap the pet in the room: its sheet opens
  let tapped = false;
  for (let i = 0; i < 10 && !tapped; i++) {
    const p = (await petsDebug(a))[0];
    const s = await a.evaluate(
      ({ x, y }) => (window as unknown as { __roomScene: { debugState: () => { worldToScreen: (x: number, y: number) => { x: number; y: number } } } }).__roomScene.debugState().worldToScreen(x, y - 4),
      { x: p.x, y: p.y },
    );
    await a.mouse.click(s.x, s.y);
    tapped = await a.getByRole('dialog', { name: 'Your pet' }).isVisible();
    if (!tapped) await a.waitForTimeout(300);
  }
  expect(tapped).toBe(true);
  await a.getByRole('button', { name: 'Close' }).last().click();

  // --- hunger: make it hungry, feed it. 10% + 25 = 35%
  await sql("update pets set fullness = 10, last_fed_at = now() where room_id = '{room}'");
  await expect.poll(async () => (await petsOf(a))[0].fullness, { timeout: 10_000 }).toBe(10);
  await a.getByRole('button', { name: 'Shop' }).click();
  await a.getByRole('tab', { name: 'Food' }).click();
  await a.locator('li', { hasText: 'Berry treat' }).getByRole('button', { name: 'Buy' }).click();
  await expect.poll(async () => (await roomOf(a))!.coins).toBe(145);
  await a.getByRole('button', { name: 'Pets' }).click();
  await expect(a.getByText('Berry treat x1')).toBeVisible();
  await a.locator('ul button[aria-label$="open details"]').first().click();
  await a.getByRole('dialog', { name: 'Your pet' }).getByRole('button', { name: /Berry treat/ }).click();
  await expect.poll(async () => (await petsOf(a))[0].fullness, { timeout: 10_000 }).toBe(35);
  await expect.poll(async () => (await petsOf(b))[0].fullness, { timeout: 10_000 }).toBe(35); // partner sees it too
  await expect.poll(async () => (await itemsOf(a)).filter((i) => i.item_key === 'food_berries').length).toBe(0); // food used up

  // --- rename: the partner sees the new name
  const sheet = a.getByRole('dialog', { name: 'Your pet' });
  await sheet.getByLabel('Name').fill('Biscuit');
  await sheet.getByLabel('Name').blur();
  await expect.poll(async () => (await petsOf(b))[0].name, { timeout: 10_000 }).toBe('Biscuit');

  // --- pets never disappear, even after 48 hours without food
  await sql("update pets set fullness = 0, last_fed_at = now() - interval '48 hours' where room_id = '{room}'");
  await expect.poll(async () => (await petsOf(a))[0].fullness, { timeout: 10_000 }).toBe(0);
  await a.getByRole('button', { name: 'Close' }).last().click();
  await a.getByRole('button', { name: 'Room' }).click();
  await expect.poll(async () => (await petsDebug(a)).length, { timeout: 10_000 }).toBe(1);
  expect((await debug(a))!.mine).toBeTruthy();
  await a.screenshot({ path: 'e2e/pets-room-a.png' });

  // --- the dog (original art, common) renders in the room and the Pets tab
  await sql("update pets set species_key = 'dog' where room_id = '{room}'");
  await a.reload();
  await a.locator('canvas').waitFor();
  await expect.poll(async () => (await petsDebug(a)).length, { timeout: 15_000 }).toBe(1);
  await a.waitForTimeout(1500);
  await a.screenshot({ path: 'e2e/pets-dog-a.png' });
  await a.getByRole('button', { name: 'Pets' }).click();
  await expect(a.getByText('Dog').first()).toBeVisible();
});
