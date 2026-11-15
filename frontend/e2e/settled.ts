import { expect, type Page } from '@playwright/test';

/**
 * Waits for "settled" states, never for time. Most intermittent journeys read something a moment before it had
 * finished changing: a canvas still re-fitting after a layout change, a session still joining, an avatar still
 * mid-walk. Use these instead of a fixed sleep (tests/e2e-hygiene.test.ts rejects new fixed waits).
 */

/** The canvas fills its host and has stopped moving for two frames: safe to compute a tap point from. */
export const canvasSettled = (page: Page) =>
  page.waitForFunction(
    () =>
      new Promise<boolean>((resolve) => {
        const rect = () => {
          const host = document.querySelector('[data-testid="room-canvas-host"]');
          const canvas = host?.querySelector('canvas');
          if (!host || !canvas) return null;
          const h = host.getBoundingClientRect();
          const c = canvas.getBoundingClientRect();
          return { h, c, key: [h.top, h.height, c.top, c.height, c.width].join(',') };
        };
        const first = rect();
        if (!first) return resolve(false);
        requestAnimationFrame(() =>
          requestAnimationFrame(() => {
            const next = rect();
            resolve(
              !!next &&
                next.key === first.key &&
                Math.abs(next.c.height - next.h.height) < 1 &&
                Math.abs(next.c.width - next.h.width) < 1,
            );
          }),
        );
      }),
  );

/** The shared furniture session is ready: usable furniture shows its hint and can be used. */
export const furnitureReady = (page: Page) =>
  expect
    .poll(() => page.evaluate(() => window.__roomScene?.debugState()?.furniture.ready === true))
    .toBe(true);

/** My partner's first position has arrived, so each phone shows the other person. */
export const presenceSynced = (page: Page) =>
  expect
    .poll(() => page.evaluate(() => (window.__roomScene?.debugState()?.theirs?.x ?? -1) >= 0))
    .toBe(true);

/** Exactly one realtime channel and it is joined. */
export const realtimeJoined = (page: Page) =>
  expect
    .poll(() =>
      page.evaluate(() => {
        const channels = window.__pocket.supabase.getChannels();
        return channels.length === 1 && channels[0].state === 'joined';
      }),
    )
    .toBe(true);

/** My avatar is not walking: the same position across ten frames. */
export const avatarStill = (page: Page) =>
  expect
    .poll(() =>
      page.evaluate(
        () =>
          new Promise<boolean>((resolve) => {
            const scene = window.__roomScene!;
            const at = () => {
              const me = scene.debugState()!.mine;
              return `${me.x},${me.y}`;
            };
            const first = at();
            let frames = 0;
            const next = () =>
              ++frames >= 10 ? resolve(at() === first) : requestAnimationFrame(next);
            requestAnimationFrame(next);
          }),
      ),
    )
    .toBe(true);

/**
 * Both people see each other online, which needs a joined realtime channel. Works on a production build too,
 * where the app's internals are not exposed. Wait for it before changing the house from outside (arrange): an
 * update sent before the channel joins is never delivered, so the page would not learn of it until a reload.
 */
export const bothOnline = (...pages: Page[]) =>
  Promise.all(pages.map((page) => expect(page.getByText(/ is online$/)).toBeVisible()));

/**
 * The house has finished switching on extra rooms: the room cards for other rooms are usable. Turning expansion on
 * makes the app reload its room data, and that reload resets any style preview and is cut short if the network
 * goes away, so wait for it through the Rooms list (works on a production build too).
 */
export async function roomsUnlocked(page: Page, room = 'Kitchen') {
  await page.getByRole('button', { name: 'Rooms', exact: true }).click();
  await expect(page.getByRole('button', { name: new RegExp(`^Enter ${room} \\(`) })).toBeEnabled();
  await page.locator('[data-sheet-close]').click();
}
