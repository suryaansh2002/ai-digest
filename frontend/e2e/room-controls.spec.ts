import type { Page } from '@playwright/test';
import { expect, ready, test } from './helpers';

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

    // Normal mode: the room chip and the dock, nothing pink.
    const normal = await buttons(page);
    const inRoom = normal.filter(
      (b) => b.name !== 'Settings' && !['Room', 'Quests', 'Feed', 'Pets', 'Shop'].includes(b.name),
    );
    expect(inRoom.map((b) => b.name).sort()).toEqual(['Edit room', 'Games', 'Nudge', 'Rooms']);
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
    // The three actions sit together, and the room switcher is apart from them, at the top.
    const rooms = inRoom.find((b) => b.name === 'Rooms')!;
    const actions = inRoom.filter((b) => b.name !== 'Rooms');
    expect(rooms.y).toBeLessThan(actions[0].y);
    expect(new Set(actions.map((b) => (size.width > size.height ? b.x : b.y))).size).toBe(1);

    // Edit mode: the dock goes, the toolbar comes, and Done is the only pink button.
    await page.getByRole('button', { name: 'Edit room' }).click();
    await expect(page.getByRole('button', { name: 'Done' })).toBeVisible();
    const editing = await buttons(page);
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
  });
}

test('the dock actions still open their sheets', async ({ home }) => {
  const page = home.a.page;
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
