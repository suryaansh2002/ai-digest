import type { Page } from '@playwright/test';
import { test, expect, itemsOf, ready, type Home } from './helpers';
import { canvasTile } from './offline-helpers';
import { bothOnline, furnitureReady } from './settled';

test.use({ debugOverlay: false });

declare global {
  interface Window {
    __POCKET_COSY_MS__?: number;
  }
}
const scene = (page: Page) => page.evaluate(() => window.__roomScene?.debugState());
/** Both phones have a joined, agreed furniture session (a seat is refused until the last placement has settled). */
async function sharedReady(a: Page, b: Page) {
  await expect
    .poll(async () => {
      const [first, second] = await Promise.all([scene(a), scene(b)]);
      return (
        !!first?.furniture.ready &&
        !!second?.furniture.ready &&
        first.furniture.term === second.furniture.term
      );
    })
    .toBe(true);
}
const together = (page: Page) =>
  page.evaluate(() => window.__roomScene?.debugState()?.together ?? null);

/**
 * Sit or sleep the way a person does: choose a piece and, if the room says "That furniture changed. Choose it
 * again." (a placement was still settling), choose it again. Each try waits for the actual result, not for time.
 */
async function relax(page: Page, name: RegExp) {
  const standUp = page.getByRole('button', { name: 'Stand up', exact: true });
  for (let attempt = 1; attempt <= 4; attempt++) {
    await furnitureReady(page);
    await page.getByRole('button', { name: 'Sit or sleep', exact: true }).click();
    await page
      .getByRole('dialog', { name: 'Sit or sleep', exact: true })
      .getByRole('button', { name })
      .click();
    if (
      await standUp.waitFor({ timeout: 4000 }).then(
        () => true,
        () => false,
      )
    )
      break;
    const error = (await scene(page))?.furniture.error;
    expect(error, `try ${attempt}: only a settling piece may be refused`).toMatch(/changed|again/i);
  }
  await expect(standUp).toBeVisible();
  await expect.poll(async () => (await scene(page))?.mine.furniture?.phase).toBe('hold');
}

/** Both people go to the Bedroom, where I buy a Cozy bed and put it down; my partner sees it arrive. */
async function bedroomWithBed(home: Home) {
  const a = home.a.page,
    b = home.b.page;
  await home.arrange({ action: 'expansion', coins: 2000 });
  await home.arrange({ action: 'furniture', coins: 2000 });
  await bothOnline(a, b);
  for (const page of [a, b]) {
    await page.getByRole('button', { name: 'Rooms', exact: true }).click();
    await page.getByRole('button', { name: 'Enter Bedroom (Bedroom 1)', exact: true }).click();
    await ready(page);
  }
  await a.getByRole('button', { name: 'Shop', exact: true }).click();
  await a
    .getByRole('listitem')
    .filter({ hasText: 'Cozy bed' })
    .getByRole('button', { name: 'Buy', exact: true })
    .click();
  await expect
    .poll(async () => (await itemsOf(a)).some((i) => i.item_key === 'bed_basic'))
    .toBe(true);
  await a.getByRole('button', { name: 'Room', exact: true }).click();
  await a.getByRole('button', { name: 'Edit room', exact: true }).click();
  await a.getByRole('button', { name: 'Inventory', exact: true }).click();
  await a.getByRole('button', { name: /^Cozy bed/ }).click();
  const point = await canvasTile(a, { x: 3, y: 9 });
  await a.mouse.click(point.x, point.y);
  await a.getByRole('button', { name: 'Place item', exact: true }).click();
  await a.getByRole('button', { name: 'Done', exact: true }).click();
  await expect
    .poll(async () => (await itemsOf(b)).some((i) => i.item_key === 'bed_basic' && i.is_placed))
    .toBe(true);
  // A seat is refused while a piece still has an unconfirmed save, so wait for both phones to be quiet.
  for (const page of [a, b])
    await expect
      .poll(() =>
        page.evaluate(() => {
          const items = (
            window.__pocket.items as unknown as {
              getState: () => { pending: object; unconfirmed: object };
            }
          ).getState();
          return Object.keys(items.pending).length + Object.keys(items.unconfirmed).length;
        }),
      )
      .toBe(0);
  await sharedReady(a, b);
}

test('sitting side by side floats hearts, and a while together pays a small capped reward to both', async ({
  home,
}) => {
  const a = home.a.page,
    b = home.b.page;
  await bothOnline(a, b);
  // The real wait is 30 seconds; shorten it for the test (development builds only).
  for (const page of [a, b]) await page.evaluate(() => (window.__POCKET_COSY_MS__ = 1500));
  const before = (await home.state()).rooms[0].coins;
  await relax(a, /Sit.*Little sofa/);
  expect((await together(a))?.together).toBeNull(); // alone on the sofa: nothing yet
  expect((await together(a))?.fx?.hearts).toBe(0);
  await relax(b, /Sit.*Little sofa/);
  for (const page of [a, b]) {
    await expect.poll(async () => (await together(page))?.together?.kind).toBe('sit');
    await expect.poll(async () => (await together(page))?.fx?.hearts).toBeGreaterThan(0);
  }
  // Each of them is paid 2 into the shared wallet once, and both phones show the new total.
  await expect.poll(async () => (await home.state()).rooms[0].coins).toBe(before + 4);
  await expect(a.locator('.coin-gain')).toBeVisible();
  // Standing up ends it on both phones: no more hearts.
  await a.getByRole('button', { name: 'Stand up', exact: true }).click();
  await expect.poll(async () => (await together(a))?.together).toBeNull();
  await expect.poll(async () => (await together(b))?.together).toBeNull();
  await expect.poll(async () => (await together(b))?.fx?.hearts).toBe(0);
});

test('going to bed dims my screen, tells my partner once, and one tap wakes me', async ({
  home,
}) => {
  const a = home.a.page,
    b = home.b.page;
  await bedroomWithBed(home);
  const goodnight = a.waitForResponse(
    (response) =>
      response.url().includes('/v1/presence/asleep') && response.request().method() === 'POST',
  );
  await relax(a, /Sleep.*Cozy bed/);
  expect((await goodnight).status()).toBe(200);
  // My screen dims; my partner just sees me asleep in the room, with nothing dimmed.
  await expect(a.getByRole('button', { name: 'Wake up' })).toBeVisible();
  await expect(a.getByText('Tap anywhere to wake up')).toBeVisible();
  await expect.poll(async () => (await scene(b))?.theirs?.furniture?.action).toBe('sleep');
  await expect(b.getByRole('button', { name: 'Wake up' })).toHaveCount(0);
  // One tap anywhere wakes me, and my partner sees me up.
  await a.getByRole('button', { name: 'Wake up' }).click();
  await expect(a.getByRole('button', { name: 'Wake up' })).toHaveCount(0);
  await expect.poll(async () => (await scene(a))?.mine.furniture).toBeNull();
  await expect.poll(async () => (await scene(b))?.theirs?.furniture ?? null).toBeNull();
  // Getting back in bed straight away does not tell them again (the server's cooldown).
  const again: string[] = [];
  a.on('response', (r) => r.url().includes('/v1/presence/asleep') && again.push(r.url()));
  await relax(a, /Sleep.*Cozy bed/);
  await expect(a.getByRole('button', { name: 'Wake up' })).toBeVisible();
  await expect.poll(() => again.length).toBe(1);
  await a.getByRole('button', { name: 'Wake up' }).click();
});

test('turning the goodnight notification off sends nothing', async ({ home }) => {
  const a = home.a.page;
  await bedroomWithBed(home);
  await a.getByRole('button', { name: 'Settings', exact: true }).click();
  await a.getByRole('switch', { name: /when I go to bed/ }).uncheck();
  await a.getByRole('button', { name: 'Done', exact: true }).click();
  await ready(a);
  const sent: string[] = [];
  a.on('request', (r) => r.url().includes('/v1/presence/asleep') && sent.push(r.url()));
  await relax(a, /Sleep.*Cozy bed/);
  await expect(a.getByRole('button', { name: 'Wake up' })).toBeVisible();
  // Give a wrongly sent request every chance to show up before saying nothing was sent.
  await a.evaluate(
    () => new Promise((done) => requestAnimationFrame(() => requestAnimationFrame(done))),
  );
  expect(sent).toEqual([]);
});
