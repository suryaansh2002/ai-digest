import { create } from 'zustand';

// Per-device preferences. Kept in localStorage (a convenience, not important data), so every
// read and write is wrapped: private windows and blocked storage must never break the app.
export type MotionPref = 'system' | 'reduce' | 'full';
type SettingsState = { sound: boolean; motion: MotionPref };

const KEY = 'pocket-home.settings';

function load(): SettingsState {
  const defaults: SettingsState = { sound: true, motion: 'system' }; // sound is on by default
  try {
    const raw = JSON.parse(localStorage.getItem(KEY) ?? '{}');
    return {
      sound: typeof raw.sound === 'boolean' ? raw.sound : defaults.sound,
      motion: raw.motion === 'reduce' || raw.motion === 'full' ? raw.motion : 'system',
    };
  } catch {
    return defaults;
  }
}

export const useSettings = create<SettingsState>(() => load());

function apply(s: SettingsState) {
  if (typeof document !== 'undefined') {
    if (s.motion === 'system') document.documentElement.removeAttribute('data-motion');
    else document.documentElement.setAttribute('data-motion', s.motion);
  }
  try {
    localStorage.setItem(KEY, JSON.stringify(s));
  } catch {
    /* storage unavailable: the setting just lasts for this session */
  }
}

useSettings.subscribe(apply);
apply(useSettings.getState());

export const setSound = (sound: boolean) => useSettings.setState({ sound });
export const setMotion = (motion: MotionPref) => useSettings.setState({ motion });

/** True when animations should be minimal (Settings override first, then the device preference). */
export function reducedMotion(): boolean {
  const { motion } = useSettings.getState();
  if (motion !== 'system') return motion === 'reduce';
  return typeof matchMedia !== 'undefined' && matchMedia('(prefers-reduced-motion: reduce)').matches;
}
