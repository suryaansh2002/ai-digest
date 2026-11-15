import type { Page } from '@playwright/test';
import { test, expect, itemsOf, ready, roomOf } from './helpers';
import { canvasTile } from './offline-helpers';

async function kitchen(page: Page) {
  await page.getByRole('button', { name: 'Rooms', exact: true }).click();
  await page.getByRole('button', { name: 'Enter Kitchen (Kitchen 1)', exact: true }).click();
  await ready(page);
}
async function pick(page: Page) {
  const point = await canvasTile(page, { x: 3, y: 8 });
  await page.mouse.click(point.x, point.y);
}

test('draft poses, rotation, storage, stale partner writes and paused rollout preserve one owned sofa', async ({
  home,
}) => {
  test.setTimeout(180_000);
  const a = home.a.page,
    b = home.b.page;
  await home.arrange({ action: 'expansion', coins: 400 });
  await home.arrange({ action: 'furniture', coins: 400 });
  await expect.poll(async () => (await roomOf(a))?.furniture_rotation_enabled).toBe(true);
  await kitchen(a);
  await kitchen(b);
  await a.getByRole('button', { name: 'Shop', exact: true }).click();
  await a
    .getByRole('listitem')
    .filter({ hasText: 'Rose cosy sofa' })
    .getByRole('button', { name: 'Buy', exact: true })
    .click();
  await expect
    .poll(
      async () => (await itemsOf(b)).filter((item) => item.item_key === 'sofa_cozy_rose').length,
    )
    .toBe(1);
  const sofa = (await itemsOf(b)).find((item) => item.item_key === 'sofa_cozy_rose')!;
  const latest = () =>
    home.state().then((state) => state.items.find((item) => item.id === sofa.id));
  await a.getByRole('button', { name: 'Room', exact: true }).click();
  await a.getByRole('button', { name: 'Edit room' }).click();
  await a.getByRole('button', { name: 'Inventory', exact: true }).click();
  await a.getByRole('button', { name: /^Rose cosy sofa/ }).click();
  await a.getByRole('button', { name: 'Rotate', exact: true }).click();
  await a.getByRole('button', { name: 'Flip', exact: true }).click();
  expect(await latest()).toMatchObject({
    rotation: 0,
    flipped: false,
    placement_version: 0,
    is_placed: false,
  });
  await pick(a);
  await a.getByRole('button', { name: 'Place item', exact: true }).click();
  await expect
    .poll(latest)
    .toMatchObject({ rotation: 90, flipped: true, placement_version: 1, tile_x: 3, tile_y: 7 });
  await expect
    .poll(async () => (await itemsOf(b)).find((item) => item.id === sofa.id))
    .toMatchObject({ rotation: 90, placement_version: 1 });
  await pick(a);
  await a.getByRole('button', { name: 'Rotate', exact: true }).click();
  await expect
    .poll(latest)
    .toMatchObject({ rotation: 180, placement_version: 2, tile_x: 3, tile_y: 7 });
  await expect
    .poll(async () => (await itemsOf(b)).find((item) => item.id === sofa.id)?.placement_version)
    .toBe(2);
  await b.getByRole('button', { name: 'Edit room' }).click();
  await pick(b);
  await home.b.pauseRealtime();
  await a.getByRole('button', { name: 'Rotate', exact: true }).click();
  await expect.poll(latest).toMatchObject({ rotation: 270, placement_version: 3 });
  const attempts: string[] = [];
  b.on('request', (request) => {
    if (request.url().includes('/rpc/set_item_placement')) attempts.push(request.url());
  });
  await b.getByRole('button', { name: 'Flip', exact: true }).click();
  await expect
    .poll(async () => (await itemsOf(b)).find((item) => item.id === sofa.id))
    .toMatchObject({ rotation: 270, flipped: true, placement_version: 3 });
  expect(attempts).toHaveLength(1);
  expect(attempts[0]).toContain('set_item_placement_v2');
  home.b.resumeRealtime();
  await a.getByRole('button', { name: 'Store', exact: true }).click();
  await expect.poll(latest).toMatchObject({
    rotation: 270,
    flipped: true,
    placement_version: 4,
    is_placed: false,
    area_id: null,
  });
  await a.getByRole('button', { name: 'Inventory', exact: true }).click();
  await a.getByRole('button', { name: /^Rose cosy sofa/ }).click();
  await a.getByRole('button', { name: 'Rotate', exact: true }).click();
  await a.getByRole('button', { name: 'Cancel', exact: true }).click();
  expect(await latest()).toMatchObject({ rotation: 270, placement_version: 4 });
  await a.getByRole('button', { name: 'Inventory', exact: true }).click();
  await a.getByRole('button', { name: /^Rose cosy sofa/ }).click();
  await pick(a);
  await a.getByRole('button', { name: 'Place item', exact: true }).click();
  await expect.poll(latest).toMatchObject({ rotation: 270, flipped: true, placement_version: 5 });
  await pick(a);
  await home.arrange({ action: 'furniture', enabled: false, coins: 290 });
  // Rotate stays on the bar but is disabled, with the reason as its tooltip.
  await expect(a.getByRole('button', { name: 'Rotate', exact: true })).toBeDisabled();
  await a.getByRole('button', { name: 'Flip', exact: true }).click();
  await expect.poll(latest).toMatchObject({ rotation: 270, flipped: false, placement_version: 6 });
  await a.getByRole('button', { name: 'Done', exact: true }).click();
  await a.reload();
  await ready(a);
  await expect
    .poll(async () => (await itemsOf(a)).find((item) => item.id === sofa.id))
    .toMatchObject({ rotation: 270, placement_version: 6 });
  expect((await home.state()).items.filter((item) => item.item_key === sofa.item_key)).toHaveLength(
    1,
  );
  expect((await home.state()).rooms[0].coins).toBe(290);
});
