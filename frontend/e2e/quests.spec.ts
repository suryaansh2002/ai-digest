import { test, expect, postPhoto, roomOf, signUp } from './helpers';

test('real photos are compressed, rewarded, shared, reacted to and kept private', async ({
  home,
}) => {
  const a = home.a.page;
  const b = home.b.page;
  await postPhoto(a, 'A moment from Ada');
  await expect.poll(async () => (await roomOf(b))?.coins).toBe(210);
  await postPhoto(b, 'A moment from Bo');
  await expect.poll(async () => (await roomOf(a))?.coins).toBe(240);
  await expect.poll(async () => (await roomOf(a))?.streak_count).toBe(1);
  await a.getByRole('button', { name: 'Feed', exact: true }).click();
  await expect(a.getByRole('article')).toHaveCount(2);
  const own = a.getByRole('article', { name: "Ada's post" });
  await expect
    .poll(() => own.getByRole('img').evaluate((image: HTMLImageElement) => image.naturalWidth))
    .toBeGreaterThan(0);
  expect(
    await own.getByRole('img').evaluate((image: HTMLImageElement) => image.naturalWidth),
  ).toBeLessThanOrEqual(400);
  await own.getByRole('button', { name: 'Open photo' }).click();
  const full = a.getByRole('dialog', { name: 'Photo' }).getByRole('img');
  await expect
    .poll(() => full.evaluate((image: HTMLImageElement) => image.naturalWidth))
    .toBe(1600);
  expect(
    await full.evaluate(
      async (image: HTMLImageElement) => (await (await fetch(image.src)).blob()).size,
    ),
  ).toBeLessThan(500_000);
  await a.keyboard.press('Escape');
  await b.getByRole('button', { name: 'Feed', exact: true }).click();
  const partnerCard = b.getByRole('article', { name: "Ada's post" });
  await partnerCard.getByRole('button', { name: 'React ❤️' }).click();
  await expect(own.getByLabel('1 ❤️')).toBeVisible();
  await partnerCard.getByRole('button', { name: 'React 🔥' }).click();
  await expect(own.getByLabel('1 🔥')).toBeVisible();
  await expect(own.getByLabel('1 ❤️')).toHaveCount(0);
  await expect(own.getByRole('button', { name: /^React / })).toHaveCount(0);
  await partnerCard.getByRole('button', { name: 'React 🔥' }).click();
  await expect(own.getByLabel('1 🔥')).toHaveCount(0);
  await signUp(home.c);
  const path = (await home.state()).posts[0].photo_path;
  const privacy = await home.c.page.evaluate(async (photoPath) => {
    const client = window.__pocket.supabase;
    const rows = await client.from('quest_posts').select('id');
    const signed = await client.storage.from('quest-photos').createSignedUrl(photoPath, 60);
    const download = await client.storage.from('quest-photos').download(photoPath);
    return { rows: rows.data, signed: signed.data, downloaded: Boolean(download.data) };
  }, path);
  expect(privacy).toEqual({ rows: [], signed: null, downloaded: false });
});

test('extra photos do not farm coins and the browser enforces the five-photo limit', async ({
  home,
}) => {
  const a = home.a.page;
  for (let index = 1; index <= 5; index++) await postPhoto(a, `Photo ${index}`);
  await expect(
    a.getByText("That's 5 photos today, the most for one day. See them in the Feed."),
  ).toBeVisible();
  await expect(a.getByRole('button', { name: 'Add another photo' })).toHaveCount(0);
  expect((await home.state()).posts).toHaveLength(5);
  expect((await home.state()).rooms[0].coins).toBe(210);
  await expect.poll(async () => (await roomOf(home.b.page))?.coins).toBe(210);
});
