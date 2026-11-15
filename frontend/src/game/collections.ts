/**
 * Which room a piece of furniture or decor belongs in, for the Shop and Inventory filters (#116). Every
 * purchasable piece has exactly one collection: a test fails for a new piece that no rule covers, so adding a
 * piece means choosing where it lives. Order matters: the specific rules come before the general ones.
 */
export const COLLECTIONS = ['Bedroom', 'Kitchen', 'Living room', 'Bathroom', 'Study'] as const;
export type Collection = (typeof COLLECTIONS)[number];

const RULES: readonly (readonly [Collection, readonly string[]])[] = [
  [
    'Bedroom',
    [
      'bed_',
      'bedroom_',
      'wardrobe',
      'dresser_',
      'nightstand_',
      'dressing_',
      'vanity_stool',
      'rug_bedroom',
      'rug_midnight',
      'mirror_oval_silver',
    ],
  ],
  ['Kitchen', ['kitchen_', 'counter_', 'water_cooler', 'dining_']],
  [
    'Bathroom',
    ['bathroom_', 'bath_', 'shower_', 'basin_', 'toilet_', 'vanity_sink', 'mirror_bathroom'],
  ],
  [
    'Study',
    [
      'study_',
      'desk_',
      'bookshelf',
      'lamp_study',
      'clock_',
      'art_study',
      'mirror_study',
      'plant_study',
    ],
  ],
  [
    'Living room',
    [
      'sofa_',
      'armchair_',
      'table_',
      'coffee_',
      'fireplace',
      'plant_',
      'lamp_',
      'globe',
      'mirror_',
      'rug_',
      'art_',
      'window_',
      'bench',
      'stool',
      'cabinet_display',
      'vase_',
      'sconce_',
      // The shared objects (#22): the TV, the record player and the piano live in the living room.
      'tv',
      'record_player',
      'piano',
    ],
  ],
];

/** The room a piece belongs in, or undefined if no rule covers it (a test makes sure that never happens). */
export function collectionOf(key: string): Collection | undefined {
  for (const [collection, prefixes] of RULES)
    if (prefixes.some((prefix) => key.startsWith(prefix))) return collection;
  return undefined;
}
