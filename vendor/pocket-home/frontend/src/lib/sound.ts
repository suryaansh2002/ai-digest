import { useSettings } from './settings';

// Tiny synthesized sound effects (no audio files). On iOS the audio engine stays locked until the
// first tap, so we create/resume it on the first user gesture; before that, sounds are skipped.
type Note = { f: number; t: number; d: number; type?: OscillatorType; v?: number };
const SOUNDS = {
  coin: [{ f: 988, t: 0, d: 0.07 }, { f: 1319, t: 0.07, d: 0.14 }],
  buy: [{ f: 659, t: 0, d: 0.07 }, { f: 880, t: 0.07, d: 0.07 }, { f: 1175, t: 0.14, d: 0.14 }],
  place: [{ f: 220, t: 0, d: 0.08, type: 'triangle' }, { f: 165, t: 0.05, d: 0.1, type: 'triangle' }],
  pop: [{ f: 520, t: 0, d: 0.06, type: 'triangle' }],
  post: [{ f: 523, t: 0, d: 0.08 }, { f: 659, t: 0.08, d: 0.08 }, { f: 784, t: 0.16, d: 0.08 }, { f: 1047, t: 0.24, d: 0.18 }],
  hatch: [{ f: 392, t: 0, d: 0.1 }, { f: 523, t: 0.1, d: 0.1 }, { f: 659, t: 0.2, d: 0.1 }, { f: 784, t: 0.3, d: 0.1 }, { f: 1047, t: 0.4, d: 0.3 }],
  error: [{ f: 150, t: 0, d: 0.16, type: 'sawtooth', v: 0.05 }],
} satisfies Record<string, Note[]>;
export type SoundName = keyof typeof SOUNDS;

let ctx: AudioContext | null = null;

function ensureContext(): AudioContext | null {
  if (ctx) return ctx;
  const Ctor = typeof window !== 'undefined' ? (window.AudioContext ?? (window as unknown as { webkitAudioContext?: typeof AudioContext }).webkitAudioContext) : undefined;
  if (!Ctor) return null;
  try {
    ctx = new Ctor();
  } catch {
    ctx = null;
  }
  return ctx;
}

/** Call from a user gesture (first tap): creates and resumes the audio engine. */
export function unlockAudio() {
  const c = ensureContext();
  if (c && c.state === 'suspended') void c.resume();
}

if (typeof window !== 'undefined') {
  const once = () => {
    unlockAudio();
    window.removeEventListener('pointerdown', once);
    window.removeEventListener('keydown', once);
  };
  window.addEventListener('pointerdown', once);
  window.addEventListener('keydown', once);
}

export function playSound(name: SoundName) {
  if (!useSettings.getState().sound) return;
  const c = ctx;
  if (!c || c.state !== 'running') return; // not unlocked yet (iOS) or unavailable
  const now = c.currentTime;
  for (const n of SOUNDS[name] as Note[]) {
    const osc = c.createOscillator();
    const gain = c.createGain();
    osc.type = n.type ?? 'square';
    osc.frequency.value = n.f;
    const v = n.v ?? 0.06;
    gain.gain.setValueAtTime(0.0001, now + n.t);
    gain.gain.exponentialRampToValueAtTime(v, now + n.t + 0.01);
    gain.gain.exponentialRampToValueAtTime(0.0001, now + n.t + n.d);
    osc.connect(gain).connect(c.destination);
    osc.start(now + n.t);
    osc.stop(now + n.t + n.d + 0.02);
  }
}
