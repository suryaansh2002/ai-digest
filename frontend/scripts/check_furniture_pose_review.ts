/** Explicitly approved local-file checks only: sequential browsers, no services. */
import assert from 'node:assert/strict';
import { mkdir, readFile, writeFile } from 'node:fs/promises';
import { fileURLToPath } from 'node:url';
import { chromium, webkit, expect } from '@playwright/test';

const root = new URL('../../docs/issue-21/rotation-review/', import.meta.url);
const review = JSON.parse(await readFile(new URL('review.json', root), 'utf8')) as {
  views: { id: string; allowed: boolean; capacity: number }[];
  characters: Record<string, unknown>;
};

for (const [engine, browserType] of Object.entries({ chromium, webkit })) {
  console.log(`${engine}: starting owned temporary browser`);
  const browser = await browserType.launch({ headless: true });
  const errors: string[] = [];
  const network: string[] = [];
  try {
    const context = await browser.newContext({ viewport: { width: 1280, height: 900 } });
    await context.route(/^https?:/, async (route) => {
      network.push(route.request().url());
      await route.abort();
    });
    await context.addInitScript(() => {
      const draw = CanvasRenderingContext2D.prototype.drawImage;
      const clear = CanvasRenderingContext2D.prototype.clearRect;
      CanvasRenderingContext2D.prototype.clearRect = function (x, y, w, h) {
        this.canvas.dataset.poseDraws = '0';
        clear.call(this, x, y, w, h);
      };
      CanvasRenderingContext2D.prototype.drawImage = function (
        image: CanvasImageSource,
        ...coordinates: number[]
      ) {
        if (image instanceof HTMLImageElement && image.naturalWidth === 384) {
          this.canvas.dataset.poseDraws = String(Number(this.canvas.dataset.poseDraws ?? 0) + 1);
        }
        Reflect.apply(draw, this, [image, ...coordinates]);
      };
    });
    const page = await context.newPage();
    page.on('pageerror', (error) => errors.push(error.message));
    await page.goto(new URL('index.html', root).href);
    await expect(page.locator('article')).toHaveCount(84);
    await expect(page.locator('article.blocked')).toHaveCount(8);
    await expect(page.locator('#play')).toHaveText('Play held poses');
    // Every view is rendered for each available character, with only valid spots.
    for (const key of Object.keys(review.characters)) {
      await page.locator('#primary').selectOption(key);
      const counts = await page.locator('article').evaluateAll((cards) =>
        cards.map((card) => ({
          id: (card as HTMLElement).dataset.view,
          count: Number(card.querySelector('canvas')?.dataset.poseDraws),
        })),
      );
      assert.deepEqual(
        counts,
        review.views.map((view) => ({
          id: view.id,
          count: view.allowed ? view.capacity : 0,
        })),
      );
    }
    await page.locator('#primary').selectOption('char_01');
    await page.locator('#item').selectOption('sofa_cozy_rose');
    await expect(page.locator('article')).toHaveCount(8);
    const snapshot = () =>
      page
        .locator('canvas')
        .first()
        .evaluate((canvas: HTMLCanvasElement) => canvas.toDataURL());
    const both = await snapshot();
    await page.locator('#occupancy').selectOption('A');
    const onlyA = await snapshot();
    await page.locator('#occupancy').selectOption('B');
    const onlyB = await snapshot();
    assert.equal(new Set([both, onlyA, onlyB]).size, 3, 'A/B must render independently');
    await page.locator('#item').selectOption('stool');
    assert.equal(await page.locator('canvas').first().getAttribute('data-pose-draws'), '0');
    await page.locator('#occupancy').selectOption('both');
    assert.equal(await page.locator('canvas').first().getAttribute('data-pose-draws'), '1');
    await page.locator('#item').selectOption('sofa_cozy_rose');
    const firstFrame = await snapshot();
    for (let i = 0; i < 3; i++) await page.locator('#step').click();
    assert.notEqual(await snapshot(), firstFrame, 'Source held-pose frames must actually change');
    await page.locator('#play').click();
    await expect(page.locator('#play')).toHaveText('Pause');
    await expect(page.locator('#frame')).not.toHaveText('Frame 3 (held-pose inspection)');
    await page.locator('#reduce').check();
    await expect(page.locator('#play')).toBeDisabled();
    await expect(page.locator('#step')).toBeDisabled();
    await expect(page.locator('#frame')).toHaveText('Frame 0 (held-pose inspection)');
    await page.locator('#reduce').uncheck();
    await page.locator('#play').click();
    await page.evaluate(() => window.dispatchEvent(new Event('pagehide')));
    await expect(page.locator('#play')).toHaveText('Play held poses');
    const destination = new URL(`${engine}/`, root);
    await mkdir(destination, { recursive: true });
    await page
      .locator('#gallery')
      .screenshot({ path: fileURLToPath(new URL('sofa-turns.png', destination)) });
    await page.locator('#item').selectOption('bed_double_blue');
    await page
      .locator('#gallery')
      .screenshot({ path: fileURLToPath(new URL('shared-bed.png', destination)) });
    await page.setViewportSize({ width: 390, height: 844 });
    await page.locator('#item').selectOption('sofa_cozy_rose');
    await page.locator('#rotation').selectOption('0');
    await page.locator('#flip').selectOption('false');
    assert.equal(
      await page.evaluate(() => document.documentElement.scrollWidth <= innerWidth),
      true,
    );
    await page.screenshot({
      path: fileURLToPath(new URL('phone-review.png', destination)),
      fullPage: true,
    });
    await page.locator('#item').selectOption('all');
    await page.locator('#rotation').selectOption('all');
    await page.locator('#flip').selectOption('all');
    await page.locator('#kind').selectOption('blocked');
    await expect(page.locator('article')).toHaveCount(8);
    assert.equal(await page.locator('canvas').first().getAttribute('data-pose-draws'), '0');
    assert.deepEqual(errors, []);
    assert.deepEqual(network, []);
    await writeFile(
      new URL('checks.json', destination),
      `${JSON.stringify({ engine, checks: 'pass', views: 84, characterViewDrawChecks: 336, blockedViews: 8, independentSpots: true, reducedMotion: true, pagehideCleanup: true, phoneOverflow: false, networkRequests: 0, browserErrors: 0, scope: 'Offline visual gallery only; no application or physical phone acceptance' }, null, 2)}\n`,
    );
    console.log(
      `${engine}: 336 character/view draw checks, eligibility, A/B, playback, reduced motion, cleanup, phone fit and screenshots PASS`,
    );
  } finally {
    await browser.close();
    console.log(`${engine}: closed owned browser`);
  }
}
