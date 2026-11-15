import { test, expect, itemsOf, roomOf, debug, tileScreen, ready } from './helpers';
import type { Page } from '@playwright/test';

// Reload/recovery exercises the normal UI, without periodic diagnostic requests.
test.use({ debugOverlay: false });

async function enter(page: Page, name: string) {
  await page.getByRole('button', { name: 'Rooms', exact: true }).click();
  await page.getByRole('button', { name: new RegExp(`^Enter ${name} \\(`) }).click();
}
async function quoteBedroom(page: Page, name: string) {
  await page.getByRole('button', { name: 'Rooms', exact: true }).click();
  await page.getByRole('button', { name: 'Add a room', exact: true }).click();
  await page.getByLabel('Room name', { exact: true }).fill(name);
  await page.getByRole('button', { name: 'Check price', exact: true }).click();
}

test('room purchases, rename, local presence and furniture stay in their own rooms', async ({
  home,
}) => {
  const a = home.a.page,
    b = home.b.page;
  await home.arrange({ action: 'expansion', coins: 2000 });
  await expect.poll(async () => (await roomOf(a))?.area_expansion_enabled).toBe(true);
  await quoteBedroom(a, 'Reading nook');
  await test
    .info()
    .attach('room-purchase-confirmation', { body: await a.screenshot(), contentType: 'image/png' });
  await a.getByRole('button', { name: 'Buy room for 200 coins' }).click();
  await expect(a.getByRole('dialog')).toBeHidden();
  await a.getByRole('button', { name: 'Rooms', exact: true }).click();
  await expect(a.getByText('5 / 6 rooms')).toBeVisible();
  await test
    .info()
    .attach('expanded-room-list', { body: await a.screenshot(), contentType: 'image/png' });
  await a
    .getByRole('dialog', { name: 'Rooms', exact: true })
    .getByRole('button', { name: 'Close', exact: true })
    .last()
    .click();
  await expect.poll(async () => (await home.state()).area_purchases.length).toBe(1);
  expect((await home.state()).rooms[0].coins).toBe(1800);
  await expect.poll(async () => (await debug(a))?.theirs).toBeNull();
  await expect.poll(async () => (await debug(b))?.theirs).toBeNull();
  await expect
    .poll(() => a.evaluate(() => window.__roomScene?.debugState()?.visibleItemIds.length))
    .toBe(0);
  expect(await a.evaluate(() => window.__roomScene?.debugState()?.walkable({ x: 3, y: 4 }))).toBe(
    true,
  );

  // Buying needs the house's room list loaded. Right after the room purchase it reloads for a moment; the Shop
  // button can look ready a frame before the action is, and an action in that moment is refused with no request.
  await expect
    .poll(() =>
      a.evaluate(() => {
        const s = window.__pocket.areas.getState();
        return s.status === 'ready' && s.complete && !!s.activeAreaId;
      }),
    )
    .toBe(true);
  await a.getByRole('button', { name: 'Shop', exact: true }).click();
  const buy = a
    .getByRole('listitem')
    .filter({ hasText: 'Round stool' })
    .getByRole('button', { name: 'Buy' });
  const bought = a.getByText('Bought Round stool');
  const refused = a.getByText('Reconnect and load your house');
  await buy.click();
  // Normally this is bought at once. If the house was still settling, the app says so and does nothing; tap
  // again once it is ready, as a person would. Anything else (neither message) fails here with that reason.
  await expect(bought.or(refused), 'the purchase was neither made nor refused').toBeVisible();
  if (await refused.isVisible()) {
    await expect
      .poll(() =>
        a.evaluate(() => {
          const s = window.__pocket.areas.getState();
          return s.status === 'ready' && s.complete && !!s.activeAreaId;
        }),
      )
      .toBe(true);
    await expect(refused).toHaveCount(0);
    await buy.click();
  }
  // Wait for the purchase to finish before leaving the Shop: the stool only reaches the Inventory once it has.
  await expect(bought).toBeVisible();
  await a.getByRole('button', { name: 'Room', exact: true }).click();
  await a.getByRole('button', { name: 'Edit room' }).click();
  await a.getByRole('button', { name: 'Inventory', exact: true }).click();
  await a.getByRole('button', { name: /^Round stool/ }).click();
  const free = await tileScreen(a, { x: 3, y: 9 });
  await a.mouse.click(free.x, free.y);
  await a.getByRole('button', { name: 'Place item' }).click();
  await expect
    .poll(async () => (await itemsOf(b)).find((item) => item.item_key === 'stool')?.is_placed)
    .toBe(true);
  const state = await home.state(),
    added = state.areas.find((area) => area.name === 'Reading nook')!;
  expect(state.items.find((item) => item.item_key === 'stool')?.area_id).toBe(added.id);
  const legacyError = await a.evaluate(async () => {
    const item = window.__pocket.items.getState().items.find((row) => row.item_key === 'stool')!;
    const { error } = await window.__pocket.supabase
      .from('items')
      .update({ flipped: !item.flipped })
      .eq('id', item.id);
    return { code: error?.code, message: error?.message };
  });
  // Managed pose/version grants reject direct PATCH before the older area trigger.
  expect(legacyError).toEqual({ code: '42501', message: 'permission denied for table items' });
  expect((await home.state()).items.find((item) => item.item_key === 'stool')?.flipped).toBe(
    state.items.find((item) => item.item_key === 'stool')?.flipped,
  );
  expect(await b.evaluate(() => window.__roomScene?.debugState()?.visibleItemIds.length)).toBe(4);
  // Still in Edit: the room name chip (not the toolbar) is how you change rooms from here.
  await a.getByRole('button', { name: 'Current room', exact: true }).click();
  await expect(a.getByRole('button', { name: 'Done', exact: true })).toBeVisible();
  await a.getByRole('button', { name: 'Enter Living room (Living room 1)', exact: true }).click();
  await expect(a.getByRole('button', { name: 'Done', exact: true })).toBeHidden();
  await expect.poll(async () => (await debug(a))?.theirs !== null).toBe(true);

  await a.getByRole('button', { name: 'Rooms', exact: true }).click();
  await a.getByRole('button', { name: 'Rename Reading nook (Bedroom 2)', exact: true }).click();
  await a.getByLabel('Room name', { exact: true }).fill('Library');
  await a.getByRole('button', { name: 'Save room name' }).click();
  await expect(
    a.getByRole('button', { name: 'Enter Library (Bedroom 2)', exact: true }),
  ).toBeVisible();
  await a.getByRole('dialog').getByRole('button', { name: 'Close', exact: true }).last().click();
  await enter(b, 'Library');
  await expect
    .poll(() => b.evaluate(() => window.__roomScene?.debugState()?.visibleItemIds.length))
    .toBe(1);
  await quoteBedroom(a, 'Guest');
  await expect(a.getByRole('button', { name: 'Buy room for 400 coins' })).toBeVisible();
});

test('a lost purchase response is reconciled after reload without another debit', async ({
  home,
}) => {
  const a = home.a.page;
  await home.arrange({ action: 'expansion', coins: 2000 });
  await expect.poll(async () => (await roomOf(a))?.area_expansion_enabled).toBe(true);
  await quoteBedroom(a, 'Guest');
  await home.a.pauseRealtime();
  await a.route(
    '**/rest/v1/rpc/buy_area',
    async (route) => {
      const response = await route.fetch();
      expect(response.ok()).toBe(true);
      // The database commits, but an upstream gateway loses the successful response.
      await route.fulfill({
        response,
        status: 503,
        body: JSON.stringify({ message: 'Response lost upstream', code: 'UPSTREAM' }),
      });
    },
    { times: 1 },
  );
  await a.getByRole('button', { name: 'Buy room for 200 coins' }).click();
  await expect(a.getByRole('button', { name: 'Check purchase result' })).toBeVisible();
  await a.waitForLoadState('networkidle');
  await a.reload();
  await ready(a);
  await a.getByRole('button', { name: 'Rooms', exact: true }).click();
  // The same durable request survives reload before Realtime can reconcile it.
  await a.getByRole('button', { name: 'Check purchase result' }).click();
  await expect(
    a.getByRole('button', { name: 'Enter Guest (Bedroom 2)', exact: true }),
  ).toBeVisible();
  const state = await home.state();
  expect(state.area_purchases).toHaveLength(1);
  expect(state.rooms[0].coins).toBe(1800);
  expect(state.areas).toHaveLength(5);
  home.a.resumeRealtime();
});

test('a larger house loads every page and restores this device room selection', async ({
  home,
}) => {
  const a = home.a.page;
  // Arrange the synthetic policy before cold loading, without background event
  // reads racing navigation in either partner's page.
  await home.a.pauseRealtime();
  await home.b.pauseRealtime();
  await a.waitForLoadState('networkidle');
  await home.b.page.waitForLoadState('networkidle');
  await home.arrange({ action: 'many-rooms' });
  await a.waitForLoadState('networkidle');
  await a.reload();
  await ready(a);
  await a.getByRole('button', { name: 'Rooms', exact: true }).click();
  await expect(a.getByText('104 / 110 rooms')).toBeVisible();
  await a.getByRole('button', { name: /^Enter Living room 101 \(Living room \d+\)$/ }).click();
  const selected = await a.evaluate(() => window.__pocket.areas.getState().activeAreaId);
  await a.waitForLoadState('networkidle');
  await a.reload();
  await ready(a);
  await expect
    .poll(() => a.evaluate(() => window.__pocket.areas.getState().activeAreaId))
    .toBe(selected);
  expect(await a.evaluate(() => window.__pocket.areas.getState().areas.length)).toBe(104);
  home.a.resumeRealtime();
  home.b.resumeRealtime();
});
