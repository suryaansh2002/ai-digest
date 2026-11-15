import { expect, ready, test } from './helpers';

const SIZES = [
  { name: 'small phone', width: 320, height: 568 },
  { name: 'phone', width: 390, height: 844 },
];

for (const size of SIZES)
  test(`the Shop can be searched, filtered by room and starred, and the stars survive a reload at ${size.name}`, async ({
    home,
  }) => {
    const page = home.a.page;
    await page.setViewportSize({ width: size.width, height: size.height });
    await ready(page);
    await page.getByRole('button', { name: 'Shop', exact: true }).click();
    const cards = page.getByRole('list').getByRole('listitem');
    const all = await cards.count();
    expect(all).toBeGreaterThan(80);

    // A room chip narrows the list and says how much it hides.
    await page.getByRole('button', { name: 'Bedroom', exact: true }).click();
    await expect(page.getByText('Olive double bed')).toBeVisible();
    await expect(page.getByText('Cream fridge')).toHaveCount(0);
    const bedroom = await cards.count();
    expect(bedroom).toBeLessThan(all);
    await expect(page.getByRole('status')).toContainText(`Showing ${bedroom} of ${all}`);

    // Search combines with it, and the text box is big enough that iOS will not zoom in on it.
    const search = page.getByRole('searchbox', { name: 'Search furniture' });
    expect(
      await search.evaluate((el) => parseFloat(getComputedStyle(el).fontSize)),
    ).toBeGreaterThanOrEqual(16);
    await search.fill('olive');
    await expect(cards).toHaveCount(1);
    await page.getByRole('button', { name: 'Show everything' }).click();
    await expect(cards).toHaveCount(all);

    // Star two pieces: 44px targets inside their cards, and the page never scrolls sideways.
    const star = page.getByRole('button', { name: 'Favourite Olive double bed' });
    const box = (await star.boundingBox())!;
    expect(box.width).toBeGreaterThanOrEqual(44);
    expect(box.height).toBeGreaterThanOrEqual(44);
    await star.click();
    await page.getByRole('button', { name: 'Favourite Cream fridge' }).click();
    await expect(star).toHaveAttribute('aria-pressed', 'true');
    await expect(page.getByRole('button', { name: /Favourites \(2\)/ })).toBeVisible();
    expect(await page.evaluate(() => document.documentElement.scrollWidth <= innerWidth)).toBe(
      true,
    );

    // Reload: still starred, and the Favourites chip shows just those two.
    await page.reload();
    await ready(page);
    await page.getByRole('button', { name: 'Shop', exact: true }).click();
    await page.getByRole('button', { name: /Favourites \(2\)/ }).click();
    await expect(cards).toHaveCount(2);
    await expect(page.getByText('Olive double bed')).toBeVisible();
    await expect(page.getByText('Cream fridge')).toBeVisible();

    // Buying is exactly as before.
    await page.getByRole('button', { name: 'Show everything' }).click();
    await page
      .getByRole('listitem')
      .filter({ hasText: 'Round stool' })
      .getByRole('button', { name: /^Buy$/ })
      .first()
      .click();
    await expect(page.getByText('Bought Round stool')).toBeVisible();
  });
