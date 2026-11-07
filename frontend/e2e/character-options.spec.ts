import type { Page, TestInfo } from '@playwright/test';
import { test, expect, ready } from './helpers';

const roomOf = (page: Page) => page.evaluate(() => window.__roomScene?.debugState());

test.use({ debugOverlay: false });

async function choose(page: Page, name: string) {
  await page.getByRole('button', { name: 'Settings', exact: true }).click();
  await page.getByRole('radio', { name, exact: true }).check();
  await page.getByRole('button', { name: 'Save profile' }).click();
  await expect(page.getByRole('status')).toHaveText('Saved.');
  await page.getByRole('button', { name: 'Done', exact: true }).click();
  await ready(page);
}

async function screenshot(page: Page, info: TestInfo, name: string) {
  const path = info.outputPath(`${name}.png`);
  await page.screenshot({ path });
  await info.attach(name, { path, contentType: 'image/png' });
}

test('eight choices fit phones and desktops; all new presets save and render for both players', async ({
  home,
}, info) => {
  test.setTimeout(180_000);
  const a = home.a.page;
  const b = home.b.page;
  await a.getByRole('button', { name: 'Settings', exact: true }).click();
  const group = a.getByRole('radiogroup', { name: 'Character' });
  await expect(group.getByRole('radio')).toHaveCount(8);
  await expect(a.getByRole('radio', { name: 'Luke' })).toBeChecked();
  expect(await a.evaluate(() => document.documentElement.scrollWidth <= innerWidth)).toBe(true);
  expect(
    await group.evaluate((node) => getComputedStyle(node).gridTemplateColumns.split(' ').length),
  ).toBe(2);
  for (const name of ['Luke', 'Max', 'Chloe', 'Ella', 'Ari', 'Bea', 'Kai', 'Noor']) {
    const radio = a.getByRole('radio', { name, exact: true });
    await radio.check();
    await expect(radio).toBeChecked();
    const card = radio.locator('..');
    const bounds = await card.boundingBox();
    expect(bounds!.width).toBeGreaterThanOrEqual(112);
    expect(bounds!.height).toBeGreaterThanOrEqual(112);
  }
  // Draft selection has not changed the persisted or rendered identity.
  expect(await a.evaluate(() => window.__pocket.session.getState().profile.character_key)).toBe(
    'char_01',
  );
  await group.scrollIntoViewIfNeeded();
  const pickerPath = info.outputPath('phone-character-picker.png');
  await group.screenshot({ path: pickerPath });
  await info.attach('phone-character-picker', { path: pickerPath, contentType: 'image/png' });
  await a.getByRole('radio', { name: 'Noor' }).focus();
  await a.keyboard.press('ArrowLeft');
  await expect(a.getByRole('radio', { name: 'Kai' })).toBeChecked();
  await a.setViewportSize({ width: 320, height: 568 });
  expect(await a.evaluate(() => document.documentElement.scrollWidth <= innerWidth)).toBe(true);
  await a.getByRole('button', { name: 'Save profile' }).scrollIntoViewIfNeeded();
  await expect(a.getByRole('button', { name: 'Save profile' })).toBeVisible();
  await a.setViewportSize({ width: 844, height: 390 });
  expect(await a.evaluate(() => document.documentElement.scrollWidth <= innerWidth)).toBe(true);
  await a.getByRole('button', { name: 'Save profile' }).scrollIntoViewIfNeeded();
  await expect(a.getByRole('button', { name: 'Save profile' })).toBeVisible();
  await a.setViewportSize({ width: 1024, height: 900 });
  expect(
    await group.evaluate((node) => getComputedStyle(node).gridTemplateColumns.split(' ').length),
  ).toBe(4);
  await a.getByRole('form', { name: 'Your profile' }).scrollIntoViewIfNeeded();
  await screenshot(a, info, 'desktop-character-picker');
  await a.setViewportSize({ width: 390, height: 760 });
  await a.getByRole('button', { name: 'Done', exact: true }).click();
  await choose(b, 'Bea');
  for (const [name, key] of [
    ['Ari', 'char_05'],
    ['Bea', 'char_06'],
    ['Kai', 'char_07'],
    ['Noor', 'char_08'],
  ]) {
    await choose(a, name);
    await expect.poll(async () => (await roomOf(a))?.mine.character).toBe(key);
    await expect.poll(async () => (await roomOf(b))?.theirs?.character).toBe(key);
    const avatar = (await roomOf(a))!.mine;
    expect(avatar).toMatchObject({
      frameWidth: 32,
      frameHeight: 32,
      originX: 0.5,
      originY: 1,
      texture: `${key}_idle`,
    });
    expect(avatar.feetY).toBe(Math.round(avatar.y + 8));
    expect(avatar.labelY).toBe(Math.round(avatar.y - 28));
    expect(avatar.depth).toBe(avatar.y);
    expect((await roomOf(a))!.characterResources).toEqual({ textures: 16, animations: 64 });
  }
  await screenshot(a, info, 'room-noor-and-bea');
  await b.reload();
  await ready(b);
  await expect.poll(async () => (await roomOf(b))?.theirs?.character).toBe('char_08');
  await a.reload();
  await ready(a);
  await expect.poll(async () => (await roomOf(a))?.mine.character).toBe('char_08');
  await a.keyboard.down('ArrowRight');
  await expect.poll(async () => (await roomOf(a))?.mine.texture).toBe('char_08_run');
  await a.keyboard.up('ArrowRight');
  await expect.poll(async () => (await roomOf(a))?.mine.anim).toBe('idle');
  const moved = (await roomOf(a))!.mine;
  expect(moved.dir).toBe('right');
  expect(Number(moved.frame)).toBeLessThan(4);
  // Repeated family changes retain a bounded shared catalogue.
  await choose(a, 'Chloe');
  expect((await roomOf(a))!.mine.frameWidth).toBe(16);
  await choose(a, 'Noor');
  expect((await roomOf(a))!.characterResources).toEqual({ textures: 16, animations: 64 });
});

test('a missing new sheet falls back safely and the saved choice recovers after reload', async ({
  home,
}) => {
  const a = home.a.page;
  const sheet = '**/assets/characters/bumblebee/v1/ari-everyday-run.png';
  await a.route(sheet, (route) => route.fulfill({ status: 404, body: '' }));
  await choose(a, 'Ari');
  await expect.poll(async () => (await roomOf(a))?.mine.character).toBe('char_01');
  expect(await a.evaluate(() => window.__pocket.session.getState().profile.character_key)).toBe(
    'char_05',
  );
  await a.keyboard.down('ArrowRight');
  await expect.poll(async () => (await roomOf(a))?.mine.texture).toBe('char_01_run');
  await a.keyboard.up('ArrowRight');
  await a.unroute(sheet);
  await a.reload();
  await ready(a);
  await expect.poll(async () => (await roomOf(a))?.mine.character).toBe('char_05');
});
