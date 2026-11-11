import { test, expect, roomOf } from './helpers';

test('profile, device preferences and guide remain usable and synchronize correctly', async ({
  home,
}) => {
  const a = home.a.page;
  const b = home.b.page;
  expect(
    await a.evaluate(async () => {
      const fonts = await Promise.all([
        document.fonts.load('16px "Inter Variable"'),
        document.fonts.load('16px "Pixelify Sans"'),
      ]);
      return fonts.every(
        (faces) => faces.length > 0 && faces.every((face) => face.status === 'loaded'),
      );
    }),
    'Actual application fonts load from the linked dependencies',
  ).toBe(true);
  await a.getByRole('button', { name: 'Settings', exact: true }).click();
  // The Setup check asks the server who you are. Let it finish before the reload below: a request cut off
  // by a reload is reported by WebKit as an access-control page error, which this journey must not hide.
  await expect(a.getByText('Checking...')).toHaveCount(0);
  await a.getByRole('switch', { name: 'Sound effects' }).uncheck();
  await a.getByLabel('Animations').selectOption('reduce');
  await expect(a.locator('html')).toHaveAttribute('data-motion', 'reduce');
  await a.reload();
  await a.getByRole('button', { name: 'Settings', exact: true }).click();
  await expect(a.getByText('Checking...')).toHaveCount(0);
  await expect(a.getByRole('switch', { name: 'Sound effects' })).not.toBeChecked();
  await expect(a.getByLabel('Animations')).toHaveValue('reduce');
  await a.getByRole('radio', { name: 'Ella' }).click();
  await a.getByRole('button', { name: 'Colour #8CC8FF' }).click();
  await a.getByLabel('Display name').fill('Ada B');
  await a.getByRole('button', { name: 'Save profile' }).click();
  await expect(a.getByRole('status')).toHaveText('Saved.');
  await expect
    .poll(() =>
      b.evaluate(() =>
        window.__pocket.session
          .getState()
          .members.map(
            (member) => `${member.display_name}|${member.character_key}|${member.accent_color}`,
          ),
      ),
    )
    .toContain('Ada B|char_04|#8CC8FF');
  await a.getByRole('button', { name: 'How Pocket Home works' }).click();
  await expect(a.getByRole('heading', { name: 'How Pocket Home works', level: 1 })).toBeVisible();
  await expect(a.getByRole('cell', { name: 'Brick fireplace' })).toBeAttached();
  await a.getByRole('button', { name: 'Back', exact: true }).click();
  await expect(a.getByRole('heading', { name: 'Settings', level: 1 })).toBeVisible();
});

test('native form validation rejects missing, malformed and short credentials before signup', async ({
  people,
}) => {
  const page = people.a.page;
  const submitted: string[] = [];
  page.on('request', (request) => {
    if (request.url().includes('/auth/v1/signup')) submitted.push(request.url());
  });
  await page.goto('/');
  await page.getByRole('button', { name: 'New here? Create an account' }).click();
  await page.getByRole('button', { name: 'Create account', exact: true }).click();
  await expect(page.getByLabel('Your name')).toBeFocused();
  await page.getByLabel('Your name').fill('Ada');
  await page.getByLabel('Email').fill('not-an-email');
  await page.getByLabel('Password').fill('LongEnough123!');
  await page.getByRole('button', { name: 'Create account', exact: true }).click();
  expect(
    await page
      .getByLabel('Email')
      .evaluate((input: HTMLInputElement) => input.validity.typeMismatch),
  ).toBe(true);
  await page.getByLabel('Email').fill(people.a.credentials.email);
  await page.getByLabel('Password').fill('');
  await page.getByLabel('Password').pressSequentially('123');
  await page.getByRole('button', { name: 'Create account', exact: true }).click();
  expect(
    await page
      .getByLabel('Password')
      .evaluate((input: HTMLInputElement) => input.validity.tooShort),
  ).toBe(true);
  expect(submitted).toHaveLength(0);
  await page.getByLabel('Password').fill(people.a.credentials.password);
  await page.getByRole('button', { name: 'Create account', exact: true }).click();
  await expect(page.getByRole('button', { name: 'Create our room' })).toBeVisible();
  expect(submitted).toHaveLength(1);
});

test('renaming the house changes it for both of you, live', async ({ home }) => {
  const a = home.a.page;
  const b = home.b.page;
  await a.getByRole('button', { name: 'Settings', exact: true }).click();
  await a.getByRole('button', { name: 'Rename' }).click();
  // Blank and unchanged names cannot be saved.
  await expect(a.getByRole('button', { name: 'Save', exact: true })).toBeDisabled();
  await a.getByLabel('House name').fill('   ');
  await expect(a.getByRole('button', { name: 'Save', exact: true })).toBeDisabled();
  await a.getByLabel('House name').fill('  Our Little Place  ');
  await a.getByRole('button', { name: 'Save', exact: true }).click();
  await expect(a.getByRole('heading', { name: 'Our Little Place' })).toBeVisible();
  // Your partner sees the new name without reloading: in the header and in their data.
  await expect.poll(async () => (await roomOf(b))?.name).toBe('Our Little Place');
  await expect(b.getByText('Our Little Place', { exact: true }).first()).toBeVisible();
  // The partner can rename it back, and a second rename works too.
  await b.getByRole('button', { name: 'Settings', exact: true }).click();
  await b.getByRole('button', { name: 'Rename' }).click();
  await b.getByLabel('House name').fill('Our Nook');
  await b.getByRole('button', { name: 'Save', exact: true }).click();
  await expect.poll(async () => (await roomOf(a))?.name).toBe('Our Nook');
  expect((await home.state()).rooms[0].name).toBe('Our Nook');
});

test('opening Settings keeps the house writable, so Rename never goes dead', async ({ home }) => {
  const a = home.a.page;
  // Opening Settings used to rebuild the live connection, which reloaded the house and left the
  // Rename button disabled for a moment. A tap in that gap did nothing (#66).
  await a.evaluate(() => {
    const seen = { disabled: false };
    (window as unknown as { __renameSeen: typeof seen }).__renameSeen = seen;
    const check = () => {
      for (const button of document.querySelectorAll('button')) {
        if (button.textContent === 'Rename' && button.disabled) seen.disabled = true;
      }
    };
    new MutationObserver(check).observe(document.body, {
      subtree: true,
      childList: true,
      attributes: true,
    });
  });
  await a.getByRole('button', { name: 'Settings', exact: true }).click();
  await expect(a.getByRole('button', { name: 'Rename' })).toBeEnabled();
  await a.waitForTimeout(1500);
  expect(
    await a.evaluate(
      () => (window as never as { __renameSeen: { disabled: boolean } }).__renameSeen.disabled,
    ),
  ).toBe(false);
  await a.getByRole('button', { name: 'Rename' }).click();
  await expect(a.getByLabel('House name')).toBeVisible();
});
