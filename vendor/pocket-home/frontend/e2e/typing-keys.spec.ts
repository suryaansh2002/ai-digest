import { test, expect, bigJpeg, debug } from './helpers';

// Real key presses, not fill(): fill() sets the value without any key events, so it can never notice a key
// being swallowed. These cover the keys the room scene uses for walking (W, A, S, D and the arrows).
const SENTENCE = 'wasd WASD was sad, swan dance; down & away: 100% sweet!';

test('every letter reaches the caption, including W, A, S and D, after visiting the room', async ({
  home,
}) => {
  const a = home.a.page;
  // Start in the room (the game is running), then go and post.
  await expect.poll(() => debug(a).then((state) => state !== null)).toBe(true);
  await a.getByRole('button', { name: 'Quests', exact: true }).click();
  await a
    .getByTestId('library-input')
    .setInputFiles({ name: 'moment.jpg', mimeType: 'image/jpeg', buffer: await bigJpeg(a) });
  const caption = a.getByLabel('Caption (optional)');
  await caption.click();
  await caption.pressSequentially(SENTENCE);
  await expect(caption).toHaveValue(SENTENCE);
});

test('the keyboard still walks the avatar when nothing is being typed into', async ({ home }) => {
  const a = home.a.page;
  await expect.poll(() => debug(a).then((state) => state !== null)).toBe(true);
  const before = (await debug(a))!.mine;
  await a.locator('canvas').click({ position: { x: 5, y: 5 }, force: true });
  await a.keyboard.down('d');
  await a.waitForTimeout(500);
  await a.keyboard.up('d');
  await expect
    .poll(async () => (await debug(a))!.mine.x, { timeout: 5000 })
    .toBeGreaterThan(before.x + 4);
});

test('on the room screen the walking keys are never blocked, and a text field keeps its letters', async ({
  home,
}) => {
  const a = home.a.page;
  await expect.poll(() => debug(a).then((state) => state !== null)).toBe(true);
  // A key the game listens for must not be cancelled for the rest of the page (that is what swallowed W, A, S, D).
  const blocked = await a.evaluate(() => {
    const out: string[] = [];
    for (const [key, code] of [
      ['w', 87],
      ['a', 65],
      ['s', 83],
      ['d', 68],
      ['ArrowUp', 38],
      ['ArrowLeft', 37],
    ] as const) {
      const event = new KeyboardEvent('keydown', {
        key,
        keyCode: code,
        which: code,
        cancelable: true,
        bubbles: true,
      });
      document.body.dispatchEvent(event);
      if (event.defaultPrevented) out.push(key);
    }
    return out;
  });
  expect(blocked).toEqual([]);

  // A text field on top of the room: real key presses arrive in full...
  await a.evaluate(() => {
    const field = document.createElement('input');
    field.setAttribute('aria-label', 'Probe field');
    document.body.appendChild(field);
    field.focus();
  });
  const field = a.getByLabel('Probe field');
  await a.keyboard.type('wasd swan WASD', { delay: 30 });
  await expect(field).toHaveValue('wasd swan WASD');

  // ...and do not walk the avatar. Only "d" is typed here: if it were read as walking it would carry the
  // avatar right, where a mixed "wasd" could cancel itself out. The avatar may still be settling after the
  // room loaded, so allow a couple of pixels.
  await field.fill('');
  await a.waitForTimeout(500);
  const before = (await debug(a))!.mine;
  await a.keyboard.type('dddddddddddd', { delay: 40 });
  await expect(field).toHaveValue('dddddddddddd');
  await a.waitForTimeout(300);
  const after = (await debug(a))!.mine;
  expect(Math.abs(after.x - before.x)).toBeLessThan(2);
  expect(Math.abs(after.y - before.y)).toBeLessThan(2);
});
