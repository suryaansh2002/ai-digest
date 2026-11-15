import type { Page } from '@playwright/test';
import { adoptPet, expect, ready, test, tileScreen, type Home } from './helpers';
import { presenceSynced } from './settled';

/**
 * Observe displayed frames, not timers: a greeting and a wave are short and a busy phone can miss them.
 * `near` is the closest the pet came to the person who arrived, `waving` whether a wave was ever shown.
 */
async function watch(page: Page) {
  await page.evaluate(() => {
    const w = window as unknown as {
      __welcome: {
        greeted: boolean;
        joy: boolean;
        near: number;
        waving: boolean;
        theirWave: boolean;
      };
      __stopWelcome?: () => void;
    };
    const scene = window.__roomScene;
    if (!scene) throw new Error('The room scene is not ready');
    w.__stopWelcome?.();
    w.__welcome = { greeted: false, joy: false, near: 9999, waving: false, theirWave: false };
    const sample = () => {
      const state = scene.debugState();
      const pet = state?.pets[0];
      if (!state) return;
      if (pet) {
        if (pet.greeting) w.__welcome.greeted = true;
        if (pet.joy > 0) w.__welcome.joy = true;
        w.__welcome.near = Math.min(
          w.__welcome.near,
          Math.hypot(pet.x - state.mine.x, pet.y - state.mine.y),
        );
      }
      if (state.mine.waving) w.__welcome.waving = true;
      if (state.theirs?.waving) w.__welcome.theirWave = true;
    };
    const stop = () => scene.events.off('postupdate', sample);
    scene.events.on('postupdate', sample);
    w.__stopWelcome = stop;
  });
}
const seen = (page: Page) =>
  page.evaluate(
    () =>
      (
        window as unknown as {
          __welcome: {
            greeted: boolean;
            joy: boolean;
            near: number;
            waving: boolean;
            theirWave: boolean;
          };
        }
      ).__welcome,
  );

async function bothInTheRoom(home: Home) {
  await adoptPet(home);
  await home.arrange({ action: 'pet-hunger', fullness: 100 });
  for (const person of [home.a.page, home.b.page]) {
    await person.getByRole('button', { name: 'Room', exact: true }).click();
    await expect
      .poll(() => person.evaluate(() => window.__roomScene?.debugState()?.pets.length ?? 0))
      .toBe(1);
    await ready(person);
  }
}

test('when someone arrives and their partner is home, a pet walks up to them on both phones', async ({
  home,
}) => {
  const a = home.a.page,
    b = home.b.page;
  await bothInTheRoom(home);
  // Each phone shows the other person only once their first position has arrived.
  await presenceSynced(a);
  await presenceSynced(b);
  await watch(a);
  await watch(b);
  // B has just arrived and A is home. The decision to greet (a few seconds after connecting, only on a real
  // arrival with the partner present) is covered by the arrival unit tests, and how long presence takes to sync
  // depends on the machine, so this journey starts the greeting directly and checks what both people see.
  // A pet that is asleep or playing is left alone (it greets only when free), so ask again until one is.
  await expect
    .poll(
      async () => {
        await b.evaluate(() =>
          (window.__roomScene as unknown as { onWelcome: () => void }).onWelcome(),
        );
        await b.waitForTimeout(400);
        // A pet already beside the arriver reacts within one frame, so the walk itself may never be sampled.
        const [first, second] = [await seen(a), await seen(b)];
        return first.greeted || second.greeted || first.joy || second.joy;
      },
      { timeout: 45_000, intervals: [100] },
    )
    .toBe(true);
  for (const page of [a, b])
    await expect.poll(async () => (await seen(page)).joy, { timeout: 30_000 }).toBe(true);
  // It came up to the arriver (their tile or the next).
  expect((await seen(b)).near).toBeLessThan(40);
  // And everything works straight after: the pet goes back to its routine and walking still works.
  await expect
    .poll(async () => b.evaluate(() => window.__roomScene?.debugState()?.pets[0].greeting))
    .toBe(false);
  const before = await b.evaluate(() => window.__roomScene!.debugState()!.mine);
  // A tap on the pet would pat it, so walk to an open tile clear of the pet, my partner and me.
  const spot = await b.evaluate(() => {
    const state = window.__roomScene!.debugState()!;
    const clear = (tile: { x: number; y: number }, from: { x: number; y: number }, by: number) =>
      Math.hypot(tile.x * 16 + 8 - from.x, tile.y * 16 + 8 - from.y) > by;
    for (let y = 2; y < 14; y++)
      for (let x = 2; x < 14; x++) {
        const tile = { x, y };
        if (
          state.walkable(tile) &&
          clear(tile, state.mine, 40) &&
          clear(tile, state.pets[0], 40) &&
          (!state.theirs || clear(tile, state.theirs, 40))
        )
          return tile;
      }
    return null;
  });
  expect(spot, 'an open tile away from everyone').not.toBeNull();
  const target = await tileScreen(b, spot!);
  await b.mouse.click(target.x, target.y);
  await expect
    .poll(async () => {
      const now = await b.evaluate(() => window.__roomScene!.debugState()!.mine);
      return Math.hypot(now.x - before.x, now.y - before.y);
    })
    .toBeGreaterThan(8);
});

test('tapping your partner offers a Wave, and a 👋 shows over you on both phones', async ({
  home,
}) => {
  const a = home.a.page,
    b = home.b.page;
  await ready(a);
  await ready(b);
  // Each phone shows the other person only once their first position has arrived.
  await presenceSynced(a);
  await presenceSynced(b);
  await watch(a);
  await watch(b);
  // Tap B's avatar on A's phone (where B stands).
  await expect
    .poll(async () => {
      const spot = await a.evaluate(() => {
        const state = window.__roomScene!.debugState()!;
        return state.theirs ? state.worldToScreen(state.theirs.x, state.theirs.y - 8) : null;
      });
      if (!spot) return false;
      await a.mouse.click(spot.x, spot.y);
      return await a
        .getByRole('button', { name: /^Wave to / })
        .isVisible()
        .catch(() => false);
    })
    .toBe(true);
  await a.getByRole('button', { name: /^Wave to / }).click();
  await expect.poll(async () => (await seen(a)).waving).toBe(true);
  await expect.poll(async () => (await seen(b)).theirWave).toBe(true);
  // The bar put itself away, and it is only a moment: the bubble is gone again soon after.
  await expect(a.getByRole('button', { name: /^Wave to / })).toHaveCount(0);
  await expect
    .poll(() => a.evaluate(() => window.__roomScene!.debugState()!.mine.waving), { timeout: 6000 })
    .toBe(false);
});

test('a tap on the tile right behind your partner still walks there instead of offering a wave', async ({
  home,
}) => {
  const a = home.a.page;
  await ready(a);
  await presenceSynced(a);
  // The open tile nearest to them, other than their own and clearly away from me: any tap there must walk.
  const behind = await a.evaluate(() => {
    const state = window.__roomScene!.debugState()!;
    const them = state.theirs!;
    const tx = Math.floor(them.x / 16),
      ty = Math.floor(them.y / 16);
    const options = [];
    for (let dy = -3; dy <= 3; dy++)
      for (let dx = -3; dx <= 3; dx++) {
        if (!dx && !dy) continue;
        const tile = { x: tx + dx, y: ty + dy };
        const centre = { x: tile.x * 16 + 8, y: tile.y * 16 + 8 };
        if (
          state.walkable(tile) &&
          Math.hypot(centre.x - state.mine.x, centre.y - state.mine.y) > 24
        )
          options.push({ tile, away: Math.hypot(centre.x - them.x, centre.y - them.y) });
      }
    options.sort((p, q) => p.away - q.away);
    return options[0]?.tile ?? null;
  });
  expect(behind, 'an open tile next to your partner').not.toBeNull();
  const before = await a.evaluate(() => window.__roomScene!.debugState()!.mine);
  const spot = await tileScreen(a, behind!);
  await a.mouse.click(spot.x, spot.y);
  await expect
    .poll(async () => {
      const now = await a.evaluate(() => window.__roomScene!.debugState()!.mine);
      return Math.hypot(now.x - before.x, now.y - before.y);
    })
    .toBeGreaterThan(8);
  await expect(a.getByRole('button', { name: /^Wave to / })).toHaveCount(0);
});
