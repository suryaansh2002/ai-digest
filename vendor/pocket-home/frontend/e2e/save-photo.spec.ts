import { readFileSync } from 'node:fs';
import type { Page } from '@playwright/test';
import { expect, postPhoto, test } from './helpers';

/** Posts one photo each (the reveal rule needs both), then opens Ada's photo as Bo. */
async function openAdasPhoto(home: Parameters<Parameters<typeof test>[2]>[0]['home']) {
  const a = home.a.page;
  const b = home.b.page;
  await postPhoto(a, 'From Ada');
  await postPhoto(b, 'From Bo');
  await b.getByRole('button', { name: 'Feed', exact: true }).click();
  await b
    .getByRole('article', { name: "Ada's post" })
    .getByRole('button', { name: 'Open photo' })
    .click();
  const gallery = b.getByRole('dialog', { name: 'Photo' });
  await expect(gallery.getByText('From Ada', { exact: true })).toBeVisible();
  return { b, gallery };
}

/** Pretend this browser can or cannot share files, whatever the test browser really does. */
const setSharing = (page: Page, mode: 'none' | 'files') =>
  page.evaluate((m) => {
    const w = window as unknown as { __shared?: { name: string; type: string; size: number }[] };
    w.__shared = [];
    const define = (name: string, value: unknown) =>
      Object.defineProperty(navigator, name, { value, configurable: true });
    if (m === 'none') {
      define('share', undefined);
      define('canShare', undefined);
    } else {
      define('canShare', () => true);
      define('share', async (data: { files: File[] }) => {
        for (const f of data.files) w.__shared!.push({ name: f.name, type: f.type, size: f.size });
      });
    }
  }, mode);

test('a photo can be saved from the gallery as a download, including your partner’s', async ({
  home,
}) => {
  const { b, gallery } = await openAdasPhoto(home);
  await setSharing(b, 'none');
  const downloading = b.waitForEvent('download');
  await gallery.getByRole('button', { name: 'Save photo' }).click();
  const download = await downloading;
  expect(download.suggestedFilename()).toMatch(/^pocket-home-\d{4}-\d{2}-\d{2}-ada\.jpg$/);
  const bytes = readFileSync((await download.path())!);
  expect(bytes.length).toBeGreaterThan(5_000);
  expect([bytes[0], bytes[1]]).toEqual([0xff, 0xd8]); // a real JPEG
  await expect(b.getByText('Photo saved')).toBeVisible();
  await expect(gallery.getByRole('button', { name: 'Save photo' })).toBeEnabled();
});

test('on a phone the photo goes to the share sheet, where Save Image puts it in Photos', async ({
  home,
}) => {
  const { b, gallery } = await openAdasPhoto(home);
  await setSharing(b, 'files');
  let downloaded = false;
  b.on('download', () => (downloaded = true));
  await gallery.getByRole('button', { name: 'Save photo' }).click();
  await expect
    .poll(() => b.evaluate(() => (window as unknown as { __shared: unknown[] }).__shared.length))
    .toBe(1);
  const [file] = await b.evaluate(
    () =>
      (window as unknown as { __shared: { name: string; type: string; size: number }[] }).__shared,
  );
  expect(file.name).toMatch(/^pocket-home-\d{4}-\d{2}-\d{2}-ada\.jpg$/);
  expect(file.type).toBe('image/jpeg');
  expect(file.size).toBeGreaterThan(5_000);
  expect(downloaded).toBe(false);
});

test('saving is switched off while offline', async ({ home }) => {
  const { b, gallery } = await openAdasPhoto(home);
  await b.context().setOffline(true);
  await expect(gallery.getByRole('button', { name: 'Save photo' })).toBeDisabled();
  await b.context().setOffline(false);
  await expect(gallery.getByRole('button', { name: 'Save photo' })).toBeEnabled();
});

test('the gallery header fits Save, Zoom and Close on the smallest phone', async ({ home }) => {
  const { b, gallery } = await openAdasPhoto(home);
  await b.setViewportSize({ width: 320, height: 568 });
  const boxes = await Promise.all(
    ['Save photo', 'Zoom in', 'Close'].map(async (name) => {
      const box = await gallery.getByRole('button', { name }).first().boundingBox();
      return { name, box: box! };
    }),
  );
  for (const { name, box } of boxes) {
    expect(box.x, `${name} starts on screen`).toBeGreaterThanOrEqual(0);
    expect(box.x + box.width, `${name} ends on screen`).toBeLessThanOrEqual(320);
    expect(box.height, `${name} is tall enough to tap`).toBeGreaterThanOrEqual(44);
  }
  const sorted = [...boxes].sort((p, q) => p.box.x - q.box.x);
  for (let i = 1; i < sorted.length; i++)
    expect(
      sorted[i].box.x,
      `${sorted[i].name} clear of ${sorted[i - 1].name}`,
    ).toBeGreaterThanOrEqual(sorted[i - 1].box.x + sorted[i - 1].box.width);
});
