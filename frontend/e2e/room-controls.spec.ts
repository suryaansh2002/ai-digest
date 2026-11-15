import type { Page } from '@playwright/test';
import { expect, itemsOf, ready, test, tileScreen } from './helpers';

type Box = { name: string; x: number; y: number; w: number; h: number; primary: boolean };

/** Every visible button on the Room screen with its box, and whether it is the pink primary style. */
const buttons = (page: Page) =>
  page.evaluate((): Box[] =>
    [...document.querySelectorAll('button')]
      .filter((el) => el.offsetParent !== null && !el.closest('nav')) // the tab bar is measured separately
      .map((el) => {
        const r = el.getBoundingClientRect();
        return {
          name: (el.getAttribute('aria-label') || el.textContent || '').trim(),
          x: Math.round(r.x),
          y: Math.round(r.y),
          w: Math.round(r.width),
          h: Math.round(r.height),
          primary: el.classList.contains('pixel-btn'),
        };
      }),
  );

const overlaps = (a: Box, b: Box) =>
  !(a.x + a.w <= b.x || b.x + b.w <= a.x || a.y + a.h <= b.y || b.y + b.h <= a.y);

const SIZES = [
  { name: 'small phone', width: 320, height: 568 },
  { name: 'phone', width: 390, height: 844 },
  { name: 'large phone', width: 430, height: 932 },
  { name: 'landscape', width: 844, height: 390 },
];

for (const size of SIZES) {
  test(`room controls at ${size.name} (${size.width}x${size.height}): quiet, reachable and clear of each other`, async ({
    home,
  }) => {
    const page = home.a.page;
    await page.setViewportSize({ width: size.width, height: size.height });
    await ready(page);
    const tabBar = await page.getByRole('navigation', { name: 'Main' }).boundingBox();
    expect(tabBar).not.toBeNull();

    // Normal mode: the quiet dock actions, and the room name chip (top left) that also opens the room list.
    const normal = await buttons(page);
    const inRoom = normal.filter(
      (b) =>
        b.name !== 'Settings' &&
        b.name !== 'Current room' && // the room name chip is measured separately below
        !['Room', 'Quests', 'Feed', 'Pets', 'Shop'].includes(b.name),
    );
    expect(inRoom.map((b) => b.name).sort()).toEqual([
      'Edit room',
      'Games',
      'Nudge',
      'Rooms',
      'Sit or sleep',
    ]);
    expect(normal.filter((b) => b.primary && b.name !== 'Settings')).toEqual([]);
    for (const b of inRoom) {
      expect(b.w, `${b.name} is at least 44px wide`).toBeGreaterThanOrEqual(44);
      expect(b.h, `${b.name} is at least 44px tall`).toBeGreaterThanOrEqual(44);
      expect(b.x, `${b.name} is on screen`).toBeGreaterThanOrEqual(0);
      expect(b.x + b.w, `${b.name} is on screen`).toBeLessThanOrEqual(size.width);
      expect(b.y + b.h, `${b.name} is above the tab bar`).toBeLessThanOrEqual(tabBar!.y);
    }
    for (const [i, a] of inRoom.entries())
      for (const b of inRoom.slice(i + 1))
        expect(overlaps(a, b), `${a.name} and ${b.name} overlap`).toBe(false);
    const chip = page.getByRole('button', { name: 'Current room', exact: true });
    await expect(chip).toBeVisible();
    // Rooms shares the same row (portrait) or column (landscape) as the other actions.
    expect(new Set(inRoom.map((b) => (size.width > size.height ? b.x : b.y))).size).toBe(1);

    // The room must not move or resize when Edit opens or closes: same canvas box, same tile on screen, same chip.
    const layout = () =>
      page.evaluate(() => {
        const canvas = document.querySelector('canvas')!.getBoundingClientRect();
        const chipBox = document
          .querySelector('[aria-label="Current room"]')!
          .getBoundingClientRect();
        const tile = window.__roomScene!.debugState()!.tileToScreen({ x: 6, y: 6 });
        const round = (n: number) => Math.round(n * 10) / 10;
        return {
          canvas: [canvas.x, canvas.y, canvas.width, canvas.height].map(round),
          chip: [chipBox.x, chipBox.y, chipBox.width, chipBox.height].map(round),
          tile: [tile.x, tile.y].map(round),
        };
      });
    const resting = await layout();

    // Edit mode: the dock goes, the toolbar comes, and Done is the only pink button.
    await page.getByRole('button', { name: 'Edit room' }).click();
    await expect(page.getByRole('button', { name: 'Done' })).toBeVisible();
    await page.waitForTimeout(400); // long enough for any resize to show up
    expect(await layout(), 'Edit does not move or resize the room').toEqual(resting);
    await expect(chip, 'the room name stays in view while editing').toBeVisible();
    const editing = await buttons(page);
    expect(editing.map((b) => b.name)).not.toContain('Rooms');
    for (const name of ['Rotate', 'Inventory'])
      expect(
        editing.map((b) => b.name),
        `${name} is on the Edit toolbar`,
      ).toContain(name);
    expect(editing.filter((b) => b.primary && b.name !== 'Settings').map((b) => b.name)).toEqual([
      'Done',
    ]);
    expect(editing.map((b) => b.name)).not.toContain('Nudge');
    const done = editing.find((b) => b.name === 'Done')!;
    expect(done.x + done.w).toBeGreaterThan(size.width / 2); // on the right, where the thumb is
    expect(done.y + done.h).toBeLessThanOrEqual(tabBar!.y);
    for (const b of editing.filter(
      (b) => b.name !== 'Settings' && !['Room', 'Quests', 'Feed', 'Pets', 'Shop'].includes(b.name),
    ))
      expect(b.h, `${b.name} is at least 44px tall`).toBeGreaterThanOrEqual(44);
    await page.getByRole('button', { name: 'Done' }).click();
    await expect(page.getByRole('toolbar', { name: 'Room actions' })).toBeVisible();
    await page.waitForTimeout(400);
    expect(await layout(), 'closing Edit puts everything back').toEqual(resting);
  });
}

for (const size of SIZES) {
  test(`the Edit toolbar fits with a piece selected at ${size.name}`, async ({ home }) => {
    const page = home.a.page;
    await page.setViewportSize({ width: size.width, height: size.height });
    await ready(page);
    const tabBar = await page.getByRole('navigation', { name: 'Main' }).boundingBox();
    await page.getByRole('button', { name: 'Edit room' }).click();
    const sofa = (await itemsOf(page)).find((item) => item.item_key === 'sofa_basic')!;
    const spot = await tileScreen(page, { x: sofa.tile_x! + 1, y: sofa.tile_y! + 1 });
    await page.mouse.click(spot.x, spot.y);
    await expect(page.getByTestId('edit-item-name')).toContainText('Selected');
    const bar = (await buttons(page)).filter((b) =>
      ['Rotate', 'Flip', 'Inventory', 'Store', 'Done'].includes(b.name),
    );
    expect(bar.map((b) => b.name).sort()).toEqual(['Done', 'Flip', 'Inventory', 'Rotate', 'Store']);
    for (const b of bar) {
      expect(b.x, `${b.name} is on screen`).toBeGreaterThanOrEqual(0);
      expect(b.x + b.w, `${b.name} is on screen`).toBeLessThanOrEqual(size.width);
      expect(b.y, `${b.name} is on screen`).toBeGreaterThanOrEqual(0);
      expect(b.y + b.h, `${b.name} is above the tab bar`).toBeLessThanOrEqual(tabBar!.y);
      expect(b.h, `${b.name} is at least 44px tall`).toBeGreaterThanOrEqual(44);
    }
    for (const [i, a] of bar.entries())
      for (const b of bar.slice(i + 1))
        expect(overlaps(a, b), `${a.name} and ${b.name} overlap`).toBe(false);
  });
}

test('the room name chip opens the room list, also while editing', async ({ home }) => {
  const page = home.a.page;
  await ready(page);
  await page.getByRole('button', { name: 'Edit room' }).click();
  await expect(page.getByRole('button', { name: 'Done' })).toBeVisible();
  await page.getByRole('button', { name: 'Current room', exact: true }).click();
  await expect(page.getByRole('dialog', { name: 'Rooms', exact: true })).toBeVisible();
});

test('the dock actions still open their sheets', async ({ home }) => {
  const page = home.a.page;
  await page.getByRole('button', { name: 'Sit or sleep', exact: true }).click();
  await expect(page.getByRole('dialog', { name: 'Sit or sleep', exact: true })).toBeVisible();
  await page
    .getByRole('button', { name: 'Close', exact: true })
    .first()
    .click({ position: { x: 20, y: 20 } });
  await page.getByRole('button', { name: 'Nudge' }).click();
  await expect(
    page.getByRole('dialog', { name: `Nudge ${home.b.credentials.name}` }),
  ).toBeVisible();
  await page
    .getByRole('button', { name: 'Close' })
    .first()
    .click({ position: { x: 20, y: 20 } });
  await page.getByRole('button', { name: 'Games' }).click();
  await expect(page.getByRole('dialog', { name: 'Mini-games' })).toBeVisible();
  // The list of games fills much of the sheet, so tap the backdrop where the sheet doesn't reach.
  await page
    .getByRole('button', { name: 'Close' })
    .first()
    .click({ position: { x: 20, y: 20 } });
  await page.getByRole('button', { name: 'Rooms' }).click();
  await expect(page.getByRole('dialog')).toBeVisible();
});
