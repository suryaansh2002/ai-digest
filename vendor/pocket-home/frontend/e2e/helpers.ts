import { readFileSync } from 'node:fs';
import { resolve } from 'node:path';
import type { Browser, Page } from '@playwright/test';

export const password = 'e2e-password-123';

export type Debug = {
  mine: { x: number; y: number; anim: string };
  theirs: { x: number; y: number; anim: string } | null;
  tileToScreen: (t: { x: number; y: number }) => { x: number; y: number };
  worldToScreen: (x: number, y: number) => { x: number; y: number };
  pets: Array<{ id: string; x: number; y: number; anim: string; sleeping: boolean }>;
};

export const debug = (page: Page) =>
  page.evaluate(() => {
    const s = (window as unknown as { __roomScene?: { debugState: () => Debug } }).__roomScene;
    const d = s?.debugState();
    return d ? { mine: d.mine, theirs: d.theirs } : null;
  });

export const tileScreen = (page: Page, t: { x: number; y: number }) =>
  page.evaluate(
    (tile) => (window as unknown as { __roomScene: { debugState: () => Debug } }).__roomScene.debugState().tileToScreen(tile),
    t,
  );

type Pocket = { items: { getState: () => { items: Array<Record<string, unknown>> } }; session: { getState: () => { room: Record<string, unknown> | null } } };
export const itemsOf = (page: Page) =>
  page.evaluate(() => (window as unknown as { __pocket: Pocket }).__pocket.items.getState().items);
export const roomOf = (page: Page) =>
  page.evaluate(() => (window as unknown as { __pocket: Pocket }).__pocket.session.getState().room);

export async function signUp(page: Page, name: string, email: string) {
  await page.goto('/');
  await page.getByRole('button', { name: 'New here? Create an account' }).click();
  await page.getByLabel('Your name').fill(name);
  await page.getByLabel('Email').fill(email);
  await page.getByLabel('Password').fill(password);
  await page.getByRole('button', { name: 'Create account' }).click();
}

/** Two signed-up, paired people in the same room. */
export async function pair(browser: Browser, stamp: number) {
  const mk = async () => (await browser.newContext({ viewport: { width: 390, height: 760 } })).newPage();
  const a = await mk();
  const b = await mk();
  await signUp(a, 'Ada', `e2e-a-${stamp}@example.com`);
  await a.getByRole('button', { name: 'Create our room' }).click();
  await a.getByRole('button', { name: 'Settings' }).click();
  const code = (await a.locator('strong.tracking-widest').innerText()).trim();
  await a.getByRole('button', { name: 'Done' }).click();
  await signUp(b, 'Bo', `e2e-b-${stamp}@example.com`);
  await b.getByLabel('Invite code').fill(code);
  await b.getByRole('button', { name: 'Join room' }).click();
  await a.locator('canvas').waitFor();
  await b.locator('canvas').waitFor();
  return { a, b };
}

export function adminToken(): string | null {
  try {
    const m = readFileSync(resolve(process.cwd(), '../.env.admin'), 'utf8').match(/SUPABASE_ACCESS_TOKEN=(\S+)/);
    return m?.[1] ?? null;
  } catch {
    return null;
  }
}

/**
 * Runs SQL on the live project using the admin token in ../.env.admin. The live project holds your
 * real data, so every statement MUST be scoped to the test's own room: write `{room}` in it and it is
 * replaced with that room's id. Statements without `{room}` are refused.
 */
export async function adminSqlForRoom(roomId: string, query: string) {
  if (!query.includes('{room}') || !/where\s/i.test(query)) throw new Error('adminSqlForRoom: query must have a WHERE clause using {room}');
  if (!/^[0-9a-f-]{36}$/.test(roomId)) throw new Error('adminSqlForRoom: bad room id');
  const env = readFileSync(resolve(process.cwd(), '.env.local'), 'utf8');
  const ref = env.match(/VITE_SUPABASE_URL=https:\/\/(\w+)\.supabase\.co/)![1];
  const res = await fetch(`https://api.supabase.com/v1/projects/${ref}/database/query`, {
    method: 'POST',
    headers: { Authorization: `Bearer ${adminToken()}`, 'Content-Type': 'application/json' },
    body: JSON.stringify({ query: query.replaceAll('{room}', roomId) }),
  });
  if (!res.ok) throw new Error(`admin sql failed: ${res.status} ${await res.text()}`);
  return res.json();
}

export const petsDebug = (page: Page) =>
  page.evaluate(() => {
    const s = (window as unknown as { __roomScene?: { debugState: () => Debug | null } }).__roomScene;
    return s?.debugState()?.pets ?? [];
  });
export const petsOf = (page: Page) =>
  page.evaluate(() => (window as unknown as { __pocket: { pets: { getState: () => { pets: Array<Record<string, unknown>> } } } }).__pocket.pets.getState().pets);
