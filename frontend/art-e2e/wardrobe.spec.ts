import { expect, test } from '@playwright/test';
import manifest from '../art/wardrobe-spike/generated/proof.generated.json' with { type: 'json' };
import { writeFile } from 'node:fs/promises';

test.beforeEach(async ({ page }) => {
  await page.goto('/art/wardrobe-spike/');
  await expect(page.locator('#status')).toContainText('Ready:');
});

test('all prepared looks animate with native frames and no backend requests', async ({
  page,
}, testInfo) => {
  const errors: string[] = [];
  page.on('pageerror', (error) => errors.push(error.message));
  page.on('requestfailed', (request) => errors.push(request.url()));
  const foreign: string[] = [];
  page.on('request', (request) => {
    if (new URL(request.url()).origin !== 'http://127.0.0.1:4179') foreign.push(request.url());
  });
  await page.reload();
  await expect(page.locator('#status')).toContainText('Ready:');
  const initialTextures = await page.evaluate(() => window.wardrobeProof.snapshot().textures);
  for (const look of manifest.looks) {
    await page.locator('#look').selectOption(look.id);
    for (const action of ['idle', 'run'] as const) {
      await page.locator('#action').selectOption(action);
      for (const direction of ['right', 'up', 'left', 'down']) {
        await page.locator('#direction').selectOption(direction);
        const snapshot = await page.evaluate(() => window.wardrobeProof.snapshot());
        expect(snapshot).toMatchObject({
          look: look.id,
          action,
          direction,
          frameCount: 4,
          frameWidth: 32,
          frameHeight: 32,
          frameRate: manifest.auditionFps[action],
          originX: 0.5,
          originY: 1,
          textures: initialTextures,
        });
        const start = manifest.directions.indexOf(direction) * 4;
        expect(snapshot.frame).toBeGreaterThanOrEqual(start);
        expect(snapshot.frame).toBeLessThan(start + 4);
        expect(snapshot.feetY - snapshot.y).toBe(8);
      }
    }
  }
  const frame = await page.evaluate(() => window.wardrobeProof.snapshot().frame);
  await expect
    .poll(() => page.evaluate(() => window.wardrobeProof.snapshot().frame))
    .not.toBe(frame);
  expect(errors).toEqual([]);
  expect(foreign).toEqual([]);
  await page.locator('#look').selectOption('ari-stripes');
  await page.locator('#action').selectOption('idle');
  await page.getByRole('button', { name: 'Pause', exact: true }).click();
  await page.locator('#room').screenshot({ path: testInfo.outputPath('room-desktop.png') });
});

test('outfit and person comparisons reuse prepared layers while preserving feet and labels', async ({
  page,
}) => {
  await page.getByRole('button', { name: 'Pause', exact: true }).click();
  const original = await page.evaluate(() => window.wardrobeProof.snapshot());
  for (const id of manifest.outfitCheck.slice(1)) {
    await page.locator('#look').selectOption(id);
    const changed = await page.evaluate(() => window.wardrobeProof.snapshot());
    expect(changed.personHashes).toEqual(original.personHashes);
    expect(changed.outfitHashes).not.toEqual(original.outfitHashes);
    expect([changed.x, changed.y, changed.feetY, changed.depth]).toEqual([
      original.x,
      original.y,
      original.feetY,
      original.depth,
    ]);
  }
  for (const id of manifest.personCheck.slice(1)) {
    await page.locator('#look').selectOption(id);
    const changed = await page.evaluate(() => window.wardrobeProof.snapshot());
    expect(changed.outfitHashes).toEqual(original.outfitHashes);
    expect(changed.personHashes).not.toEqual(original.personHashes);
  }
  const tight = await page.evaluate(() => window.wardrobeProof.snapshot());
  await page.locator('#label-space').check();
  const spaced = await page.evaluate(() => window.wardrobeProof.snapshot());
  expect(spaced.labelGap - tight.labelGap).toBe(4);
  expect(spaced.feetY).toBe(tight.feetY);
  expect(spaced.labelBottom).toBeLessThan(spaced.feetY);
});

test('room depth, phone-sized canvas and moving preview use the existing world scale', async ({
  page,
}, testInfo) => {
  await page.setViewportSize({ width: 390, height: 844 });
  await expect
    .poll(() => page.locator('#room canvas').evaluate((node) => node.clientWidth))
    .toBe(358);
  await expect
    .poll(() => page.locator('#room canvas').evaluate((node) => node.clientHeight))
    .toBeLessThanOrEqual(270);
  expect(
    await page.locator('#room canvas').evaluate((node) => node.clientHeight),
  ).toBeGreaterThanOrEqual(268);
  expect(await page.evaluate(() => document.documentElement.scrollWidth)).toBe(390);
  await page.locator('#position').selectOption('behind');
  const behind = await page.evaluate(() => window.wardrobeProof.snapshot());
  expect(behind.depth).toBeLessThan(behind.sofaDepth);
  await page.locator('#position').selectOption('front');
  const front = await page.evaluate(() => window.wardrobeProof.snapshot());
  expect(front.depth).toBeGreaterThan(front.sofaDepth);
  await page.getByRole('button', { name: 'Pause', exact: true }).click();
  await page.locator('#room').screenshot({ path: testInfo.outputPath('room-phone-front.png') });
  await page.locator('#position').selectOption('behind');
  await page.locator('#room').screenshot({ path: testInfo.outputPath('room-phone-behind.png') });
  await page.locator('#label-space').check();
  await page.getByRole('button', { name: 'Walk across room' }).click();
  const first = await page.evaluate(() => window.wardrobeProof.snapshot());
  await expect.poll(() => page.evaluate(() => window.wardrobeProof.snapshot().x)).not.toBe(first.x);
  const moving = await page.evaluate(() => window.wardrobeProof.snapshot());
  expect(moving.action).toBe('run');
  expect(moving.feetY).toBe(moving.y + 8);
  await page.getByRole('button', { name: 'Pause', exact: true }).click();
  await page.screenshot({ path: testInfo.outputPath('proof-phone.png'), fullPage: true });
});

test('reduced motion starts still and disposing removes the renderer', async ({ page }) => {
  await page.emulateMedia({ reducedMotion: 'reduce' });
  await page.reload();
  await expect(page.locator('#status')).toContainText('Ready:');
  expect(await page.evaluate(() => window.wardrobeProof.snapshot().playing)).toBe(false);
  await expect(page.getByRole('button', { name: 'Play', exact: true })).toBeVisible();
  const frame = await page.evaluate(() => window.wardrobeProof.snapshot().frame);
  await page.locator('#look').selectOption('copper-buns');
  expect(await page.evaluate(() => window.wardrobeProof.snapshot().frame)).toBe(frame);
  await page.evaluate(() => {
    window.wardrobeProof.dispose();
    window.wardrobeProof.dispose();
  });
  await expect(page.locator('#status')).toContainText('Disposed:');
  await expect(page.locator('canvas')).toHaveCount(0);
  await expect(page.locator('#look')).toBeDisabled();
});

test('each native frame preserves feet, headroom and source dimensions', async ({
  page,
}, testInfo) => {
  await page.getByRole('button', { name: 'Pause', exact: true }).click();
  await expect(page.locator('#frame')).toBeEnabled();
  const inspected = await page.evaluate(
    async ({ ids, directions }) => {
      const choose = (id: string, value: string) => {
        const select = document.getElementById(id) as HTMLSelectElement;
        select.value = value;
        select.dispatchEvent(new Event('change', { bubbles: true }));
      };
      const results = [];
      for (const id of ids) {
        choose('look', id);
        for (const action of ['idle', 'run']) {
          choose('action', action);
          for (const direction of directions) {
            choose('direction', direction);
            for (let frame = 0; frame < 4; frame++) {
              choose('frame', String(frame));
              await new Promise<void>((resolve) => requestAnimationFrame(() => resolve()));
              results.push(window.wardrobeProof.snapshot());
            }
          }
        }
      }
      return results;
    },
    { ids: manifest.looks.map((look) => look.id), directions: manifest.directions },
  );
  expect(inspected).toHaveLength(256);
  for (let index = 0; index < inspected.length; index++) {
    const state = inspected[index];
    expect(state.frame).toBe(manifest.directions.indexOf(state.direction) * 4 + (index % 4));
    expect(state.frameWidth).toBe(32);
    expect(state.frameHeight).toBe(32);
    expect(state.feetY - state.y).toBe(8);
    expect(state.labelGap).toBeGreaterThanOrEqual(1);
  }
  await page.locator('#room').screenshot({ path: testInfo.outputPath('phase-4-frame-detail.png') });
});

test('repeated appearance changes keep bounded prepared textures and release renderer resources', async ({
  page,
}, testInfo) => {
  const requests: string[] = [];
  const errors: string[] = [];
  page.on('request', (request) => {
    if (request.url().startsWith('http')) requests.push(request.url());
  });
  page.on('pageerror', (error) => errors.push(error.message));
  const before = await page.evaluate(() => window.wardrobeProof.resources());
  expect(before.preparedTextureCount).toBe(16);
  expect(before.preparedPixelBytes).toBe(1_048_576);
  const samples = await page.evaluate(
    async (ids) => {
      const samples = [];
      const select = document.getElementById('look') as HTMLSelectElement;
      for (let round = 0; round < 6; round++) {
        for (const id of ids) {
          const start = performance.now();
          select.value = id;
          select.dispatchEvent(new Event('change', { bubbles: true }));
          await new Promise<void>((resolve) => requestAnimationFrame(() => resolve()));
          samples.push({
            switchToFrameMs: performance.now() - start,
            ...window.wardrobeProof.resources(),
          });
        }
      }
      return samples;
    },
    manifest.looks.map((look) => look.id),
  );
  expect(samples).toHaveLength(48);
  for (const sample of samples) {
    expect(sample.textureCount).toBe(before.textureCount);
    expect(sample.animationCount).toBe(before.animationCount);
    expect(sample.preparedTextureCount).toBe(16);
    expect(sample.preparedPixelBytes).toBe(1_048_576);
    expect(sample.connectedCanvases).toBe(1);
  }
  expect(requests).toEqual([]);
  await page.evaluate(() => {
    window.wardrobeProof.dispose();
    window.wardrobeProof.dispose();
  });
  await expect
    .poll(() => page.evaluate(() => window.wardrobeProof.resources().renderLoopRunning))
    .toBe(false);
  const after = await page.evaluate(() => window.wardrobeProof.resources());
  expect(after.textureCount).toBe(0);
  expect(after.preparedTextureCount).toBe(0);
  expect(after.animationCount).toBe(0);
  expect(after.connectedCanvases).toBe(0);
  expect(errors).toEqual([]);
  await writeFile(
    testInfo.outputPath('phase-4-resources.json'),
    JSON.stringify({ before, samples, after }, null, 2),
  );
});

test('all four current characters remain selectable alongside the proof', async ({ page }) => {
  for (const id of ['char_01', 'char_02', 'char_03', 'char_04']) {
    await page.locator('#legacy').selectOption(id);
    expect(await page.evaluate(() => window.wardrobeProof.snapshot().legacy)).toBe(id);
  }
});
