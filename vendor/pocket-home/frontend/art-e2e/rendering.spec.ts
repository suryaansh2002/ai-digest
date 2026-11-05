import { expect, test } from '@playwright/test';

test('old/new icons, placed furniture and cross-sheet placement previews render', async ({
  page,
}, testInfo) => {
  const errors: string[] = [];
  page.on('pageerror', (error) => errors.push(error.message));
  page.on('requestfailed', (request) => errors.push(request.url()));
  await page.goto('/art-e2e/');
  await expect(page.locator('#status')).toContainText('Ready:');
  await expect(page.locator('canvas')).toBeVisible();
  const images = await page.evaluate(() => window.artProof.snapshot());
  expect(images.filter((image) => image.texture === 'interiors')).toHaveLength(1);
  expect(images.filter((image) => image.texture === 'room_furniture')).toHaveLength(3);
  expect(images.every((image) => image.width > 0 && image.height > 0)).toBe(true);
  const pixels = await page.locator('canvas').evaluate(async (canvas) => {
    await new Promise<void>((resolve) =>
      requestAnimationFrame(() => requestAnimationFrame(() => resolve())),
    );
    const context = (canvas as HTMLCanvasElement).getContext('2d')!;
    return [
      [48, 72],
      [96, 72],
      [160, 80],
    ].map(([x, y]) => Array.from(context.getImageData(x, y, 1, 1).data));
  });
  for (const pixel of pixels) {
    expect(pixel[3]).toBe(255);
    expect(pixel.slice(0, 3)).not.toEqual([228, 212, 186]);
    expect(pixel.slice(0, 3)).not.toEqual([198, 181, 156]);
  }
  expect(
    await page
      .locator('#icons [style*="background-image"]')
      .evaluateAll((elements) =>
        elements.map((element) => (element as HTMLElement).style.backgroundImage),
      ),
  ).toEqual(
    expect.arrayContaining([
      expect.stringContaining('/assets/limezu/interiors.png'),
      expect.stringContaining('/assets/rooms/furniture.png'),
    ]),
  );
  await page.getByRole('button', { name: 'Old-sheet preview' }).click();
  expect(
    await page.evaluate(() => window.artProof.snapshot().find((image) => image.ghost)?.texture),
  ).toBe('interiors');
  await page.getByRole('button', { name: 'New-sheet preview' }).click();
  expect(
    await page.evaluate(() => window.artProof.snapshot().find((image) => image.ghost)),
  ).toMatchObject({
    texture: 'room_furniture',
    frame: 'item_kitchen_fridge',
    width: 24,
    height: 56,
  });
  await page.screenshot({ path: testInfo.outputPath('art-proof.png'), fullPage: true });
  await page.getByRole('button', { name: 'Old-sheet preview' }).click();
  expect(
    await page.evaluate(() => window.artProof.snapshot().find((image) => image.ghost)),
  ).toMatchObject({ texture: 'interiors', frame: 'item_sofa_cream', width: 48 });
  await page.getByRole('button', { name: 'Hide preview' }).click();
  expect(
    await page.evaluate(() => window.artProof.snapshot().find((image) => image.ghost)?.visible),
  ).toBe(false);
  expect(errors).toEqual([]);
});
