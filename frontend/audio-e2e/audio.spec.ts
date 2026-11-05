import { expect, test, type Page, type TestInfo } from '@playwright/test';

async function requireOffline(page: Page, info: TestInfo) {
  const capability = await page.evaluate(() => window.nativeAudioCapabilities);
  const unavailable = !capability.offline && !capability.webkitOffline;
  test.skip(
    unavailable && process.platform === 'win32' && info.project.name === 'webkit',
    'Installed Windows WebKit has no native offline Web Audio renderer; no PCM pass is claimed.',
  );
  expect(unavailable, 'Native audio rendering is required on supported CI/browser platforms').toBe(
    false,
  );
}

test.beforeEach(async ({ page }) => {
  await page.goto('/audio-e2e/');
  await page.getByRole('slider').waitFor();
});

test('records native capabilities and prevents any real-time speaker output', async ({
  page,
  browser,
}, info) => {
  const native = await page.evaluate(() => window.nativeAudioCapabilities);
  const outputDisabled = await page.evaluate(
    () =>
      typeof window.AudioContext === 'undefined' &&
      typeof (window as unknown as { webkitAudioContext?: unknown }).webkitAudioContext ===
        'undefined',
  );
  expect(outputDisabled).toBe(true);
  await info.attach('capabilities', {
    body: JSON.stringify({ native, platform: process.platform, browserVersion: browser.version() }),
    contentType: 'application/json',
  });
});

for (const rate of [44_100, 48_000]) {
  test(`all adopted cues decode to finite non-silent PCM at ${rate} Hz`, async ({ page }, info) => {
    await requireOffline(page, info);
    const results = await page.evaluate(
      (sampleRate) => window.audioProof.decodeAll(sampleRate),
      rate,
    );
    expect(results).toHaveLength(35);
    for (const result of results) {
      expect(result.channels).toBe(1);
      expect(result.duration).toBeLessThan(2);
      expect(result.peak).toBeLessThan(1);
      expect(result.rms).toBeGreaterThan(0.05);
    }
    await info.attach(`decoded-${rate}`, {
      body: JSON.stringify(results, null, 2),
      contentType: 'application/json',
    });
  });
}
test('real engine renders synth fallback and cached buffers through the same bounded mixer', async ({
  page,
}, info) => {
  await requireOffline(page, info);
  const synth = await page.evaluate(() =>
    window.audioProof.renderCue('coin', 'coin-sparkle', 0.3, false),
  );
  const sample = await page.evaluate(() =>
    window.audioProof.renderCue('place', 'place-wood', 0.3, true),
  );
  const loud = await page.evaluate(() =>
    window.audioProof.renderCue('place', 'place-wood', 1, true),
  );
  const overlap = await page.evaluate(() =>
    window.audioProof.renderCue('place', 'place-wood', 1, true, true),
  );
  for (const result of [synth, sample, loud, overlap]) {
    expect(result.accepted).toBe(true);
    expect(result.rms).toBeGreaterThan(0.001);
    expect(result.peak).toBeLessThan(1);
    expect(result.after.voices).toBe(0);
  }
  expect(synth.before.voices).toBe(2);
  expect(sample.before.voices).toBe(1);
  expect(overlap.before.voices).toBe(2);
  expect(sample.rms / loud.rms).toBeCloseTo(0.3, 2);
  await info.attach('engine-output', {
    body: JSON.stringify({ synth, sample, loud, overlap }, null, 2),
    contentType: 'application/json',
  });
});
test('an undecodable adopted file uses the immediate synth fallback without a delayed replay', async ({
  page,
}, info) => {
  await requireOffline(page, info);
  await page.route('**/assets/audio/place-wood.wav', (route) =>
    route.fulfill({ contentType: 'audio/wav', body: 'broken WAV' }),
  );
  const result = await page.evaluate(() =>
    window.audioProof.renderCue('place', 'place-wood', 0.3, true),
  );
  expect(result.accepted).toBe(true);
  expect(result.before.voices).toBe(2);
  expect(result.rms).toBeGreaterThan(0.0001);
  expect(result.after.voices).toBe(0);
});
test('legacy preferences migrate and controls persist even with browser audio unavailable', async ({
  page,
}) => {
  await page.evaluate(() =>
    localStorage.setItem(
      'pocket-home.settings',
      JSON.stringify({ sound: false, motion: 'reduce' }),
    ),
  );
  await page.reload();
  await expect(page.getByRole('switch', { name: 'Sound effects' })).not.toBeChecked();
  await expect(page.getByRole('slider')).toHaveValue('30');
  await expect(page.getByRole('switch', { name: 'Footsteps' })).not.toBeChecked();
  await page.getByRole('slider').focus();
  for (let i = 0; i < 7; i++) await page.getByRole('slider').press('ArrowRight');
  await page.getByRole('switch', { name: 'Footsteps' }).check();
  await page.reload();
  await expect(page.getByRole('slider')).toHaveValue('65');
  await expect(page.getByRole('switch', { name: 'Footsteps' })).toBeChecked();
  await page.getByRole('switch', { name: 'Sound effects' }).check();
  await page.getByRole('button', { name: 'Preview sound' }).click();
  await expect(page.getByRole('switch', { name: 'Sound effects' })).toBeChecked();
});
