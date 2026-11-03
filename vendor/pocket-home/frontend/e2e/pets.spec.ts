import { test, expect, petsOf, roomOf, itemsOf, type Home } from './helpers';

async function adopt(home: Home) {
  const a = home.a.page;
  const b = home.b.page;
  await a.getByRole('button', { name: 'Shop', exact: true }).click();
  await a.getByRole('tab', { name: 'Eggs' }).click();
  await a
    .getByRole('listitem')
    .filter({ hasText: 'Forest egg' })
    .getByRole('button', { name: 'Buy' })
    .click();
  await expect.poll(async () => (await roomOf(b))?.coins).toBe(150);
  await a.getByRole('button', { name: 'Pets', exact: true }).click();
  await b.getByRole('button', { name: 'Pets', exact: true }).click();
  await expect(b.getByText(/Hatches in/)).toBeVisible();
  await expect(a.getByRole('button', { name: 'Hatch' })).toBeDisabled();
  await home.arrange({ action: 'egg-ready' });
  await expect(b.getByText('Ready to hatch!')).toBeVisible();
  await a.getByRole('button', { name: 'Hatch' }).click();
  const reveal = a.getByRole('dialog', { name: 'New pet' });
  await expect(reveal.getByText(/^(common|uncommon|rare)$/)).toBeVisible();
  await reveal.getByRole('button', { name: 'Great' }).click();
  await expect.poll(async () => (await petsOf(b)).length).toBe(1);
  await home.arrange({ action: 'pet-hunger', fullness: 10 });
  await expect.poll(async () => (await petsOf(a))[0].fullness).toBe(10);
}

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
  const initial = await host.evaluate(() => window.__roomScene?.debugState()?.simulatedPets[0]);
  expect(initial).toBeTruthy();
  expect(initial?.wait).toEqual(expect.any(Number));
  await expect
    .poll(() =>
      host.evaluate((origin) => {
        const pet = window.__roomScene?.debugState()?.simulatedPets[0];
        // Advancing the idle/sleep timer also proves simulation: sleeping pets
        // legitimately keep the same position for as long as sixteen seconds.
        return (
          !!pet &&
          !!origin &&
          (Math.hypot(pet.x - origin.x, pet.y - origin.y) > 3 || origin.wait - pet.wait > 0.2)
        );
      }, initial!),
    )
    .toBe(true);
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
