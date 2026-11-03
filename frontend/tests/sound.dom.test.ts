import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest';

// A stand-in for iOS Safari's audio engine: it starts suspended and only begins running when resume()
// is called while handling a finished touch, a click or a key press (never on pointerdown).
const GESTURES = new Set(['touchend', 'pointerup', 'click', 'keydown']);
let lastEvent = '';
class FakeAudioContext {
  static instances: FakeAudioContext[] = [];
  state: string = 'suspended';
  currentTime = 0;
  destination = {};
  onstatechange: (() => void) | null = null;
  resume = vi.fn(() => {
    if (GESTURES.has(lastEvent)) this.set('running');
    return Promise.resolve();
  });
  started: unknown[] = [];
  oscillators = 0;
  constructor() {
    FakeAudioContext.instances.push(this);
  }
  set(state: string) {
    this.state = state;
    this.onstatechange?.();
  }
  createBuffer = () => ({});
  createBufferSource = () => ({
    buffer: null,
    connect: () => undefined,
    start: (t: number) => this.started.push(t),
  });
  createGain = () => ({
    gain: { setValueAtTime: () => undefined, exponentialRampToValueAtTime: () => undefined },
    connect: () => this.destination,
  });
  createOscillator = () => {
    this.oscillators++;
    return {
      type: '',
      frequency: { value: 0 },
      connect: () => ({ connect: () => undefined }),
      start: () => undefined,
      stop: () => undefined,
    };
  };
}

const tap = (type: string) => {
  lastEvent = type;
  window.dispatchEvent(new Event(type));
};
async function load() {
  vi.resetModules();
  const sound = await import('../src/lib/sound');
  const { useSettings } = await import('../src/lib/settings');
  return { ...sound, useSettings };
}

beforeEach(() => {
  FakeAudioContext.instances.length = 0;
  lastEvent = '';
  vi.stubGlobal('AudioContext', FakeAudioContext);
  Object.defineProperty(window, 'AudioContext', { configurable: true, value: FakeAudioContext });
});
afterEach(() => vi.unstubAllGlobals());

describe('unlocking audio on a phone', () => {
  it('does not start on pointerdown, which iOS does not count as a gesture', async () => {
    await load();
    tap('pointerdown');
    expect(FakeAudioContext.instances).toHaveLength(0);
  });

  it.each(['touchend', 'pointerup', 'click', 'keydown'])(
    'starts the engine on %s and plays a silent sample to open the output',
    async (type) => {
      await load();
      tap(type);
      const [ctx] = FakeAudioContext.instances;
      expect(ctx.state).toBe('running');
      expect(ctx.resume).toHaveBeenCalled();
      expect(ctx.started).toEqual([0]);
    },
  );

  it('keeps trying on later taps while the engine is still suspended, then stops listening', async () => {
    await load();
    tap('pointerdown'); // no effect
    lastEvent = 'blocked';
    window.dispatchEvent(new Event('click')); // a tap the engine refuses (resume not honoured)
    const [ctx] = FakeAudioContext.instances;
    expect(ctx.state).toBe('suspended');
    expect(ctx.resume).toHaveBeenCalledTimes(1);
    tap('click'); // the next tap works
    expect(ctx.state).toBe('running');
    const calls = ctx.resume.mock.calls.length;
    tap('click');
    expect(ctx.resume.mock.calls.length).toBe(calls); // running: no more listening
  });

  it('listens again when the engine is suspended later, for example after the app was in the background', async () => {
    await load();
    tap('click');
    const [ctx] = FakeAudioContext.instances;
    expect(ctx.state).toBe('running');
    ctx.set('interrupted'); // what iOS reports when the app leaves the foreground
    tap('touchend');
    expect(ctx.state).toBe('running');
  });
});

describe('playing sounds', () => {
  it('plays notes only once the engine is running and sound is on', async () => {
    const { playSound, useSettings } = await load();
    tap('click');
    const [ctx] = FakeAudioContext.instances;
    playSound('coin');
    expect(ctx.oscillators).toBe(2);
    useSettings.setState({ sound: false });
    playSound('coin');
    expect(ctx.oscillators).toBe(2);
  });

  it('skips a sound while suspended but asks the engine to resume', async () => {
    const { playSound } = await load();
    tap('click');
    const [ctx] = FakeAudioContext.instances;
    ctx.set('suspended');
    const before = ctx.resume.mock.calls.length;
    playSound('pop');
    expect(ctx.oscillators).toBe(0);
    expect(ctx.resume.mock.calls.length).toBe(before + 1);
  });

  it('does nothing, without error, when there is no audio support', async () => {
    Object.defineProperty(window, 'AudioContext', { configurable: true, value: undefined });
    const { playSound } = await load();
    tap('click');
    expect(() => playSound('buy')).not.toThrow();
  });
});
