import { test, expect, ready } from './helpers';
import { savedCopy } from './offline-helpers';

test.use({ arrivalNotifications: false, baseURL: process.env.POCKET_E2E_PRODUCTION_URL });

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

test('v5 saves the complete house and reopens the selected room read only offline', async ({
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
                s?.v === 5 &&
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

test('the service worker gives copied artwork a content revision, so a changed picture reaches saved copies', async ({
  request,
}) => {
  // Without a revision a device that cached an old facings.png keeps it for ever while the new code draws from
  // positions in the new one: furniture looks broken or vanishes. Vite's own hashed files need none.
  const sw = await (await request.get('/sw.js')).text();
  const revisioned = (url: string) =>
    new RegExp(`\\{url:"${url.replaceAll('.', '\\.')}",revision:"[0-9a-f]{32}"\\}`).test(sw);
  expect(revisioned('assets/rooms/facings.png')).toBe(true);
  expect(revisioned('assets/rooms/furniture.png')).toBe(true);
  expect(revisioned('assets/limezu/interiors.png')).toBe(true);
  expect(sw).toMatch(/\{url:"assets\/index-[A-Za-z0-9_-]{8}\.js",revision:null\}/);
  expect(sw).not.toMatch(
    /\{url:"assets\/(rooms|pets|audio|characters|limezu)\/[^"]*",revision:null\}/,
  );
});
