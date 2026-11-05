import { expect, test, type Page } from '@playwright/test';

async function frames(page: Page, count = 20) {
  const start = await page.evaluate(() => window.movementProof.state().frames);
  await expect
    .poll(() => page.evaluate(() => window.movementProof.state().frames))
    .toBeGreaterThanOrEqual(start + count);
}
test('all approved native views and a same-item/same-key ghost turn use real pixels and new footprints', async ({
  page,
}, info) => {
  const errors: string[] = [];
  page.on('pageerror', (error) => errors.push(error.message));
  await page.goto('/art-e2e/rotations.html');
  await expect(page.locator('#status')).toContainText('Ready:');
  const initial = await page.evaluate(() => window.rotationProof.snapshot());
  expect(initial.images).toHaveLength(18);
  expect(initial.images.every((image) => image.angle === 0)).toBe(true);
  await page.evaluate(() => window.rotationProof.turn(90, true));
  const turned = await page.evaluate(() => window.rotationProof.snapshot());
  const focus = turned.images.find((image) => image.id === 'focus')!;
  const ghost = turned.images.find((image) => image.id === 'ghost')!;
  for (const image of [focus, ghost])
    expect(image).toMatchObject({
      texture: 'furniture_facings',
      frame: 'item_sofa_cozy_rose@90',
      width: 32,
      height: 48,
      flip: true,
      angle: 0,
    });
  expect(focus).toMatchObject({ x: 96, y: 288, depth: 288 });
  expect(turned.selection).toEqual({ x: 96, y: 240, w: 32, h: 48 });
  await page.screenshot({ path: info.outputPath('native-sofa-views.png'), fullPage: true });
  await page.evaluate(() => window.rotationProof.turn(180, false));
  expect(
    (await page.evaluate(() => window.rotationProof.snapshot())).images.find(
      (image) => image.id === 'focus',
    ),
  ).toMatchObject({ width: 48, height: 32, y: 272, depth: 272, flip: false });
  expect(errors).toEqual([]);
});

test.describe('real scene walking and quiet cases', () => {
  let errors: string[];
  test.beforeEach(async ({ page }) => {
    errors = [];
    page.on('pageerror', (error) => errors.push(error.message));
    page.on('request', (request) => {
      // Phaser decodes fetched images through same-origin blob URLs.
      const url = new URL(request.url());
      if (url.protocol !== 'data:' && url.origin !== 'http://127.0.0.1:4179')
        errors.push(`Unexpected request: ${request.url()}`);
    });
    await page.goto('/art-e2e/movement.html');
    await expect(page.locator('#status')).toContainText('Ready:');
  });
  test.afterEach(() => expect(errors).toEqual([]));
  test('only opted-in local distance requests steps; muting, zero volume, editing and menus stay quiet', async ({
    page,
  }) => {
    await page.keyboard.down('ArrowRight');
    await expect
      .poll(() => page.evaluate(() => window.movementProof.state().x))
      .toBeGreaterThan(122);
    await page.keyboard.up('ArrowRight');
    expect(await page.evaluate(() => window.movementProof.state().steps)).toBe(0);
    await page.evaluate(() => window.movementProof.preferences(true, true));
    await page.context().setOffline(true);
    await page.keyboard.down('ArrowLeft');
    await expect
      .poll(() => page.evaluate(() => window.movementProof.state().steps))
      .toBeGreaterThan(0);
    await page.keyboard.up('ArrowLeft');
    await page.context().setOffline(false);
    for (const mode of ['muted', 'zero', 'editing', 'menu'] as const) {
      await page.evaluate((mode) => {
        window.movementProof.preferences(mode !== 'muted', true, mode === 'zero' ? 0 : 0.3);
        window.movementProof.editing(mode === 'editing');
        window.movementProof.menu(mode === 'menu');
      }, mode);
      const start = await page.evaluate(() => window.movementProof.state());
      await page.keyboard.down('ArrowRight');
      await frames(page);
      await page.keyboard.up('ArrowRight');
      expect(await page.evaluate(() => window.movementProof.state().steps)).toBe(start.steps);
    }
  });
  test('blocked keyboard movement and furniture-induced corrections do not request extra footsteps', async ({
    page,
  }) => {
    await page.evaluate(() => window.movementProof.preferences(true, true));
    await page.keyboard.down('ArrowUp');
    await expect.poll(() => page.evaluate(() => window.movementProof.state().y)).toBeLessThan(49);
    await expect.poll(() => page.evaluate(() => window.movementProof.state().anim)).toBe('idle');
    const start = await page.evaluate(() => window.movementProof.state());
    await frames(page);
    expect(await page.evaluate(() => window.movementProof.state().steps)).toBe(start.steps);
    await page.keyboard.up('ArrowUp');
    await page.evaluate(() => {
      const state = window.movementProof.state();
      window.movementProof.block(Math.floor(state.x / 16), 3, 90);
    });
    const corrected = await page.evaluate(() => window.movementProof.state());
    await frames(page);
    expect(await page.evaluate(() => window.movementProof.state().steps)).toBe(corrected.steps);
  });
  test('a rotated blocker updates walking tiles and cancels a route whose middle became blocked', async ({
    page,
  }) => {
    const goal = await page.evaluate(() => window.movementProof.point(12, 7));
    await page.mouse.click(goal.x, goal.y);
    await page.evaluate(() => window.movementProof.block(10, 6, 90));
    const start = await page.evaluate(() => window.movementProof.state());
    await frames(page);
    expect(await page.evaluate(() => window.movementProof.state().x)).toBe(start.x);
    expect(await page.evaluate(() => window.movementProof.walkable(10, 8))).toBe(false);
    expect(await page.evaluate(() => window.movementProof.walkable(12, 6))).toBe(true);
    expect(await page.evaluate(() => window.movementProof.refreshHiddenDrag())).toBe(true);
  });
  test('scene disposal is idempotent and stops future walking/step work', async ({ page }) => {
    await page.evaluate(() => window.movementProof.preferences(true, true));
    await page.keyboard.down('ArrowRight');
    await expect
      .poll(() => page.evaluate(() => window.movementProof.state().steps))
      .toBeGreaterThan(0);
    await page.evaluate(() => window.movementProof.dispose());
    const start = await page.evaluate(() => window.movementProof.state());
    await frames(page);
    await page.keyboard.up('ArrowRight');
    expect(await page.evaluate(() => window.movementProof.state().steps)).toBe(start.steps);
    expect(await page.evaluate(() => window.movementProof.state().x)).toBe(start.x);
  });
});
