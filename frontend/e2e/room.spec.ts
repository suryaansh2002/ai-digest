import { test, expect, debug, tileScreen, roomOf, itemsOf } from './helpers';
import type { Scene } from 'phaser';

function resizeState() {
  const game = (window.__roomScene as unknown as Scene).sys.game;
  const canvas = document.querySelector('canvas')!;
  return {
    viewport: { width: innerWidth, height: innerHeight },
    visible: document.visibilityState,
    focused: document.hasFocus(),
    parent: canvas.parentElement!.getBoundingClientRect().toJSON(),
    canvas: canvas.getBoundingClientRect().toJSON(),
    frame: game.loop.frame,
    paused: game.isPaused,
    running: game.loop.running,
    parentSize: { width: game.scale.parentSize.width, height: game.scale.parentSize.height },
    gameSize: { width: game.scale.gameSize.width, height: game.scale.gameSize.height },
  };
}

test('two people pair, move and leave a live room', async ({ home }) => {
  const { page: a } = home.a;
  const { page: b } = home.b;
  await a.bringToFront();
  await expect.poll(async () => Boolean((await debug(a))?.theirs)).toBe(true);
  const target = await tileScreen(a, { x: 2, y: 10 });
  await a.mouse.click(target.x, target.y);
  await expect
    .poll(async () => {
      const mine = (await debug(a))!.mine;
      return Math.hypot(mine.x - 40, mine.y - 168);
    })
    .toBeLessThan(1);
  await expect
    .poll(async () => {
      const partner = (await debug(b))?.theirs;
      return partner ? Math.hypot(partner.x - 40, partner.y - 168) : Infinity;
    })
    .toBeLessThan(2);
  const before = (await debug(b))!.mine.x;
  await b.bringToFront();
  await b.keyboard.down('d');
  try {
    await expect.poll(async () => (await debug(b))!.mine.x).toBeGreaterThan(before + 10);
  } finally {
    await b.keyboard.up('d');
  }
  await a.bringToFront();
  await home.b.context.close();
  await expect(a.getByText('Bo is online')).toBeHidden({ timeout: 30_000 });
  await expect.poll(async () => (await debug(a))?.theirs).toBeNull();
});

test('[REG-016] a foreground canvas follows portrait and landscape viewport changes', async ({
  home,
}) => {
  const page = home.b.page;
  await page.bringToFront();
  await expect.poll(() => page.evaluate(() => document.visibilityState)).toBe('visible');
  await page.evaluate(async () => {
    await document.fonts.ready;
  });
  const before = await page.evaluate(resizeState);
  await page.setViewportSize({ width: 500, height: 900 });
  await expect.poll(async () => (await page.locator('canvas').boundingBox())?.width).toBe(500);
  const portrait = await page.evaluate(resizeState);
  await page.setViewportSize({ width: 900, height: 700 });
  await expect.poll(async () => (await page.evaluate(resizeState)).parent.width).toBe(900);
  await expect
    .poll(async () => (await page.evaluate(resizeState)).frame)
    .toBeGreaterThan(portrait.frame + 2);
  expect((await page.evaluate(resizeState)).focused).toBe(true);
  try {
    await expect
      .poll(async () => (await page.locator('canvas').boundingBox())?.width, { timeout: 3000 })
      .toBe(900);
  } finally {
    await test.info().attach('resize-state', {
      body: JSON.stringify({ before, portrait, after: await page.evaluate(resizeState) }),
      contentType: 'application/json',
    });
  }
  await page.setViewportSize({ width: 390, height: 664 });
  await expect.poll(async () => (await page.locator('canvas').boundingBox())?.width).toBe(390);
  // The canvas element resizes first and the scene re-lays itself out a moment later. Measuring the
  // tile in between gives a position that is stale by the time of the click, which then lands on a
  // different tile and the avatar never walks. Wait for two identical readings in a row.
  let previous = '';
  await expect
    .poll(async () => {
      const now = JSON.stringify(await tileScreen(page, { x: 2, y: 10 }));
      const settled = now === previous;
      previous = now;
      return settled;
    })
    .toBe(true);
  const target = await tileScreen(page, { x: 2, y: 10 });
  await page.mouse.click(target.x, target.y);
  await expect
    .poll(async () => {
      const mine = (await debug(page))!.mine;
      return Math.hypot(mine.x - 40, mine.y - 168);
    })
    .toBeLessThan(1);
});

test('realtime reconnect resynchronizes inventory missed during transport loss', async ({
  home,
}) => {
  const a = home.a.page;
  const b = home.b.page;
  await expect(a.getByTestId('debug')).toContainText('connected');
  await home.a.pauseRealtime();
  await b.getByRole('button', { name: 'Shop', exact: true }).click();
  await b
    .getByRole('listitem')
    .filter({ hasText: 'Round stool' })
    .getByRole('button', { name: 'Buy' })
    .click();
  await expect.poll(async () => (await itemsOf(b)).length).toBe(5);
  home.a.resumeRealtime();
  await expect(a.getByTestId('debug')).toContainText('connected', { timeout: 30_000 });
  await expect.poll(async () => (await itemsOf(a)).length, { timeout: 30_000 }).toBe(5);
  await expect(a.getByText('Bo is online')).toBeAttached();
});

test('[REG-014] reconnect refreshes missed room wallet changes', async ({ home }) => {
  const a = home.a.page;
  const b = home.b.page;
  await expect(a.getByTestId('debug')).toContainText('connected');
  await home.a.pauseRealtime();
  await home.arrange({ action: 'wallet', coins: 100 });
  await expect.poll(async () => (await roomOf(b))?.coins).toBe(100);
  home.a.resumeRealtime();
  await expect(a.getByTestId('debug')).toContainText('connected', { timeout: 30_000 });
  await expect.poll(async () => (await roomOf(a))?.coins, { timeout: 3000 }).toBe(100);
});
