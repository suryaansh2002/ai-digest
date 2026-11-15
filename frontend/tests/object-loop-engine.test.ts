import { afterEach, beforeEach, expect, it, vi } from 'vitest';
import { AudioEngine } from '../src/lib/audioEngine';
import { AudioContextFake, audioBuffer } from './support/audio';
let engine: AudioEngine, context: AudioContextFake;
beforeEach(() => {
  context = new AudioContextFake();
  engine = new AudioEngine(() => context.asContext(), {
    sound: true,
    effectsVolume: 0.3,
    footsteps: false,
  });
  vi.stubGlobal(
    'fetch',
    vi.fn().mockImplementation(async () => new Response(new Uint8Array([1, 2, 3]))),
  );
  context.decodeAudioData.mockResolvedValue(audioBuffer(8));
  engine.unlock();
});
afterEach(() => engine.dispose());
it('does not start after preparation, and bounds repeated loop replacements and cache memory', async () => {
  await Promise.resolve();
  await Promise.resolve(); // primer preparation owns its usual slots first
  for (let i = 0; i < 12; i++) await Promise.resolve();
  expect(await engine.prepareObject('object-calm')).toBe(true);
  expect(engine.stats().objectLoops).toBe(0);
  for (let n = 0; n < 25; n++)
    expect(engine.startObjectLoop('object-calm', engine.captureScope())).toBe(true);
  expect(engine.stats().objectLoops).toBe(1);
  expect(engine.stats().retiringLoops).toBeLessThanOrEqual(1);
  expect(engine.stats().bytes).toBeLessThanOrEqual(2 * 1024 * 1024);
  engine.reset();
  expect(engine.stats().objectLoops).toBe(0);
  expect(engine.stats().retiringLoops).toBe(0);
});
it('rejects stale scopes, muted playback and non-music oversized decodes', async () => {
  for (let i = 0; i < 12; i++) await Promise.resolve();
  expect(await engine.prepareObject('object-evening')).toBe(true);
  const old = engine.captureScope();
  engine.reset();
  expect(engine.startObjectLoop('object-evening', old)).toBe(false);
  engine.setPreferences({ sound: false, effectsVolume: 0.3, footsteps: false });
  expect(engine.startObjectLoop('object-evening', engine.captureScope())).toBe(false);
  expect(await engine.prepareObject('object-piano-c')).toBe(false);
});

it('immediately stops an active loop on mute and requires new explicit playback after unmute', async () => {
  for (let i = 0; i < 12; i++) await Promise.resolve();
  expect(await engine.prepareObject('object-calm')).toBe(true);
  expect(engine.startObjectLoop('object-calm', engine.captureScope())).toBe(true);
  engine.setPreferences({ sound: false, effectsVolume: 0.3, footsteps: false });
  expect(engine.stats().objectLoops).toBe(0);
  expect(engine.stats().retiringLoops).toBe(0);
  engine.setPreferences({ sound: true, effectsVolume: 0.3, footsteps: false });
  engine.unlock();
  expect(engine.stats().objectLoops).toBe(0);
});

it('keeps explicit listening when a menu cancels feedback, but invalidates delayed effect callbacks', async () => {
  for (let i = 0; i < 12; i++) await Promise.resolve();
  await engine.prepareObject('object-calm');
  expect(engine.startObjectLoop('object-calm', engine.captureScope())).toBe(true);
  const old = engine.captureScope();
  engine.resetFeedback();
  expect(engine.stats().objectLoops).toBe(1);
  expect(
    engine.play({
      key: 'stale-confirmation',
      recipe: 'select',
      clip: 'select-click',
      priority: 'quiet',
      cooldownMs: 0,
      scope: old,
    }),
  ).toBe(false);
  engine.reset();
  expect(engine.stats().objectLoops).toBe(0);
});
