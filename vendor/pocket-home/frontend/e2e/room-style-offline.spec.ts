import type { Page } from '@playwright/test';
import { test, expect, ready } from './helpers';
import { readSavedSnapshot, savedCopy } from './offline-helpers';
import { bothOnline, roomsUnlocked } from './settled';

test.use({
  arrivalNotifications: false,
  baseURL: process.env.POCKET_E2E_PRODUCTION_URL,
  debugOverlay: false,
});

async function enter(page: Page, name: string, shop = false) {
  await page.getByRole('button', { name: shop ? 'Change room' : 'Rooms', exact: true }).click();
  await page.getByRole('button', { name: new RegExp(`^Enter ${name} \\(`) }).click();
}
async function look(page: Page, name: string) {
  await page.getByRole('button', { name: 'Shop', exact: true }).click();
  await page.getByRole('tab', { name: 'Walls', exact: true }).click();
  await page.getByRole('button', { name: `Preview ${name}`, exact: true }).click();
  await page.getByRole('button', { name: 'Apply style', exact: true }).click();
  await expect(page.getByRole('button', { name: 'Apply style', exact: true })).toBeHidden();
  await page.getByRole('button', { name: 'Room', exact: true }).click();
}
async function capture(page: Page, name: string) {
  await page.evaluate(async () => {
    await Promise.all(
      document
        .querySelector('[data-testid="room-canvas-host"]')
        ?.getAnimations()
        .map((animation) => animation.finished.catch(() => undefined)) ?? [],
    );
  });
  await expect(page.locator('.coin-gain')).toBeHidden();
  await test.info().attach(name, { body: await page.screenshot(), contentType: 'image/png' });
}

test('v5 cold-starts each confirmed room offline, excludes drafts and catches up without following the partner', async ({
  home,
}) => {
  const a = home.a.page,
    b = home.b.page;
  await bothOnline(a, b);
  await home.arrange({ action: 'expansion', coins: 2000 });
  await roomsUnlocked(a);
  await roomsUnlocked(b);
  await look(a, 'Fresh Mint');
  await enter(a, 'Kitchen');
  await look(a, 'Woodland');
  await enter(a, 'Bedroom');
  await look(a, 'Cool Tiles');
  await savedCopy(a);
  await expect
    .poll(async () => {
      const snap = await readSavedSnapshot(a);
      return (
        snap?.v === 5 &&
        snap.areaContext.areas.some(
          (area) =>
            area.template_key === 'bedroom' &&
            area.wall_key === 'wall_mint' &&
            area.floor_key === 'floor_teal' &&
            area.theme_revision === 1,
        )
      );
    })
    .toBe(true);
  const confirmed = (await readSavedSnapshot(a))!;
  expect(confirmed.areaContext.areas.every((area) => Number.isInteger(area.theme_revision))).toBe(
    true,
  );
  await a.getByRole('button', { name: 'Shop', exact: true }).click();
  await a.getByRole('tab', { name: 'Walls', exact: true }).click();
  await a.getByRole('button', { name: 'Preview Warm Sunshine', exact: true }).click();
  await a.getByRole('button', { name: 'Try in room', exact: true }).click();
  // The persisted copy must continue to contain confirmed styles during preview.
  expect((await readSavedSnapshot(a))?.areaContext.areas).toEqual(confirmed.areaContext.areas);
  await home.a.pauseRealtime();
  await expect(a.getByText(/ is online$/)).toHaveCount(0);
  await a.waitForLoadState('networkidle');
  const writes: string[] = [];
  const onRequest = (request: import('@playwright/test').Request) => {
    if (
      new URL(request.url()).pathname.startsWith('/rest/v1/') &&
      ['POST', 'PATCH', 'DELETE', 'PUT'].includes(request.method())
    )
      writes.push(request.url());
  };
  a.on('request', onRequest);
  await home.a.context.setOffline(true);
  await expect(a.getByRole('region', { name: 'Style preview' })).toBeHidden();
  await a.reload();
  await expect(
    a.getByRole('status').filter({ hasText: /Showing your last saved copy/ }),
  ).toBeVisible({ timeout: 25000 });
  await ready(a);
  await expect(a.getByLabel('Current room', { exact: true })).toHaveText('Bedroom');
  await expect(a.getByRole('button', { name: 'Edit room' })).toBeDisabled();
  await capture(a, 'offline-bedroom-phone');
  await a.getByRole('button', { name: 'Rooms', exact: true }).click();
  await expect(a.getByRole('button', { name: 'Go there', exact: true })).toHaveCount(0);
  await expect(a.getByRole('button', { name: 'Add a room', exact: true })).toBeDisabled();
  await capture(a, 'offline-confirmed-room-cards');
  await a.getByRole('button', { name: /^Enter Kitchen \(/ }).click();
  await capture(a, 'offline-kitchen-phone');
  await a.getByRole('button', { name: 'Shop', exact: true }).click();
  await a.getByRole('tab', { name: 'Walls', exact: true }).click();
  await expect(a.getByRole('heading', { name: 'Walls for: Kitchen' })).toBeVisible();
  await expect(a.getByRole('button', { name: 'Preview Fresh Mint', exact: true })).toBeDisabled();
  await expect(a.getByRole('button', { name: 'In use', exact: true })).toBeDisabled();
  await capture(a, 'offline-shop-read-only');
  await a.getByRole('button', { name: 'Room', exact: true }).click();
  expect(writes).toEqual([]);
  a.off('request', onRequest);
  await enter(b, 'Kitchen');
  await look(b, 'Fresh Mint');
  home.a.resumeRealtime();
  await home.a.context.setOffline(false);
  await expect(
    a.getByRole('status').filter({ hasText: /Showing your last saved copy/ }),
  ).toBeHidden({ timeout: 30000 });
  await expect(a.getByRole('button', { name: 'Edit room' })).toBeEnabled();
  await expect(a.getByLabel('Current room', { exact: true })).toHaveText('Kitchen');
  await expect
    .poll(async () =>
      (await readSavedSnapshot(a))?.areaContext.areas.find(
        (area) => area.template_key === 'kitchen',
      ),
    )
    .toMatchObject({ wall_key: 'wall_mint', floor_key: 'floor_grey', theme_revision: 2 });
  await capture(a, 'reconnected-kitchen-latest');
  await enter(a, 'Bedroom');
  await expect
    .poll(async () => (await readSavedSnapshot(a))?.areaContext.activeAreaId)
    .toBe(confirmed.areaContext.activeAreaId);
  expect(
    (await readSavedSnapshot(a))?.areaContext.areas.find((area) => area.template_key === 'bedroom'),
  ).toEqual(confirmed.areaContext.areas.find((area) => area.template_key === 'bedroom'));
});
