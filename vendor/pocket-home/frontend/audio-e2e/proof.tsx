import { createRoot } from 'react-dom/client';
import { AudioEngine } from '../src/lib/audioEngine';
import { AUDIO_CLIPS, clipUrl, type AudioClip } from '../src/lib/audioClips';
import type { SoundName } from '../src/lib/soundPalette';

function levels(signal: Float32Array) {
  let peak = 0,
    sum = 0;
  for (const sample of signal) {
    if (!Number.isFinite(sample)) throw Error('Non-finite output');
    peak = Math.max(peak, Math.abs(sample));
    sum += sample * sample;
  }
  return { peak, rms: Math.sqrt(sum / signal.length) };
}
async function idle(engine: AudioEngine) {
  const deadline = performance.now() + 5000;
  while (engine.stats().pending && performance.now() < deadline)
    await new Promise((resolve) => setTimeout(resolve, 10));
  if (engine.stats().pending) throw Error('Audio loading did not finish');
}
async function decodeAll(rate: number) {
  const context = offlineContext(1, rate);
  const results = [];
  for (const id of AUDIO_CLIPS) {
    const response = await fetch(clipUrl(id));
    if (!response.ok) throw Error(`Missing ${id}`);
    const buffer = await context.decodeAudioData(await response.arrayBuffer());
    results.push({
      id,
      duration: buffer.duration,
      channels: buffer.numberOfChannels,
      ...levels(buffer.getChannelData(0)),
    });
  }
  await context.startRendering();
  return results;
}
async function renderCue(
  recipe: SoundName,
  clip: AudioClip,
  volume: number,
  buffered: boolean,
  double = false,
) {
  const offline = offlineContext(48_000, 48_000);
  // Real offline nodes/decoder/mixer, with lifecycle shims only. Gesture and
  // interruption behaviour are tested separately; no real-time output is opened.
  const context = new Proxy(offline, {
    get(target, key) {
      if (key === 'state') return 'running';
      if (key === 'resume' || key === 'suspend' || key === 'close') return () => Promise.resolve();
      const value = Reflect.get(target, key, target);
      return typeof value === 'function' ? value.bind(target) : value;
    },
    set(target, key, value) {
      return Reflect.set(target, key, value, target);
    },
  }) as unknown as AudioContext;
  const engine = new AudioEngine(() => context, {
    sound: true,
    effectsVolume: volume,
    footsteps: true,
  });
  try {
    engine.unlock();
    if (buffered) {
      await Promise.resolve();
      await idle(engine);
      engine.prepare(clip);
      await idle(engine);
    }
    const request = {
      key: 'proof',
      recipe,
      clip,
      priority: 'normal' as const,
      cooldownMs: 0,
      footstep: recipe === 'footstep',
    };
    const accepted = engine.play(request);
    if (double) engine.play({ ...request, key: 'second' });
    const before = engine.stats();
    const rendered = await offline.startRendering();
    const deadline = performance.now() + 1000;
    while (engine.stats().voices && performance.now() < deadline)
      await new Promise((resolve) => setTimeout(resolve, 0));
    return { accepted, before, after: engine.stats(), ...levels(rendered.getChannelData(0)) };
  } finally {
    engine.dispose();
  }
}

window.audioProof = { decodeAll, renderCue };
function offlineContext(length: number, rate: number): OfflineAudioContext {
  const Ctor =
    window.OfflineAudioContext ??
    (window as unknown as { webkitOfflineAudioContext?: typeof OfflineAudioContext })
      .webkitOfflineAudioContext;
  if (!Ctor) throw Error('Native offline audio renderer unavailable');
  return new Ctor(1, length, rate);
}
declare global {
  interface Window {
    nativeAudioCapabilities: {
      audio: boolean;
      webkitAudio: boolean;
      offline: boolean;
      webkitOffline: boolean;
    };
    audioProof: { decodeAll: typeof decodeAll; renderCue: typeof renderCue };
  }
}
if (
  typeof window.AudioContext !== 'undefined' ||
  typeof (window as unknown as { webkitAudioContext?: unknown }).webkitAudioContext !== 'undefined'
)
  throw Error('Real-time audio must be disabled before loading the proof controls');
void import('../src/features/settings/SoundSettings').then(({ SoundSettings }) => {
  createRoot(document.getElementById('root')!).render(<SoundSettings />);
});
