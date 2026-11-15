import { OBJECT_DEFINITIONS } from './objectDefinitions';

export const isUsableObject = (key: string) => Object.hasOwn(OBJECT_DEFINITIONS, key);
export const CHANNELS = {
  aquarium: 'Aquarium',
  scenery: 'Cosy scenery',
  programme: 'Little programme',
} as const;
export const TRACKS = { calm: 'Calm', playful: 'Playful', evening: 'Evening' } as const;
export const mediaOptions = (key: string) =>
  key === 'tv' ? CHANNELS : key === 'record_player' ? TRACKS : null;
export const selectedMedia = (item: { item_key: string; media_key?: string | null }) =>
  item.media_key ?? OBJECT_DEFINITIONS[item.item_key]?.mediaKeys[0] ?? null;
