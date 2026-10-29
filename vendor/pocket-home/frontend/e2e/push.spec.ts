import { expect, test, type Page } from '@playwright/test';
import { readFileSync } from 'node:fs';
import { resolve } from 'node:path';
import { pair } from './helpers';

const stamp = Date.now() + 7;
const API = 'http://localhost:8000';
const envLocal = readFileSync(resolve(process.cwd(), '.env.local'), 'utf8');
const SUPABASE = envLocal.match(/VITE_SUPABASE_URL=(\S+)/)![1];
const ANON = envLocal.match(/VITE_SUPABASE_ANON_KEY=(\S+)/)![1];

const token = (page: Page) =>
  page.evaluate(() => {
    const k = Object.keys(localStorage).find((x) => x.startsWith('sb-') && x.endsWith('-auth-token'))!;
    return (JSON.parse(localStorage.getItem(k)!) as { access_token: string }).access_token;
  });

const myRows = async (t: string) =>
  (await (await fetch(`${SUPABASE}/rest/v1/push_subscriptions?select=endpoint`, { headers: { apikey: ANON, Authorization: `Bearer ${t}` } })).json()) as Array<{ endpoint: string }>;

test('notifications: settings toggle shows, server subscribe/unsubscribe is per-user', async ({ browser }) => {
  const up = await fetch(`${API}/health`).then((r) => r.ok).catch(() => false);
  test.skip(!up, 'start the backend (uvicorn on :8000) to run this');

  const { a, b } = await pair(browser, stamp);
  await a.getByRole('button', { name: 'Settings' }).click();
  await expect(a.getByRole('region', { name: 'Notifications' })).toBeVisible();
  await expect(a.getByRole('button', { name: 'Turn notifications on' })).toBeVisible();
  await a.getByRole('button', { name: 'Done' }).click();

  const ta = await token(a);
  const tb = await token(b);
  const endpoint = `https://push.example.test/e2e-${stamp}`;
  const body = JSON.stringify({ endpoint, keys: { p256dh: 'BPk', auth: 'au' } });
  const headers = (t: string) => ({ Authorization: `Bearer ${t}`, 'Content-Type': 'application/json' });

  expect((await fetch(`${API}/v1/push/subscribe`, { method: 'POST', headers: { 'Content-Type': 'application/json' }, body })).status).toBe(401);
  expect((await fetch(`${API}/v1/push/subscribe`, { method: 'POST', headers: headers(ta), body })).status).toBe(204);
  expect((await fetch(`${API}/v1/push/subscribe`, { method: 'POST', headers: headers(ta), body })).status).toBe(204); // idempotent
  expect((await myRows(ta)).map((r) => r.endpoint)).toEqual([endpoint]);
  expect(await myRows(tb)).toEqual([]); // partner can't see it

  // B trying to remove A's subscription removes nothing
  await fetch(`${API}/v1/push/subscribe`, { method: 'DELETE', headers: headers(tb), body: JSON.stringify({ endpoint }) });
  expect(await myRows(ta)).toHaveLength(1);

  expect((await fetch(`${API}/v1/push/subscribe`, { method: 'DELETE', headers: headers(ta), body: JSON.stringify({ endpoint }) })).status).toBe(204);
  expect(await myRows(ta)).toEqual([]);

});
