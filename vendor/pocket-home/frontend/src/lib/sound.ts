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

/** Call from a user gesture (a tap): creates the audio engine and asks it to start. */
export function unlockAudio() {
  const c = ensureContext();
  if (!c) return;
  if (c.state !== 'running') void c.resume().catch(() => undefined);
  // iOS only opens the output when something is actually played inside the gesture, so play one
  // silent sample (resume() alone leaves the context suspended there).
  try {
    const source = c.createBufferSource();
    source.buffer = c.createBuffer(1, 1, 22050);
    source.connect(c.destination);
    source.start(0);
  } catch {
    /* the engine is not usable yet; the next tap tries again */
  }
}

// iOS Safari only counts a finished touch (touchend, pointerup, click) or a key press as a user gesture
// for audio. pointerdown does not unlock it, and the old one-shot listener on pointerdown was removed
// after the first tap, so on an iPhone the engine stayed suspended for good and every sound was skipped.
// So: listen to the events that do count, keep listening until the engine is really running, and start
// listening again whenever it stops (the app going to the background suspends it).
const GESTURES = ['touchend', 'pointerup', 'click', 'keydown'] as const;
let armed = false;

function onGesture() {
  unlockAudio();
  if (ctx?.state === 'running') disarm();
}
function arm() {
  if (armed || typeof window === 'undefined') return;
  armed = true;
  for (const type of GESTURES)
    window.addEventListener(type, onGesture, { passive: true, capture: true });
}
function disarm() {
  armed = false;
  for (const type of GESTURES) window.removeEventListener(type, onGesture, { capture: true });
  const c = ctx;
  // 'interrupted' is iOS's word for suspended by a call, an alarm or the app leaving the foreground.
  if (c && !c.onstatechange)
    c.onstatechange = () => {
      if (c.state !== 'running') arm();
    };
}

arm();

export function playSound(name: SoundName) {
  if (!useSettings.getState().sound) return;
  const c = ctx;
  if (!c) return; // unavailable
  if (c.state !== 'running') {
    // Not unlocked yet, or suspended since (iOS does this when the app leaves the foreground). A resume
    // from here works if this call came from a tap; this sound is skipped either way.
    void c.resume().catch(() => undefined);
    return;
  }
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
