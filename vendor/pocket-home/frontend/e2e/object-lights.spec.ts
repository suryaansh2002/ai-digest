import { test, expect, ready, itemsOf, signUp } from './helpers';
import { canvasTile } from './offline-helpers';
import { captureObjectReview } from './object-review-capture';
import { readSavedSnapshot } from './offline-helpers';
import type { ObjectSnapshot } from '../src/data/offline';
import type { Page } from '@playwright/test';

test.use({ debugOverlay: false, hasTouch: true });
const scene = (page: Page) => page.evaluate(() => window.__roomScene!.debugState()!);
const enter = async (page: Page, name: string) => {
  await page.getByRole('button', { name: 'Rooms', exact: true }).click();
  await page.getByRole('button', { name: new RegExp(`^Enter ${name} \\(`) }).click();
};
test.describe('shared lights', () => {
  test.beforeEach(async ({ home }) => {
    await home.arrange({ action: 'lights', coins: 2000 });
    for (const actor of [home.a, home.b]) {
      await actor.page.reload();
      await ready(actor.page);
    }
    await expect.poll(async () => (await scene(home.a.page)).objects?.count).toBe(7);
    await expect.poll(async () => (await scene(home.b.page)).objects?.count).toBe(7);
  });

  test('all six lamps and fireplace share confirmed state, survive reload and render on phone/landscape', async ({
    home,
  }, info) => {
    const a = home.a.page,
      b = home.b.page;
    await captureObjectReview(a, info, 'all-off-phone');
    await a.getByRole('button', { name: 'Interact', exact: true }).click();
    for (const name of [
      'Cream lamp',
      'Blue lamp',
      'Dining tripod lamp',
      'Cream reading lamp',
      'Compact reading lamp',
      'Wide-shade floor lamp',
      'Brick fireplace',
    ]) {
      await a.getByRole('button', { name: `Turn on ${name}`, exact: true }).click();
      await expect(a.getByRole('button', { name: `Turn off ${name}`, exact: true })).toBeEnabled();
    }
    await expect.poll(async () => (await itemsOf(b)).filter((x) => x.is_on).length).toBe(7);
    await expect
      .poll(async () => (await scene(a)).objects?.items.every((x) => x.alpha === 1))
      .toBe(true);
    await captureObjectReview(a, info, 'interact-phone');
    await a.locator('[data-sheet-close]').click();
    await captureObjectReview(a, info, 'all-on-phone');
    await a.reload();
    await ready(a);
    await expect
      .poll(async () => (await scene(a)).objects?.items.filter((x) => x.on).length)
      .toBe(7);
    await a.setViewportSize({ width: 844, height: 390 });
    await captureObjectReview(a, info, 'all-on-landscape');
    expect((await home.state()).rooms[0].coins).toBe(2000);
  });

  test('object actions preserve a seated partner, leave movement usable, and respect Edit/reduced motion', async ({
    home,
  }, info) => {
    const a = home.a.page;
    await expect.poll(async () => (await scene(a)).furniture.ready).toBe(true);
    await a.getByRole('button', { name: 'Interact', exact: true }).click();
    await a.getByRole('button', { name: /Sit.*Little sofa/ }).click();
    await expect.poll(async () => (await scene(a)).mine.furniture?.phase).toBe('hold');
    await a.getByRole('button', { name: 'Rooms', exact: true }).click();
    await a.getByRole('button', { name: 'Use objects in this room' }).click();
    await a.getByRole('button', { name: 'Turn on Cream lamp', exact: true }).click();
    await expect(a.getByRole('button', { name: 'Turn off Cream lamp', exact: true })).toBeEnabled();
    expect((await scene(a)).mine.furniture?.phase).toBe('hold');
    await a.locator('[data-sheet-close]').click();
    const blue = (await itemsOf(a)).find((x) => x.item_key === 'lamp_blue')!;
    const point = await a.evaluate((id) => {
      const s = window.__roomScene!.debugState()!;
      const p = s.objects!.items.find((x) => x.id === id)!;
      return s.worldToScreen(p.x, p.y);
    }, blue.id);
    await a.touchscreen.tap(point.x, point.y);
    await expect
      .poll(async () => (await itemsOf(a)).find((x) => x.id === blue.id)?.is_on)
      .toBe(true);
    expect((await scene(a)).mine.furniture?.phase).toBe('hold');
    await captureObjectReview(a, info, 'seated-switch');
    const floor = await canvasTile(a, { x: 12, y: 10 });
    await a.touchscreen.tap(floor.x, floor.y);
    await expect.poll(async () => (await scene(a)).mine.furniture).toBeNull();
    await expect.poll(async () => Math.abs((await scene(a)).mine.x - 200)).toBeLessThan(1);
    const box = await a.locator('canvas').boundingBox();
    await a.getByRole('button', { name: 'Edit room', exact: true }).click();
    expect(await a.locator('canvas').boundingBox()).toEqual(box);
    await a.touchscreen.tap(point.x, point.y);
    expect((await itemsOf(a)).find((x) => x.id === blue.id)?.state_version).toBe(1);
    await a.getByRole('button', { name: 'Done', exact: true }).click();
    await a.emulateMedia({ reducedMotion: 'reduce' });
    await expect.poll(async () => (await scene(a)).objects?.reduced).toBe(true);
    await a.setViewportSize({ width: 320, height: 568 });
    await a.getByRole('button', { name: 'Interact', exact: true }).click();
    const buttons = await a
      .getByRole('dialog')
      .locator('button:visible')
      .evaluateAll((nodes) =>
        nodes.map((n) => ({
          width: n.getBoundingClientRect().width,
          height: n.getBoundingClientRect().height,
        })),
      );
    expect(buttons.every((x) => x.width >= 44 && x.height >= 44)).toBe(true);
    await captureObjectReview(a, info, 'small-phone-reduced');
  });

  test('late switches cannot leak rooms; flip/store update effects and outsider JWT writes fail', async ({
    home,
  }) => {
    const a = home.a.page;
    let release: () => void = () => {};
    const delayed = new Promise<void>((done) => {
      release = done;
    });
    let complete: () => void = () => {};
    const fulfilled = new Promise<void>((done) => {
      complete = done;
    });
    await a.route('**/rest/v1/rpc/set_item_state', async (route) => {
      const response = await route.fetch();
      await delayed;
      await route.fulfill({ response });
      complete();
    });
    await a.getByRole('button', { name: 'Interact', exact: true }).click();
    await a.getByRole('button', { name: 'Turn on Blue lamp', exact: true }).click();
    await a.locator('[data-sheet-close]').click();
    await enter(a, 'Kitchen');
    await expect.poll(async () => (await scene(a)).objects?.count).toBe(0);
    release();
    await fulfilled;
    await a.unroute('**/rest/v1/rpc/set_item_state');
    await enter(a, 'Living room');
    await expect
      .poll(async () => (await itemsOf(a)).find((x) => x.item_key === 'lamp_blue')?.is_on)
      .toBe(true);
    const blue = (await itemsOf(a)).find((x) => x.item_key === 'lamp_blue')!;
    const before = (await scene(a)).objects!.items.find((x) => x.id === blue.id)!.x;
    await a.evaluate(async (item) => {
      const { error } = await window.__pocket.supabase.rpc('set_item_placement_v2', {
        p_room: item.room_id,
        p_item: item.id,
        p_area: item.area_id,
        p_is_placed: true,
        p_tile_x: item.tile_x,
        p_tile_y: item.tile_y,
        p_flipped: true,
        p_rotation: 0,
        p_expected_version: item.placement_version,
      });
      if (error) throw error;
    }, blue);
    await expect
      .poll(async () => (await scene(a)).objects?.items.find((x) => x.id === blue.id)?.x)
      .toBe(before - 1);
    const current = (await itemsOf(a)).find((x) => x.id === blue.id)!;
    await a.evaluate(async (item) => {
      const { error } = await window.__pocket.supabase.rpc('set_item_placement_v2', {
        p_room: item.room_id,
        p_item: item.id,
        p_area: null,
        p_is_placed: false,
        p_tile_x: null,
        p_tile_y: null,
        p_flipped: false,
        p_rotation: 0,
        p_expected_version: item.placement_version,
      });
      if (error) throw error;
    }, current);
    await expect.poll(async () => (await scene(a)).objects?.count).toBe(6);
    await expect
      .poll(async () => (await itemsOf(a)).find((x) => x.id === blue.id)?.is_on)
      .toBe(false);
    await signUp(home.c);
    const denied = await home.c.page.evaluate(
      async (item) =>
        (
          await window.__pocket.supabase.rpc('set_item_state', {
            p_room: item.room_id,
            p_item: item.id,
            p_is_on: true,
            p_media_key: null,
            p_expected_state_version: 0,
            p_expected_placement_version: 0,
          })
        ).error?.message,
      blue,
    );
    expect(denied).toContain('not a member');
  });
});

test.describe('production saved lights', () => {
  test.use({ baseURL: process.env.POCKET_E2E_PRODUCTION_URL, debugOverlay: false, hasTouch: true });
  test('production v5 cold-start shows confirmed lamps offline, disables writes and reconnects', async ({
    home,
  }, info) => {
    const a = home.a.page;
    await home.arrange({ action: 'lights', coins: 2000 });
    for (const actor of [home.a, home.b]) {
      await actor.page.reload();
      await ready(actor.page);
    }
    await a.getByRole('button', { name: 'Interact', exact: true }).click();
    await a.getByRole('button', { name: 'Turn on Cream lamp', exact: true }).click();
    await expect(a.getByRole('button', { name: 'Turn off Cream lamp', exact: true })).toBeEnabled();
    await a.locator('[data-sheet-close]').click();
    await expect
      .poll(async () => {
        const snap = (await readSavedSnapshot(a)) as unknown as ObjectSnapshot | null;
        return snap?.v === 5 && snap.items.some((x) => x.item_key === 'lamp_cream' && x.is_on);
      })
      .toBe(true);
    await home.a.pauseRealtime();
    await a.waitForLoadState('networkidle');
    await home.a.context.setOffline(true);
    await a.reload();
    await expect(
      a.getByRole('status').filter({ hasText: /Showing your last saved copy/ }),
    ).toBeVisible({ timeout: 25000 });
    await ready(a);
    await a.getByRole('button', { name: 'Interact', exact: true }).click();
    await expect(
      a.getByRole('button', { name: 'Turn off Cream lamp', exact: true }),
    ).toBeDisabled();
    await expect(a.getByText('ON', { exact: true })).toBeVisible();
    await captureObjectReview(a, info, 'offline-saved-lamp');
    await home.a.context.setOffline(false);
    home.a.resumeRealtime();
    await a.reload();
    await ready(a);
    await a.getByRole('button', { name: 'Interact', exact: true }).click();
    await expect(a.getByRole('button', { name: 'Turn off Cream lamp', exact: true })).toBeEnabled();
  });
});
