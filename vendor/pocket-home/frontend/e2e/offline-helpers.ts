import type { Page } from '@playwright/test';
import type { Snapshot, ObjectSnapshot } from '../src/data/offline';
import { expect, ready, type Home } from './helpers';
import { ROOM_H, ROOM_W, TILE_SIZE } from '../src/game/config';

/** Click world tiles through the visible production canvas, without development hooks. */
export async function canvasTile(page: Page, tile: { x: number; y: number }) {
  // Edit changes the reserved viewport. Wait for Phaser's ResizeObserver to
  // match its host before computing production coordinates (no dev hooks).
  await expect
    .poll(() =>
      page.locator('canvas').evaluate((canvas) => {
        const host = canvas.parentElement!.getBoundingClientRect(),
          box = canvas.getBoundingClientRect();
        return (
          box.width > 0 &&
          box.height > 0 &&
          Math.abs(box.width - host.width) < 1 &&
          Math.abs(box.height - host.height) < 1
        );
      }),
    )
    .toBe(true);
  await page.evaluate(
    () =>
      new Promise<void>((resolve) =>
        requestAnimationFrame(() => requestAnimationFrame(() => resolve())),
      ),
  );
  const box = await page.locator('canvas').boundingBox();
  if (!box) throw new Error('Room canvas is not ready');
  const zoom = Math.max(0.5, Math.min(box.width / ROOM_W, box.height / ROOM_H));
  return {
    x: box.x + box.width / 2 + ((tile.x + 0.5) * TILE_SIZE - ROOM_W / 2) * zoom,
    y: box.y + box.height / 2 + ((tile.y + 0.5) * TILE_SIZE - ROOM_H / 2) * zoom,
  };
}

export async function readSavedSnapshot(page: Page): Promise<Snapshot | ObjectSnapshot | null> {
  return page.evaluate(async () => {
    const databases = await indexedDB.databases();
    if (!databases.some((database) => database.name === 'keyval-store')) return null;
    return new Promise<Snapshot | ObjectSnapshot | null>((resolve, reject) => {
      const opened = indexedDB.open('keyval-store');
      opened.onerror = () => reject(opened.error);
      opened.onsuccess = () => {
        const database = opened.result;
        if (!database.objectStoreNames.contains('keyval')) {
          database.close();
          resolve(null);
          return;
        }
        const request = database
          .transaction('keyval')
          .objectStore('keyval')
          .get('pocket-home.snapshot');
        request.onsuccess = () => {
          database.close();
          resolve(request.result ?? null);
        };
        request.onerror = () => {
          database.close();
          reject(request.error);
        };
      };
    });
  });
}

/** Cold-start coverage: quiesce the live document before disconnecting transport.
 * Other journeys separately exercise connectivity loss with the app open.
 */
export async function openSavedOffline(actor: Home['a']) {
  await actor.pauseRealtime();
  await expect(actor.page.getByText(/ is online$/)).toHaveCount(0);
  await actor.page.waitForLoadState('networkidle');
  await actor.page.goto('about:blank');
  await actor.page.waitForLoadState('networkidle');
  await actor.context.setOffline(true);
  await actor.page.goto('/');
  await ready(actor.page);
}

/** Establish SW control and a complete saved copy before simulating lost connectivity. */
export async function savedCopy(page: Page, expectedItems = 4) {
  await page.evaluate(async () => {
    await navigator.serviceWorker.ready;
  });
  await expect(page.getByRole('button', { name: 'Edit room' })).toBeEnabled();
  await page.waitForLoadState('networkidle');
  await page.reload();
  await ready(page);
  await expect
    .poll(() => page.evaluate(() => Boolean(navigator.serviceWorker.controller)))
    .toBe(true);
  await expect
    .poll(async () => {
      const snapshot = await readSavedSnapshot(page);
      return Boolean(snapshot?.room && snapshot.items.length === expectedItems);
    })
    .toBe(true);
}
