import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest';
import { AudioContextFake } from './support/audio';

let sound: typeof import('../src/lib/sound') | undefined;
let lastEvent = '';
const gestures = new Set(['touchend', 'pointerup', 'click', 'keydown']);
class PhoneAudio extends AudioContextFake {
  override resume = vi.fn(async () => {
    if (gestures.has(lastEvent)) this.change('running');
  });
}
function tap(type: string) {
  lastEvent = type;
  window.dispatchEvent(new Event(type));
}
async function load() {
  vi.resetModules();
  sound = await import('../src/lib/sound');
  const settings = await import('../src/lib/settings');
  return { ...sound, ...settings };
}
beforeEach(() => {
  lastEvent = '';
  AudioContextFake.instances.length = 0;
  Object.defineProperty(window, 'AudioContext', { configurable: true, value: PhoneAudio });
  Object.defineProperty(document, 'visibilityState', { configurable: true, value: 'visible' });
  vi.stubGlobal(
    'fetch',
    vi.fn(async () => new Response('', { status: 404 })),
  );
});
afterEach(() => {
  sound?.disposeAudio();
  sound = undefined;
});

describe('gesture, preferences and page lifecycle', () => {
  it('ignores pointerdown and does not initialize audio while muted', async () => {
    const { setSound } = await load();
    tap('pointerdown');
    expect(AudioContextFake.instances).toHaveLength(0);
    setSound(false);
    tap('click');
    expect(AudioContextFake.instances).toHaveLength(0);
    expect(fetch).not.toHaveBeenCalled();
  });
  it.each([...gestures])('unlocks on %s and cleans up the silent iOS primer', async (gesture) => {
    await load();
    tap(gesture);
    const [context] = AudioContextFake.instances;
    expect(context.state).toBe('running');
    expect(context.sources).toHaveLength(1);
    context.sources[0].finish();
    expect(context.sources[0].disconnect).toHaveBeenCalledOnce();
    tap('click');
    expect(AudioContextFake.instances).toHaveLength(1);
  });
  it('cancels playing notes immediately when the setting changes', async () => {
    const { playSound, setSound } = await load();
    tap('click');
    const [context] = AudioContextFake.instances;
    playSound('coin');
    expect(context.oscillators).toHaveLength(2);
    setSound(false);
    playSound('coin');
    expect(context.oscillators).toHaveLength(2);
    expect(context.oscillators.every((node) => node.disconnect.mock.calls.length === 1)).toBe(true);
  });
  it('stops on hidden/pagehide, drops background cues, and recovers on a visible gesture', async () => {
    const { playSound } = await load();
    tap('click');
    playSound('pop');
    const [context] = AudioContextFake.instances;
    Object.defineProperty(document, 'visibilityState', { configurable: true, value: 'hidden' });
    document.dispatchEvent(new Event('visibilitychange'));
    tap('click');
    playSound('coin');
    expect(context.oscillators).toHaveLength(1);
    Object.defineProperty(document, 'visibilityState', { configurable: true, value: 'visible' });
    window.dispatchEvent(new Event('pageshow'));
    tap('click');
    playSound('coin');
    expect(context.oscillators).toHaveLength(3);
    window.dispatchEvent(new Event('pagehide'));
    playSound('buy');
    expect(context.oscillators).toHaveLength(3);
  });
  it('requires a new gesture after interruption and never replays the dropped sound', async () => {
    const { playSound } = await load();
    tap('click');
    const [context] = AudioContextFake.instances;
    context.change('interrupted');
    playSound('coin');
    expect(context.oscillators).toHaveLength(0);
    tap('touchend');
    expect(context.oscillators).toHaveLength(0);
    playSound('coin');
    expect(context.oscillators).toHaveLength(2);
  });
  it('makes semantic scope/operation ownership available without wiring new gameplay callers', async () => {
    const { playInteractionSound, captureAudioScope, resetAudioScope } = await load();
    tap('click');
    const scope = captureAudioScope();
    resetAudioScope();
    expect(playInteractionSound('edit.rotate', { scope, operationId: 'old' })).toBe(false);
    expect(
      playInteractionSound('edit.rotate', { scope: captureAudioScope(), operationId: 'new' }),
    ).toBe(true);
    expect(playInteractionSound('game.reward', { operationId: 'new' })).toBe(false);
  });
  it('removes listeners and closes the owned context on disposal', async () => {
    const { disposeAudio } = await load();
    tap('click');
    const [context] = AudioContextFake.instances;
    disposeAudio();
    tap('click');
    expect(context.close).toHaveBeenCalledOnce();
    expect(AudioContextFake.instances).toHaveLength(1);
  });
  it('contains absent and throwing browser audio support', async () => {
    Object.defineProperty(window, 'AudioContext', { configurable: true, value: undefined });
    const { playSound } = await load();
    expect(() => {
      tap('click');
      playSound('buy');
    }).not.toThrow();
  });
});
