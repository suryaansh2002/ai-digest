import { create } from 'zustand';

// Per-device preferences. Kept in localStorage (a convenience, not important data), so every
// read and write is wrapped: private windows and blocked storage must never break the app.
export type MotionPref = 'system' | 'reduce' | 'full';
export type SettingsState = {
  sound: boolean;
  effectsVolume: number;
  footsteps: boolean;
  motion: MotionPref;
  /** Let my partner know (a notification, at most once an hour) when I open the app and they are away. */
  tellPartnerWhenHome: boolean;
  /** Let my partner know (a notification, at most once every few hours) when I go to sleep in a bed (#23). */
  tellPartnerWhenSleeping: boolean;
};
export const DEFAULT_EFFECTS_VOLUME = 0.3;

export function effectsVolume(value: unknown): number {
  return typeof value === 'number' && Number.isFinite(value)
    ? Math.max(0, Math.min(1, value))
    : DEFAULT_EFFECTS_VOLUME;
}

const KEY = 'pocket-home.settings';

function load(): SettingsState {
  const defaults: SettingsState = {
    sound: true,
    effectsVolume: DEFAULT_EFFECTS_VOLUME,
    footsteps: false,
    motion: 'system',
    tellPartnerWhenHome: true,
    tellPartnerWhenSleeping: true,
  };
  try {
    const raw = JSON.parse(localStorage.getItem(KEY) ?? '{}');
    return {
      sound: typeof raw.sound === 'boolean' ? raw.sound : defaults.sound,
      effectsVolume: effectsVolume(raw.effectsVolume),
      footsteps: typeof raw.footsteps === 'boolean' ? raw.footsteps : false,
      motion: raw.motion === 'reduce' || raw.motion === 'full' ? raw.motion : 'system',
      tellPartnerWhenHome:
        typeof raw.tellPartnerWhenHome === 'boolean' ? raw.tellPartnerWhenHome : true,
      tellPartnerWhenSleeping:
        typeof raw.tellPartnerWhenSleeping === 'boolean' ? raw.tellPartnerWhenSleeping : true,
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
export const setTellPartnerWhenHome = (tellPartnerWhenHome: boolean) =>
  useSettings.setState({ tellPartnerWhenHome });
export const setTellPartnerWhenSleeping = (tellPartnerWhenSleeping: boolean) =>
  useSettings.setState({ tellPartnerWhenSleeping });
export const setEffectsVolume = (value: number) =>
  useSettings.setState({ effectsVolume: effectsVolume(value) });
export const setFootsteps = (footsteps: boolean) => useSettings.setState({ footsteps });

/** True when animations should be minimal (Settings override first, then the device preference). */
export function reducedMotion(): boolean {
  const { motion } = useSettings.getState();
  if (motion !== 'system') return motion === 'reduce';
  return (
    typeof matchMedia !== 'undefined' && matchMedia('(prefers-reduced-motion: reduce)').matches
  );
}
