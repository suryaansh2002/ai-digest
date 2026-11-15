import { test, expect, ready, type Home } from './helpers';
import { avatarStill } from './settled';
import type { Page } from '@playwright/test';

test.use({ debugOverlay: false });
const debug = (page: Page) =>
  page.evaluate(() => {
    const state = window.__roomScene?.debugState();
    return state
      ? {
          mine: state.mine,
          wallKey: state.wallKey,
          floorKey: state.floorKey,
          tileCount: state.tileCount,
          areaId: state.areaId,
        }
      : null;
  });

async function chooseLook(page: Page, name: string) {
  await page.getByRole('button', { name: 'Shop', exact: true }).click();
  await page.getByRole('tab', { name: 'Walls', exact: true }).click();
  await page.getByRole('button', { name: `Preview ${name}`, exact: true }).click();
}
async function enter(page: Page, name: string, shop = false) {
  await page.getByRole('button', { name: shop ? 'Change room' : 'Rooms', exact: true }).click();
  await page.getByRole('button', { name: new RegExp(`^Enter ${name} \\(`) }).click();
}
async function capture(page: Page, name: string) {
  await expect(page.locator('.coin-gain')).toBeHidden();
  await test.info().attach(name, { body: await page.screenshot(), contentType: 'image/png' });
}
const saved = async (home: Home, template = 'living_room') =>
  (await home.state()).areas.find((area) => area.template_key === template)!;

test('private style previews apply per room, copy safely and reuse one canvas', async ({
  home,
}) => {
  const a = home.a.page,
    b = home.b.page;
  await home.arrange({ action: 'expansion', coins: 2000 });
  await expect
    .poll(async () => a.evaluate(() => window.__pocket.areas.getState().expansionEnabled))
    .toBe(true);
  await a.evaluate(() =>
    document.querySelector('canvas')!.setAttribute('data-style-origin', 'kept'),
  );
  const initial = await home.state();
  await chooseLook(a, 'Fresh Mint');
  await expect(a.getByRole('button', { name: 'Try in room', exact: true })).toBeInViewport();
  await expect(a.getByRole('button', { name: 'Apply style', exact: true })).toBeInViewport();
  await expect(
    a.getByRole('heading', { name: 'Walls for: Living room', exact: true }),
  ).toBeInViewport();
  await expect(a.getByRole('button', { name: 'Change room', exact: true })).toBeInViewport();
  await capture(a, 'style-shop-phone');
  // Sample the baseline once the avatar has stopped: it may still be finishing its arrival walk, and that is
  // not input leaking through.
  await avatarStill(a);
  const before = (await debug(a))!.mine;
  await a.keyboard.down('d');
  await a.evaluate(
    () =>
      new Promise<void>((resolve) => {
        let frames = 0;
        const next = () => (++frames === 8 ? resolve() : requestAnimationFrame(next));
        requestAnimationFrame(next);
      }),
  );
  await a.keyboard.up('d');
  const hidden = (await debug(a))!.mine;
  expect(hidden.x).toBe(before.x);
  expect(hidden.y).toBe(before.y);
  await a.getByRole('button', { name: 'Try in room', exact: true }).click();
  await expect(a.locator('canvas')).toBeVisible();
  await expect.poll(async () => (await debug(a))?.wallKey).toBe('wall_mint');
  await expect.poll(async () => (await debug(a))?.floorKey).toBe('floor_grey');
  await expect(a.locator('canvas')).toHaveCount(1);
  await expect(a.locator('canvas')).toHaveAttribute('data-style-origin', 'kept');
  expect((await debug(a))?.tileCount).toBe(192);
  expect((await saved(home)).theme_revision).toBe(0);
  expect((await debug(b))?.wallKey).toBe('wall_default');
  await capture(a, 'style-private-room-phone');
  await a.getByRole('button', { name: 'Apply style', exact: true }).click();
  await expect(a.getByRole('region', { name: 'Style preview' })).toBeHidden();
  await expect.poll(async () => (await debug(b))?.wallKey).toBe('wall_mint');
  await expect.poll(async () => (await saved(home)).theme_revision).toBe(1);
  await capture(a, 'style-applied-room-phone');
  await a.getByRole('button', { name: 'Shop', exact: true }).click();
  await a.getByRole('tab', { name: 'Walls', exact: true }).click();
  await enter(a, 'Kitchen', true);
  await expect(a.getByRole('heading', { name: 'Walls for: Kitchen' })).toBeVisible();
  await a.getByLabel('Copy style from', { exact: true }).selectOption((await saved(home)).id);
  expect((await saved(home, 'kitchen')).theme_revision).toBe(0);
  await a.getByRole('button', { name: 'Try in room', exact: true }).click();
  await expect.poll(async () => (await debug(a))?.floorKey).toBe('floor_grey');
  await a.getByRole('button', { name: 'Cancel', exact: true }).click();
  await expect.poll(async () => (await debug(a))?.wallKey).toBe('wall_default');
  await chooseLook(a, 'Woodland');
  await a.getByRole('button', { name: 'Try in room', exact: true }).click();
  await a.getByRole('button', { name: 'Apply style', exact: true }).click();
  await expect.poll(async () => (await saved(home, 'kitchen')).wall_key).toBe('wall_wood');
  expect((await debug(b))?.wallKey).toBe('wall_mint');
  expect((await debug(b))?.areaId).toBe((await saved(home)).id);
  await capture(a, 'style-kitchen-independent-phone');
  const after = await home.state();
  expect(after.rooms[0].coins).toBe(2000);
  expect(after.items).toEqual(initial.items);
  expect(after.areas.map(({ id, name, template_key }) => ({ id, name, template_key }))).toEqual(
    initial.areas.map(({ id, name, template_key }) => ({ id, name, template_key })),
  );
  await a.setViewportSize({ width: 320, height: 568 });
  await chooseLook(a, 'Cool Tiles');
  await a.getByRole('button', { name: 'Try in room', exact: true }).click();
  await expect(a.getByRole('button', { name: 'Apply style', exact: true })).toBeInViewport();
  await expect(a.getByRole('button', { name: 'Cancel', exact: true })).toBeInViewport();
  expect(await a.evaluate(() => document.documentElement.scrollWidth <= window.innerWidth)).toBe(
    true,
  );
  await capture(a, 'style-preview-small-phone');
  await a.getByRole('button', { name: 'Cancel', exact: true }).click();
  await a.setViewportSize({ width: 1280, height: 800 });
  await chooseLook(a, 'Fresh Mint');
  await capture(a, 'style-shop-desktop');
});

test('partner changes pause previews; cancellation and explicit review use the latest style', async ({
  home,
}) => {
  const a = home.a.page,
    b = home.b.page;
  await chooseLook(a, 'Fresh Mint');
  await a.getByRole('button', { name: 'Try in room', exact: true }).click();
  await chooseLook(b, 'Woodland');
  await b.getByRole('button', { name: 'Apply style', exact: true }).click();
  await expect(a.getByRole('button', { name: 'Review my preview', exact: true })).toBeVisible();
  await expect.poll(async () => (await debug(a))?.wallKey).toBe('wall_wood');
  await capture(a, 'style-partner-conflict-phone');
  await a.getByRole('button', { name: 'Cancel', exact: true }).click();
  expect((await debug(a))?.wallKey).toBe('wall_wood');
  await chooseLook(a, 'Fresh Mint');
  await a.getByRole('button', { name: 'Try in room', exact: true }).click();
  await b.getByRole('button', { name: 'Preview Warm Sunshine', exact: true }).click();
  await b.getByRole('button', { name: 'Apply style', exact: true }).click();
  await expect(a.getByRole('button', { name: 'Review my preview', exact: true })).toBeVisible();
  await a.getByRole('button', { name: 'Review my preview', exact: true }).click();
  await expect.poll(async () => (await debug(a))?.wallKey).toBe('wall_mint');
  await a.getByRole('button', { name: 'Apply style', exact: true }).click();
  await expect.poll(async () => (await saved(home)).theme_revision).toBe(3);
  await expect.poll(async () => (await debug(b))?.wallKey).toBe('wall_mint');
});

test('failed saves stay private and leaving or going offline discards the preview', async ({
  home,
}) => {
  const a = home.a.page;
  await chooseLook(a, 'Cool Tiles');
  await a.route('**/rest/v1/rpc/set_area_theme', (route) =>
    route.fulfill({
      status: 503,
      contentType: 'application/json',
      body: JSON.stringify({ message: 'Temporary test interruption' }),
    }),
  );
  await a.getByRole('button', { name: 'Apply style', exact: true }).click();
  await expect(a.getByRole('alert')).toHaveText(/Couldn't confirm the style/);
  expect((await saved(home)).theme_revision).toBe(0);
  await capture(a, 'style-save-error-phone');
  await a.getByRole('button', { name: 'Try in room', exact: true }).click();
  await a.getByRole('button', { name: 'Feed', exact: true }).click();
  await a.getByRole('button', { name: 'Room', exact: true }).click();
  await ready(a);
  await expect(a.getByRole('region', { name: 'Style preview' })).toBeHidden();
  await expect.poll(async () => (await debug(a))?.wallKey).toBe('wall_default');
  await chooseLook(a, 'Fresh Mint');
  await a.getByRole('button', { name: 'Try in room', exact: true }).click();
  await home.a.context.setOffline(true);
  await expect(a.getByRole('region', { name: 'Style preview' })).toBeHidden();
  await expect.poll(async () => (await debug(a))?.wallKey).toBe('wall_default');
  await home.a.context.setOffline(false);
});
