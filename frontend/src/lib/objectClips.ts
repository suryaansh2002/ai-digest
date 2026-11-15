export const MUSIC = {
  calm: 'object-calm',
  playful: 'object-playful',
  evening: 'object-evening',
} as const;
export type MusicKey = keyof typeof MUSIC;
export const PIANO = ['object-piano-c', 'object-piano-e', 'object-piano-g'] as const;
export type ObjectClip = (typeof MUSIC)[MusicKey] | (typeof PIANO)[number];
export const isMusicClip = (clip: string) =>
  Object.values(MUSIC).includes(clip as (typeof MUSIC)[MusicKey]);

export const OBJECT_CLIPS: readonly ObjectClip[] = [...Object.values(MUSIC), ...PIANO];
