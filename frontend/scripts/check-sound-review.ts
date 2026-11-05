// Run only with permission: one temporary muted Chromium, local files, no server.
import assert from 'node:assert/strict';
import { writeFileSync } from 'node:fs';
import { fileURLToPath } from 'node:url';
import { chromium } from '@playwright/test';
import { SOUND_RECIPES, type SoundNote } from '../src/lib/soundPalette';
import { REVIEW_OPTIONS } from './audio-review/options';

const root = new URL('../../docs/issue-3/', import.meta.url);
const evidencePrefix = REVIEW_OPTIONS.some((clip) => clip.id.startsWith('kenney-'))
  ? 'sound-scout'
  : 'sound-review';
const browser = await chromium.launch({ headless: true, args: ['--mute-audio'] });
try {
  const page = await browser.newPage({ viewport: { width: 1100, height: 850 } });
  const errors: string[] = [];
  page.on('pageerror', (error) => errors.push(error.message));
  await page.goto(new URL('sound-palette.html', root).href);
  assert.equal(await page.locator('button[data-cue]').count(), REVIEW_OPTIONS.length);
  assert.equal(
    await page.locator('#player').evaluate((element) => (element as HTMLAudioElement).paused),
    true,
  );
  const measured = await page.evaluate(async () => {
    const decoder = new OfflineAudioContext(1, 1, 24000);
    const clips = JSON.parse(document.getElementById('review-clips')!.textContent!) as {
      id: string;
      url: string;
    }[];
    const levels = [];
    for (const clip of clips) {
      const bytes = Uint8Array.from(atob(clip.url.split(',')[1]), (char) => char.charCodeAt(0));
      const audio = await decoder.decodeAudioData(bytes.buffer);
      const samples = audio.getChannelData(0);
      let sum = 0;
      let peak = 0;
      for (const value of samples) {
        sum += value * value;
        peak = Math.max(peak, Math.abs(value));
      }
      levels.push({
        id: clip.id,
        peak,
        rms: Math.sqrt(sum / samples.length),
        seconds: audio.duration,
      });
    }
    return levels;
  });
  for (const clip of measured) {
    assert.ok(clip.rms > 0.055 && clip.rms <= 0.121, `Audibility regression: ${clip.id}`);
    assert.ok(clip.peak <= 0.721 && clip.peak > 0.15, `Clipping/silence: ${clip.id}`);
  }
  const originals = await page.evaluate(
    async (recipes) => {
      const result = [];
      for (const name of ['place', 'pop', 'select', 'footstep', 'coin'] as const) {
        const notes = recipes[name];
        const seconds = Math.max(...notes.map((n) => n.t + n.d)) + 0.025;
        const context = new OfflineAudioContext(1, Math.ceil(seconds * 24000), 24000);
        const master = context.createGain();
        master.gain.value = 0.3;
        master.connect(context.destination);
        for (const note of notes) {
          const osc = context.createOscillator();
          const gain = context.createGain();
          osc.type = note.type ?? 'square';
          osc.frequency.value = note.f;
          gain.gain.setValueAtTime(0.0001, note.t);
          gain.gain.exponentialRampToValueAtTime(note.v ?? 0.06, note.t + 0.01);
          gain.gain.exponentialRampToValueAtTime(0.0001, note.t + note.d);
          osc.connect(gain).connect(master);
          osc.start(note.t);
          osc.stop(note.t + note.d + 0.02);
        }
        const samples = (await context.startRendering()).getChannelData(0);
        let sum = 0;
        for (const value of samples) sum += value * value;
        result.push({ id: name, previousRmsAt30Percent: Math.sqrt(sum / samples.length) });
      }
      return result;
    },
    SOUND_RECIPES as Record<string, SoundNote[]>,
  );
  await page
    .locator('details')
    .evaluateAll((elements) =>
      elements.forEach((element) => ((element as HTMLDetailsElement).open = true)),
    );
  for (const option of REVIEW_OPTIONS) {
    await page.locator(`[data-cue="${option.id}"]`).click();
    await page.waitForFunction(
      () => {
        const player = document.getElementById('player') as HTMLAudioElement;
        return !player.error && player.currentTime > 0.01;
      },
      undefined,
      { timeout: 4000 },
    );
    assert.match(await page.locator('#status').innerText(), /^(Playing|Finished):/);
  }
  await page.locator('#stop').click();
  assert.equal(
    await page.locator('#player').evaluate((element) => (element as HTMLAudioElement).paused),
    true,
  );
  await page.locator('#volume').fill('0');
  await page.locator('[data-cue="speaker-test"]').click();
  assert.equal(
    await page.locator('#player').evaluate((element) => (element as HTMLAudioElement).paused),
    true,
  );
  assert.match(await page.locator('#status').innerText(), /level is zero/);
  await page.locator('#volume').fill('35');
  await page.evaluate(() => {
    HTMLMediaElement.prototype.play = () => Promise.reject(new Error('Simulated browser refusal'));
  });
  await page.locator('[data-cue="speaker-test"]').click();
  await page.waitForFunction(() =>
    document.getElementById('status')!.textContent!.startsWith('Could not play'),
  );
  await page.reload();
  await page.locator('#search').fill('pet-owl');
  assert.equal(await page.locator('button[data-cue]:visible').count(), 1);
  await page.locator('#search').fill('no-such-cue');
  assert.equal(await page.locator('#empty').isVisible(), true);
  await page.locator('#search').fill('');
  await page.locator('#search').blur();
  await page.evaluate(() => window.scrollTo(0, 0));
  await page.screenshot({ path: fileURLToPath(new URL(`${evidencePrefix}-desktop.png`, root)) });
  await page.setViewportSize({ width: 390, height: 844 });
  await page.evaluate(() => window.scrollTo(0, 0));
  assert.equal(
    await page.evaluate(() => document.documentElement.scrollWidth <= window.innerWidth),
    true,
  );
  await page.screenshot({ path: fileURLToPath(new URL(`${evidencePrefix}-phone.png`, root)) });
  assert.deepEqual(errors, []);
  const comparisons = originals.map((original) => {
    const updated = measured.find((clip) => clip.id === `previous-${original.id}`)!;
    const reviewRms = updated.rms * 0.35;
    return {
      ...original,
      balancedRmsAt35Percent: reviewRms,
      increaseDb: 20 * Math.log10(reviewRms / original.previousRmsAt30Percent),
    };
  });
  writeFileSync(
    new URL(`${evidencePrefix}-browser.json`, root),
    JSON.stringify(
      {
        date: '2026-11-04',
        browser: `Chromium ${browser.version()}`,
        file: 'sound-palette.html',
        mutedDeviceOutput: true,
        noAutoplay: true,
        testedButtons: measured.length,
        allWavsDecoded: true,
        muteAndStop: true,
        visiblePlaybackFailure: true,
        search: true,
        phoneWidth: 390,
        noHorizontalOverflow: true,
        comparisons,
        physicalListening: 'Not measured by automation; user review pending',
      },
      null,
      2,
    ) + '\n',
  );
  console.log(
    `Passed: ${measured.length} WAV decodes and real button playback checks; mute/stop/error/search/390px layout. Browser closes now.`,
  );
  console.log(
    'Previous quiet cues versus balanced review (dB increase):',
    comparisons.map((row) => `${row.id} ${row.increaseDb.toFixed(1)}`).join(', '),
  );
} finally {
  await browser.close();
}
