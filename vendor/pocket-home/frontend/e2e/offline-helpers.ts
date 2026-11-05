import type { Page } from '@playwright/test';
import type { Snapshot } from '../src/data/offline';
import { expect, ready } from './helpers';
import { ROOM_H, ROOM_W, TILE_SIZE } from '../src/game/config';

/** Click world tiles through the visible production canvas, without development hooks. */
export async function canvasTile(page: Page, tile: { x: number; y: number }) {
  const box = await page.locator('canvas').boundingBox();
  if (!box) throw new Error('Room canvas is not ready');
  const zoom = Math.max(0.5, Math.min(box.width / ROOM_W, box.height / ROOM_H));
  return {
    x: box.x + box.width / 2 + ((tile.x + 0.5) * TILE_SIZE - ROOM_W / 2) * zoom,
    y: box.y + box.height / 2 + ((tile.y + 0.5) * TILE_SIZE - ROOM_H / 2) * zoom,
  };
}

export async function readSavedSnapshot(page: Page): Promise<Snapshot | null> {
  return page.evaluate(async () => {
    const databases = await indexedDB.databases();
    if (!databases.some((database) => database.name === 'keyval-store')) return null;
    return new Promise<Snapshot | null>((resolve, reject) => {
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
