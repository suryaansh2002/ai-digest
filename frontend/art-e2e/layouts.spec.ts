import { test, expect } from '@playwright/test';
import { EXAMPLE_LAYOUTS } from './layouts';
import { CATALOG_BY_KEY } from '../src/game/catalog';
import art from '../src/game/roomArt.generated.json' with { type: 'json' };
import { ROOM_H, ROOM_W, TILE_SIZE } from '../src/game/config';

test('all selected pictures, four furnished layouts and phone-width rendering', async ({
  page,
}, testInfo) => {
  const errors: string[] = [];
  page.on('pageerror', (error) => errors.push(error.message));
  page.on('requestfailed', (request) => errors.push(request.url()));
  await page.goto('/art-e2e/layouts.html');
  await expect(page.locator('#status')).toContainText('Ready:');
  await page.evaluate(() => document.fonts.ready);
  const frames = await page.evaluate(() => window.layoutProof.frames());
  expect(frames).toHaveLength(113);
  for (const frame of frames) {
    const entry = CATALOG_BY_KEY[frame.key];
    expect(frame).toMatchObject({
      texture: entry.spriteSheet,
      width: entry.sprite!.w,
      height: entry.sprite!.h,
    });
  }
  await expect(page.locator('#gallery .entry')).toHaveCount(Object.keys(art.frames).length);
  const iconsFit = await page.locator('#gallery [style*="background-image"]').evaluateAll((icons) =>
    icons.every((icon) => {
      const crop = icon.getBoundingClientRect(),
        box = icon.parentElement!.getBoundingClientRect();
      return (
        crop.width > 0 &&
        crop.height > 0 &&
        crop.left >= box.left - 0.1 &&
        crop.right <= box.right + 0.1 &&
        crop.top >= box.top - 0.1 &&
        crop.bottom <= box.bottom + 0.1
      );
    }),
  );
  expect(iconsFit).toBe(true);
  await page.locator('#gallery').screenshot({ path: testInfo.outputPath('all-shop-icons.png') });
  for (const layout of EXAMPLE_LAYOUTS) {
    await page.getByRole('button', { name: layout.title, exact: true }).click();
    expect(await page.evaluate(() => window.layoutProof.key)).toBe(layout.key);
    const rendered = await page.evaluate(() => window.layoutProof.snapshot());
    expect(rendered).toHaveLength(layout.pieces.length);
    for (const piece of layout.pieces) {
      const entry = CATALOG_BY_KEY[piece.key];
      expect(rendered.find((image) => image.key === piece.key)).toMatchObject({
        texture: entry.spriteSheet,
        frame: `item_${piece.key}`,
        width: entry.sprite!.w,
        height: entry.sprite!.h,
        flipped: piece.flipped ?? false,
        depth:
          entry.placement === 'rug'
            ? -500
            : entry.placement === 'wall'
              ? -900
              : (piece.y + entry.footprint!.h) * TILE_SIZE,
      });
    }
    await page.evaluate(
      () =>
        new Promise<void>((resolve) =>
          requestAnimationFrame(() => requestAnimationFrame(() => resolve())),
        ),
    );
    await expect(page.locator('canvas')).toHaveAttribute('width', String(ROOM_W));
    await expect(page.locator('canvas')).toHaveAttribute('height', String(ROOM_H));
    await expect(page.locator('canvas')).toHaveCSS('image-rendering', 'pixelated');
    await page.locator('#example').screenshot({ path: testInfo.outputPath(`${layout.key}.png`) });
  }
  await page.setViewportSize({ width: 390, height: 844 });
  await page.getByRole('button', { name: 'Kitchen', exact: true }).click();
  const canvas = await page.locator('canvas').boundingBox();
  expect(canvas!.width).toBeLessThanOrEqual(390);
  expect(canvas!.width / canvas!.height).toBeCloseTo(ROOM_W / ROOM_H);
  await page.locator('#example').screenshot({ path: testInfo.outputPath('kitchen-phone.png') });
  expect(errors).toEqual([]);
});
