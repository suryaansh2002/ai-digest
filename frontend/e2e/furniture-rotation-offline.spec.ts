import { test, expect, ready } from './helpers';
import { canvasTile, readSavedSnapshot, savedCopy } from './offline-helpers';

test.use({ baseURL: process.env.POCKET_E2E_PRODUCTION_URL, debugOverlay: false });

test('v3 native sofa poses and adopted audio reopen from a saved production copy offline without writes', async ({
  home,
}) => {
  test.setTimeout(150_000);
  const a = home.a.page;
  await home.arrange({ action: 'expansion', coins: 400 });
  await home.arrange({ action: 'furniture', coins: 400 });
  await a.reload();
  await ready(a);
  await a.getByRole('button', { name: 'Rooms', exact: true }).click();
  await a.getByRole('button', { name: 'Enter Kitchen (Kitchen 1)', exact: true }).click();
  await a.getByRole('button', { name: 'Shop', exact: true }).click();
  await a
    .getByRole('listitem')
    .filter({ hasText: 'Grey cosy sofa' })
    .getByRole('button', { name: 'Buy', exact: true })
    .click();
  await expect(a.getByRole('listitem').filter({ hasText: 'Grey cosy sofa' })).toContainText(
    'own 1',
  );
  await a.getByRole('button', { name: 'Room', exact: true }).click();
  await a.getByRole('button', { name: 'Edit room' }).click();
  await a.getByRole('button', { name: 'Inventory', exact: true }).click();
  await a.getByRole('button', { name: /^Grey cosy sofa/ }).click();
  for (let turn = 0; turn < 3; turn++)
    await a.getByRole('button', { name: 'Rotate', exact: true }).click();
  await a.getByRole('button', { name: 'Flip', exact: true }).click();
  const point = await canvasTile(a, { x: 3, y: 8 });
  await a.mouse.click(point.x, point.y);
  await a.getByRole('button', { name: 'Place item', exact: true }).click();
  await expect
    .poll(async () => (await home.state()).items.find((item) => item.item_key === 'sofa_cozy_grey'))
    .toMatchObject({ rotation: 270, flipped: true, placement_version: 1 });
  await a.getByRole('button', { name: 'Done', exact: true }).click();
  await savedCopy(a, 5);
  await expect.poll(async () => (await readSavedSnapshot(a))?.v).toBe(3);
  // Snapshot writes are debounced: item count alone also matches the earlier, stored sofa.
  await expect
    .poll(async () =>
      (await readSavedSnapshot(a))?.items.find((item) => item.item_key === 'sofa_cozy_grey'),
    )
    .toMatchObject({ rotation: 270, flipped: true, placement_version: 1 });
  const snap = await readSavedSnapshot(a);
  const pose = snap!.items.find((item) => item.item_key === 'sofa_cozy_grey')!;
  expect(pose).toMatchObject({ rotation: 270, flipped: true, placement_version: 1 });
  expect(snap!.room).toMatchObject({
    furniture_contract_version: 2,
    furniture_rotation_enabled: true,
  });
  expect(
    await a.evaluate(async () =>
      Boolean(await caches.match('/assets/rooms/facings.png', { ignoreSearch: true })),
    ),
  ).toBe(true);
  expect(
    await a.evaluate(async () =>
      Boolean(await caches.match('/assets/audio/rotate-ratchet.wav', { ignoreSearch: true })),
    ),
  ).toBe(true);
  const writes: string[] = [];
  a.on('request', (request) => {
    if (
      request.url().includes('/rest/v1/') &&
      ['POST', 'PATCH', 'PUT', 'DELETE'].includes(request.method())
    )
      writes.push(request.url());
  });
  await a.waitForLoadState('networkidle');
  // This journey checks an offline launch from the saved copy. Close the live
  // document before cutting transport; WebKit can report aborted background
  // metadata reads as page errors during that cut. Other offline journeys keep
  // testing loss/recovery of transport while the application is open.
  await a.goto('about:blank');
  await home.a.context.setOffline(true);
  await a.goto('/');
  await ready(a);
  await expect(
    a.getByRole('status').filter({ hasText: /Showing your last saved copy/ }),
  ).toBeVisible();
  await expect(a.getByRole('button', { name: 'Edit room' })).toBeDisabled();
  expect((await readSavedSnapshot(a))?.items.find((item) => item.id === pose.id)).toEqual(pose);
  expect(writes).toEqual([]);
  await test
    .info()
    .attach('offline-rotated-sofa', { body: await a.screenshot(), contentType: 'image/png' });
});
