import { adoptPet as adopt, test, expect, petsOf, itemsOf } from './helpers';

test('eggs hatch into shared pets, consume food once and synchronize names', async ({ home }) => {
  await adopt(home);
  const a = home.a.page;
  const b = home.b.page;
  await a.getByRole('button', { name: 'Shop', exact: true }).click();
  await a.getByRole('tab', { name: 'Food' }).click();
  await a
    .getByRole('listitem')
    .filter({ hasText: 'Berry treat' })
    .getByRole('button', { name: 'Buy' })
    .click();
  await expect
    .poll(async () => (await itemsOf(b)).some((item) => item.item_key === 'food_berries'))
    .toBe(true);
  await a.getByRole('button', { name: 'Pets', exact: true }).click();
  await a.getByRole('button', { name: /open details/ }).click();
  const sheet = a.getByRole('dialog', { name: 'Your pet' });
  await sheet.getByRole('button', { name: /Berry treat/ }).click();
  await expect(sheet.getByRole('progressbar', { name: 'Fullness' })).toHaveAttribute(
    'aria-valuenow',
    '35',
  );
  await expect.poll(async () => (await petsOf(b))[0].fullness).toBe(35);
  expect((await home.state()).items.some((item) => item.item_key === 'food_berries')).toBe(false);
  expect((await itemsOf(a)).some((item) => item.item_key === 'food_berries')).toBe(false);
  await sheet.getByLabel('Name').fill('Biscuit');
  await sheet.getByLabel('Name').blur();
  await expect(b.getByRole('button', { name: 'Biscuit, open details' })).toBeVisible();
  await home.arrange({ action: 'pet-hunger', fullness: 0 });
  await expect.poll(async () => (await petsOf(b))[0].fullness).toBe(0);
  await sheet.getByRole('button', { name: 'Close' }).last().click();
  await a.getByRole('button', { name: 'Room', exact: true }).click();
  await expect
    .poll(() => a.evaluate(() => window.__roomScene?.debugState()?.pets.length ?? 0))
    .toBe(1);
});

test('[REG-015] food consumed by one partner disappears from the other inventory', async ({
  home,
}) => {
  await adopt(home);
  const a = home.a.page;
  const b = home.b.page;
  await a.getByRole('button', { name: 'Shop', exact: true }).click();
  await a.getByRole('tab', { name: 'Food' }).click();
  await a
    .getByRole('listitem')
    .filter({ hasText: 'Berry treat' })
    .getByRole('button', { name: 'Buy' })
    .click();
  await expect
    .poll(async () => (await itemsOf(b)).some((item) => item.item_key === 'food_berries'))
    .toBe(true);
  await a.getByRole('button', { name: 'Pets', exact: true }).click();
  await a.getByRole('button', { name: /open details/ }).click();
  await a
    .getByRole('dialog', { name: 'Your pet' })
    .getByRole('button', { name: /Berry treat/ })
    .click();
  await expect.poll(async () => (await petsOf(b))[0].fullness).toBe(35);
  expect((await home.state()).items.some((item) => item.item_key === 'food_berries')).toBe(false);
  await expect
    .poll(async () => (await itemsOf(b)).some((item) => item.item_key === 'food_berries'), {
      timeout: 3000,
    })
    .toBe(false);
});

test('the pet host keeps the living-room simulation running while visiting another room', async ({
  home,
}) => {
  await adopt(home);
  await home.arrange({ action: 'expansion', coins: 2000 });
  const a = home.a.page,
    b = home.b.page;
  await a.getByRole('button', { name: 'Room', exact: true }).click();
  await b.getByRole('button', { name: 'Room', exact: true }).click();
  const aId = await a.evaluate(() => window.__pocket.session.getState().profile.id);
  const bId = await b.evaluate(() => window.__pocket.session.getState().profile.id);
  const host = aId < bId ? a : b,
    guest = aId < bId ? b : a;
  await host.bringToFront();
  await expect.poll(() => host.evaluate(() => document.visibilityState)).toBe('visible');
  await host.getByRole('button', { name: 'Rooms', exact: true }).click();
  await host.getByRole('button', { name: 'Enter Bedroom (Bedroom 1)', exact: true }).click();
  await expect
    .poll(() => host.evaluate(() => window.__roomScene?.debugState()?.pets.length))
    .toBe(0);
  await expect
    .poll(() => guest.evaluate(() => window.__roomScene?.debugState()?.pets.length))
    .toBe(1);
  const initial = await host.evaluate(() => window.__roomScene?.debugState());
  expect(initial?.simulatedPets[0]).toBeTruthy();
  expect(initial?.petSimulationSeconds).toEqual(expect.any(Number));
  // The host's own simulation clock keeps advancing while it stands in another room. A pet's
  // position or timer cannot prove this: a pet that naps stays put with a fresh 8 to 16 second
  // timer, longer than this wait (#75).
  await expect
    .poll(
      () =>
        host.evaluate(
          (origin) => (window.__roomScene?.debugState()?.petSimulationSeconds ?? 0) - origin,
          initial!.petSimulationSeconds,
        ),
      { timeout: 15000 },
    )
    .toBeGreaterThan(1);
  await guest.bringToFront();
  await expect
    .poll(async () => {
      const h = await host.evaluate(() => window.__roomScene?.debugState()?.simulatedPets[0]);
      const g = await guest.evaluate(() => window.__roomScene?.debugState()?.pets[0]);
      return h && g ? Math.hypot(h.x - g.x, h.y - g.y) : 1000;
    })
    .toBeLessThan(20);
  await host.bringToFront();
  await host.getByRole('button', { name: 'Rooms', exact: true }).click();
  await host
    .getByRole('button', { name: 'Enter Living room (Living room 1)', exact: true })
    .click();
  await expect
    .poll(() => host.evaluate(() => window.__roomScene?.debugState()?.pets.length))
    .toBe(1);
  expect((await home.state()).pets).toHaveLength(1);
});
