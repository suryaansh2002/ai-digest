import type { Page, TestInfo } from '@playwright/test';
import { copyFile, mkdir, writeFile } from 'node:fs/promises';
import { resolve } from 'node:path';
import type Phaser from 'phaser';
import { test, expect, ready, itemsOf } from './helpers';
import { canvasTile } from './offline-helpers';

test.use({ debugOverlay: false });
const scene = (page: Page) => page.evaluate(() => window.__roomScene?.debugState());
async function sharedReady(a: Page, b: Page) {
  await expect
    .poll(async () => {
      const [first, second] = await Promise.all([scene(a), scene(b)]);
      return (
        !!first?.furniture.ready &&
        !!second?.furniture.ready &&
        first.furniture.term === second.furniture.term
      );
    })
    .toBe(true);
}
async function captureReview(page: Page, info: TestInfo, name: string) {
  // A resize clears WebGL before the next Phaser paint. DOM button visibility
  // alone does not prove the room has rendered at the new dimensions.
  await page.evaluate(
    () =>
      new Promise<void>((done) => {
        const events = window.__roomScene!.events;
        events.once('postupdate', () => events.once('postupdate', () => done()));
      }),
  );
  const rendering = await page.evaluate(
    () =>
      new Promise<{
        colors: number;
        width: number;
        height: number;
        renderer: number;
        lost: boolean;
        png: string;
      }>((done) => {
        const room = window.__roomScene as unknown as Phaser.Scene;
        const renderer = room.sys.game.renderer;
        renderer.snapshot((image) => {
          if (!(image instanceof HTMLImageElement)) {
            done({ colors: 0, width: 0, height: 0, renderer: renderer.type, lost: false, png: '' });
            return;
          }
          const canvas = document.createElement('canvas');
          canvas.width = image.width;
          canvas.height = image.height;
          const ctx = canvas.getContext('2d')!;
          ctx.drawImage(image, 0, 0);
          const pixels = ctx.getImageData(0, 0, canvas.width, canvas.height).data;
          const colors = new Set<number>();
          for (let i = 0; i < pixels.length; i += 16)
            colors.add(pixels[i] * 65536 + pixels[i + 1] * 256 + pixels[i + 2]);
          done({
            colors: colors.size,
            width: canvas.width,
            height: canvas.height,
            renderer: renderer.type,
            lost: 'gl' in renderer ? renderer.gl.isContextLost() : false,
            png: image.src,
          });
        });
      }),
  );
  expect(
    rendering.colors,
    'The actual renderer snapshot must contain the room, not a blank surface',
  ).toBeGreaterThan(20);
  expect(rendering.lost).toBe(false);
  const path = info.outputPath(`${name}.png`);
  await page.screenshot({ path, scale: 'css' });
  await info.attach(name, { path, contentType: 'image/png' });
  // Keep each engine's local evidence when the next engine clears Playwright's output.
  const review = resolve('test-results/issue-21-production', info.project.name);
  await mkdir(review, { recursive: true });
  await copyFile(path, resolve(review, `${name}.png`));
  const frame = resolve(review, `${name}-renderer.png`);
  await writeFile(frame, Buffer.from(rendering.png.split(',')[1], 'base64'));
  await info.attach(`${name}-renderer`, { path: frame, contentType: 'image/png' });
}
test.beforeEach(async ({ home }) => {
  await sharedReady(home.a.page, home.b.page);
  for (const actor of [home.a, home.b])
    await actor.page.evaluate(() => {
      const journal: unknown[] = [];
      Object.assign(window, { __seatJournal: journal });
      let previous = '';
      window.__roomScene?.events.on('postupdate', () => {
        const state = window.__roomScene?.debugState();
        if (!state) return;
        const next = JSON.stringify({
          furniture: state.furniture,
          activity: state.furnitureActivity,
          pose: state.mine.furniture?.phase,
          areaStatus: window.__pocket.areas.getState().status,
          dialog: !!document.querySelector('[role=dialog]'),
          visible: document.visibilityState,
        });
        if (next !== previous) {
          previous = next;
          journal.push(JSON.parse(next));
          if (journal.length > 70) journal.shift();
        }
      });
    });
});
test.afterEach(async ({ home }, info) => {
  if (info.status !== info.expectedStatus)
    for (const [name, actor] of [
      ['a', home.a],
      ['b', home.b],
    ] as const)
      await info.attach(`furniture-${name}`, {
        body: JSON.stringify(
          {
            state: await scene(actor.page),
            journal: await actor.page.evaluate(
              () => (window as unknown as { __seatJournal: unknown[] }).__seatJournal,
            ),
          },
          null,
          2,
        ),
        contentType: 'application/json',
      });
});
async function relax(page: Page, name: RegExp) {
  await expect.poll(async () => (await scene(page))?.furniture.ready).toBe(true);
  await page.getByRole('button', { name: 'Sit or sleep', exact: true }).click();
  await page
    .getByRole('dialog', { name: 'Sit or sleep', exact: true })
    .getByRole('button', { name })
    .click();
  await expect(page.getByRole('button', { name: 'Stand up', exact: true })).toBeVisible();
  await expect.poll(async () => (await scene(page))?.mine.furniture?.phase).toBe('hold');
}

test('both partners occupy separate sofa spots and floor/keyboard/Stand up release independently', async ({
  home,
}, info) => {
  const a = home.a.page,
    b = home.b.page;
  await relax(a, /Sit.*Little sofa/);
  await relax(b, /Sit.*Little sofa/);
  const first = (await scene(a))!,
    second = (await scene(b))!;
  expect(first.mine.furniture?.spot).not.toBe(second.mine.furniture?.spot);
  await expect.poll(async () => (await scene(a))?.theirs?.furniture?.phase).toBe('hold');
  await expect.poll(async () => (await scene(b))?.furniture.claims.length).toBe(2);
  await captureReview(a, info, 'production-two-partner-sofa');
  const before = (await scene(a))!.mine.x;
  await a.keyboard.down('ArrowLeft');
  await expect.poll(async () => (await scene(a))?.mine.x).not.toBe(before);
  await a.keyboard.up('ArrowLeft');
  await expect.poll(async () => (await scene(a))?.mine.furniture).toBeNull();
  await expect.poll(async () => (await scene(b))?.furniture.claims.length).toBe(1);
  expect((await scene(b))?.mine.furniture?.phase).toBe('hold');
  await b.getByRole('button', { name: 'Stand up', exact: true }).click();
  await expect.poll(async () => (await scene(b))?.mine.furniture).toBeNull();
  await expect.poll(async () => (await scene(a))?.furniture.claims.length).toBe(0);
});

test('late join preserves a seated partner and leaving Room releases the owned spot', async ({
  home,
}) => {
  const a = home.a.page,
    b = home.b.page;
  // Exercise the remote-grant path deterministically, rather than letting random
  // connection ordering choose whether the acting player is the coordinator.
  for (const [actor, prefix] of [
    [home.a, 'f'],
    [home.b, '0'],
  ] as const) {
    await actor.context.addInitScript((first) => {
      const uuid = crypto.randomUUID.bind(crypto);
      Object.defineProperty(crypto, 'randomUUID', { value: () => first + uuid().slice(1) });
    }, prefix);
    await actor.page.reload();
    await ready(actor.page);
  }
  await expect.poll(async () => (await scene(a))?.furniture.connection?.startsWith('f')).toBe(true);
  await expect.poll(async () => (await scene(b))?.furniture.connection?.startsWith('0')).toBe(true);
  await sharedReady(a, b);
  await relax(a, /Sit.*Little sofa/);
  await b.reload();
  await ready(b);
  await expect
    .poll(async () => (await scene(b))?.theirs?.furniture?.phase, { timeout: 20000 })
    .toBe('hold');
  expect((await scene(a))?.mine.furniture?.phase).toBe('hold');
  await a.getByRole('button', { name: 'Shop', exact: true }).click();
  await expect.poll(async () => (await scene(b))?.furniture.claims.length).toBe(0);
  await a.getByRole('button', { name: 'Room', exact: true }).click();
  await ready(a);
  await expect.poll(async () => (await scene(a))?.mine.furniture).toBeNull();
  await relax(a, /Sit.*Little sofa/);
  await home.a.context.setOffline(true);
  await expect.poll(async () => (await scene(a))?.mine.furniture).toBeNull();
  await home.a.context.setOffline(false);
});

test('touch or click enters a seat, one floor action escapes, and repeated poses stay bounded', async ({
  home,
  browserName,
}, info) => {
  test.setTimeout(180000);
  const a = home.a.page;
  await a.emulateMedia({ reducedMotion: 'reduce' });
  const sofa = (await itemsOf(a)).find((item) => item.item_key === 'sofa_basic')!;
  const tap = async (point: { x: number; y: number }) => {
    if (browserName === 'webkit') await a.touchscreen.tap(point.x, point.y);
    else await a.mouse.click(point.x, point.y);
  };
  let resources;
  for (let n = 0; n < 8; n++) {
    await expect.poll(async () => (await scene(a))?.furniture.ready).toBe(true);
    const point = await a.evaluate(
      ({ x, y }) => window.__roomScene!.debugState()!.worldToScreen(x, y),
      { x: (sofa.tile_x! + 1.5) * 16, y: (sofa.tile_y! + 1) * 16 },
    );
    await tap(point);
    await expect.poll(async () => (await scene(a))?.mine.furniture?.phase).toBe('hold');
    await a.evaluate(
      () =>
        new Promise<void>((done) => window.__roomScene!.events.once('postupdate', () => done())),
    );
    const current = (await scene(a))!;
    expect(current.furniturePoseSprites).toBeLessThanOrEqual(2);
    // The first entry may already be adjacent; the second also warms the
    // walking destination marker. Subsequent cycles must allocate no more.
    if (n === 1) resources = current.renderResources;
    else if (n > 1) expect(current.renderResources).toEqual(resources);
    const floor = await canvasTile(a, { x: 10, y: 8 });
    await tap(floor);
    await expect.poll(async () => (await scene(a))?.mine.furniture).toBeNull();
    await expect.poll(async () => Math.round((await scene(a))!.mine.x)).toBe(168);
  }
  await relax(a, /Sit.*Little sofa/);
  for (const [name, size] of [
    ['landscape', { width: 844, height: 390 }],
    ['desktop', { width: 1280, height: 800 }],
  ] as const) {
    await a.setViewportSize(size);
    const stand = a.getByRole('button', { name: 'Stand up', exact: true });
    await expect(stand).toBeInViewport();
    const box = (await stand.boundingBox())!;
    expect(box.width).toBeGreaterThanOrEqual(44);
    expect(box.height).toBeGreaterThanOrEqual(44);
    await captureReview(a, info, `production-${name}`);
  }
});

test('both styles sleep together on a purchased double bed and occupied furniture changes recover safely', async ({
  home,
}, info) => {
  test.setTimeout(180000);
  const a = home.a.page,
    b = home.b.page;
  await home.arrange({ action: 'expansion', coins: 2000 });
  await home.arrange({ action: 'furniture', coins: 2000 });
  for (const page of [a, b]) {
    await page.getByRole('button', { name: 'Rooms', exact: true }).click();
    await page.getByRole('button', { name: 'Enter Bedroom (Bedroom 1)', exact: true }).click();
    await ready(page);
  }
  await b.getByRole('button', { name: 'Settings', exact: true }).click();
  await b.getByRole('radio', { name: 'Ari', exact: true }).check();
  await b.getByRole('button', { name: 'Save profile' }).click();
  await expect(b.getByRole('status')).toHaveText('Saved.');
  await b.getByRole('button', { name: 'Done', exact: true }).click();
  await ready(b);
  await a.getByRole('button', { name: 'Shop', exact: true }).click();
  await a
    .getByRole('listitem')
    .filter({ hasText: 'Blue double bed' })
    .getByRole('button', { name: 'Buy', exact: true })
    .click();
  await expect
    .poll(async () => (await itemsOf(a)).some((i) => i.item_key === 'bed_double_blue'))
    .toBe(true);
  await a.getByRole('button', { name: 'Room', exact: true }).click();
  await a.getByRole('button', { name: 'Edit room', exact: true }).click();
  await a.getByRole('button', { name: 'Inventory', exact: true }).click();
  await a.getByRole('button', { name: /^Blue double bed/ }).click();
  const point = await canvasTile(a, { x: 3, y: 9 });
  await a.mouse.click(point.x, point.y);
  await a.getByRole('button', { name: 'Place item', exact: true }).click();
  await a.getByRole('button', { name: 'Done', exact: true }).click();
  await expect
    .poll(async () =>
      (await itemsOf(b)).some((i) => i.item_key === 'bed_double_blue' && i.is_placed),
    )
    .toBe(true);
  await relax(a, /Sleep.*Blue double bed/);
  await relax(b, /Sleep.*Blue double bed/);
  expect((await scene(a))?.mine.furniture?.action).toBe('sleep');
  expect((await scene(b))?.mine.character).toBe('char_05');
  await expect.poll(async () => (await scene(a))?.theirs?.furniture?.action).toBe('sleep');
  await captureReview(a, info, 'production-mixed-style-bed');
  await b.getByRole('button', { name: 'Edit room', exact: true }).click();
  const selected = await canvasTile(b, { x: 3, y: 9 });
  await b.mouse.click(selected.x, selected.y);
  await b.getByRole('button', { name: 'Store', exact: true }).click();
  await expect.poll(async () => (await scene(a))?.mine.furniture).toBeNull();
  await expect.poll(async () => (await scene(a))?.furniture.claims.length).toBe(0);
  await b.getByRole('button', { name: 'Done', exact: true }).click();
});

/** Buys a piece in the Shop, places it in the Bedroom at a tile and returns its id; both people start in the Bedroom. */
async function bedroomWith(
  home: Parameters<Parameters<typeof test>[2]>[0]['home'],
  shopName: string,
  key: string,
) {
  const a = home.a.page,
    b = home.b.page;
  await home.arrange({ action: 'expansion', coins: 2000 });
  await home.arrange({ action: 'furniture', coins: 2000 });
  for (const page of [a, b]) {
    await page.getByRole('button', { name: 'Rooms', exact: true }).click();
    await page.getByRole('button', { name: 'Enter Bedroom (Bedroom 1)', exact: true }).click();
    await ready(page);
  }
  await a.getByRole('button', { name: 'Shop', exact: true }).click();
  await a
    .getByRole('listitem')
    .filter({ hasText: shopName })
    .getByRole('button', { name: 'Buy', exact: true })
    .click();
  await expect.poll(async () => (await itemsOf(a)).some((i) => i.item_key === key)).toBe(true);
  await a.getByRole('button', { name: 'Room', exact: true }).click();
  await a.getByRole('button', { name: 'Edit room', exact: true }).click();
  await a.getByRole('button', { name: 'Inventory', exact: true }).click();
  await a.getByRole('button', { name: new RegExp(`^${shopName}`) }).click();
  const point = await canvasTile(a, { x: 3, y: 9 });
  await a.mouse.click(point.x, point.y);
  await a.getByRole('button', { name: 'Place item', exact: true }).click();
  await a.getByRole('button', { name: 'Done', exact: true }).click();
  await expect
    .poll(async () => (await itemsOf(b)).some((i) => i.item_key === key && i.is_placed))
    .toBe(true);
}
/** Turns the placed piece one step (Edit, tap it, Rotate, Done) and waits for the saved rotation on both phones. */
async function turnPlaced(
  home: Parameters<Parameters<typeof test>[2]>[0]['home'],
  key: string,
  rotation: number,
) {
  const a = home.a.page;
  await a.getByRole('button', { name: 'Edit room', exact: true }).click();
  const tile = await canvasTile(a, { x: 4, y: 10 });
  await a.mouse.click(tile.x, tile.y);
  await a.getByRole('button', { name: 'Rotate', exact: true }).click();
  await expect
    .poll(async () => (await itemsOf(home.b.page)).find((i) => i.item_key === key)?.rotation)
    .toBe(rotation);
  await a.getByRole('button', { name: 'Done', exact: true }).click();
}

test('an olive double bed turns to both sides and both people sleep along it', async ({ home }) => {
  const a = home.a.page,
    b = home.b.page;
  await bedroomWith(home, 'Olive double bed', 'bed_double_olive');
  for (const rotation of [90, 270]) {
    await turnPlaced(home, 'bed_double_olive', rotation);
    await sharedReady(a, b);
    await relax(a, /Sleep.*Olive double bed/);
    await relax(b, /Sleep.*Olive double bed/);
    // The lying figures are turned along the bed, on both phones, and each person has their own place.
    expect((await scene(a))?.mine.furniture).toMatchObject({ action: 'sleep', angle: rotation });
    await expect
      .poll(async () => (await scene(a))?.theirs?.furniture)
      .toMatchObject({ action: 'sleep', angle: rotation });
    expect((await scene(a))?.mine.furniture?.spot).not.toBe((await scene(b))?.mine.furniture?.spot);
    await a.getByRole('button', { name: 'Stand up', exact: true }).click();
    await b.getByRole('button', { name: 'Stand up', exact: true }).click();
    await expect.poll(async () => (await scene(a))?.mine.furniture).toBeNull();
  }
});

test('a cosy armchair turned sideways can be sat in, facing along the seat', async ({ home }) => {
  const a = home.a.page;
  await bedroomWith(home, 'Cream cosy armchair', 'armchair_cozy_cream');
  for (const [rotation, label] of [
    [90, 'left'],
    [270, 'right'],
  ] as const) {
    await turnPlaced(home, 'armchair_cozy_cream', rotation);
    await sharedReady(a, home.b.page);
    await relax(a, /Sit.*Cream cosy armchair/);
    expect((await scene(a))?.mine.furniture).toMatchObject({ action: 'sit', label });
    await a.getByRole('button', { name: 'Stand up', exact: true }).click();
    await expect.poll(async () => (await scene(a))?.mine.furniture).toBeNull();
  }
});
