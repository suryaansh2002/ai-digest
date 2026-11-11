import type { Page } from '@playwright/test';
import { test, expect, itemsOf, roomOf, tileScreen, ready } from './helpers';

test.use({ debugOverlay: false });

async function enterKitchen(page: Page) {
  await page.getByRole('button', { name: 'Rooms', exact: true }).click();
  await page.getByRole('button', { name: 'Enter Kitchen (Kitchen 1)', exact: true }).click();
  await ready(page);
}

test('new artwork can be bought, placed in the kitchen and loaded by both partners', async ({
  home,
}) => {
  const a = home.a.page,
    b = home.b.page;
  await home.arrange({ action: 'expansion', coins: 140 });
  await expect.poll(async () => (await roomOf(a))?.area_expansion_enabled).toBe(true);
  await expect.poll(async () => (await roomOf(a))?.coins).toBe(140);
  await enterKitchen(a);
  await a.getByRole('button', { name: 'Shop', exact: true }).click();
  const card = a.getByRole('listitem').filter({ hasText: 'Cream fridge' });
  await expect(card.locator('[style*="background-image"]')).toHaveCSS(
    'background-image',
    /assets\/rooms\/furniture\.png/,
  );
  await card.getByRole('button', { name: 'Buy', exact: true }).click();
  await expect.poll(async () => (await roomOf(b))?.coins).toBe(0);
  await expect
    .poll(
      async () => (await itemsOf(b)).filter((item) => item.item_key === 'kitchen_fridge').length,
    )
    .toBe(1);
  const fridge = (await itemsOf(b)).find((item) => item.item_key === 'kitchen_fridge')!;
  expect(fridge.is_placed).toBe(false);
  await a.getByRole('button', { name: 'Room', exact: true }).click();
  await a.getByRole('button', { name: 'Edit room' }).click();
  await a.getByRole('button', { name: 'Inventory', exact: true }).click();
  await a.getByRole('button', { name: /^Cream fridge/ }).click();
  const spot = await tileScreen(a, { x: 3, y: 8 });
  await a.mouse.click(spot.x, spot.y);
  await a.getByRole('button', { name: 'Place item', exact: true }).click();
  await expect
    .poll(async () => (await itemsOf(b)).find((item) => item.id === fridge.id))
    .toMatchObject({
      is_placed: true,
      tile_x: 3,
      tile_y: 8,
    });
  const state = await home.state();
  const kitchen = state.areas.find((area) => area.template_key === 'kitchen')!;
  expect(state.items.find((item) => item.id === fridge.id)?.area_id).toBe(kitchen.id);
  await a.getByRole('button', { name: 'Done', exact: true }).click();
  await a.reload();
  await ready(a);
  await expect
    .poll(() => a.evaluate(() => window.__roomScene?.debugState()?.areaId))
    .toBe(kitchen.id);
  await expect
    .poll(() => a.evaluate(() => window.__roomScene?.debugState()?.visibleItemIds))
    .toEqual([fridge.id]);
  await enterKitchen(b);
  await expect
    .poll(() => b.evaluate(() => window.__roomScene?.debugState()?.visibleItemIds))
    .toEqual([fridge.id]);
  await expect.poll(async () => (await roomOf(a))?.coins).toBe(0);
  await test.info().attach('purchased-fridge-in-kitchen', {
    body: await a.screenshot(),
    contentType: 'image/png',
  });
});
