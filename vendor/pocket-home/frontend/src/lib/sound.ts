import { useSettings } from './settings';
import { AudioEngine, type AudioPriority } from './audioEngine';
import { SOUND_CLIPS, type AudioClip } from './audioClips';
import { INTERACTION_CUES, type InteractionCue, type SoundName } from './soundPalette';
export type { SoundName } from './soundPalette';

const engine = new AudioEngine(() => {
  if (typeof window === 'undefined') return null;
  const Ctor =
    window.AudioContext ??
    (window as unknown as { webkitAudioContext?: typeof AudioContext }).webkitAudioContext;
  return Ctor ? new Ctor() : null;
}, useSettings.getState());

const GESTURES = ['touchend', 'pointerup', 'click', 'keydown'] as const;
const visibility = () => engine.setForeground(document.visibilityState !== 'hidden');
const pageHide = () => engine.setForeground(false);
export function unlockAudio() {
  engine.unlock();
}
export function resetAudioScope() {
  engine.reset();
}
export function captureAudioScope() {
  return engine.captureScope();
}

export type SoundOptions = { operationId?: string; scope?: number; clip?: AudioClip };
const cooldown = (priority: AudioPriority, step: boolean) =>
  step ? 140 : priority === 'quiet' ? 80 : 60;

/** Low-level recipe previews remain compatible; gameplay controllers use semantic cues. */
export function playSound(name: SoundName) {
  const priority =
    name === 'footstep' || name === 'select'
      ? 'quiet'
      : name === 'error' || name === 'coin' || name === 'hatch'
        ? 'important'
        : 'normal';
  engine.play({
    key: name,
    recipe: name,
    clip: SOUND_CLIPS[name],
    priority,
    cooldownMs: cooldown(priority, name === 'footstep'),
    footstep: name === 'footstep',
  });
}

export function playInteractionSound(event: InteractionCue, options: SoundOptions = {}) {
  const cue = INTERACTION_CUES[event];
  const step = event === 'avatar.step';
  return engine.play({
    key: event,
    recipe: cue.recipe,
    clip: options.clip ?? SOUND_CLIPS[cue.recipe],
    priority: cue.priority,
    cooldownMs: cooldown(cue.priority, step),
    footstep: step,
    scope: options.scope,
    operationId: options.operationId,
  });
}

/** Explicit settings gestures only; never delay a preview behind an unlock promise. */
export function previewSound() {
  unlockAudio();
  return playSound('pop');
}

const unsubscribe = useSettings.subscribe((settings) => engine.setPreferences(settings));
if (typeof window !== 'undefined') {
  for (const gesture of GESTURES)
    window.addEventListener(gesture, unlockAudio, { capture: true, passive: true });
  document.addEventListener('visibilitychange', visibility);
  window.addEventListener('pagehide', pageHide);
  window.addEventListener('pageshow', visibility);
  visibility();
}

/** HMR/tests/app teardown remove every listener and close only this engine's context. */
export function disposeAudio() {
  unsubscribe();
  if (typeof window !== 'undefined') {
    for (const gesture of GESTURES)
      window.removeEventListener(gesture, unlockAudio, { capture: true });
    document.removeEventListener('visibilitychange', visibility);
    window.removeEventListener('pagehide', pageHide);
    window.removeEventListener('pageshow', visibility);
  }
  engine.dispose();
}
if (import.meta.hot) import.meta.hot.dispose(disposeAudio);
