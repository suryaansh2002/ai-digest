import { expect, test } from '@playwright/test';
import { debug, pair, roomOf } from './helpers';

const stamp = Date.now() + 4;

test('settings, guide, sound, motion, avatar, offline', async ({ browser }) => {
  const { a, b } = await pair(browser, stamp);
  await expect.poll(async () => (await roomOf(a))?.id).toBeTruthy();

  // --- sound is ON by default; switching it off sticks across a reload
  await a.getByRole('button', { name: 'Settings' }).click();
  const sound = a.getByRole('switch', { name: 'Sound effects' });
  await expect(sound).toBeChecked();
  await sound.uncheck();
  await a.reload();
  await a.getByRole('button', { name: 'Settings' }).click();
  await expect(a.getByRole('switch', { name: 'Sound effects' })).not.toBeChecked();
  await a.getByRole('switch', { name: 'Sound effects' }).check();

  // --- reduce-motion override sets the page attribute
  await a.getByLabel('Animations').selectOption('reduce');
  await expect(a.locator('html')).toHaveAttribute('data-motion', 'reduce');
  await a.getByLabel('Animations').selectOption('system');
  await expect(a.locator('html')).not.toHaveAttribute('data-motion', /.+/);

  // --- guide: opens, shows the real rules, jumps to a section, closes
  await a.getByRole('button', { name: 'How Pocket Home works' }).click();
  await expect(a.getByRole('heading', { name: 'How Pocket Home works', level: 1 })).toBeVisible();
  await expect(a.getByRole('heading', { name: 'Coins: how to earn and spend' })).toBeAttached();
  await expect(a.getByText('Post your daily photo').first()).toBeAttached();
  await expect(a.getByRole('cell', { name: 'Brick fireplace' })).toBeAttached(); // generated price table
  await a.getByRole('link', { name: 'Pets', exact: true }).click();
  await a.getByRole('button', { name: 'Back' }).click();
  await expect(a.getByRole('heading', { name: 'Settings' })).toBeVisible();

  // --- avatar picker: choose Bob + a colour; the partner sees it live
  await a.getByRole('radio', { name: 'Bob' }).click();
  await a.getByRole('button', { name: 'Colour #8CC8FF' }).click();
  await a.getByLabel('Display name').fill('Ada B');
  await a.getByRole('button', { name: 'Save profile' }).click();
  await expect(a.getByText('Saved.')).toBeVisible();
  await expect
    .poll(async () => b.evaluate(() => (window as unknown as { __pocket: { session: { getState: () => { members: Array<{ display_name: string; character_key: string; accent_color: string }> } } } }).__pocket.session.getState().members.map((m) => `${m.display_name}|${m.character_key}|${m.accent_color}`)), { timeout: 15_000 })
    .toContain('Ada B|char_04|#8CC8FF');
  await a.getByRole('button', { name: 'Done' }).click();

  // --- loading skeleton, then the room; debug overlay with ?debug=1
  await a.goto('/?debug=1');
  await expect(a.locator('canvas')).toBeVisible();
  await expect(a.getByTestId('debug')).toContainText('fps');
  await expect(a.getByTestId('debug')).toContainText('connected', { timeout: 15_000 });

  // --- offline (the dev server has no service worker, so start from a room that's already loaded)
  await a.context().setOffline(true);
  await expect(a.getByRole('status').filter({ hasText: "You're offline" })).toBeVisible();
  await expect(a.getByRole('button', { name: 'Edit room' })).toBeDisabled();
  await expect(a.locator('canvas')).toBeVisible();
  await a.getByRole('button', { name: 'Quests' }).click();
  await expect(a.getByRole('button', { name: "You're offline" })).toBeDisabled();
  await a.getByRole('button', { name: 'Shop' }).click();
  await expect(a.getByRole('button', { name: 'Offline' }).first()).toBeDisabled();
  await a.context().setOffline(false);
  await expect(a.getByRole('status').filter({ hasText: "You're offline" })).toBeHidden({ timeout: 15_000 });
  await a.getByRole('button', { name: 'Room' }).click();
  await expect(a.getByRole('button', { name: 'Edit room' })).toBeEnabled({ timeout: 15_000 });
  expect((await debug(a))?.mine).toBeTruthy();
});
