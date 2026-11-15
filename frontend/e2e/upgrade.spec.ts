import type { Page } from '@playwright/test';
import { test, expect, signUp, ready, roomOf } from './helpers';

test.use({ arrivalNotifications: false, baseURL: process.env.POCKET_E2E_PRODUCTION_URL });

async function snapshotVersion(
  page: Page,
): Promise<{ v: number; areaCount: number; items: string[] } | null> {
  return page.evaluate(async () => {
    if (!(await indexedDB.databases()).some((db) => db.name === 'keyval-store')) return null;
    return new Promise((resolve, reject) => {
      const opened = indexedDB.open('keyval-store');
      opened.onerror = () => reject(opened.error);
      opened.onsuccess = () => {
        const database = opened.result;
        const read = database
          .transaction('keyval')
          .objectStore('keyval')
          .get('pocket-home.snapshot');
        read.onsuccess = () => {
          database.close();
          const s = read.result;
          resolve(
            s
              ? {
                  v: s.v,
                  areaCount: s.areaContext?.areas.length ?? 0,
                  items: s.items.map((i: { id: string }) => i.id),
                }
              : null,
          );
        };
        read.onerror = () => {
          database.close();
          reject(read.error);
        };
      };
    });
  });
}

async function tile(page: Page, x: number, y: number) {
  const box = await page.locator('canvas').boundingBox();
  if (!box) throw new Error('Room canvas is not ready');
  const zoom = Math.min(box.width / 256, box.height / 192);
  return {
    x: box.x + box.width / 2 + ((x + 0.5) * 16 - 128) * zoom,
    y: box.y + box.height / 2 + ((y + 0.5) * 16 - 96) * zoom,
  };
}

test('recorded PATCH client is read-compatible, cannot bypass versioned saves, and upgrades its real v1 PWA cache', async ({
  people,
}) => {
  test.setTimeout(150_000);
  const a = people.a.page,
    b = people.b.page;
  expect(await people.publishBaseline()).toBe('1ab17978bf76e6e0899cd1a099fdc90b9d5a02cc');
  await signUp(people.a);
  await a.getByRole('button', { name: 'Create our room' }).click();
  await ready(a);
  await expect(a.getByRole('button', { name: 'Rooms', exact: true })).toHaveCount(0);
  people.b.entryPath = process.env.POCKET_E2E_APP_URL + '/?debug=1';
  await signUp(people.b);
  await b.getByLabel('Invite code').fill((await people.state()).rooms[0].invite_code);
  await b.getByRole('button', { name: 'Join room' }).click();
  await ready(b);
  await expect(a.getByText('Bo is online')).toBeAttached();
  await expect(b.getByRole('button', { name: 'Rooms', exact: true })).toBeVisible();

  // Keep the actual baseline UI and its unmodified legacy PATCH payloads.
  await a.getByRole('button', { name: 'Shop', exact: true }).click();
  await a
    .getByRole('listitem')
    .filter({ hasText: 'Round stool' })
    .getByRole('button', { name: 'Buy' })
    .click();
  await expect.poll(async () => (await people.state()).items.length).toBe(5);
  await expect.poll(async () => (await roomOf(b))?.coins).toBe(185);
  await a.getByRole('button', { name: 'Room', exact: true }).click();
  await a.getByRole('button', { name: 'Edit room' }).click();
  await a.getByRole('button', { name: 'Inventory', exact: true }).click();
  await a.getByRole('button', { name: /^Round stool/ }).click();
  const refused = a.waitForResponse(
    (response) =>
      response.request().method() === 'PATCH' &&
      new URL(response.url()).pathname === '/rest/v1/items',
  );
  await a.getByRole('button', { name: 'Place item' }).click();
  expect((await refused).status()).toBe(403);
  expect((await people.state()).items.find((item) => item.item_key === 'stool')?.is_placed).toBe(
    false,
  );
  await a.getByRole('button', { name: 'Cancel', exact: true }).click();
  await a.getByRole('button', { name: 'Done', exact: true }).click();
  // The current client uses v2 even in a not-yet-enabled contract-1 house.
  await b.getByRole('button', { name: 'Edit room' }).click();
  await b.getByRole('button', { name: 'Inventory', exact: true }).click();
  await b.getByRole('button', { name: /^Round stool/ }).click();
  await b.getByRole('button', { name: 'Place item' }).click();
  await expect
    .poll(async () => (await people.state()).items.find((i) => i.item_key === 'stool')?.is_placed)
    .toBe(true);
  let stool = (await people.state()).items.find((i) => i.item_key === 'stool')!;
  const placed = await tile(b, stool.tile_x!, stool.tile_y!),
    moved = await tile(b, 12, 9);
  await b.mouse.move(placed.x, placed.y);
  await b.mouse.down();
  await b.mouse.move(moved.x, moved.y, { steps: 10 });
  await b.mouse.up();
  await expect
    .poll(async () => (await people.state()).items.find((i) => i.id === stool.id))
    .toMatchObject({ tile_x: 12, tile_y: 9 });
  await b.mouse.click(moved.x, moved.y);
  await b.getByRole('button', { name: 'Flip', exact: true }).click();
  await expect
    .poll(async () => (await people.state()).items.find((i) => i.id === stool.id)?.flipped)
    .toBe(true);
  await b.getByRole('button', { name: 'Store', exact: true }).click();
  await expect
    .poll(async () => (await people.state()).items.find((i) => i.id === stool.id))
    .toMatchObject({ is_placed: false, area_id: null });
  await b.getByRole('button', { name: 'Inventory', exact: true }).click();
  await b.getByRole('button', { name: /^Round stool/ }).click();
  await b.getByRole('button', { name: 'Place item' }).click();
  await b.getByRole('button', { name: 'Done', exact: true }).click();
  await a.getByRole('button', { name: 'Shop', exact: true }).click();
  await a.getByRole('tab', { name: 'Walls', exact: true }).click();
  await a
    .getByRole('listitem')
    .filter({ hasText: 'Mint wall' })
    .getByRole('button', { name: 'Use', exact: true })
    .click();
  await expect.poll(async () => (await roomOf(b))?.wall_key).toBe('wall_mint');
  await a.getByRole('tab', { name: 'Floors', exact: true }).click();
  await a
    .getByRole('listitem')
    .filter({ hasText: 'Grey stone' })
    .getByRole('button', { name: 'Use', exact: true })
    .click();
  await expect.poll(async () => (await roomOf(b))?.floor_key).toBe('floor_grey');
  await a.getByRole('button', { name: 'Room', exact: true }).click();
  await ready(a);
  await a.evaluate(async () => {
    await navigator.serviceWorker.ready;
  });
  await a.waitForLoadState('networkidle');
  await a.reload();
  await ready(a);
  await expect.poll(() => a.evaluate(() => Boolean(navigator.serviceWorker.controller))).toBe(true);
  await expect.poll(async () => (await snapshotVersion(a))?.v).toBe(1);
  const originalIds = (await people.state()).items.map((i) => i.id).sort();

  // A sleeping/offline old partner cannot silently edit after the shared house expands.
  await a.waitForLoadState('networkidle');
  await people.a.context.setOffline(true);
  await people.arrange({ action: 'expansion', coins: 2000 });
  await b.getByRole('button', { name: 'Rooms', exact: true }).click();
  await b.getByRole('button', { name: 'Add a room', exact: true }).click();
  await b.getByLabel('Room name', { exact: true }).fill('Guest room');
  await b.getByRole('button', { name: 'Check price', exact: true }).click();
  await b.getByRole('button', { name: 'Buy room for 200 coins' }).click();
  await expect(b.getByRole('dialog')).toBeHidden();
  await b.getByRole('button', { name: 'Rooms', exact: true }).click();
  await expect(b.getByText('5 / 6 rooms')).toBeVisible();
  await people.a.context.setOffline(false);
  await expect(a.getByRole('button', { name: 'Edit room' })).toBeEnabled();
  await a.getByRole('button', { name: 'Edit room' }).click();
  stool = (await people.state()).items.find((i) => i.item_key === 'stool')!;
  const oldSpot = await tile(a, stool.tile_x!, stool.tile_y!);
  await a.mouse.click(oldSpot.x, oldSpot.y);
  const blocked = a.waitForResponse(
    (r) => r.request().method() === 'PATCH' && new URL(r.url()).pathname === '/rest/v1/items',
  );
  await a.getByRole('button', { name: 'Flip', exact: true }).click();
  const rejected = await blocked;
  expect(rejected.ok()).toBe(false);
  // 0021 revokes direct pose grants before the old area trigger can run.
  expect(await rejected.json()).toMatchObject({
    code: '42501',
    message: 'permission denied for table items',
  });
  expect((await people.state()).items.find((i) => i.id === stool.id)?.flipped).toBe(stool.flipped);
  await a.getByRole('button', { name: 'Done', exact: true }).click();

  // Serve the current bundle on this same origin, then let the real SW upgrade.
  await people.publishUpdate();
  await a.evaluate(async () => {
    const sw = await navigator.serviceWorker.ready;
    await sw.update();
  });
  const update = a.getByRole('button', { name: 'Update available. Tap to refresh.' });
  await expect(update).toBeVisible({ timeout: 30_000 });
  await a.waitForLoadState('networkidle');
  // The waiting worker has cached the new build. Activate it with real network
  // loss; page routing cannot reliably intercept WebKit service-worker fetches.
  await people.a.context.setOffline(true);
  await update.click();
  await expect(a.getByText('Saved living room · read only', { exact: true })).toBeVisible({
    timeout: 30_000,
  });
  await ready(a);
  await expect(a.getByRole('button', { name: 'Edit room' })).toBeDisabled();
  expect((await snapshotVersion(a))?.v).toBe(1);
  await a.waitForLoadState('networkidle');
  await a.reload();
  await expect(a.getByText('Saved living room · read only', { exact: true })).toBeVisible({
    timeout: 25_000,
  });
  await expect(a.getByRole('button', { name: 'Edit room' })).toBeDisabled();
  await people.a.context.setOffline(false);
  await expect(a.getByRole('button', { name: 'Rooms', exact: true })).toBeVisible({
    timeout: 30_000,
  });
  await expect(a.getByRole('button', { name: 'Edit room' })).toBeEnabled();
  await ready(a);
  await expect.poll(async () => (await snapshotVersion(a))?.v).toBe(5);
  const saved = await snapshotVersion(a);
  expect(saved?.areaCount).toBe(5);
  expect(saved?.items.sort()).toEqual(originalIds);
  const final = await people.state();
  expect(final.area_purchases).toHaveLength(1);
  expect(final.rooms[0].coins).toBe(1800);
});
