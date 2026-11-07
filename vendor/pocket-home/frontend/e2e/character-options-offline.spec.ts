import { test, expect, ready } from './helpers';
import { readSavedSnapshot, savedCopy } from './offline-helpers';

test.use({ baseURL: process.env.POCKET_E2E_PRODUCTION_URL, debugOverlay: false });

test('new character keys and every native sheet survive a production offline reload', async ({
  home,
}, info) => {
  test.setTimeout(150_000);
  const a = home.a.page;
  await a.getByRole('button', { name: 'Settings', exact: true }).click();
  await a.getByRole('radio', { name: 'Ari' }).check();
  await a.getByRole('button', { name: 'Save profile' }).click();
  await expect(a.getByRole('status')).toHaveText('Saved.');
  await a.getByRole('button', { name: 'Done', exact: true }).click();
  await savedCopy(a);
  await expect
    .poll(async () => (await readSavedSnapshot(a))?.profile.character_key)
    .toBe('char_05');
  const cached = await a.evaluate(async () => {
    const paths = ['ari-everyday', 'bea', 'kai', 'noor'].flatMap((name) =>
      ['idle', 'run'].map((action) => `/assets/characters/bumblebee/v1/${name}-${action}.png`),
    );
    paths.push('/assets/characters/bumblebee/v1/NOTICE.txt');
    return Promise.all(
      paths.map(async (path) => Boolean(await caches.match(path, { ignoreSearch: true }))),
    );
  });
  expect(cached).toEqual(Array(9).fill(true));
  // Stop background reads before going offline; this checks a genuine cold navigation.
  await a.goto('about:blank');
  await home.a.context.setOffline(true);
  const writes: string[] = [];
  a.on('request', (request) => {
    if (
      request.url().includes('/rest/v1/') &&
      ['POST', 'PATCH', 'PUT', 'DELETE'].includes(request.method())
    )
      writes.push(request.url());
  });
  await a.goto('/');
  await ready(a);
  await expect(
    a.getByRole('status').filter({ hasText: /Showing your last saved copy/ }),
  ).toBeVisible();
  const roomPath = info.outputPath('offline-ari-room.png');
  await a.screenshot({ path: roomPath });
  await info.attach('offline-ari-room', { path: roomPath, contentType: 'image/png' });
  await a.getByRole('button', { name: 'Settings', exact: true }).click();
  await expect(a.getByRole('radio', { name: 'Ari' })).toBeChecked();
  await expect(a.getByRole('button', { name: 'Save profile' })).toBeDisabled();
  expect((await readSavedSnapshot(a))?.profile.character_key).toBe('char_05');
  expect(writes).toEqual([]);
});
