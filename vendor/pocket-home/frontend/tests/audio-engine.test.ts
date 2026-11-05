import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest';
import { AudioEngine, AUDIO_LIMITS, type AudioRequest } from '../src/lib/audioEngine';
import { AudioContextFake } from './support/audio';

let clock = 0;
let context: AudioContextFake;
let engine: AudioEngine;
const preferences = { sound: true, effectsVolume: 0.3, footsteps: false };
const request = (changes: Partial<AudioRequest> = {}): AudioRequest => ({
  key: 'test',
  recipe: 'pop',
  clip: 'pop-bubble',
  priority: 'normal',
  cooldownMs: 60,
  ...changes,
});
beforeEach(() => {
  clock = 0;
  context = new AudioContextFake();
  engine = new AudioEngine(
    () => context.asContext(),
    preferences,
    () => clock,
  );
  vi.stubGlobal('fetch', vi.fn().mockResolvedValue(new Response('', { status: 404 })));
});
afterEach(() => engine.dispose());

describe('gesture and failure boundaries', () => {
  it.each([{ sound: false }, { effectsVolume: 0 }])('does no work when disabled: %j', (change) => {
    const create = vi.fn(() => context.asContext());
    engine.dispose();
    engine = new AudioEngine(create, { ...preferences, ...change });
    engine.unlock();
    expect(engine.play(request())).toBe(false);
    expect(create).not.toHaveBeenCalled();
    expect(fetch).not.toHaveBeenCalled();
  });
  it('does not create or resume from a game callback, or create while hidden', () => {
    expect(engine.play(request())).toBe(false);
    engine.setForeground(false);
    engine.unlock();
    expect(context.resume).not.toHaveBeenCalled();
    expect(context.createGain).not.toHaveBeenCalled();
    engine.setForeground(true);
    engine.unlock();
    expect(context.resume).toHaveBeenCalledOnce();
  });
  it('reuses one context and primer while resume remains pending, and retries a later gesture', () => {
    context.resume.mockImplementation(() => new Promise(() => {}));
    engine.unlock();
    engine.unlock();
    expect(context.resume).toHaveBeenCalledOnce();
    clock = 251;
    engine.unlock();
    expect(context.resume).toHaveBeenCalledTimes(2);
    expect(context.createBufferSource).toHaveBeenCalledOnce();
    expect(engine.play(request())).toBe(false);
  });
  it('drops a suspended cue and recovers only on a new gesture', () => {
    engine.unlock();
    context.change('interrupted');
    const before = context.resume.mock.calls.length;
    expect(engine.play(request())).toBe(false);
    expect(context.resume).toHaveBeenCalledTimes(before);
    engine.unlock();
    expect(engine.play(request())).toBe(true);
  });
  it('does not fetch clips if a refused resume resolves without starting the context', async () => {
    context.resume.mockImplementationOnce(async () => {});
    engine.unlock();
    await Promise.resolve();
    expect(engine.play(request())).toBe(false);
    expect(fetch).not.toHaveBeenCalled();
  });
  it('requires a new gesture after foregrounding even if browser suspension is delayed', () => {
    engine.unlock();
    context.suspend.mockImplementation(() => new Promise(() => {}));
    engine.setForeground(false);
    engine.setForeground(true);
    expect(context.state).toBe('running');
    expect(engine.play(request())).toBe(false);
    engine.unlock();
    expect(engine.play(request())).toBe(true);
  });
  it('contains unsupported/throwing construction and partially built contexts', () => {
    engine.dispose();
    engine = new AudioEngine(() => {
      throw Error('unsupported');
    }, preferences);
    expect(() => engine.unlock()).not.toThrow();
    engine.dispose();
    engine = new AudioEngine(() => context.asContext(), preferences);
    context.createGain.mockImplementationOnce(() => {
      throw Error('gain');
    });
    expect(() => engine.unlock()).not.toThrow();
    expect(context.close).toHaveBeenCalledOnce();
  });
  it('handles rejected resume and a late successful resume after mute without replay', async () => {
    let finish!: () => void;
    context.resume.mockImplementationOnce(
      () =>
        new Promise<void>((resolve) => {
          finish = resolve;
        }),
    );
    engine.unlock();
    engine.setPreferences({ ...preferences, sound: false });
    finish();
    await Promise.resolve();
    await Promise.resolve();
    expect(context.suspend).toHaveBeenCalled();
    expect(fetch).not.toHaveBeenCalled();
    engine.setPreferences(preferences);
    context.resume.mockRejectedValueOnce(Error('blocked'));
    engine.unlock();
    await Promise.resolve();
    expect(engine.play(request())).toBe(false);
    clock = 300;
    engine.unlock();
    expect(engine.play(request())).toBe(true);
  });
});

describe('playback ownership and resource limits', () => {
  beforeEach(() => engine.unlock());
  it.each(['mute', 'hidden', 'scope', 'dispose'] as const)(
    'stops and disconnects active and scheduled notes on %s',
    (reason) => {
      expect(engine.play(request({ recipe: 'hatch' }))).toBe(true);
      const voices = [...context.oscillators];
      if (reason === 'mute') engine.setPreferences({ ...preferences, sound: false });
      if (reason === 'hidden') engine.setForeground(false);
      if (reason === 'scope') engine.reset();
      if (reason === 'dispose') engine.dispose();
      expect(engine.stats()).toMatchObject({ cues: 0, voices: 0, dedupe: 0 });
      for (const node of voices) {
        expect(node.stop).toHaveBeenCalledTimes(2);
        expect(node.disconnect).toHaveBeenCalledOnce();
      }
      if (reason === 'dispose') expect(context.close).toHaveBeenCalledOnce();
    },
  );
  it('disconnects natural endings and updates master volume without changing motion', () => {
    engine.play(request());
    context.finish();
    expect(engine.stats().voices).toBe(0);
    expect(context.oscillators[0].disconnect).toHaveBeenCalledOnce();
    engine.setPreferences({ ...preferences, effectsVolume: 0.7 });
    expect(context.gains[0].gain.value).toBeCloseTo(0.7 * AUDIO_LIMITS.headroom);
    engine.play(request({ key: 'another' }));
    engine.setPreferences({ ...preferences, effectsVolume: 0 });
    expect(engine.stats().voices).toBe(0);
  });
  it('bounds voices/cues and lets an important result replace normal feedback', () => {
    expect(engine.play(request({ key: 'hatch', recipe: 'hatch', priority: 'important' }))).toBe(
      true,
    );
    expect(engine.play(request({ key: 'buy', recipe: 'buy' }))).toBe(true);
    expect(engine.stats()).toMatchObject({ cues: 2, voices: 8 });
    expect(engine.play(request({ key: 'quiet', priority: 'quiet' }))).toBe(false);
    expect(engine.play(request({ key: 'result', recipe: 'coin', priority: 'important' }))).toBe(
      true,
    );
    expect(engine.stats()).toMatchObject({ cues: 2, voices: 7 });
    expect(engine.play(request({ key: 'other-result', priority: 'important' }))).toBe(false);
  });
  it('evicts the quietest cue before replacing normal action feedback', () => {
    engine.play(request({ key: 'buy', recipe: 'buy' }));
    engine.play(request({ key: 'step', priority: 'quiet' }));
    expect(engine.play(request({ key: 'result', recipe: 'coin', priority: 'important' }))).toBe(
      true,
    );
    expect(engine.stats()).toMatchObject({ cues: 2, voices: 5 });
  });
  it('deduplicates one operation across cue types, expires IDs and allows distinct actions on the same item', () => {
    expect(engine.play(request({ operationId: 'rotate:1' }))).toBe(true);
    context.finish();
    clock = 100;
    expect(engine.play(request({ key: 'reward', operationId: 'rotate:1' }))).toBe(false);
    expect(engine.play(request({ operationId: 'rotate:2' }))).toBe(true);
    context.finish();
    clock = AUDIO_LIMITS.dedupeMs + 1;
    expect(engine.play(request({ operationId: 'rotate:1' }))).toBe(true);
  });
  it('bounds deduplication and rejects stale scope tokens after scene changes', () => {
    for (let i = 0; i < 200; i++) {
      engine.play(request({ operationId: `op:${i}`, cooldownMs: 0 }));
      context.finish();
    }
    expect(engine.stats().dedupe).toBe(AUDIO_LIMITS.dedupe);
    const scope = engine.captureScope();
    engine.reset();
    expect(engine.play(request({ scope }))).toBe(false);
    expect(engine.play(request({ scope: engine.captureScope() }))).toBe(true);
  });
  it('suppresses rapid taps and keeps steps subordinate to both preferences', () => {
    engine.play(request());
    context.finish();
    expect(engine.play(request())).toBe(false);
    clock = 61;
    expect(engine.play(request())).toBe(true);
    context.finish();
    expect(engine.play(request({ footstep: true }))).toBe(false);
    engine.setPreferences({ ...preferences, footsteps: true });
    clock = 122;
    expect(engine.play(request({ footstep: true }))).toBe(true);
    engine.setPreferences(preferences);
    expect(engine.stats().voices).toBe(0);
  });
  it.each(['createGain', 'createOscillator'] as const)(
    'cleans up after %s throws without consuming a budget',
    (method) => {
      context[method].mockImplementationOnce(() => {
        throw Error('unavailable');
      });
      expect(() => engine.play(request())).not.toThrow();
      expect(engine.stats()).toMatchObject({ cues: 0, voices: 0 });
      expect(engine.play(request())).toBe(true);
    },
  );
  it('cleans up if scheduling a later note fails after the first note started', () => {
    const first = context.createBufferSource();
    context.createOscillator
      .mockImplementationOnce(() => first)
      .mockImplementationOnce(() => {
        throw Error('second');
      });
    expect(engine.play(request({ recipe: 'coin' }))).toBe(false);
    expect(first.stop).toHaveBeenCalledTimes(2);
    expect(first.disconnect).toHaveBeenCalledOnce();
    expect(engine.stats().voices).toBe(0);
  });
  it('uses a decoded buffer for a later action without replaying the cache miss', async () => {
    vi.mocked(fetch).mockImplementation(async () => new Response(new Uint8Array(4)));
    expect(engine.play(request({ clip: 'coin-sparkle' }))).toBe(true);
    const scheduled = context.sources.length;
    context.finish();
    await vi.waitFor(() => expect(engine.stats().cached).toBeGreaterThan(0));
    expect(context.sources).toHaveLength(scheduled);
    clock = 100;
    expect(engine.play(request({ clip: 'coin-sparkle' }))).toBe(true);
    expect(context.sources).toHaveLength(scheduled + 1);
    const bufferVoice = context.sources.at(-1)!;
    expect(bufferVoice.buffer).not.toBeNull();
    engine.reset();
    expect(bufferVoice.disconnect).toHaveBeenCalledOnce();
  });
});
