import { browserEnvironment } from '../scripts/browser-environment';
import { test, expect, ready } from './helpers';

const ARRIVED = '/v1/presence/arrived';

test('opening the app tells nobody while my partner is already in the house', async ({ home }) => {
  const a = home.a.page;
  const calls: string[] = [];
  a.on('request', (request) => {
    if (request.url().endsWith(ARRIVED)) calls.push(request.method());
  });
  await a.reload();
  await ready(a);
  await a.waitForTimeout(7000); // longer than the few seconds the app waits before deciding
  expect(calls).toEqual([]);
});

test('opening the app with my partner away tells them once, and again only after the cooldown', async ({
  home,
  request,
}) => {
  test.setTimeout(120_000);
  const a = home.a.page;
  // Offline for A, without closing the page: closing it can cut off its own in-flight ping, which WebKit
  // reports as an access-control page error that this harness (rightly) treats as a failure.
  await home.b.pauseRealtime();
  const arrived = () =>
    a.waitForResponse((r) => r.url().endsWith(ARRIVED) && r.request().method() === 'POST', {
      timeout: 30_000,
    });

  const first = arrived();
  await a.reload();
  const response = await first;
  expect(response.status()).toBe(200);
  // The partner has no push subscription in this environment: a quiet success, not an error.
  expect(await response.json()).toEqual({ sent: 0, reason: 'sent' });
  const body = response.request().postDataJSON() as { area_id?: string };
  expect(Object.keys(body).every((key) => key === 'area_id')).toBe(true);

  // Reopening straight away is inside the hour: the server says so and nothing goes. Asked directly rather than
  // by a second reload: the developer overlay's own five-second ping would sit in flight at that moment, and
  // WebKit reports a request cut off by a reload as an access-control page error.
  const token = await a.evaluate(
    async () => (await window.__pocket.supabase.auth.getSession()).data.session!.access_token,
  );
  const url = `${browserEnvironment(process.env).controlURL}/pocket${ARRIVED}`;
  const again = await request.post(url, {
    headers: { Authorization: `Bearer ${token}` },
    data: {},
  });
  expect(again.status()).toBe(200);
  expect(await again.json()).toEqual({ sent: 0, reason: 'cooldown' });
});

test('the setting turns it off, and the server never takes a recipient or wording from the client', async ({
  home,
  request,
}) => {
  const a = home.a.page;
  // Offline for A, without closing the page: closing it can cut off its own in-flight ping, which WebKit
  // reports as an access-control page error that this harness (rightly) treats as a failure.
  await home.b.pauseRealtime();
  await a.getByRole('button', { name: 'Settings', exact: true }).click();
  await expect(a.getByText('Checking...')).toHaveCount(0); // the Setup check has finished
  const toggle = a.getByRole('switch', {
    name: new RegExp(`Tell ${home.b.credentials.name} when I come home`),
  });
  await expect(toggle).toBeChecked();
  await toggle.uncheck();
  const calls: string[] = [];
  a.on('request', (r) => {
    if (r.url().endsWith(ARRIVED)) calls.push(r.method());
  });
  await a.reload();
  await ready(a);
  await a.waitForTimeout(7000);
  expect(calls).toEqual([]);

  // The API: a token is required and extra fields are ignored; the recipient is never a parameter.
  const token = await a.evaluate(
    async () => (await window.__pocket.supabase.auth.getSession()).data.session!.access_token,
  );
  const url = `${browserEnvironment(process.env).controlURL}/pocket${ARRIVED}`;
  expect((await request.post(url, { data: {} })).status()).toBe(401);
  const auth = { Authorization: `Bearer ${token}` };
  expect(
    (await request.post(url, { headers: auth, data: { area_id: 'not-a-uuid' } })).status(),
  ).toBe(422);
  expect(
    (await request.post(url, { headers: auth, data: { to: 'someone', body: 'hi' } })).status(),
  ).toBe(200);
});
