import { test, expect } from './helpers';
import { browserEnvironment } from '../scripts/browser-environment';

test('a nudge is sent through the real server and only for a signed-in user and a preset', async ({
  home,
  request,
}) => {
  const env = browserEnvironment(process.env);
  const a = home.a.page;
  const b = home.b.page;
  await a.getByRole('button', { name: 'Nudge' }).click();
  await expect(a.getByRole('dialog', { name: `Nudge ${home.b.credentials.name}` })).toBeVisible();
  const sent = a.waitForResponse(
    (r) => r.url().endsWith('/v1/nudge') && r.request().method() === 'POST',
  );
  await a.getByRole('button', { name: 'Hug' }).click();
  const response = await sent;
  expect(response.status()).toBe(200);
  expect(response.request().postDataJSON()).toEqual({ kind: 'hug' });
  // The partner has no push subscription in this environment: a quiet success, not an error.
  expect(await response.json()).toEqual({ sent: 0 });
  await expect(a.getByText(`Sent to ${home.b.credentials.name}`)).toBeVisible();
  await expect(a.getByRole('dialog')).toHaveCount(0);

  // The partner sees the button too, and it is hidden while editing.
  await expect(b.getByRole('button', { name: 'Nudge' })).toBeVisible();
  await a.getByRole('button', { name: 'Edit room' }).click();
  await expect(a.getByRole('button', { name: 'Nudge' })).toHaveCount(0);
  await a.getByRole('button', { name: 'Done', exact: true }).click();
  await expect(a.getByRole('button', { name: 'Nudge' })).toBeVisible();

  // The API itself: a token and a preset are required; the recipient is never a parameter.
  const token = await a.evaluate(
    async () => (await window.__pocket.supabase.auth.getSession()).data.session!.access_token,
  );
  const url = `${env.controlURL}/pocket/v1/nudge`;
  expect((await request.post(url, { data: { kind: 'hug' } })).status()).toBe(401);
  const auth = { Authorization: `Bearer ${token}` };
  expect(
    (await request.post(url, { headers: auth, data: { kind: 'anything I like' } })).status(),
  ).toBe(422);
  expect(
    (await request.post(url, { headers: auth, data: { kind: 'miss', to: 'someone' } })).status(),
  ).toBe(200);
});

test('the nudge menu is grouped, remembers recent sends and sends the new presets', async ({
  home,
}) => {
  const a = home.a.page;
  await a.getByRole('button', { name: 'Nudge' }).click();
  for (const group of ['Affection', 'Support', 'Through the day'])
    await expect(a.getByRole('region', { name: group })).toBeVisible();
  await expect(a.getByRole('region', { name: 'Recent' })).toHaveCount(0);
  for (const [label, kind] of [
    ['Goodnight', 'night'],
    ['No photo yet?', 'photo'],
  ] as const) {
    const sent = a.waitForResponse(
      (r) => r.url().endsWith('/v1/nudge') && r.request().method() === 'POST',
    );
    await a
      .getByRole('region', { name: 'Through the day' })
      .getByRole('button', { name: label })
      .click();
    const response = await sent;
    expect(response.status()).toBe(200);
    expect(response.request().postDataJSON()).toEqual({ kind });
    await expect(a.getByRole('dialog')).toHaveCount(0);
    await a.getByRole('button', { name: 'Nudge' }).click();
  }
  await expect(a.getByRole('region', { name: 'Recent' }).getByRole('button')).toHaveText([
    'No photo yet?',
    'Goodnight',
  ]);
});

test('a slow nudge shows what is happening, then confirms', async ({ home }) => {
  const a = home.a.page;
  let release: () => void = () => {};
  const held = new Promise<void>((resolve) => (release = resolve));
  await a.route('**/v1/nudge', async (route) => {
    await held;
    await route.continue();
  });
  await a.getByRole('button', { name: 'Nudge' }).click();
  await a.getByRole('button', { name: 'Hug' }).click();
  const sending = a.getByRole('button', { name: 'Sending…' });
  await expect(sending).toBeVisible();
  await expect(sending).toBeDisabled();
  await expect(
    a.getByRole('status').filter({ hasText: `Sending to ${home.b.credentials.name}` }),
  ).toBeVisible();
  await expect(a.getByRole('button', { name: 'Miss you' })).toBeDisabled();
  release();
  await expect(a.getByText(`Sent to ${home.b.credentials.name}`)).toBeVisible();
  await expect(a.getByRole('dialog')).toHaveCount(0);
});
