import type { Dir } from './movement';

// profiles.character_key -> character file (LimeZu free characters, hair recoloured by scripts/make_characters.py). Add a key here to offer a new character.
export const CHARACTERS: Record<string, { name: string; file: string }> = {
  char_01: { name: 'Luke', file: 'GuyBlonde' },
  char_02: { name: 'Max', file: 'GuyBrunette' },
  char_03: { name: 'Chloe', file: 'GirlBlonde' },
  char_04: { name: 'Ella', file: 'GirlBrunette' },
};

export const characterKeys = Object.keys(CHARACTERS);
export const characterOrFallback = (key: string) => (key in CHARACTERS ? key : 'char_01');

// Each 384x32 sheet is 24 frames of 16x32: 6 frames per direction, in this order.
export const DIR_ORDER: Dir[] = ['right', 'up', 'left', 'down'];
export const FRAMES_PER_DIR = 6;
