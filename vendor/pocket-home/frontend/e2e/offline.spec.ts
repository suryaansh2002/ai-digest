import { test, expect, ready } from './helpers';

test.use({ baseURL: process.env.POCKET_E2E_PRODUCTION_URL });

async function savedCopy(page: import('@playwright/test').Page) {
  await page.evaluate(async () => {
    await navigator.serviceWorker.ready;
  });
  // Finish live loading before navigation so WebKit does not report cancelled
  // cross-origin reads as page errors. The offline boundary starts below.
  await expect(page.getByRole('button', { name: 'Edit room' })).toBeEnabled();
  await page.waitForLoadState('networkidle');
  await page.reload();
  await ready(page);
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

test('v2 saves the complete house and reopens the selected room read only offline', async ({
  home,
}) => {
  const a = home.a.page;
  await home.arrange({ action: 'expansion', coins: 2000 });
  await a.getByRole('button', { name: 'Rooms', exact: true }).click();
  await a.getByRole('button', { name: 'Enter Bedroom (Bedroom 1)', exact: true }).click();
  await savedCopy(a);
  await expect
    .poll(() =>
      a.evaluate(async () => {
        return new Promise<boolean>((resolve, reject) => {
          const request = indexedDB.open('keyval-store');
          request.onerror = () => reject(request.error);
          request.onsuccess = () => {
            const database = request.result;
            const read = database
              .transaction('keyval')
              .objectStore('keyval')
              .get('pocket-home.snapshot');
            read.onsuccess = () => {
              database.close();
              const s = read.result;
              resolve(
                s?.v === 2 &&
                  s.areaContext?.complete &&
                  s.areaContext.areas.length === 4 &&
                  s.areaContext.areas.some(
                    (area: { id: string; template_key: string }) =>
                      area.id === s.areaContext.activeAreaId && area.template_key === 'bedroom',
                  ),
              );
            };
            read.onerror = () => {
              database.close();
              reject(read.error);
            };
          };
        });
      }),
    )
    .toBe(true);
  await expect(a.getByRole('button', { name: 'Edit room' })).toBeEnabled();
  await a.waitForLoadState('networkidle');
  await home.a.context.setOffline(true);
  await a.reload();
  await expect(
    a.getByRole('status').filter({ hasText: /Showing your last saved copy/ }),
  ).toBeVisible({ timeout: 25_000 });
  await expect(a.getByRole('button', { name: 'Edit room' })).toBeDisabled();
  await ready(a); // Dismiss the iPhone install hint after the offline cold start.
  await a.getByRole('button', { name: 'Rooms', exact: true }).click();
  await expect(a.getByText('4 / 6 rooms')).toBeVisible();
  await expect(
    a.getByRole('button', { name: 'Enter Bedroom (Bedroom 1)', exact: true }),
  ).toHaveAttribute('aria-current', 'true');
  await expect(a.getByRole('button', { name: 'Add a room', exact: true })).toBeDisabled();
  await a.getByRole('button', { name: 'Enter Kitchen (Kitchen 1)', exact: true }).click();
  await home.a.context.setOffline(false);
  await expect(
    a.getByRole('status').filter({ hasText: /Showing your last saved copy/ }),
  ).toBeHidden({ timeout: 30_000 });
  await expect(a.getByRole('button', { name: 'Edit room' })).toBeEnabled();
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
