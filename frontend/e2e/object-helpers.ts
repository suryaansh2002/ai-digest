import type { Page } from '@playwright/test';
import { expect, ready, type Home } from './helpers';

declare global {
  interface Window {
    __objectAudioProof: {
      starts: number;
      active: number;
      contexts: number;
      notes: number;
      realtime: boolean;
      offline: boolean;
    };
  }
}
export const objectScene = (page: Page) => page.evaluate(() => window.__roomScene!.debugState()!);
export const objectAudioProof = (page: Page) => page.evaluate(() => window.__objectAudioProof);
export const openObjects = (page: Page) =>
  page.getByRole('button', { name: 'Interact', exact: true }).click();
export const closeObjects = (page: Page) => page.locator('[data-sheet-close]').click();
/**
 * Waits until this phone shows the record player as on. A track chosen before the confirmed "on" has arrived is
 * sent against an older version and is (correctly) rejected as a conflict, so the other phone would never change.
 */
export const recordPlayerIsOn = (page: Page) =>
  expect(page.getByRole('button', { name: 'Turn off Oak record player' })).toBeVisible();

/** Keep the real context/decoder/source graph but silence only its destination. */
export async function silenceObjectAudio(page: Page) {
  await page.addInitScript(() => {
    const Base =
      window.AudioContext ??
      (window as unknown as { webkitAudioContext: typeof AudioContext }).webkitAudioContext;
    window.__objectAudioProof = {
      starts: 0,
      active: 0,
      contexts: 0,
      notes: 0,
      realtime: typeof Base === 'function',
      offline:
        typeof (
          window.OfflineAudioContext ??
          (window as unknown as { webkitOfflineAudioContext?: unknown }).webkitOfflineAudioContext
        ) === 'function',
    };
    if (typeof Base !== 'function') return;
    window.AudioContext = class extends Base {
      constructor(options?: AudioContextOptions) {
        super(options);
        window.__objectAudioProof.contexts++;
        const sink = this.createGain();
        sink.gain.value = 0;
        sink.connect(this.destination);
        const gain = this.createGain.bind(this),
          source = this.createBufferSource.bind(this),
          oscillator = this.createOscillator.bind(this);
        this.createGain = () => {
          const node = gain(),
            connect = node.connect.bind(node);
          node.connect = ((target: AudioNode) =>
            connect(target === this.destination ? sink : target)) as typeof node.connect;
          return node;
        };
        this.createBufferSource = () => {
          const node = source(),
            start = node.start.bind(node),
            stop = node.stop.bind(node);
          let live = false;
          node.start = ((...args: Parameters<typeof start>) => {
            if (node.loop) {
              live = true;
              window.__objectAudioProof.starts++;
              window.__objectAudioProof.active++;
            }
            return start(...args);
          }) as typeof node.start;
          node.stop = (...args: Parameters<typeof stop>) => {
            if (live) {
              live = false;
              window.__objectAudioProof.active--;
            }
            return stop(...args);
          };
          return node;
        };
        this.createOscillator = () => {
          window.__objectAudioProof.notes++;
          return oscillator();
        };
      }
    };
  });
}
export async function listenObject(page: Page, name: string) {
  await page.getByRole('button', { name: `Listen here to ${name}` }).click();
  await expect(
    page.getByText(/Sound ready|Listening to .* on this phone|Sound unavailable/),
  ).toBeVisible();
  if (await page.getByRole('button', { name: `Listen here to ${name}` }).count())
    await page.getByRole('button', { name: `Listen here to ${name}` }).click();
  await expect(
    page.getByText(new RegExp(`Listening to ${name.toLowerCase()} on this phone`)),
  ).toBeVisible();
}
export async function arrangeObjectHome(home: Home, native = true) {
  // Arrange with both apps inactive: a house capability update can otherwise
  // start metadata reads just as WebKit reloads and report aborted reads as CORS errors.
  for (const actor of [home.a, home.b]) {
    if (native)
      await expect
        .poll(() => actor.page.evaluate(() => window.__pocket.areas.getState().status))
        .toMatch(/^(ready|legacy)$/);
    await actor.page.waitForLoadState('networkidle');
    await actor.page.goto('about:blank');
    await silenceObjectAudio(actor.page);
  }
  await home.arrange({ action: 'objects', coins: 2000 });
  for (const actor of [home.a, home.b]) {
    await actor.page.goto(actor.entryPath);
    await ready(actor.page);
    if (native)
      await expect.poll(async () => (await objectScene(actor.page))?.media?.count).toBe(3);
  }
}
