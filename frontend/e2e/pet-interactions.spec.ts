import type { Page } from '@playwright/test';
import { adoptPet, expect, petsOf, test, tileScreen, type Home } from './helpers';

/** Observe displayed frames: browser timers can miss a short-lived effect on a busy phone. */
async function watchPet(page: Page) {
  await page.evaluate(() => {
    const w = window as unknown as {
      __seen: { joy: boolean; ball: boolean; play: boolean; sparkle: boolean; carry: boolean };
      __watch?: () => void;
    };
    const scene = window.__roomScene;
    if (!scene) throw new Error('The pet scene is not ready');
    w.__watch?.();
    w.__seen = { joy: false, ball: false, play: false, sparkle: false, carry: false };
    const sample = () => {
      const pet = scene.debugState()?.pets[0];
      if (!pet) return;
      if (pet.joy > 0) w.__seen.joy = true;
      if (pet.ball) w.__seen.ball = true;
      if (pet.catchSparkle) w.__seen.sparkle = true;
      if (pet.carrying && pet.carryVisual) w.__seen.carry = true;
      if (pet.pose.endsWith('play')) w.__seen.play = true;
    };
    const stop = () => {
      scene.events.off('postupdate', sample);
      scene.events.off('shutdown', stop);
    };
    scene.events.on('postupdate', sample);
    scene.events.once('shutdown', stop);
    w.__watch = stop;
  });
}
const seen = (page: Page) =>
  page.evaluate(
    () =>
      (
        window as unknown as {
          __seen: { joy: boolean; ball: boolean; play: boolean; sparkle: boolean; carry: boolean };
        }
      ).__seen,
  );

async function inTheRoom(home: Home) {
  await adoptPet(home);
  // Fed, so the loved heart is what shows (a hungry pet shows its food first).
  await home.arrange({ action: 'pet-hunger', fullness: 100 });
  for (const person of [home.a.page, home.b.page]) {
    await person.getByRole('button', { name: 'Room', exact: true }).click();
    await expect
      .poll(() => person.evaluate(() => window.__roomScene?.debugState()?.pets.length ?? 0))
      .toBe(1);
    await watchPet(person);
  }
}

/**
 * Taps a pet where it is standing now. Pets keep walking, so on a slow machine one tap can land a little
 * behind it: look again and retry until the action bar shows.
 */
async function tapPet(page: Page) {
  const bar = page.getByRole('group', { name: /actions$/ });
  for (let attempt = 0; attempt < 8; attempt++) {
    const at = await page.evaluate(() => {
      const state = window.__roomScene?.debugState();
      const centre = state?.pets[0]?.centre;
      return centre && state ? state.worldToScreen(centre.x, centre.y) : null;
    });
    if (!at) throw new Error('No pet to tap');
    await page.mouse.click(at.x, at.y);
    if (await bar.isVisible({ timeout: 1500 }).catch(() => false)) return;
  }
  throw new Error('The pet could not be tapped');
}

test('tapping a pet pats it on both phones, remembers it, and offers play and details', async ({
  home,
}) => {
  await inTheRoom(home);
  const a = home.a.page;
  const b = home.b.page;

  await tapPet(a);
  const bar = a.getByRole('group', { name: /actions$/ });
  await expect(bar).toBeVisible();
  await expect(bar.getByRole('button', { name: /^Play with/ })).toBeVisible();

  // It reacts here straight away, and on your partner's phone through the live channel.
  await expect.poll(async () => (await seen(a)).joy).toBe(true);
  await expect.poll(async () => (await seen(b)).joy).toBe(true);
  // ...and it bounces about for a moment (the play animation) on both.
  await expect.poll(async () => (await seen(a)).play).toBe(true);
  await expect.poll(async () => (await seen(b)).play).toBe(true);

  // The pat is remembered on the server and shows on both phones.
  await expect.poll(async () => (await petsOf(b))[0].last_petted_at).not.toBeNull();
  await expect.poll(async () => (await petsOf(a))[0].last_petted_at).not.toBeNull();

  // The bar tidies itself away after 8 seconds and the checks above can take longer on a slow machine,
  // so bring it back before using it.
  await tapPet(a);
  // Details opens the pet sheet, which says the pet feels loved.
  await bar.getByRole('button', { name: /details$/ }).click();
  const sheet = a.getByRole('dialog', { name: 'Your pet' });
  await expect(sheet.getByText('💗 Feeling loved')).toBeVisible();
  await expect(bar).toHaveCount(0);
});

test('throwing a ball sends the pet after it on both phones, and it is caught', async ({
  home,
}) => {
  await inTheRoom(home);
  const a = home.a.page;
  const b = home.b.page;

  await tapPet(a);
  await a.getByRole('button', { name: /^Play with/ }).click();
  await expect(a.getByText('Tap the floor to throw the ball')).toBeVisible();

  // Walkable floor can sit behind the pet bar. Choose a point whose native hit
  // target is the canvas, so this input throws rather than clicking Cancel.
  const target = await a.evaluate(() => {
    const state = window.__roomScene!.debugState()!;
    const pet = state.pets[0];
    const here = { x: Math.floor(pet.x / 16), y: Math.floor(pet.y / 16) };
    for (let r = 4; r <= 8; r++)
      for (const [dx, dy] of [
        [r, 0],
        [-r, 0],
        [0, r],
        [0, -r],
        [r, r],
        [-r, -r],
      ]) {
        const tile = { x: here.x + dx, y: here.y + dy };
        if (!state.walkable(tile)) continue;
        const point = state.tileToScreen(tile);
        if (document.elementFromPoint(point.x, point.y) instanceof HTMLCanvasElement) return tile;
      }
    return null;
  });
  expect(target, 'an uncovered floor tile near the pet').not.toBeNull();
  await watchPet(a);
  await watchPet(b);
  const at = await tileScreen(a, target!);
  expect(
    await a.evaluate(
      ({ x, y }) => document.elementFromPoint(x, y) instanceof HTMLCanvasElement,
      at,
    ),
    'The throw must hit the canvas rather than an overlaid control',
  ).toBe(true);
  await a.mouse.click(at.x, at.y);

  // The throw is a one-off: the bar goes back to its normal text, and the ball shows on both phones.
  await expect(a.getByText('Tap the floor to throw the ball')).toHaveCount(0);
  await expect.poll(async () => (await seen(a)).ball).toBe(true);
  await expect.poll(async () => (await seen(b)).ball).toBe(true);

  // The pet reaches it: the ball is gone and the pet is pleased, on both phones.
  for (const page of [a, b]) {
    await expect
      .poll(() => page.evaluate(() => window.__roomScene?.debugState()?.pets[0].ball ?? false), {
        timeout: 15_000,
      })
      .toBe(false);
    await expect.poll(async () => (await seen(page)).joy).toBe(true);
    await expect.poll(async () => (await seen(page)).sparkle).toBe(true);
  }

  // The pet then carries the ball back to the thrower and puts it down: seen on both phones, and nothing is left.
  for (const page of [a, b]) {
    try {
      await expect.poll(async () => (await seen(page)).carry, { timeout: 15_000 }).toBe(true);
    } catch (error) {
      // Say why, so an intermittent failure is diagnosable from the report alone.
      const pet = await page.evaluate(() => window.__roomScene?.debugState()?.pets[0]);
      throw new Error(`The pet never showed a carried ball: ${JSON.stringify(pet)}\n${error}`, {
        cause: error,
      });
    }
    await expect
      .poll(
        () =>
          page.evaluate(() => {
            const pet = window.__roomScene?.debugState()?.pets[0];
            return !!pet && !pet.carrying && pet.carryVisual === null;
          }),
        { timeout: 30_000 },
      )
      .toBe(true);
  }
});

test('tapping the floor with nothing to throw puts the action bar away', async ({ home }) => {
  await inTheRoom(home);
  const a = home.a.page;
  await tapPet(a);
  const bar = a.getByRole('group', { name: /actions$/ });
  await expect(bar).toBeVisible();
  const floor = await a.evaluate(() => {
    const state = window.__roomScene!.debugState()!;
    for (let y = 6; y < 11; y++)
      for (let x = 2; x < 14; x++) if (state.walkable({ x, y })) return { x, y };
    return null;
  });
  const at = await tileScreen(a, floor!);
  await a.mouse.click(at.x, at.y);
  await expect(bar).toHaveCount(0);
});
