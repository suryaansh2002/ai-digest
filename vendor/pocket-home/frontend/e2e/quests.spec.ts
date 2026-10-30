import { expect, test, type Page } from '@playwright/test';
import { pair, roomOf, signUp } from './helpers';

const stamp = Date.now() + 2;

/** A large JPEG made in the browser so we can check the app shrinks it. */
async function bigJpeg(page: Page, w = 3000, h = 2000): Promise<Buffer> {
  const b64 = await page.evaluate(
    ({ w, h }) => {
      const c = document.createElement('canvas');
      c.width = w;
      c.height = h;
      const g = c.getContext('2d')!;
      const grad = g.createLinearGradient(0, 0, w, h);
      grad.addColorStop(0, '#e8527a');
      grad.addColorStop(1, '#8cc8ff');
      g.fillStyle = grad;
      g.fillRect(0, 0, w, h);
      for (let i = 0; i < 400; i++) {
        g.fillStyle = `hsl(${(i * 37) % 360} 70% 60%)`;
        g.fillRect((i * 97) % w, (i * 53) % h, 120, 120);
      }
      return c.toDataURL('image/jpeg', 0.95).split(',')[1];
    },
    { w, h },
  );
  return Buffer.from(b64, 'base64');
}

async function postPhoto(page: Page, caption: string) {
  await page.getByRole('button', { name: 'Quests' }).click();
  await page.locator('input[type=file]').setInputFiles({ name: 'p.jpg', mimeType: 'image/jpeg', buffer: await bigJpeg(page) });
  await page.getByLabel('Caption (optional)').fill(caption);
  await page.getByRole('button', { name: 'Post', exact: true }).click();
}

test('daily quest: post, rewards, feed, reactions, privacy', async ({ browser }) => {
  const { a, b } = await pair(browser, stamp);
  await a.getByRole('button', { name: 'Quests' }).click();
  await b.getByRole('button', { name: 'Quests' }).click();
  await expect(a.getByRole('region', { name: "Today's photo" })).toContainText('waiting for you');
  await expect(a.getByRole('region', { name: "Today's photo" })).toContainText('Bo: not yet'); // partner's name, even though they joined after us
  // No daily prompt: any photo from your day.
  await expect(a.getByText('Share a photo from your day')).toBeVisible();

  await a.screenshot({ path: 'e2e/quests-a.png' });

  // --- A posts: +10 coins for both HUDs, partner is told
  await postPhoto(a, 'hello from A');
  await expect(a.getByText("You've posted today")).toBeVisible({ timeout: 20_000 });
  await expect.poll(async () => (await roomOf(a))!.coins).toBe(210);
  await expect(b.getByText('Ada posted'), 'partner toast').toBeVisible({ timeout: 10_000 });
  await expect.poll(async () => (await roomOf(b))!.coins, { timeout: 10_000 }).toBe(210);
  expect((await roomOf(a))!.streak_count).toBe(0);

  // --- B posts: both-posted bonus (+10 +20) and the streak starts
  await postPhoto(b, 'hello from B');
  await expect(b.getByText("You've posted today")).toBeVisible({ timeout: 20_000 });
  await expect.poll(async () => (await roomOf(b))!.coins).toBe(240);
  await expect.poll(async () => (await roomOf(a))!.coins, { timeout: 10_000 }).toBe(240);
  await expect.poll(async () => (await roomOf(a))!.streak_count, { timeout: 10_000 }).toBe(1);
  await expect(a.getByText('🔥 1-day streak')).toBeVisible();

  // --- feed shows both posts with working thumbnails; the full photo is shrunk to <= 1600px
  await a.getByRole('button', { name: 'Feed' }).click();
  await expect(a.getByRole('article')).toHaveCount(2);
  await expect(a.getByText('Today', { exact: true })).toBeVisible();
  await expect.poll(async () => a.locator('article img').evaluateAll((els) => els.every((e) => (e as HTMLImageElement).naturalWidth > 0))).toBe(true);
  const thumbW = await a.locator('article img').first().evaluate((e) => (e as HTMLImageElement).naturalWidth);
  expect(thumbW).toBeLessThanOrEqual(400);
  await a.getByRole('button', { name: 'Open photo' }).first().click();
  const full = a.getByRole('dialog', { name: 'Photo' }).locator('img');
  await expect(full).toBeVisible();
  await expect.poll(async () => full.evaluate((e) => (e as HTMLImageElement).naturalWidth)).toBe(1600);
  const bytes = await full.evaluate(async (e) => (await (await fetch((e as HTMLImageElement).src)).blob()).size);
  expect(bytes).toBeLessThan(500_000);
  await a.keyboard.press('Escape');

  // --- reactions: B reacts to A's post, A sees it; tapping again removes it; one per person
  await b.getByRole('button', { name: 'Feed' }).click();
  const aPostOnB = b.getByRole('article', { name: "Ada's post" });
  const aPostOnA = a.getByRole('article', { name: "Ada's post" });
  await aPostOnB.getByRole('button', { name: 'React ❤️' }).click();
  await expect(aPostOnA.getByLabel('1 ❤️')).toBeVisible({ timeout: 10_000 });
  await aPostOnB.getByRole('button', { name: 'React 🔥' }).click(); // switching replaces, not adds
  await expect(aPostOnA.getByLabel('1 🔥')).toBeVisible({ timeout: 10_000 });
  await expect(aPostOnA.getByLabel('1 ❤️')).toHaveCount(0);
  // The author sees the counts but has no buttons: you can't react to your own post.
  await expect(aPostOnA.getByRole('button', { name: /^React / })).toHaveCount(0);
  await expect(b.getByRole('article', { name: "Bo's post" }).getByRole('button', { name: /^React / })).toHaveCount(0);
  await aPostOnB.getByRole('button', { name: 'React 🔥' }).click(); // tap again removes
  await expect(aPostOnA.getByLabel('1 🔥')).toHaveCount(0, { timeout: 10_000 });

  await b.screenshot({ path: 'e2e/feed-b.png' });

  // --- privacy: a stranger with an account can't see rows or sign URLs for these photos
  const path = await a.evaluate(() => {
    const q = (window as unknown as { __pocket: { quests: { getState: () => { posts: Array<{ photo_path: string }> } } } }).__pocket.quests.getState();
    return q.posts[0].photo_path;
  });
  const c = await (await browser.newContext()).newPage();
  await signUp(c, 'Cy', `e2e-c-${stamp}@example.com`);
  await c.getByRole('button', { name: 'Create our room' }).waitFor();
  const result = await c.evaluate(async (p) => {
    const sb = (window as unknown as { __pocket: { supabase: any } }).__pocket.supabase; // eslint-disable-line @typescript-eslint/no-explicit-any
    const rows = await sb.from('quest_posts').select('id');
    const signed = await sb.storage.from('quest-photos').createSignedUrl(p, 60);
    const dl = await sb.storage.from('quest-photos').download(p);
    return { rows: rows.data?.length ?? -1, signedUrl: signed.data?.signedUrl ?? null, downloaded: Boolean(dl.data) };
  }, path);
  expect(result).toEqual({ rows: 0, signedUrl: null, downloaded: false });

  // --- a second photo the same day is allowed, earns nothing, and only the first one notifies
  await a.getByRole('button', { name: 'Quests' }).click();
  await expect(a.getByRole('button', { name: 'Add another photo' })).toBeVisible();
  await postPhoto(a, 'second one');
  await expect(a.getByText("You've posted today (2 of 5)")).toBeVisible({ timeout: 20_000 });
  expect((await roomOf(a))!.coins).toBe(240); // unchanged
  await expect(b.getByText('posted today\'s photo')).toHaveCount(0); // no second toast for the partner
  await a.getByRole('button', { name: 'Feed' }).click();
  await expect(a.getByRole('article', { name: "Ada's post" })).toHaveCount(2);
});
