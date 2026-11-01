import { test, expect, ready } from './helpers';

test.use({ baseURL: process.env.POCKET_E2E_PRODUCTION_URL });

async function savedCopy(page: import('@playwright/test').Page) {
  await page.evaluate(async () => {
    await navigator.serviceWorker.ready;
  });
  await page.reload();
  await expect
    .poll(() => page.evaluate(() => Boolean(navigator.serviceWorker.controller)))
    .toBe(true);
  await expect
    .poll(() =>
      page.evaluate(async () => {
        const databases = await indexedDB.databases();
        if (!databases.some((database) => database.name === 'keyval-store')) return false;
        return new Promise<boolean>((resolve, reject) => {
          const opened = indexedDB.open('keyval-store');
          opened.onerror = () => reject(opened.error);
          opened.onsuccess = () => {
            const database = opened.result;
            const transaction = database.transaction('keyval');
            const request = transaction.objectStore('keyval').get('pocket-home.snapshot');
            request.onsuccess = () => {
              database.close();
              resolve(Boolean(request.result?.room && request.result?.items?.length === 4));
            };
            request.onerror = () => {
              database.close();
              reject(request.error);
            };
          };
        });
      }),
    )
    .toBe(true);
}

test('production service worker opens a saved room offline and recovers after reconnecting', async ({
  home,
}) => {
  const a = home.a.page;
  await savedCopy(a);
  await home.a.context.setOffline(true);
  await a.reload();
  await expect(
    a.getByRole('status').filter({ hasText: /Showing your last saved copy/ }),
  ).toBeVisible({ timeout: 25_000 });
  await expect(a.getByText('Our Nook', { exact: true })).toBeVisible();
  await a.getByRole('button', { name: 'Shop', exact: true }).click();
  await expect(a.getByRole('button', { name: 'Offline' }).first()).toBeDisabled();
  await a.getByRole('button', { name: 'Quests', exact: true }).click();
  await expect(a.getByRole('button', { name: "You're offline" })).toBeDisabled();
  await home.a.context.setOffline(false);
  await expect(
    a.getByRole('status').filter({ hasText: /Showing your last saved copy/ }),
  ).toBeHidden({ timeout: 30_000 });
  await expect(a.getByRole('button', { name: 'Take photo' })).toBeEnabled();
});

test('signing out removes the saved room before an offline reload', async ({ home }) => {
  const a = home.a.page;
  await savedCopy(a);
  await a.getByRole('button', { name: 'Settings', exact: true }).click();
  await a.getByRole('button', { name: 'Sign out' }).click();
  await expect(a.getByRole('button', { name: 'Sign in', exact: true })).toBeVisible();
  await home.a.context.setOffline(true);
  await a.reload();
  await expect(a.getByRole('button', { name: 'Sign in', exact: true })).toBeVisible();
  await expect(a.getByText('Our Nook', { exact: true })).toHaveCount(0);
  await expect(
    a.getByRole('status').filter({ hasText: /Showing your last saved copy/ }),
  ).toHaveCount(0);
});

test('a production update prompts before reloading into the new service-worker build', async ({
  home,
}) => {
  const a = home.a.page;
  await savedCopy(a);
  const version = await home.publishUpdate();
  await a.evaluate(async () => {
    const registration = await navigator.serviceWorker.ready;
    await registration.update();
  });
  const update = a.getByRole('button', { name: 'Update available. Tap to refresh.' });
  await expect(update).toBeVisible({ timeout: 30_000 });
  await expect(a.getByRole('button', { name: 'Edit room' })).toBeVisible();
  await update.click();
  await expect(update).toBeHidden();
  await ready(a);
  await a.getByRole('button', { name: 'Settings', exact: true }).click();
  await expect(a.getByText(`Pocket Home version ${version}`, { exact: true })).toBeVisible();
});
