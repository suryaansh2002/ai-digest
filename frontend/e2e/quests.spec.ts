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
  // The feed shows the phone-sized variant (the 3000px test photo is cut to 1080), not the 400px thumbnail.
  await expect
    .poll(() => own.getByRole('img').evaluate((image: HTMLImageElement) => image.naturalWidth))
    .toBe(1080);
  await own.getByRole('button', { name: 'Open photo' }).click();
  const full = a.getByRole('dialog', { name: 'Photo' }).getByRole('img');
  await expect
    .poll(() => full.evaluate((image: HTMLImageElement) => image.naturalWidth))
    .toBe(1600);
  expect(
    await full.evaluate(
      async (image: HTMLImageElement) => (await (await fetch(image.src)).blob()).size,
    ),
  ).toBeLessThan(700_000);
  await a.keyboard.press('Escape');
  // All three sizes were stored for that person's post (their folder holds exactly one post).
  const stored = await a.evaluate(
    async (folder) => {
      const listed = await window.__pocket.supabase.storage.from('quest-photos').list(folder);
      return (listed.data ?? []).map((file) => file.name).sort();
    },
    (await home.state()).posts[0].photo_path.split('/').slice(0, 2).join('/'),
  );
  expect(stored.filter((name) => name.endsWith('-thumb.jpg'))).toHaveLength(1);
  expect(stored.filter((name) => name.endsWith('-feed.jpg'))).toHaveLength(1);
  expect(stored).toHaveLength(3);
  await b.getByRole('button', { name: 'Feed', exact: true }).click();
  const partnerCard = b.getByRole('article', { name: "Ada's post" });
  // Reactions: one React button opens a tray of five; choosing closes it again.
  const react = async (emoji: string) => {
    await partnerCard.getByRole('button', { name: 'React', exact: true }).click();
    await partnerCard.getByRole('button', { name: `React ${emoji}` }).click();
  };
  await react('❤️');
  await expect(own.getByLabel('1 ❤️')).toBeVisible();
  await react('🔥');
  await expect(own.getByLabel('1 🔥')).toBeVisible();
  await expect(own.getByLabel('1 ❤️')).toHaveCount(0);
  await expect(own.getByRole('button', { name: /^React/ })).toHaveCount(0);
  await react('🔥');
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

test('a partner photo waits behind a card until you post yours', async ({ home }) => {
  const a = home.a.page;
  const b = home.b.page;
  await postPhoto(a, 'A moment from Ada');
  await b.getByRole('button', { name: 'Feed', exact: true }).click();
  const card = b.getByRole('region', { name: 'Photo waiting for you' });
  await expect(card).toContainText(`${home.a.credentials.name} posted today's photo`);
  await expect(b.getByText(/No photos yet/)).toHaveCount(0);
  await expect(b.getByRole('article')).toHaveCount(0); // the photo itself stays hidden
  await card.getByRole('button', { name: 'Take your photo' }).click();
  await expect(b.getByRole('button', { name: 'Choose from library' })).toBeVisible();
  await postPhoto(b, 'A moment from Bo');
  await b.getByRole('button', { name: 'Feed', exact: true }).click();
  await expect(b.getByRole('region', { name: 'Photo waiting for you' })).toHaveCount(0);
  await expect(b.getByRole('article')).toHaveCount(2);
});

test('the photo gallery: swipe through photos, react from it and see reactions live', async ({
  home,
}) => {
  const a = home.a.page;
  const b = home.b.page;
  const nameB = home.b.credentials.name;
  await postPhoto(a, 'From Ada');
  await postPhoto(b, 'From Bo');
  await a.getByRole('button', { name: 'Feed', exact: true }).click();
  await b.getByRole('button', { name: 'Feed', exact: true }).click();

  // Ada opens her own photo: the position, the caption and a place for reactions.
  await a
    .getByRole('article', { name: "Ada's post" })
    .getByRole('button', { name: 'Open photo' })
    .click();
  const galleryA = a.getByRole('dialog', { name: 'Photo' });
  await expect(galleryA).toBeVisible();
  await expect(galleryA.getByText(/^\d \/ 2$/)).toBeVisible();
  await expect(galleryA.getByText('From Ada', { exact: true })).toBeVisible();
  await expect(galleryA.getByText('No reactions yet')).toBeVisible();
  expect(await a.evaluate(() => document.body.style.overflow)).toBe('hidden'); // the page behind is locked

  // Bo opens Ada's photo and gives it a heart with a double tap.
  await b
    .getByRole('article', { name: "Ada's post" })
    .getByRole('button', { name: 'Open photo' })
    .click();
  const galleryB = b.getByRole('dialog', { name: 'Photo' });
  await expect(galleryB.getByText('From Ada', { exact: true })).toBeVisible();
  await galleryB.getByRole('group', { name: 'From Ada' }).dblclick();
  await expect(galleryB.getByRole('button', { name: 'React ❤️' })).toHaveAttribute(
    'aria-pressed',
    'true',
  );
  // ...and Ada sees it arrive, with who gave it, without reloading.
  await expect(galleryA.getByLabel(`1 ❤️: ${nameB}`)).toBeVisible();

  // Bo steps to the newer photo with the arrow key (it is his own, so no reaction buttons) and closes.
  await b.keyboard.press('ArrowLeft');
  await expect(galleryB.getByText('From Bo', { exact: true })).toBeVisible();
  await expect(galleryB.getByRole('button', { name: /^React / })).toHaveCount(0);
  await b.keyboard.press('Escape');
  await expect(galleryB).toBeHidden();
  expect(await b.evaluate(() => document.body.style.overflow)).toBe('');

  // Ada closes with the button and the Feed is back where it was.
  await galleryA.getByRole('button', { name: 'Close' }).click();
  await expect(galleryA).toBeHidden();
});
