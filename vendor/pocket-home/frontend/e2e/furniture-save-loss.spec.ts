import { test, expect, itemsOf, roomOf, ready } from './helpers';
import { canvasTile } from './offline-helpers';

test('a committed pose with a lost acknowledgement is reconciled without another turn or write', async ({
  home,
}) => {
  const page = home.a.page;
  await home.arrange({ action: 'expansion', coins: 400 });
  await home.arrange({ action: 'furniture', coins: 400 });
  await expect.poll(async () => (await roomOf(page))?.furniture_rotation_enabled).toBe(true);
  await page.getByRole('button', { name: 'Rooms', exact: true }).click();
  await page.getByRole('button', { name: 'Enter Kitchen (Kitchen 1)', exact: true }).click();
  await page.getByRole('button', { name: 'Shop', exact: true }).click();
  await page
    .getByRole('listitem')
    .filter({ hasText: 'Rose cosy sofa' })
    .getByRole('button', { name: 'Buy', exact: true })
    .click();
  await expect
    .poll(async () => (await itemsOf(page)).some((item) => item.item_key === 'sofa_cozy_rose'))
    .toBe(true);
  await page.getByRole('button', { name: 'Room', exact: true }).click();
  await page.getByRole('button', { name: 'Edit room' }).click();
  await page.getByRole('button', { name: 'Inventory', exact: true }).click();
  await page.getByRole('button', { name: /^Rose cosy sofa/ }).click();
  const point = await canvasTile(page, { x: 4, y: 8 });
  await page.mouse.click(point.x, point.y);
  await page.getByRole('button', { name: 'Place item', exact: true }).click();
  const sofa = () =>
    home.state().then((state) => state.items.find((item) => item.item_key === 'sofa_cozy_rose'));
  await expect.poll(sofa).toMatchObject({ rotation: 0, placement_version: 1, is_placed: true });
  await page.mouse.click(point.x, point.y);
  let writes = 0;
  await page.route('**/rpc/set_item_placement_v2', async (route) => {
    writes++;
    const response = await route.fetch();
    expect(response.ok()).toBe(true); // SQL committed the first target pose.
    await route.fulfill({
      status: 503,
      contentType: 'application/json',
      body: JSON.stringify({ message: 'Save acknowledgement unavailable', code: 'TEST_ACK_LOST' }),
    });
  });
  await page.getByRole('button', { name: 'Rotate', exact: true }).click();
  await expect.poll(sofa).toMatchObject({ rotation: 90, placement_version: 2 });
  await expect(page.getByRole('button', { name: 'Rotate', exact: true })).toBeEnabled();
  await expect
    .poll(async () => (await itemsOf(page)).find((item) => item.item_key === 'sofa_cozy_rose'))
    .toMatchObject({ rotation: 90, placement_version: 2 });
  expect(writes).toBe(1);
  await page.unroute('**/rpc/set_item_placement_v2');
  await page.getByRole('button', { name: 'Done', exact: true }).click();
  await page.reload();
  await ready(page);
  await expect
    .poll(async () => (await itemsOf(page)).find((item) => item.item_key === 'sofa_cozy_rose'))
    .toMatchObject({ rotation: 90, placement_version: 2 });
  expect((await home.state()).rooms[0].coins).toBe(290);
});
