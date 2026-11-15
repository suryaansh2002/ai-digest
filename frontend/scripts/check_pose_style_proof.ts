/** Starts only the user's approved isolated artwork server and sequential browsers. */
import assert from 'node:assert/strict';
import { readFile, mkdir, writeFile } from 'node:fs/promises';
import { fileURLToPath } from 'node:url';
import { createHash } from 'node:crypto';
import { createServer } from 'vite';
import { chromium, webkit, expect } from '@playwright/test';
import type { PoseView } from '../art/pose-style-runtime';

const frontend = fileURLToPath(new URL('../', import.meta.url));
const output = new URL('../../docs/issue-21/phase-2/', import.meta.url);
const proof = JSON.parse(await readFile(new URL('proof.json', output), 'utf8')) as {
  characters: Record<string, { family: string }>;
  views: (PoseView & {
    id: string;
    key: string;
    rotation: number;
    allowed: boolean;
    capacity: number;
  })[];
};
const inputHash = createHash('sha256')
  .update(await readFile(new URL('evidence.json', output)))
  .digest('hex');
const selected = process.argv.find((arg) => arg.startsWith('--engine='))?.split('=')[1];
if (selected && !['chromium', 'webkit'].includes(selected))
  throw new Error('Expected --engine=chromium or --engine=webkit');
const server = await createServer({
  root: frontend,
  configFile: fileURLToPath(new URL('../vite.art.config.ts', import.meta.url)),
  optimizeDeps: { entries: ['art-e2e/pose-styles.html'] },
  server: {
    host: '127.0.0.1',
    port: 0,
    strictPort: true,
    fs: { allow: [frontend, fileURLToPath(new URL('../../docs/', import.meta.url))] },
  },
});
try {
  await server.listen();
  const address = server.httpServer!.address();
  if (!address || typeof address === 'string') throw new Error('Missing owned artwork server port');
  const origin = `http://127.0.0.1:${address.port}`;
  for (const [engine, browserType] of Object.entries({ chromium, webkit })) {
    if (selected && selected !== engine) continue;
    console.log(`${engine}: starting Phase 2 visual checks`);
    const browser = await browserType.launch({ headless: true });
    try {
      const context = await browser.newContext({ viewport: { width: 1120, height: 1000 } });
      const errors: string[] = [];
      const external: string[] = [];
      await context.route('**/*', async (route) => {
        const url = route.request().url();
        if (
          url.startsWith(origin + '/') ||
          url.startsWith(`blob:${origin}/`) ||
          url.startsWith('data:') ||
          url.startsWith('file:')
        )
          await route.continue();
        else {
          external.push(url);
          await route.abort();
        }
      });
      const page = await context.newPage();
      page.on('pageerror', (error) => errors.push(error.message));
      // Offline HTML exercises every item/view and character without a backend.
      await page.goto(new URL('index.html', output).href);
      await expect(page.locator('article')).toHaveCount(84);
      for (const key of Object.keys(proof.characters)) {
        await page.locator('#primary').selectOption(key);
        await page.locator('#stage').selectOption('frames');
        assert.equal(await page.locator('article.candidate canvas').count(), 76);
        const pixels = await page
          .locator('article.candidate canvas')
          .evaluateAll((canvases) =>
            canvases.map((canvas) => (canvas as HTMLCanvasElement).toDataURL()),
          );
        assert.ok(pixels.every((value) => value.length > 1000));
      }
      const destination = new URL(`${engine}/`, output);
      await mkdir(destination, { recursive: true });
      await page.locator('#item').selectOption('sofa_cozy_rose');
      await page.locator('#primary').selectOption('char_01');
      await page.locator('#partner').selectOption('char_05');
      await page
        .locator('#gallery')
        .screenshot({ path: fileURLToPath(new URL('mixed-style-sofa-turns.png', destination)) });
      await page.locator('#item').selectOption('bed_double_blue');
      await page
        .locator('#gallery')
        .screenshot({ path: fileURLToPath(new URL('mixed-style-bed.png', destination)) });
      // Actual Phaser/FurnitureLayer/Avatar proof, isolated from the application.
      await page.goto(`${origin}/art-e2e/pose-styles.html`);
      await page.waitForFunction(() => Boolean(window.poseStyleProof));
      await page.evaluate(() => document.fonts.ready);
      const set = async (settings: Record<string, string | number | boolean>) =>
        page.evaluate((settings) => window.poseStyleProof.set(settings), settings);
      for (const key of Object.keys(proof.characters))
        for (const item of ['sofa_cozy_rose', 'bed_double_blue', 'stool']) {
          await set({
            primary: key,
            partner: key.startsWith('char_0') && Number(key.slice(-1)) <= 4 ? 'char_05' : 'char_01',
            item,
            rotation: 0,
            flip: false,
            occupancy: 'both',
            mode: 'cycle',
          });
          for (const tick of [0, 1, 3, 4, 5, 6, 9, 10, 11, 13]) {
            await set({ tick });
            const state = await page.evaluate(() => window.poseStyleProof.snapshot());
            assert.equal(state.actors[0].key, key);
            assert.equal(state.actors[0].visible, true);
            assert.equal(state.actors[1].visible, item !== 'stool');
            if (tick === 6) assert.equal(state.actors[0].pose, true);
            if ([0, 11, 13].includes(tick)) {
              assert.equal(state.actors[0].pose, false);
              assert.equal(state.actors[0].standing.character, key);
            }
          }
        }
      await set({
        primary: 'char_01',
        partner: 'char_05',
        item: 'sofa_cozy_rose',
        mode: 'frames',
        tick: 0,
        reduce: false,
      });
      for (const rotation of [0, 90, 180, 270])
        for (const flip of [false, true]) {
          await set({ rotation, flip });
          const state = await page.evaluate(() => window.poseStyleProof.snapshot());
          assert.equal(state.actors.filter((a) => a.visible && a.pose).length, 2);
        }
      await set({ rotation: 0, flip: false });
      const baseline = await page.evaluate(() => window.poseStyleProof.snapshot());
      for (let i = 0; i < 40; i++) await set({ primary: Object.keys(proof.characters)[i % 8] });
      const after = await page.evaluate(() => window.poseStyleProof.snapshot());
      assert.equal(after.textures, baseline.textures);
      assert.equal(after.children, baseline.children);
      await set({ primary: 'char_01', partner: 'char_05' });
      await page
        .locator('#room')
        .screenshot({ path: fileURLToPath(new URL('phaser-mixed-sofa.png', destination)) });
      await set({ item: 'bed_double_blue' });
      await page
        .locator('#room')
        .screenshot({ path: fileURLToPath(new URL('phaser-mixed-bed.png', destination)) });
      await set({ item: 'stool', primary: 'char_05', tick: 4, mode: 'cycle' });
      await page
        .locator('#room')
        .screenshot({ path: fileURLToPath(new URL('phaser-stool-transition.png', destination)) });
      await set({ item: 'sofa_cozy_rose', reduce: true, mode: 'cycle', tick: 2 });
      assert.equal((await page.evaluate(() => window.poseStyleProof.snapshot())).phase, 'Hold');
      await page.locator('#stand').click();
      assert.equal((await page.evaluate(() => window.poseStyleProof.snapshot())).phase, 'Standing');
      await page.setViewportSize({ width: 390, height: 844 });
      await set({ reduce: false, mode: 'frames', tick: 0 });
      assert.equal(
        await page.evaluate(() => document.documentElement.scrollWidth <= innerWidth),
        true,
      );
      await page.screenshot({
        path: fileURLToPath(new URL('phone-phaser-proof.png', destination)),
        fullPage: true,
      });
      await page.evaluate(() => window.poseStyleProof.shutdown());
      await expect(page.locator('canvas')).toHaveCount(0);
      assert.deepEqual(errors, []);
      assert.deepEqual(external, []);
      await writeFile(
        new URL('checks.json', destination),
        `${JSON.stringify({ engine, status: 'pass', evidenceSha256: inputHash, offlineCharacterViewCases: 672, phaserCharacterItemPhaseCases: 240, rotatedPairedSofas: 8, appearanceCycles: 40, textureGrowth: 0, childGrowth: 0, phoneOverflow: false, shutdown: true, externalRequests: 0, scope: 'Isolated Phase 2 visual proof; no production interactions or physical iPhone verification' }, null, 2)}\n`,
      );
      console.log(`${engine}: Phase 2 offline/Phaser checks and screenshots PASS`);
    } finally {
      await browser.close();
      console.log(`${engine}: owned browser stopped`);
    }
  }
} finally {
  await server.close();
  console.log('Owned artwork server stopped');
}
