import { test, expect, ready } from './helpers';
import { savedCopy, readSavedSnapshot, canvasTile, openSavedOffline } from './offline-helpers';
import { CATALOG_BY_KEY } from '../src/game/catalog';
import art from '../src/game/roomArt.generated.json' with { type: 'json' };

test.use({ baseURL: process.env.POCKET_E2E_PRODUCTION_URL, debugOverlay: false });

test('new floor, wall and rug artwork survives a production offline reload without writes', async ({
  home,
}) => {
  test.setTimeout(150_000);
  const a = home.a.page,
    b = home.b.page;
  let stage = 'fixture setup';
  a.on('pageerror', (error) =>
    test
      .info()
      .annotations.push({ type: 'offline-stage', description: `${stage}: ${error.message}` }),
  );
  expect(await a.evaluate(() => '__pocket' in window || '__roomScene' in window)).toBe(false);
  await home.arrange({ action: 'expansion', coins: 400 });
  await expect.poll(async () => (await home.state()).rooms[0].area_expansion_enabled).toBe(true);
  // Wait for actual client readiness rather than reloading during the
  // administered expansion's asynchronous metadata refresh.
  stage = 'live artwork edits';
  await a.getByRole('button', { name: 'Rooms', exact: true }).click();
  await expect(
    a.getByRole('button', { name: 'Enter Kitchen (Kitchen 1)', exact: true }),
  ).toBeEnabled();
  await a.getByRole('button', { name: 'Enter Kitchen (Kitchen 1)', exact: true }).click();
  const pieces = [
    { key: 'kitchen_fridge', x: 1, y: 6 },
    { key: 'kitchen_cupboard', x: 6, y: 1 },
    { key: 'bathroom_mat', x: 1, y: 6 },
  ];
  for (const piece of pieces) {
    const entry = CATALOG_BY_KEY[piece.key];
    await a.getByRole('button', { name: 'Shop', exact: true }).click();
    await a
      .getByRole('tab', { name: entry.kind === 'furniture' ? 'Furniture' : 'Decor', exact: true })
      .click();
    const card = a.getByRole('listitem').filter({ has: a.getByText(entry.name, { exact: true }) });
    await card.getByRole('button', { name: 'Buy', exact: true }).click();
    await b.getByRole('button', { name: 'Shop', exact: true }).click();
    await b
      .getByRole('tab', { name: entry.kind === 'furniture' ? 'Furniture' : 'Decor', exact: true })
      .click();
    await expect(
      b
        .getByRole('listitem')
        .filter({ has: b.getByText(entry.name, { exact: true }) })
        .getByText(/own 1/),
    ).toBeVisible();
    await a.getByRole('button', { name: 'Room', exact: true }).click();
    await a.getByRole('button', { name: 'Edit room' }).click();
    await a.getByRole('button', { name: 'Inventory', exact: true }).click();
    await a.getByRole('button', { name: new RegExp(`^${entry.name}\\b`) }).click();
    // Placement centers the footprint on the tapped tile (wide rugs need an offset).
    const spot = await canvasTile(a, {
      x: piece.x + Math.floor((entry.footprint!.w - 1) / 2),
      y: piece.y + Math.floor((entry.footprint!.h - 1) / 2),
    });
    await a.mouse.click(spot.x, spot.y);
    await a.getByRole('button', { name: 'Place item', exact: true }).click();
    await expect
      .poll(async () => (await home.state()).items.find((item) => item.item_key === piece.key))
      .toMatchObject({
        is_placed: true,
        tile_x: piece.x,
        tile_y: piece.y,
      });
    await a.getByRole('button', { name: 'Done', exact: true }).click();
  }
  const expectedCoins =
    400 - pieces.reduce((sum, piece) => sum + CATALOG_BY_KEY[piece.key].price, 0);
  await expect.poll(async () => (await home.state()).rooms[0].coins).toBe(expectedCoins);
  await expect(b.getByText(`🪙 ${expectedCoins}`, { exact: true })).toBeVisible();
  await a.getByRole('button', { name: 'Edit room' }).click();
  const fridgeSpot = await canvasTile(a, { x: 1, y: 7 });
  await a.mouse.click(fridgeSpot.x, fridgeSpot.y);
  await a.getByRole('button', { name: 'Flip', exact: true }).click();
  await expect
    .poll(
      async () =>
        (await home.state()).items.find((item) => item.item_key === 'kitchen_fridge')?.flipped,
    )
    .toBe(true);
  await a.getByRole('button', { name: 'Done', exact: true }).click();
  stage = 'saved-copy reload';
  // Item count alone also matches the earlier unflipped fridge. Establish the
  // exact debounced confirmed copy before asking the service worker to reload.
  await expect
    .poll(
      async () =>
        (await readSavedSnapshot(a))?.items.find((item) => item.item_key === 'kitchen_fridge')
          ?.flipped,
    )
    .toBe(true);
  await savedCopy(a, 7);
  const state = await home.state();
  const kitchen = state.areas.find((area) => area.template_key === 'kitchen')!;
  const ids = state.items
    .filter((item) => pieces.some((piece) => piece.key === item.item_key))
    .map((item) => item.id)
    .sort();
  await expect
    .poll(async () =>
      (await readSavedSnapshot(b))?.items.find((item) => item.item_key === 'kitchen_fridge'),
    )
    .toMatchObject({ flipped: true, area_id: kitchen.id });
  await expect
    .poll(async () => {
      const snapshot = await readSavedSnapshot(a);
      return snapshot?.items
        .filter((item) => ids.includes(item.id))
        .map((item) => ({
          key: item.item_key,
          area: item.area_id,
          placed: item.is_placed,
          flipped: item.flipped,
        }))
        .sort((x, y) => x.key.localeCompare(y.key));
    })
    .toEqual(
      pieces
        .map((piece) => ({
          key: piece.key,
          area: kitchen.id,
          placed: true,
          flipped: piece.key === 'kitchen_fridge',
        }))
        .sort((x, y) => x.key.localeCompare(y.key)),
    );
  const cached = await a.evaluate(async () => {
    const image = await caches.match('/assets/rooms/furniture.png', { ignoreSearch: true });
    const notice = await caches.match('/assets/rooms/NOTICE.txt', { ignoreSearch: true });
    if (!image || !notice) return null;
    const hash = await crypto.subtle.digest('SHA-256', await image.arrayBuffer());
    return {
      hash: Array.from(new Uint8Array(hash), (byte) => byte.toString(16).padStart(2, '0')).join(''),
      notice: await notice.text(),
    };
  });
  expect(cached?.hash).toBe(art.sheet.sha256);
  for (const creator of ['Bitglow', 'Antea', 'FrozenTaurus'])
    expect(cached?.notice).toContain(creator);
  const writes: string[] = [];
  a.on('request', (request) => {
    if (
      new URL(request.url()).pathname.startsWith('/rest/v1/') &&
      ['POST', 'PATCH', 'PUT', 'DELETE'].includes(request.method())
    )
      writes.push(request.url());
  });
  stage = 'offline cold start';
  await openSavedOffline(home.a);
  stage = 'offline assertions';
  await expect(
    a.getByRole('status').filter({ hasText: /Showing your last saved copy/ }),
  ).toBeVisible({ timeout: 25_000 });
  await ready(a);
  await expect(a.getByRole('button', { name: 'Edit room' })).toBeDisabled();
  await expect(a.getByLabel('Current room', { exact: true })).toHaveText('Kitchen');
  expect((await readSavedSnapshot(a))?.areaContext.activeAreaId).toBe(kitchen.id);
  expect((await readSavedSnapshot(a))?.items.filter((item) => ids.includes(item.id))).toHaveLength(
    3,
  );
  await a.evaluate(
    () =>
      new Promise<void>((resolve) =>
        requestAnimationFrame(() => requestAnimationFrame(() => resolve())),
      ),
  );
  await test
    .info()
    .attach('new-art-offline-kitchen', { body: await a.screenshot(), contentType: 'image/png' });
  await a.getByRole('button', { name: 'Shop', exact: true }).click();
  await expect(a.getByRole('button', { name: 'Offline', exact: true }).first()).toBeDisabled();
  expect(writes).toEqual([]);
  stage = 'reconnect';
  home.a.resumeRealtime();
  await home.a.context.setOffline(false);
  await expect(
    a.getByRole('status').filter({ hasText: /Showing your last saved copy/ }),
  ).toBeHidden({ timeout: 30_000 });
  await expect(a.getByRole('button', { name: 'Offline', exact: true })).toHaveCount(0);
  expect((await home.state()).rooms[0].coins).toBe(expectedCoins);
  expect((await home.state()).items).toHaveLength(7);
});
