/** Security/media vocabulary only; these definitions do not enable canvas actions. */
export type ObjectDefinition = { action: 'toggle' | 'play'; mediaKeys: readonly string[] };
const lamp: ObjectDefinition = { action: 'toggle', mediaKeys: [] };
export const OBJECT_DEFINITIONS: Readonly<Record<string, ObjectDefinition>> = {
  lamp_cream: lamp,
  lamp_blue: lamp,
  kitchen_tripod_lamp: lamp,
  lamp_study_tall: lamp,
  lamp_study_compact: lamp,
  lamp_wide_shade: lamp,
  fireplace: { action: 'toggle', mediaKeys: [] },
  // Approved original media objects; choices are validated by the server.
  tv: { action: 'toggle', mediaKeys: ['aquarium', 'scenery', 'programme'] },
  record_player: { action: 'toggle', mediaKeys: ['calm', 'playful', 'evening'] },
  piano: { action: 'play', mediaKeys: [] },
};

export function validObjectMedia(key: string, media: unknown): boolean {
  const rule = Object.hasOwn(OBJECT_DEFINITIONS, key) ? OBJECT_DEFINITIONS[key] : undefined;
  return media === null || (typeof media === 'string' && !!rule?.mediaKeys.includes(media));
}
