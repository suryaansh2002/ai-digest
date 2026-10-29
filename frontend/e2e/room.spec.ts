import { expect, test } from '@playwright/test';
import { debug, pair, tileScreen } from './helpers';

// Two real browser contexts, two throwaway accounts (e2e-*@example.com, removed afterwards).
const stamp = Date.now();

test('two people share a live room', async ({ browser }) => {
  const { a, b } = await pair(browser, stamp);

  // --- both in the room, both see the other online
  await expect(a.locator('canvas')).toBeVisible();
  await expect(b.locator('canvas')).toBeVisible();
  await expect(a.getByText('Bo is online')).toBeAttached({ timeout: 20_000 });
  await expect(b.getByText('Ada is online')).toBeAttached({ timeout: 20_000 });

  // --- each side sees the other's avatar
  await expect.poll(async () => (await debug(a))?.theirs, { timeout: 15_000 }).not.toBeNull();
  await expect.poll(async () => (await debug(b))?.theirs, { timeout: 15_000 }).not.toBeNull();

  // --- tap-to-walk on A; B sees A arrive
  const target = { x: 2, y: 10 };
  const before = (await debug(a))!.mine;
  const pt = await tileScreen(a, target);
  await a.mouse.click(pt.x, pt.y);
  await expect.poll(async () => (await debug(a))!.mine.anim).toBe('run');
  await expect
    .poll(async () => Math.hypot((await debug(a))!.mine.x - (2 * 16 + 8), (await debug(a))!.mine.y - (10 * 16 + 8)), { timeout: 15_000 })
    .toBeLessThan(1);
  const aEnd = (await debug(a))!.mine;
  expect(Math.hypot(aEnd.x - before.x, aEnd.y - before.y)).toBeGreaterThan(20);
  await expect
    .poll(async () => {
      const t = (await debug(b))!.theirs!;
      return Math.hypot(t.x - aEnd.x, t.y - aEnd.y);
    }, { timeout: 10_000 })
    .toBeLessThan(2);

  // --- clicking the wall does nothing
  const wall = await tileScreen(a, { x: 8, y: 1 });
  await a.mouse.click(wall.x, wall.y);
  await a.waitForTimeout(400);
  expect((await debug(a))!.mine.y).toBeGreaterThan(3 * 16);

  // --- keyboard on B moves B; A sees it
  const bBefore = (await debug(b))!.mine;
  await b.keyboard.down('d');
  await b.waitForTimeout(600);
  await b.keyboard.up('d');
  const bAfter = (await debug(b))!.mine;
  expect(bAfter.x).toBeGreaterThan(bBefore.x + 10);
  await expect
    .poll(async () => {
      const t = (await debug(a))!.theirs!;
      return Math.hypot(t.x - bAfter.x, t.y - bAfter.y);
    }, { timeout: 10_000 })
    .toBeLessThan(2);

  // --- partner leaves: avatar and dot go away on the other side
  await b.context().close();
  await expect(a.getByText('Bo is online')).toBeHidden({ timeout: 30_000 });
  await expect.poll(async () => (await debug(a))!.theirs, { timeout: 15_000 }).toBeNull();

  await a.screenshot({ path: 'e2e/room-a.png' });
});
