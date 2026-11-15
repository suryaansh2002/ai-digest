import type { CatalogEntry } from './catalog';
import { supportedRotations } from './itemPose';

/**
 * Why a piece cannot turn. Rotation is derived from real artwork (see supportedRotations), never from a flag, so
 * this file only records the decision for every piece that has no extra view. A test requires each placeable
 * piece to either turn or be listed here, so a new Shop item cannot skip the question.
 *
 * - Wall pieces never turn: they hang flat and always face into the room.
 * - ROUND pieces look the same from every side, so turning would change nothing you could see.
 * - FRONT_ONLY pieces are drawn from the front only. A turned copy of a front picture shows the wrong face, so they
 *   wait for original side artwork (tracked in #109).
 */
export const ROUND_KEYS: readonly string[] = [
  'bedroom_vase_blue',
  'dining_table_round',
  'globe',
  'kitchen_tripod_lamp',
  'lamp_blue',
  'lamp_cream',
  'lamp_study_compact',
  'lamp_study_tall',
  'lamp_wide_shade',
  'plant_basic',
  'plant_fern',
  'plant_monstera',
  'plant_palm',
  'plant_small',
  'plant_study_round',
  'stool',
  'stool_round_oak',
  'table_round_steel',
  'vanity_stool',
  'vase_rose',
];

export const FRONT_ONLY_KEYS: readonly string[] = [
  'sofa_basic',
  'table_basic',
  'sofa_cream',
  'sofa_tan',
  'table_oak',
  'bench',
  'bookshelf_a',
  'bookshelf_b',
  'wardrobe',
  'dresser_small',
  'dresser_wide',
  'fireplace',
  'mirror_floor',
  'kitchen_fridge',
  'kitchen_stove',
  'kitchen_counter',
  'kitchen_sink',
  'bathroom_bath',
  'bathroom_toilet',
  'bathroom_basin',
  'bathroom_cabinet',
  'bedroom_nightstand',
  'study_desk',
  'study_chair',
  'kitchen_fridge_charcoal',
  'kitchen_counter_olive',
  'kitchen_sink_olive',
  'kitchen_counter_wide',
  'dining_bench_oak',
  'counter_microwave',
  'counter_blender',
  'counter_coffee',
  'water_cooler',
  'kitchen_steel_drawers',
  'wardrobe_oak',
  'wardrobe_cream',
  'dresser_oak_three',
  'dresser_cream_wide',
  'dressing_table_oak',
  'dressing_table_cream',
  'nightstand_oak',
  'nightstand_taupe',
  'bedroom_bench_cream',
  'bathroom_cabinet_wide_taupe',
  'bathroom_cabinet_wide_oak',
  'bathroom_cabinet_wide_cream',
  'bathroom_cabinet_tall_oak',
  'bathroom_cabinet_tall_taupe',
  'bath_clawfoot_olive',
  'shower_enclosed',
  'basin_pedestal',
  'toilet_vintage',
  'vanity_sink_oak',
  'bathroom_linen_locker',
  'mirror_study_tall',
  'study_computer_desk',
  'study_executive_desk',
  'study_rolling_chair',
  'study_printer_cabinet',
  'study_filing_cabinet',
  'coffee_table_cream',
  'sofa_reading_blue',
  'tv',
  'record_player',
  'piano',
];

export type RotationNote = 'wall' | 'round' | 'front-only';

const ROUND = new Set(ROUND_KEYS);
const FRONT_ONLY = new Set(FRONT_ONLY_KEYS);

const TEXT: Record<RotationNote, string> = {
  wall: "This hangs on the wall, so it can't turn.",
  round: 'It looks the same from every side, so turning would change nothing.',
  'front-only': "Only its front is drawn so far, so it can't turn yet.",
};

/** The recorded reason a piece cannot turn, or undefined if it can (or is not furniture). */
export function rotationNote(entry: CatalogEntry | undefined): RotationNote | undefined {
  if (!entry?.placement || supportedRotations(entry).length > 1) return undefined;
  if (entry.placement === 'wall') return 'wall';
  if (ROUND.has(entry.key)) return 'round';
  if (FRONT_ONLY.has(entry.key)) return 'front-only';
  return undefined;
}

export const rotationNoteText = (note: RotationNote) => TEXT[note];
