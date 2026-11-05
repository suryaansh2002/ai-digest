import type { Page } from '@playwright/test';
import { adoptPet, expect, petsOf, test, tileScreen, type Home } from './helpers';

/** Starts a sampler on a page so a short-lived effect (a hop, a ball) cannot be missed between polls. */
async function watchPet(page: Page) {
  await page.evaluate(() => {
    const w = window as unknown as {
      __seen: { joy: boolean; ball: boolean; play: boolean; sparkle: boolean };
      __watch?: number;
    };
    w.__seen = { joy: false, ball: false, play: false, sparkle: false };
    window.clearInterval(w.__watch);
    w.__watch = window.setInterval(() => {
      const pet = window.__roomScene?.debugState()?.pets[0];
      if (!pet) return;
      if (pet.joy > 0) w.__seen.joy = true;
      if (pet.ball) w.__seen.ball = true;
      if (pet.catchSparkle) w.__seen.sparkle = true;
      if (pet.pose.endsWith('play')) w.__seen.play = true;
    }, 25);
  });
}
const seen = (page: Page) =>
  page.evaluate(
    () =>
      (
        window as unknown as {
          __seen: { joy: boolean; ball: boolean; play: boolean; sparkle: boolean };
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

  // Pick a free floor tile a few tiles from the pet and tap it.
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
      ])
        if (state.walkable({ x: here.x + dx, y: here.y + dy }))
          return { x: here.x + dx, y: here.y + dy };
    return null;
  });
  expect(target, 'a free floor tile near the pet').not.toBeNull();
  await watchPet(a);
  await watchPet(b);
  const at = await tileScreen(a, target!);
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
