import { test, expect } from './helpers';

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
  await a.getByRole('switch', { name: 'Sound effects' }).uncheck();
  await a.getByLabel('Animations').selectOption('reduce');
  await expect(a.locator('html')).toHaveAttribute('data-motion', 'reduce');
  await a.reload();
  await a.getByRole('button', { name: 'Settings', exact: true }).click();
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
