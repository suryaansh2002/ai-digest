import type { Page } from '@playwright/test';
import type { RoomScene } from '../src/game/scenes/RoomScene';
import { test, expect, ready } from './helpers';

test.use({ debugOverlay: false });
async function enter(page: Page, name: string) {
  await page.getByRole('button', { name: 'Rooms', exact: true }).click();
  await page.getByRole('button', { name: new RegExp(`^Enter ${name} \\(`) }).click();
}
async function look(page: Page, name: string) {
  // The benchmark setup applies several different rooms in succession. Wait
  // for each database-driven metadata refresh before beginning the next one.
  await expect
    .poll(() =>
      page.evaluate(() => {
        const areas = window.__pocket.areas.getState();
        return areas.status === 'ready' && areas.complete && areas.expansionEnabled;
      }),
    )
    .toBe(true);
  await page.getByRole('button', { name: 'Shop', exact: true }).click();
  await page.getByRole('tab', { name: 'Walls', exact: true }).click();
  await page.getByRole('button', { name: `Preview ${name}`, exact: true }).click();
  const before = await page.evaluate(() => {
    const state = window.__pocket.areas.getState();
    return state.areas.find((area) => area.id === state.activeAreaId)!;
  });
  const refreshed = page.waitForResponse(async (response) => {
    if (
      response.request().method() !== 'GET' ||
      !response.ok() ||
      new URL(response.url()).pathname !== '/rest/v1/areas'
    )
      return false;
    const rows = (await response.json()) as Array<{ id: string; theme_revision: number }>;
    return (
      Array.isArray(rows) &&
      rows.some((area) => area.id === before.id && area.theme_revision > before.theme_revision!)
    );
  });
  await Promise.all([
    refreshed,
    page.getByRole('button', { name: 'Apply style', exact: true }).click(),
  ]);
  await expect
    .poll(() =>
      page.evaluate(
        ({ id, revision }) => {
          const areas = window.__pocket.areas.getState();
          return (
            areas.status === 'ready' &&
            areas.complete &&
            areas.activeAreaId === id &&
            areas.areas.some((area) => area.id === id && area.theme_revision! > revision)
          );
        },
        { id: before.id, revision: before.theme_revision! },
      ),
    )
    .toBe(true);
  await expect(page.getByRole('button', { name: 'Apply style', exact: true })).toBeHidden();
  await page.getByRole('button', { name: 'Room', exact: true }).click();
}
const styles = (page: Page) =>
  page.evaluate(() => {
    const state = window.__roomScene!.debugState()!;
    return { areaId: state.areaId, wall: state.wallKey, floor: state.floorKey };
  });
async function settle(page: Page) {
  await page.evaluate(async () => {
    await Promise.all(
      document
        .querySelector('[data-testid="room-canvas-host"]')
        ?.getAnimations()
        .map((animation) => animation.finished.catch(() => undefined)) ?? [],
    );
    await new Promise<void>((resolve) =>
      requestAnimationFrame(() => requestAnimationFrame(() => resolve())),
    );
  });
}
async function capture(page: Page, name: string) {
  await settle(page);
  await expect(page.locator('.coin-gain')).toBeHidden();
  await test.info().attach(name, { body: await page.screenshot(), contentType: 'image/png' });
}

test('missed partner styles resync without navigation and departed/returning presence stays fresh', async ({
  home,
}) => {
  const a = home.a.page,
    b = home.b.page;
  await home.arrange({ action: 'expansion', coins: 2000 });
  await enter(a, 'Bedroom');
  await look(a, 'Cool Tiles');
  await enter(b, 'Kitchen');
  await look(b, 'Woodland');
  const bedroom = await styles(a);
  await expect
    .poll(() =>
      a.evaluate(
        () =>
          window.__pocket.areas.getState().areas.find((area) => area.template_key === 'kitchen')
            ?.wall_key,
      ),
    )
    .toBe('wall_wood');
  await a.getByRole('button', { name: 'Rooms', exact: true }).click();
  await expect(a.getByText("Bo's selected room", { exact: true })).toBeVisible();
  await capture(a, 'connected-partner-kitchen');
  await home.a.pauseRealtime();
  await expect(a.getByRole('button', { name: 'Go there', exact: true })).toHaveCount(0);
  await expect(a.getByText("Bo's selected room", { exact: true })).toHaveCount(0);
  await capture(a, 'reconnecting-no-stale-badge');
  await look(b, 'Warm Sunshine');
  home.a.resumeRealtime();
  await expect
    .poll(
      () =>
        a.evaluate(
          () =>
            window.__pocket.areas.getState().areas.find((area) => area.template_key === 'kitchen')
              ?.wall_key,
        ),
      { timeout: 25000 },
    )
    .toBe('wall_yellow');
  expect(await styles(a)).toEqual(bedroom);
  await expect(a.getByText("Bo's selected room", { exact: true })).toBeVisible();
  await b.goto('about:blank');
  await expect(a.getByText("Bo's selected room", { exact: true })).toHaveCount(0, {
    timeout: 20000,
  });
  await expect(a.getByRole('button', { name: 'Go there', exact: true })).toHaveCount(0);
  await capture(a, 'partner-left-no-badge');
  await b.goto(home.b.entryPath);
  await ready(b);
  await expect(b.getByLabel('Current room', { exact: true })).toHaveText('Kitchen');
  await expect(a.getByText("Bo's selected room", { exact: true })).toBeVisible({ timeout: 20000 });
  await a.getByRole('button', { name: 'Go there', exact: true }).click();
  await expect.poll(() => styles(a)).toMatchObject({ wall: 'wall_yellow', floor: 'floor_default' });
  await capture(a, 'go-there-after-reconnect');
});

async function resources(page: Page) {
  // Measure a settled live session, including after foreground/socket rebuilds. The channel check and the
  // snapshot are one reading: a socket that drops between two separate reads must not look like a leak.
  // Missing, duplicated or permanently unjoined channels still fail, because the poll never succeeds.
  let reading: Awaited<ReturnType<typeof snapshot>> | null = null;
  await expect
    .poll(async () => {
      await settle(page);
      // The sparkles on usable furniture appear once the shared furniture session is ready, so a count taken
      // before that is not comparable with one taken after it.
      const furnitureReady = await page.evaluate(
        () => window.__roomScene?.debugState()?.furniture.ready === true,
      );
      reading = await snapshot(page);
      return (
        furnitureReady && reading.channels.length === 1 && reading.channels[0].state === 'joined'
      );
    })
    .toBe(true);
  return reading!;
}
function snapshot(page: Page) {
  return page.evaluate(() => {
    const scene = window.__roomScene as unknown as RoomScene;
    const counts = (emitter: Phaser.Events.EventEmitter) =>
      emitter
        .eventNames()
        .map((name) => [String(name), emitter.listenerCount(name)])
        .sort((a, b) => String(a[0]).localeCompare(String(b[0])));
    return {
      canvases: document.querySelectorAll('canvas').length,
      tiles: scene.debugState()!.tileCount,
      textures: scene.textures.getTextureKeys().sort(),
      objects: scene.children.length,
      tweens: scene.tweens.getTweens().length,
      input: counts(scene.input),
      scene: counts(scene.events),
      game: counts(scene.game.events),
      scale: counts(scene.scale),
      channels: window.__pocket.supabase
        .getChannels()
        .map((channel) => ({ topic: channel.topic, state: channel.state })),
      fades: document.querySelector('[data-testid="room-canvas-host"]')!.getAnimations().length,
      opacity: getComputedStyle(document.querySelector('[data-testid="room-canvas-host"]')!)
        .opacity,
    };
  });
}
async function frameSample(page: Page) {
  return page.evaluate(
    () =>
      new Promise<{ median: number; p95: number }>((resolve) => {
        const samples: number[] = [];
        let previous = 0;
        const frame = (now: number) => {
          if (previous) samples.push(now - previous);
          previous = now;
          if (samples.length < 60) requestAnimationFrame(frame);
          else {
            samples.sort((a, b) => a - b);
            resolve({ median: samples[30], p95: samples[57] });
          }
        };
        requestAnimationFrame(frame);
      }),
  );
}

test('repeated switches and previews keep one game with bounded objects, textures and listeners', async ({
  home,
}) => {
  test.setTimeout(150000);
  const a = home.a.page,
    b = home.b.page;
  await a.emulateMedia({ reducedMotion: 'no-preference' });
  await home.arrange({ action: 'expansion', coins: 2000 });
  await enter(b, 'Kitchen');
  await look(a, 'Fresh Mint');
  await enter(a, 'Kitchen');
  await look(a, 'Woodland');
  await enter(a, 'Bedroom');
  await look(a, 'Cool Tiles');
  await enter(a, 'Bathroom');
  await enter(a, 'Living room');
  await expect(a.getByText('Bo is online')).toBeAttached();
  await a.evaluate(() =>
    document.querySelector('canvas')!.setAttribute('data-lifecycle-origin', 'kept'),
  );
  const before = await resources(a),
    framesBefore = await frameSample(a);
  for (let cycle = 0; cycle < 8; cycle++) {
    for (const room of ['Kitchen', 'Bedroom', 'Bathroom', 'Living room']) await enter(a, room);
    await a.getByRole('button', { name: 'Shop', exact: true }).click();
    await a.getByRole('tab', { name: 'Walls', exact: true }).click();
    await a.getByRole('button', { name: 'Preview Warm Sunshine', exact: true }).click();
    await a.getByRole('button', { name: 'Try in room', exact: true }).click();
    await a.getByRole('button', { name: 'Cancel', exact: true }).click();
    expect(await resources(a)).toEqual(before);
    await expect(a.locator('canvas')).toHaveAttribute('data-lifecycle-origin', 'kept');
  }
  // Bypass only the UI cadence here to supersede native fades within one frame.
  // This still calls the production selection function, including all input cleanup.
  const rapid = await a.evaluate(async () => {
    const modulePath = '/src/data/areas.ts';
    const { selectArea } = (await import(
      /* @vite-ignore */ modulePath
    )) as typeof import('../src/data/areas');
    const state = window.__pocket.areas.getState();
    const ids = state.areas.map((area) => area.id);
    const start = ids.indexOf(state.activeAreaId!);
    if (start < 0) throw new Error('The initial selected room is missing');
    const switches = ids.length * 10;
    for (let n = 0; n < switches; n++) selectArea(ids[(start + n + 1) % ids.length]);
    const host = document.querySelector('[data-testid="room-canvas-host"]')!;
    if (host.getAnimations().length > 1) throw new Error('Superseded fades accumulated');
    return { areaId: state.activeAreaId, switches };
  });
  expect((await styles(a)).areaId).toBe(rapid.areaId);
  expect(await resources(a)).toEqual(before);
  const framesAfter = await frameSample(a);
  await test.info().attach('lifecycle-resources', {
    body: JSON.stringify(
      {
        before,
        after: await resources(a),
        framesBefore,
        framesAfter,
        switches: 32 + rapid.switches,
        previews: 8,
      },
      null,
      2,
    ),
    contentType: 'application/json',
  });
  await a.setViewportSize({ width: 844, height: 390 });
  await capture(a, 'bounded-room-landscape');
  await a.setViewportSize({ width: 1280, height: 800 });
  await capture(a, 'bounded-room-desktop');
  // Unmount/remount through Feed; old game's teardown must remove its canvas/listeners.
  // Phaser Text creates a UUID-backed texture for each new game. Compare those
  // slots by count on remount, while retaining exact keys within the same game.
  const remountResources = (value: Awaited<ReturnType<typeof resources>>) => ({
    ...value,
    textures: value.textures
      .map((key) =>
        /^[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}$/i.test(key)
          ? '<generated>'
          : key,
      )
      .sort(),
  });
  for (let n = 0; n < 3; n++) {
    await a.getByRole('button', { name: 'Feed', exact: true }).click();
    await expect(a.locator('canvas')).toHaveCount(0);
    await a.getByRole('button', { name: 'Room', exact: true }).click();
    await ready(a);
    await expect(a.locator('canvas')).not.toHaveAttribute('data-lifecycle-origin', 'kept');
    expect(remountResources(await resources(a))).toEqual(remountResources(before));
  }
});
