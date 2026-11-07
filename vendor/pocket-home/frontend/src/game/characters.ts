import presets from './characterPresets.generated.json';
import type { Anim, Dir } from './movement';

type Character = { name: string; file: string; family: 'limezu' | 'bumblebee' };

/** Stable profile IDs. Never rename or repurpose an existing key. */
export const CHARACTERS: Record<string, Character> = {
  char_01: { name: 'Luke', file: 'GuyBlonde', family: 'limezu' },
  char_02: { name: 'Max', file: 'GuyBrunette', family: 'limezu' },
  char_03: { name: 'Chloe', file: 'GirlBlonde', family: 'limezu' },
  char_04: { name: 'Ella', file: 'GirlBrunette', family: 'limezu' },
  ...Object.fromEntries(
    Object.entries(presets).map(
      ([key, preset]) => [key, { ...preset, family: 'bumblebee' as const }] as const,
    ),
  ),
};

export const characterKeys = Object.keys(CHARACTERS);
export const characterOrFallback = (key: string) =>
  Object.hasOwn(CHARACTERS, key) ? key : 'char_01';

export const DIR_ORDER: Dir[] = ['right', 'up', 'left', 'down'];
// Legacy export for existing art tools. Gameplay reads characterLayout instead.
export const FRAMES_PER_DIR = 6;

const LAYOUTS = {
  limezu: { width: 16, height: 32, framesPerDirection: 6, idleFps: 6, runFps: 12, labelOffset: 24 },
  bumblebee: {
    width: 32,
    height: 32,
    framesPerDirection: 4,
    idleFps: 4,
    runFps: 8,
    labelOffset: 28,
  },
} as const;

export function characterLayout(key: string) {
  return LAYOUTS[CHARACTERS[characterOrFallback(key)].family];
}

export function characterSheet(key: string, action: Anim) {
  const character = CHARACTERS[characterOrFallback(key)];
  return character.family === 'limezu'
    ? `/assets/limezu/characters/${character.file}_${action === 'idle' ? 'idle_anim' : 'run'}.png`
    : `/assets/characters/bumblebee/v1/${character.file}-${action}.png`;
}

export function characterFrames(key: string, direction: Dir) {
  const count = characterLayout(key).framesPerDirection;
  const start = DIR_ORDER.indexOf(direction) * count;
  return { start, end: start + count - 1 };
}
