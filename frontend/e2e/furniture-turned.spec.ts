import { test, expect, itemsOf, roomOf } from './helpers';
import { canvasTile } from './offline-helpers';

/** The Cream cosy armchair and the Blue and gold rug use quarter-turned pictures (#90): both must turn. */
test('the cream cosy armchair and the blue and gold rug can be rotated, and both people see it', async ({
  home,
}) => {
  test.setTimeout(180_000);
  const a = home.a.page;
  const b = home.b.page;
  await home.arrange({ action: 'furniture', coins: 400 });
  await expect.poll(async () => (await roomOf(a))?.furniture_rotation_enabled).toBe(true);

  await a.getByRole('button', { name: 'Shop', exact: true }).click();
  await a
    .getByRole('listitem')
    .filter({ hasText: 'Cream cosy armchair' })
    .getByRole('button', { name: 'Buy', exact: true })
    .click();
  await a.getByRole('tab', { name: 'Decor' }).click();
  await a
    .getByRole('listitem')
    .filter({ hasText: 'Blue and gold rug' })
    .getByRole('button', { name: 'Buy', exact: true })
    .click();
  await expect
    .poll(
      async () =>
        (await itemsOf(b)).filter((i) =>
          ['armchair_cozy_cream', 'rug_blue_gold'].includes(i.item_key),
        ).length,
    )
    .toBe(2);
  const find = (key: string) => home.state().then((s) => s.items.find((i) => i.item_key === key));

  await a.getByRole('button', { name: 'Room', exact: true }).click();
  await a.getByRole('button', { name: 'Edit room' }).click();

  for (const [name, key, at] of [
    ['Cream cosy armchair', 'armchair_cozy_cream', { x: 3, y: 8 }],
    ['Blue and gold rug', 'rug_blue_gold', { x: 9, y: 8 }],
  ] as const) {
    await a.getByRole('button', { name: 'Inventory', exact: true }).click();
    await a.getByRole('button', { name: new RegExp(`^${name}`) }).click();
    const point = await canvasTile(a, at);
    await a.mouse.click(point.x, point.y);
    await a.getByRole('button', { name: 'Place item', exact: true }).click();
    await expect.poll(() => find(key)).toMatchObject({ is_placed: true, rotation: 0 });

    // Select it again and turn it: the Rotate button is there and the turn is saved for both people.
    const placed = (await find(key))!;
    const spot = await canvasTile(a, { x: placed.tile_x!, y: placed.tile_y! });
    await a.mouse.click(spot.x, spot.y);
    await expect(a.getByText(`Selected: ${name}`)).toBeVisible();
    await a.getByRole('button', { name: 'Rotate', exact: true }).click();
    await expect.poll(() => find(key)).toMatchObject({ rotation: 90 });
    await expect
      .poll(async () => (await itemsOf(b)).find((i) => i.item_key === key)?.rotation)
      .toBe(90);
  }

  // The armchair goes on to its other side, then back to the front.
  const chair = (await find('armchair_cozy_cream'))!;
  const spot = await canvasTile(a, { x: chair.tile_x!, y: chair.tile_y! });
  await a.mouse.click(spot.x, spot.y);
  await expect(a.getByText('Selected: Cream cosy armchair')).toBeVisible();
  await a.getByRole('button', { name: 'Rotate', exact: true }).click();
  await expect.poll(() => find('armchair_cozy_cream')).toMatchObject({ rotation: 270 });
  await a.getByRole('button', { name: 'Rotate', exact: true }).click();
  await expect.poll(() => find('armchair_cozy_cream')).toMatchObject({ rotation: 0 });
});
