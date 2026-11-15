import { test, expect, roomOf } from './helpers';
import { canvasTile } from './offline-helpers';
import type { Page } from '@playwright/test';

test.use({ debugOverlay: false });
async function enter(page: Page, name: string) {
  await page.getByRole('button', { name: 'Rooms', exact: true }).click();
  await page.getByRole('button', { name: new RegExp(`^Enter ${name} \\(`) }).click();
}
async function capture(page: Page, name: string) {
  await expect(page.locator('.coin-gain')).toBeHidden();
  await page.evaluate(async () => {
    const host = document.querySelector('[data-testid="room-canvas-host"]');
    await Promise.all(
      host?.getAnimations().map((animation) => animation.finished.catch(() => undefined)) ?? [],
    );
  });
  await expect
    .poll(() =>
      page.evaluate(() => {
        const panel = document.querySelector('[role="dialog"] .pixel-panel');
        if (!panel) return true;
        const clip = panel.getBoundingClientRect();
        return [...panel.querySelectorAll('[data-room-card]')]
          .filter((card) => {
            const rect = card.getBoundingClientRect();
            return (
              rect.bottom > clip.top &&
              rect.top < clip.bottom &&
              rect.bottom > 0 &&
              rect.top < innerHeight
            );
          })
          .every((card) => !!card.querySelector('.room-card-art [style*="background-image"]'));
      }),
    )
    .toBe(true);
  await test.info().attach(name, { body: await page.screenshot(), contentType: 'image/png' });
}
async function editFits(page: Page) {
  expect(
    await page.evaluate(() => {
      const host = document
        .querySelector('[data-testid="room-canvas-host"]')!
        .getBoundingClientRect();
      const toolbar = document
        .querySelector('[aria-label="Furniture editing"]')!
        .getBoundingClientRect();
      const tabs = document.querySelector('nav[aria-label="Main"]')!.getBoundingClientRect();
      // The toolbar floats over the room view (it takes no space from it) and stays above the tab bar.
      return (
        host.height > 0 &&
        toolbar.top >= host.top &&
        toolbar.bottom <= host.bottom &&
        toolbar.bottom <= tabs.top
      );
    }),
  ).toBe(true);
}
async function fits(page: Page) {
  expect(await page.evaluate(() => document.documentElement.scrollWidth <= innerWidth)).toBe(true);
  await expect(page.getByRole('button', { name: 'Rooms', exact: true })).toBeInViewport();
  const boxes = await page.evaluate(() => {
    const actions = document.querySelector('[aria-label="Room actions"]')!.getBoundingClientRect();
    const nav = document.querySelector('nav[aria-label="Main"]')!.getBoundingClientRect();
    return {
      actions: {
        top: actions.top,
        bottom: actions.bottom,
        left: actions.left,
        right: actions.right,
      },
      nav: { top: nav.top, bottom: nav.bottom, left: nav.left, right: nav.right },
    };
  });
  const a = boxes.actions,
    b = boxes.nav;
  expect(a.right <= b.left || a.left >= b.right || a.bottom <= b.top || a.top >= b.bottom).toBe(
    true,
  );
}

test('room cards show saved styles, furnishings and the live partner; Go there changes only this view', async ({
  home,
}) => {
  const a = home.a.page,
    b = home.b.page;
  await a.emulateMedia({ reducedMotion: 'no-preference' });
  await home.arrange({ action: 'expansion', coins: 2000 });
  await expect.poll(async () => (await roomOf(a))?.area_expansion_enabled).toBe(true);
  await a.evaluate(() =>
    document.querySelector('canvas')!.setAttribute('data-navigation-origin', 'kept'),
  );
  await enter(b, 'Kitchen');
  await b.getByRole('button', { name: 'Shop', exact: true }).click();
  await b.getByRole('tab', { name: 'Walls', exact: true }).click();
  await b.getByRole('button', { name: 'Preview Woodland', exact: true }).click();
  await b.getByRole('button', { name: 'Apply style', exact: true }).click();
  await expect
    .poll(
      async () =>
        (await home.state()).areas.find((area) => area.template_key === 'kitchen')?.wall_key,
    )
    .toBe('wall_wood');
  const state = await home.state(),
    kitchen = state.areas.find((area) => area.template_key === 'kitchen')!,
    living = state.areas.find((area) => area.template_key === 'living_room')!;
  expect(await a.evaluate(() => window.__pocket.areas.getState().activeAreaId)).toBe(living.id);
  await fits(a);
  await capture(a, 'navigation-play-phone');
  await a.getByRole('button', { name: 'Rooms', exact: true }).click();
  await expect(
    a.getByText(`${home.b.credentials.name}'s selected room`, { exact: true }),
  ).toBeVisible();
  await expect(a.getByText('You are here', { exact: true })).toBeVisible();
  await expect(a.locator('canvas')).toHaveCount(1);
  await expect(
    a
      .locator('[data-room-card]')
      .first()
      .locator('.room-card-art [style*="background-image"]')
      .first(),
  ).toBeVisible();
  await capture(a, 'navigation-cards-phone');
  await a.getByRole('button', { name: 'Go there', exact: true }).scrollIntoViewIfNeeded();
  await capture(a, 'navigation-partner-room-card');
  await a.getByRole('button', { name: 'Go there', exact: true }).click();
  await expect
    .poll(async () => a.evaluate(() => window.__pocket.areas.getState().activeAreaId))
    .toBe(kitchen.id);
  expect(await b.evaluate(() => window.__pocket.areas.getState().activeAreaId)).toBe(kitchen.id);
  await expect(a.locator('canvas')).toHaveAttribute('data-navigation-origin', 'kept');
  await expect(a.getByLabel('Current room', { exact: true })).toHaveText('Kitchen');
  await capture(a, 'navigation-go-there-phone');
  await a.setViewportSize({ width: 320, height: 568 });
  await fits(a);
  await capture(a, 'navigation-small-phone');
  await enter(a, 'Living room');
  await a.getByRole('button', { name: 'Edit room', exact: true }).click();
  await expect(a.getByRole('toolbar', { name: 'Furniture editing' })).toBeVisible();
  const bed = state.items.find((item) => item.item_key === 'bed_basic')!;
  const point = await canvasTile(a, { x: bed.tile_x! + 1, y: bed.tile_y! + 1 });
  expect(
    await a.evaluate(({ x, y }) => document.elementFromPoint(x, y)?.tagName, point),
    'The first furniture-selection tap must reach the canvas',
  ).toBe('CANVAS');
  await a.mouse.click(point.x, point.y);
  for (const name of ['Current room', 'Rotate', 'Inventory', 'Flip', 'Store', 'Done'])
    await expect(a.getByRole('button', { name, exact: true })).toBeInViewport();
  // Switching rooms lives in the room name chip: the Edit toolbar has no Rooms button.
  await expect(a.getByRole('button', { name: 'Rooms', exact: true })).toHaveCount(0);
  await editFits(a);
  await capture(a, 'navigation-edit-small-phone');
  await a.getByRole('button', { name: 'Current room', exact: true }).click();
  await a.getByRole('button', { name: 'Enter Kitchen (Kitchen 1)', exact: true }).click();
  await expect(a.getByRole('button', { name: 'Done', exact: true })).toBeHidden();
  await a.setViewportSize({ width: 844, height: 390 });
  await fits(a);
  await capture(a, 'navigation-landscape');
  await a.getByRole('button', { name: 'Edit room', exact: true }).click();
  await expect(a.getByRole('button', { name: 'Current room', exact: true })).toBeInViewport();
  await expect(a.getByRole('button', { name: 'Done', exact: true })).toBeInViewport();
  await editFits(a);
  await capture(a, 'navigation-edit-landscape');
  await a.getByRole('button', { name: 'Current room', exact: true }).click();
  await expect(a.getByRole('button', { name: 'Done', exact: true })).toBeVisible();
  await a.getByRole('button', { name: 'Enter Bedroom (Bedroom 1)', exact: true }).click();
  await expect(a.getByRole('button', { name: 'Done', exact: true })).toBeHidden();
  expect(await b.evaluate(() => window.__pocket.areas.getState().activeAreaId)).toBe(kitchen.id);
  await a.setViewportSize({ width: 1280, height: 800 });
  await fits(a);
  await a.getByRole('button', { name: 'Rooms', exact: true }).click();
  await capture(a, 'navigation-cards-desktop');
  await a.getByRole('button', { name: 'Rename Bedroom (Bedroom 1)', exact: true }).click();
  await a.keyboard.press('Tab');
  await expect(
    a.getByRole('dialog').getByRole('button', { name: 'Close', exact: true }).last(),
  ).toBeFocused();
  await a.keyboard.press('Escape');
  await expect(a.getByRole('dialog')).toBeHidden();
  expect((await home.state()).rooms[0].coins).toBe(2000);
});

test('badges clear during reconnect, and room-list dismissal preserves a private style preview', async ({
  home,
}) => {
  const a = home.a.page,
    b = home.b.page;
  await home.arrange({ action: 'expansion', coins: 2000 });
  await expect.poll(async () => (await roomOf(b))?.area_expansion_enabled).toBe(true);
  await enter(b, 'Kitchen');
  await a.getByRole('button', { name: 'Shop', exact: true }).click();
  await a.getByRole('tab', { name: 'Walls', exact: true }).click();
  await a.getByRole('button', { name: 'Change room', exact: true }).click();
  await capture(a, 'navigation-shop-room-list');
  await a.getByRole('dialog').getByRole('button', { name: 'Close', exact: true }).last().click();
  await a.getByRole('button', { name: 'Preview Fresh Mint', exact: true }).click();
  await a.getByRole('button', { name: 'Try in room', exact: true }).click();
  await a.getByRole('button', { name: 'Rooms', exact: true }).click();
  await expect(a.getByRole('button', { name: 'Go there', exact: true })).toBeVisible();
  await home.a.pauseRealtime();
  await expect(a.getByRole('button', { name: 'Go there', exact: true })).toBeHidden();
  await capture(a, 'navigation-reconnecting-cards');
  home.a.resumeRealtime();
  await expect(a.getByRole('button', { name: 'Go there', exact: true })).toBeVisible();
  await a.getByRole('dialog').getByRole('button', { name: 'Close', exact: true }).last().click();
  await expect(a.getByRole('region', { name: 'Style preview' })).toBeVisible();
  await a.getByRole('button', { name: 'Rooms', exact: true }).click();
  await a.getByRole('button', { name: 'Enter Bathroom (Bathroom 1)', exact: true }).click();
  await expect(a.getByRole('region', { name: 'Style preview' })).toBeHidden();
});

test('rapid navigation stays bounded and reduced motion makes no room fades', async ({ home }) => {
  const a = home.a.page;
  await home.arrange({ action: 'expansion', coins: 2000 });
  await expect.poll(async () => (await roomOf(a))?.area_expansion_enabled).toBe(true);
  await a.evaluate(() => {
    const host = document.querySelector<HTMLElement>('[data-testid="room-canvas-host"]')!;
    const native = host.animate.bind(host);
    host.dataset.transitionCalls = '0';
    host.animate = (frames, options) => {
      host.dataset.transitionCalls = String(Number(host.dataset.transitionCalls) + 1);
      return native(frames, options);
    };
  });
  await a.emulateMedia({ reducedMotion: 'no-preference' });
  for (const room of ['Kitchen', 'Bedroom', 'Bathroom', 'Living room']) {
    await enter(a, room);
    expect(
      await a.getByTestId('room-canvas-host').evaluate((host) => host.getAnimations().length),
    ).toBeLessThanOrEqual(1);
  }
  await capture(a, 'navigation-after-switches');
  await expect(a.getByTestId('room-canvas-host')).toHaveCSS('opacity', '1');
  const calls = await a.getByTestId('room-canvas-host').getAttribute('data-transition-calls');
  expect(Number(calls)).toBe(4);
  await a.emulateMedia({ reducedMotion: 'reduce' });
  await enter(a, 'Kitchen');
  await enter(a, 'Bedroom');
  await expect(a.getByTestId('room-canvas-host')).toHaveAttribute('data-transition-calls', calls!);
  expect(
    await a.getByTestId('room-canvas-host').evaluate((host) => host.getAnimations().length),
  ).toBe(0);
  await expect(a.getByTestId('room-canvas-host')).toHaveCSS('opacity', '1');
  await expect(a.locator('canvas')).toHaveCount(1);
});
