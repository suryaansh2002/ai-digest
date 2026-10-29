import { expect, test } from '@playwright/test';
import { pair } from './helpers';

// Runs against the production build (service worker + saved copy), not the dev server.
test.use({ baseURL: 'http://localhost:4173' });
const stamp = Date.now() + 5;

test('opens with no signal from the saved copy, then recovers', async ({ browser }) => {
  const { a } = await pair(browser, stamp);
  await expect(a.locator('canvas')).toBeVisible();
  await expect(a.getByText('Our Nook')).toBeVisible();

  // The service worker must be installed and in control, and the saved copy written (it's debounced).
  await a.evaluate(async () => { await navigator.serviceWorker.ready; });
  await a.reload();
  await a.evaluate(async () => { await navigator.serviceWorker.ready; });
  await expect.poll(() => a.evaluate(() => Boolean(navigator.serviceWorker.controller)), { timeout: 15_000 }).toBe(true);
  await expect(a.locator('canvas')).toBeVisible();
  await a.waitForTimeout(3500);

  // --- cold open with no network
  await a.context().setOffline(true);
  await a.reload();
  await expect(a.getByText(/Showing your last saved copy/)).toBeVisible({ timeout: 20_000 });
  await expect(a.getByText('Our Nook')).toBeVisible();
  await expect(a.getByText(/🪙 \d+/)).toBeVisible();
  await a.getByRole('button', { name: 'Shop' }).click();
  await expect(a.getByRole('button', { name: 'Offline' }).first()).toBeDisabled(); // can't buy offline
  await a.getByRole('button', { name: 'Pets' }).click();
  await expect(a.getByRole('heading', { name: 'Nursery' })).toBeVisible();
  await a.getByRole('button', { name: 'Quests' }).click();
  await expect(a.getByRole('button', { name: "You're offline" })).toBeDisabled();

  // --- back online: live data replaces the saved copy and actions work again
  await a.context().setOffline(false);
  await expect(a.getByText(/Showing your last saved copy/)).toBeHidden({ timeout: 20_000 });
  await expect(a.getByRole('button', { name: 'Take photo' })).toBeEnabled({ timeout: 15_000 });
});
