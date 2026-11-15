import type { Page } from '@playwright/test';
import { adoptPet, expect, test, type Home } from './helpers';
import { ROOM_COLS, ROOM_ROWS, TILE_SIZE, WALL_ROWS } from '../src/game/config';

test.use({ hasTouch: true, isMobile: true });

async function roomReady(page: Page) {
  await expect(page.getByRole('button', { name: 'Rooms', exact: true })).toBeVisible();
  await expect.poll(() => page.evaluate(() => !!window.__roomScene?.debugState())).toBe(true);
  const installHint = page.getByRole('button', { name: 'Got it', exact: true });
  if (await installHint.isVisible()) await installHint.tap();
}

async function setup(home: Home) {
  await adoptPet(home);
  await home.arrange({ action: 'expansion', coins: 150 });
  await home.arrange({ action: 'pet-hunger', fullness: 100 });
  for (const page of [home.a.page, home.b.page]) {
    await page.getByRole('button', { name: 'Room', exact: true }).tap();
    await roomReady(page);
    await expect
      .poll(() => page.evaluate(() => window.__roomScene?.debugState()?.pets.length))
      .toBe(1);
  }
}

async function tapPet(page: Page) {
  for (let attempt = 0; attempt < 10; attempt++) {
    const point = await page.evaluate(() => {
      const state = window.__roomScene!.debugState()!;
      const centre = state.pets[0].centre!;
      return state.worldToScreen(centre.x, centre.y);
    });
    await page.touchscreen.tap(point.x, point.y);
    if (await page.getByRole('group', { name: /actions$/ }).isVisible()) return;
  }
  throw new Error('Pet could not be tapped');
}

/** Choose an actual canvas hit, away from pets and UI overlays, without moving any entity in code. */
async function floor(page: Page) {
  // Entering/leaving Edit resizes the canvas. Wait for its observer and a
  // rendered frame before deriving a target from the camera's world view.
  await page.evaluate(
    () =>
      new Promise<void>((resolve) => {
        window.__roomScene!.events.once('postupdate', () =>
          requestAnimationFrame(() => requestAnimationFrame(() => resolve())),
        );
      }),
  );
  return page.evaluate(
    ({ cols, rows, size, wall }) => {
      const state = window.__roomScene!.debugState()!;
      const choices = [];
      for (let y = wall + 1; y < rows - 1; y++)
        for (let x = 1; x < cols - 1; x++) {
          if (!state.walkable({ x, y })) continue;
          const wx = x * size + size / 2,
            wy = y * size + size / 2;
          const distance = Math.hypot(wx - state.mine.x, wy - state.mine.y);
          if (distance < 48 || state.pets.some((pet) => Math.hypot(wx - pet.x, wy - pet.y) < 64))
            continue;
          // A tap on your partner's own tile offers a wave rather than a walk (#112), so aim elsewhere.
          if (state.theirs && Math.hypot(wx - state.theirs.x, wy - state.theirs.y) < 24) continue;
          const point = state.tileToScreen({ x, y });
          if (document.elementFromPoint(point.x, point.y)?.tagName !== 'CANVAS') continue;
          choices.push({ ...point, wx, wy, distance });
        }
      choices.sort((a, b) => a.distance - b.distance);
      if (!choices.length) throw new Error('No unobstructed walkable target');
      return choices[0];
    },
    { cols: ROOM_COLS, rows: ROOM_ROWS, size: TILE_SIZE, wall: WALL_ROWS },
  );
}

async function walk(page: Page) {
  const target = await floor(page);
  await page.touchscreen.tap(target.x, target.y);
  await expect
    .poll(
      () =>
        page.evaluate(({ wx, wy }) => {
          const mine = window.__roomScene!.debugState()!.mine;
          return Math.hypot(mine.x - wx, mine.y - wy);
        }, target),
      { timeout: 15_000 },
    )
    .toBeLessThan(1);
}

async function enter(page: Page, name: string) {
  await page.getByRole('button', { name: 'Rooms', exact: true }).tap();
  await page.getByRole('button', { name, exact: true }).tap();
}

test('pending Play never consumes the first walk tap after a room switch, including repeated cycles', async ({
  home,
}) => {
  await setup(home);
  const page = home.a.page;
  for (let cycle = 0; cycle < 2; cycle++) {
    await tapPet(page);
    await page.getByRole('button', { name: /^Play with/ }).tap();
    await expect
      .poll(() => page.evaluate(() => window.__roomScene!.debugState()!.readyBall?.visible))
      .toBe(true);
    await enter(page, 'Enter Kitchen (Kitchen 1)');
    await expect
      .poll(() => page.evaluate(() => window.__roomScene!.debugState()!.readyBall))
      .toBeNull();
    await expect(page.getByRole('group', { name: /actions$/ })).toHaveCount(0);
    await walk(page);
    await expect
      .poll(() =>
        page.evaluate(() =>
          window.__roomScene!.debugState()!.simulatedPets.some((pet) => 'ball' in pet && pet.ball),
        ),
      )
      .toBe(false);
    await enter(page, 'Enter Living room (Living room 1)');
    await walk(page);
  }
});

test('touch throw renders a ball and both partners can still walk and change rooms', async ({
  home,
}) => {
  await setup(home);
  const a = home.a.page,
    b = home.b.page;
  await tapPet(a);
  await a.getByRole('button', { name: /^Play with/ }).tap();
  // Keep a sampler so a short flight cannot be missed between browser polls.
  await a.evaluate(() => {
    const events: unknown[] = [];
    (window as unknown as { __petBallFrames: unknown[] }).__petBallFrames = events;
    const feedback = { bounce: false, sparkle: false };
    (window as unknown as { __petFeedback: typeof feedback }).__petFeedback = feedback;
    const end = performance.now() + 12_000;
    const sample = () => {
      const ball = window.__roomScene?.debugState()?.pets[0]?.ballVisual;
      const pet = window.__roomScene?.debugState()?.pets[0];
      if (ball?.phase === 'bounce') feedback.bounce = true;
      if (pet?.catchSparkle) feedback.sparkle = true;
      if (ball && events.length < 120) events.push({ ...ball });
      if (performance.now() < end) requestAnimationFrame(sample);
    };
    requestAnimationFrame(sample);
  });
  const target = await floor(a);
  await a.touchscreen.tap(target.x, target.y);
  await expect
    .poll(() =>
      a.evaluate(() =>
        (
          window as unknown as {
            __petBallFrames: { visible: boolean; airborne: boolean; texture: string }[];
          }
        ).__petBallFrames.some(
          (ball) => ball.visible && ball.airborne && ball.texture === 'pet_play_ball',
        ),
      ),
    )
    .toBe(true);
  await walk(a);
  await walk(b);
  await expect
    .poll(() =>
      a.evaluate(
        () =>
          (
            window as unknown as {
              __petFeedback: { bounce: boolean; sparkle: boolean };
            }
          ).__petFeedback,
      ),
    )
    .toEqual({ bounce: true, sparkle: true });
  await enter(a, 'Enter Kitchen (Kitchen 1)');
  await walk(a);
  await enter(a, 'Enter Living room (Living room 1)');
  await walk(a);
  await a.getByRole('button', { name: 'Shop', exact: true }).tap();
  await a.getByRole('button', { name: 'Room', exact: true }).tap();
  await roomReady(a);
  await walk(a);
});

for (const reduce of [false, true]) {
  test(`feeding celebrates only after success and respects ${reduce ? 'reduced' : 'full'} motion`, async ({
    home,
  }) => {
    await adoptPet(home);
    const page = home.a.page;
    await page.evaluate(
      (motion) => {
        const settings = JSON.parse(localStorage.getItem('pocket-home.settings') ?? '{}');
        localStorage.setItem('pocket-home.settings', JSON.stringify({ ...settings, motion }));
      },
      reduce ? 'reduce' : 'full',
    );
    await page.reload();
    await roomReady(page);
    await page.getByRole('button', { name: 'Shop', exact: true }).tap();
    await page.getByRole('tab', { name: 'Food', exact: true }).tap();
    await page
      .getByRole('listitem')
      .filter({ hasText: 'Berry treat' })
      .getByRole('button', { name: 'Buy', exact: true })
      .tap();
    await page.getByRole('button', { name: 'Pets', exact: true }).tap();
    await page.getByRole('button', { name: /open details$/ }).tap();
    const sheet = page.getByRole('dialog', { name: 'Your pet' });
    await expect(sheet.locator('.pet-food-pop')).toHaveCount(0);
    await sheet.getByRole('button', { name: /Berry treat/ }).tap();
    const feedback = sheet.locator('.pet-food-pop');
    await expect(feedback).toHaveCount(1);
    const styles = await feedback.evaluate((element) => ({
      animation: getComputedStyle(element).animationName,
      transition: getComputedStyle(
        element.closest('[role="dialog"]')!.querySelector('.pet-fullness-fill')!,
      ).transitionDuration,
    }));
    await test.info().attach(`feeding-${reduce ? 'reduce' : 'full'}`, {
      body: await page.screenshot(),
      contentType: 'image/png',
    });
    await expect(sheet.getByRole('progressbar', { name: 'Fullness' })).toHaveAttribute(
      'aria-valuenow',
      '35',
    );
    expect(styles.animation).toBe(reduce ? 'none' : 'pet-food-rise');
    expect(styles.transition).toBe(reduce ? '0s' : '0.28s');
    await expect(feedback).toHaveCount(0);
    await sheet.getByRole('button', { name: 'Close', exact: true }).last().tap();
    await page.getByRole('button', { name: 'Room', exact: true }).tap();
    await roomReady(page);
    await walk(page);
  });
}

test('Edit and Details cancel Play instead of leaving a hidden throw armed', async ({ home }) => {
  await setup(home);
  const page = home.a.page;
  await tapPet(page);
  await page.getByRole('button', { name: /^Play with/ }).tap();
  await page.getByRole('button', { name: 'Edit room', exact: true }).tap();
  await page.getByRole('button', { name: 'Done', exact: true }).tap();
  await expect(page.getByRole('group', { name: /actions$/ })).toHaveCount(0);
  await walk(page);
  await tapPet(page);
  await page.getByRole('button', { name: /^Play with/ }).tap();
  await page.getByRole('button', { name: /details$/ }).tap();
  await page
    .getByRole('dialog', { name: 'Your pet' })
    .getByRole('button', { name: 'Close', exact: true })
    .last()
    .tap();
  await walk(page);
});

test('reduced motion keeps the pixel ball clearly drawn without flight', async ({ home }) => {
  await setup(home);
  const page = home.a.page;
  await page.evaluate(() => {
    // Per-device preference through the actual Settings UI's persisted contract.
    const settings = JSON.parse(localStorage.getItem('pocket-home.settings') ?? '{}');
    localStorage.setItem('pocket-home.settings', JSON.stringify({ ...settings, motion: 'reduce' }));
  });
  await page.reload();
  await roomReady(page);
  await expect
    .poll(() => page.evaluate(() => window.__roomScene?.debugState()?.pets.length))
    .toBe(1);
  await tapPet(page);
  await page.getByRole('button', { name: /^Play with/ }).tap();
  const target = await floor(page);
  await page.touchscreen.tap(target.x, target.y);
  await expect
    .poll(() => page.evaluate(() => window.__roomScene!.debugState()!.pets[0].ballVisual))
    .toMatchObject({
      visible: true,
      airborne: false,
      texture: 'pet_play_ball',
      x: target.wx,
    });
  await test.info().attach('pixel-ball-reduced-motion', {
    body: await page.screenshot(),
    contentType: 'image/png',
  });
  await walk(page);
});
