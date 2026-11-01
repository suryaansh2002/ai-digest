import { test, expect } from './helpers';
import { browserEnvironment } from '../scripts/browser-environment';

test('actual notification API verifies tokens, keeps subscriptions private and cleans them', async ({
  home,
  request,
}) => {
  const env = browserEnvironment(process.env);
  const a = home.a.page;
  await a.getByRole('button', { name: 'Settings', exact: true }).click();
  await expect(a.getByRole('region', { name: 'Notifications' })).toContainText(
    'Notifications are not set up on this server yet.',
  );
  const token = async (page: import('@playwright/test').Page) =>
    page.evaluate(
      async () => (await window.__pocket.supabase.auth.getSession()).data.session!.access_token,
    );
  const ta = await token(a);
  const tb = await token(home.b.page);
  const endpoint = `https://push.example.test/browser-${crypto.randomUUID()}`;
  const body = { endpoint, keys: { p256dh: 'synthetic-key', auth: 'synthetic-auth' } };
  const url = `${env.controlURL}/pocket/v1/push/subscribe`;
  expect((await request.post(url, { data: body })).status()).toBe(401);
  for (let index = 0; index < 2; index++)
    expect(
      (
        await request.post(url, { headers: { Authorization: `Bearer ${ta}` }, data: body })
      ).status(),
    ).toBe(204);
  const subscriptions = (page: import('@playwright/test').Page) =>
    page.evaluate(
      async () =>
        (await window.__pocket.supabase.from('push_subscriptions').select('endpoint')).data,
    );
  expect(await subscriptions(a)).toEqual([{ endpoint }]);
  expect(await subscriptions(home.b.page)).toEqual([]);
  expect(
    (
      await request.delete(url, { headers: { Authorization: `Bearer ${tb}` }, data: { endpoint } })
    ).status(),
  ).toBe(204);
  expect(await subscriptions(a)).toEqual([{ endpoint }]);
  expect(
    (
      await request.delete(url, { headers: { Authorization: `Bearer ${ta}` }, data: { endpoint } })
    ).status(),
  ).toBe(204);
  expect(await subscriptions(a)).toEqual([]);
});
