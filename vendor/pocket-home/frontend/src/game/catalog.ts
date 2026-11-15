// SOURCE OF TRUTH for everything that can be bought or placed.
// After editing, run `npm run catalog:sync` and paste/run the generated SQL (see README).
// Sprite rectangles use native pixels; an omitted spriteSheet keeps the original LimeZu sheet.

import {
  preparedSprite,
  preparedFacing,
  type ItemSheetKey,
  type PreparedFacingKey,
  type PreparedArtKey,
} from './itemSheets';
import furnitureInteractions from './furnitureInteractions.generated.json' with { type: 'json' };
import type { FurnitureInteraction } from './furnitureInteractionTypes';
import { isLightObject } from './lightObjects';
import objectArt from './objectArt.generated.json' with { type: 'json' };

export type Placement = 'floor' | 'wall' | 'rug';
export type Kind = 'furniture' | 'decor' | 'wall' | 'floor' | 'food' | 'egg';
export type Rect = { x: number; y: number; w: number; h: number };
export type Rotation = 0 | 90 | 180 | 270;
export type ItemFacing = { sprite: Rect; spriteSheet?: ItemSheetKey };

/** Explicit action routing; objects never acquire avatar movement ownership. */
export type Interaction =
  | { type: 'launch'; target: 'games' }
  | FurnitureInteraction
  | { type: 'toggle' }
  | { type: 'play' };

export type CatalogEntry = {
  key: string;
  kind: Kind;
  name: string;
  price: number;
  purchasable: boolean;
  /** Placeable items only. */
  placement?: Placement;
  footprint?: { w: number; h: number }; // in tiles
  blocksWalking?: boolean;
  sprite?: Rect; // source rect, also used as the shop/inventory icon
  spriteSheet?: ItemSheetKey;
  /** Native alternate drawings, not bitmap transforms. Zero uses the base sprite. */
  facings?: Partial<Record<Exclude<Rotation, 0>, ItemFacing>>;
  /** Given (already placed) to every new room, top-left tile. */
  starter?: { x: number; y: number };
  foodValue?: number; // fullness restored when fed to a pet
  interaction?: Interaction;
};

const r = (x: number, y: number, w: number, h: number): Rect => ({ x, y, w, h });

const floorItem = (
  key: string,
  kind: 'furniture' | 'decor',
  name: string,
  price: number,
  sprite: Rect,
  w: number,
  h: number,
  extra: Partial<CatalogEntry> = {},
): CatalogEntry => ({
  key,
  kind,
  name,
  price,
  purchasable: true,
  placement: 'floor',
  footprint: { w, h },
  blocksWalking: true,
  sprite,
  ...extra,
});
const rug = (
  key: string,
  name: string,
  price: number,
  sprite: Rect,
  w: number,
  h: number,
): CatalogEntry => ({
  key,
  kind: 'decor',
  name,
  price,
  purchasable: true,
  placement: 'rug',
  footprint: { w, h },
  blocksWalking: false,
  sprite,
});
const wallItem = (
  key: string,
  name: string,
  price: number,
  sprite: Rect,
  w: number,
  h: number,
): CatalogEntry => ({
  key,
  kind: 'decor',
  name,
  price,
  purchasable: true,
  placement: 'wall',
  footprint: { w, h },
  blocksWalking: false,
  sprite,
});
const food = (
  key: string,
  name: string,
  price: number,
  sprite: Rect,
  foodValue: number,
): CatalogEntry => ({
  key,
  kind: 'food',
  name,
  price,
  purchasable: true,
  sprite,
  foodValue,
});
const theme = (key: string, kind: 'wall' | 'floor', name: string): CatalogEntry => ({
  key,
  kind,
  name,
  price: 0,
  purchasable: true,
});

// New room artwork shares one frame lookup with the icon, furniture and preview renderers.
const roomItem = (
  key: PreparedArtKey,
  kind: 'furniture' | 'decor',
  name: string,
  price: number,
  placement: Placement,
  w: number,
  h: number,
): CatalogEntry => ({
  key,
  kind,
  name,
  price,
  purchasable: true,
  placement,
  footprint: { w, h },
  blocksWalking: placement === 'floor',
  ...preparedSprite(key),
});

const withGamesLaunch = (entry: CatalogEntry): CatalogEntry => ({
  ...entry,
  interaction: { type: 'launch', target: 'games' },
});

/**
 * Genuine extra views, cropped from the same free Bitglow pack (see docs/issue-3/scout-facing-candidates.json).
 * Chairs have four directions; the tables a second orientation; shelves, cabinets and desks a rear view.
 * The two cosy armchairs and every rug use quarter-turned pictures instead (flat or plan-view art only, see
 * docs/ASSETS.md): a rug turns once, to the other orientation; an armchair to its right and left sides.
 */
const NATIVE_VIEWS: Record<string, readonly Exclude<Rotation, 0>[]> = {
  dining_chair_oak: [90, 180, 270],
  dining_chair_cream: [90, 180, 270],
  dining_table_oak: [90],
  dining_table_rustic: [90],
  bookshelf_oak_wide: [180],
  bookshelf_oak_low: [180],
  bookshelf_oak_narrow: [180],
  cabinet_display_cream: [180],
  kitchen_cookbook_hutch: [180],
  desk_writing_oak: [180],
  desk_writing_cream: [180],
  armchair_cozy_cream: [90, 270],
  armchair_cozy_grey: [90, 270],
  bed_basic: [90, 270],
  bed_cream: [90, 270],
  bed_red: [90, 270],
  bed_tall_cream: [90, 270],
  bed_tall_blue: [90, 270],
  bed_double_blue: [90, 270],
  bed_double_olive: [90, 270],
  bed_single_grey: [90, 270],
};

const withNativeViews = (entry: CatalogEntry): CatalogEntry => {
  const angles =
    NATIVE_VIEWS[entry.key] ?? (entry.placement === 'rug' ? ([90] as const) : undefined);
  if (!angles) return entry;
  return {
    ...entry,
    facings: Object.fromEntries(
      angles.map((angle) => [angle, preparedFacing(`${entry.key}_${angle}` as PreparedFacingKey)]),
    ),
  };
};

const BASE_CATALOG: CatalogEntry[] = [
  // --- walls and floors (free, switch any time)
  theme('wall_default', 'wall', 'Terracotta wall'),
  theme('wall_yellow', 'wall', 'Sunny wall'),
  theme('wall_mint', 'wall', 'Mint wall'),
  theme('wall_wood', 'wall', 'Wood panel wall'),
  theme('floor_default', 'floor', 'Cream tiles'),
  theme('floor_brick', 'floor', 'Red brick'),
  theme('floor_teal', 'floor', 'Teal tiles'),
  theme('floor_grey', 'floor', 'Grey stone'),
  theme('floor_wood', 'floor', 'Wooden parquet'),

  // --- starter pieces: free and already placed in a new room, but also for sale in the Shop. A free starter
  // piece sells back for its full Shop price (see sell_item in migration 0024).
  floorItem('bed_basic', 'furniture', 'Cozy bed', 70, r(92, 16, 42, 33), 3, 2, {
    starter: { x: 2, y: 4 },
  }),
  floorItem('sofa_basic', 'furniture', 'Little sofa', 60, r(17, 1156, 47, 28), 3, 2, {
    starter: { x: 9, y: 5 },
  }),
  floorItem('table_basic', 'furniture', 'Small table', 40, r(12, 160, 40, 36), 3, 2, {
    starter: { x: 6, y: 8 },
  }),
  floorItem('plant_basic', 'decor', 'Leafy plant', 20, r(167, 713, 18, 31), 1, 1, {
    starter: { x: 13, y: 4 },
  }),

  // --- furniture
  floorItem('bed_cream', 'furniture', 'Cream bed', 90, r(92, 48, 42, 33), 3, 2),
  floorItem('bed_red', 'furniture', 'Red daybed', 80, r(128, 288, 32, 26), 2, 2),
  floorItem('bed_tall_cream', 'furniture', 'Tall cream bed', 110, r(144, 80, 32, 49), 2, 3),
  floorItem('bed_tall_blue', 'furniture', 'Tall blue bed', 130, r(188, 80, 40, 49), 3, 3),
  floorItem('sofa_cream', 'furniture', 'Cream sofa', 100, r(64, 1156, 48, 28), 3, 2),
  floorItem('sofa_tan', 'furniture', 'Tan loveseat', 70, r(112, 1156, 32, 28), 2, 2),
  floorItem('table_oak', 'furniture', 'Oak table', 60, r(92, 160, 40, 36), 3, 2),
  floorItem('bench', 'furniture', 'Long bench', 40, r(116, 215, 40, 23), 3, 1),
  floorItem('stool', 'furniture', 'Round stool', 15, r(96, 208, 16, 16), 1, 1),
  floorItem('bookshelf_a', 'furniture', 'Bookshelf', 70, r(80, 224, 32, 32), 2, 2),
  floorItem('bookshelf_b', 'furniture', 'Full bookshelf', 70, r(80, 256, 32, 32), 2, 2),
  floorItem('wardrobe', 'furniture', 'Wardrobe', 120, r(113, 772, 29, 38), 2, 2),
  floorItem('dresser_small', 'furniture', 'Small dresser', 50, r(52, 949, 26, 25), 2, 1),
  floorItem('dresser_wide', 'furniture', 'Wide dresser', 65, r(80, 949, 32, 26), 2, 1),
  floorItem('fireplace', 'furniture', 'Brick fireplace', 180, r(64, 1088, 33, 40), 2, 2),

  // --- decor on the floor
  floorItem('plant_small', 'decor', 'Small plant', 20, r(193, 722, 14, 23), 1, 1),
  floorItem('plant_palm', 'decor', 'Palm', 35, r(213, 704, 23, 31), 1, 1),
  floorItem('lamp_cream', 'decor', 'Cream lamp', 25, r(173, 887, 19, 26), 1, 1),
  floorItem('lamp_blue', 'decor', 'Blue lamp', 25, r(208, 904, 16, 32), 1, 1),
  floorItem('globe', 'decor', 'Globe', 30, r(192, 1057, 15, 21), 1, 1),
  floorItem('mirror_floor', 'decor', 'Standing mirror', 45, r(133, 1064, 21, 32), 1, 1),

  // --- rugs (walk over them)
  rug('rug_blue_gold', 'Blue and gold rug', 60, r(211, 178, 42, 60), 3, 4),
  rug('rug_red_gold', 'Red and gold rug', 60, r(113, 243, 62, 41), 4, 3),
  rug('rug_small_blue', 'Small blue rug', 25, r(180, 254, 26, 20), 2, 1),

  // --- wall decor
  wallItem('art_sunset', 'Sunset painting', 30, r(129, 329, 30, 14), 2, 1),
  wallItem('art_lake', 'Lake painting', 30, r(129, 360, 30, 16), 2, 1),
  wallItem('art_forest', 'Forest painting', 25, r(165, 346, 22, 14), 1, 1),
  wallItem('art_fish1', 'Goldfish picture', 25, r(6, 330, 21, 14), 1, 1),
  wallItem('art_fish2', 'Aquarium picture', 25, r(6, 362, 21, 14), 1, 1),
  wallItem('window_curtain', 'Curtain window', 60, r(70, 390, 36, 29), 2, 2),
  wallItem('window_red', 'Red window', 40, r(115, 391, 26, 21), 2, 1),
  wallItem('window_plain', 'White window', 40, r(147, 391, 26, 21), 2, 1),
  wallItem('mirror_gold', 'Gold mirror', 30, r(159, 424, 15, 18), 1, 1),

  // --- food (Phase 5 feeds it to pets)
  food('food_berries', 'Berry treat', 5, r(180, 212, 9, 9), 25),
  food('food_bread', 'Bread roll', 5, r(179, 197, 10, 10), 25),
  food('food_cookie', 'Cookie', 8, r(196, 213, 9, 8), 35),
  food('food_cake', 'Cake slice', 12, r(196, 227, 9, 10), 50),

  // --- eggs (Phase 5)
  { key: 'egg_basic', kind: 'egg', name: 'Forest egg', price: 50, purchasable: true },

  // --- kitchen additions (baseline)
  roomItem('kitchen_fridge', 'furniture', 'Cream fridge', 140, 'floor', 2, 2),
  roomItem('kitchen_stove', 'furniture', 'Kitchen stove', 110, 'floor', 2, 2),
  roomItem('kitchen_counter', 'furniture', 'Kitchen counter', 50, 'floor', 2, 2),
  roomItem('kitchen_sink', 'furniture', 'Kitchen sink unit', 80, 'floor', 2, 2),
  roomItem('kitchen_cupboard', 'decor', 'Wall cupboard', 45, 'wall', 2, 1),

  // --- bathroom additions (baseline)
  roomItem('bathroom_bath', 'furniture', 'Cream bathtub', 110, 'floor', 5, 2),
  roomItem('bathroom_toilet', 'furniture', 'Bathroom toilet', 60, 'floor', 2, 2),
  roomItem('bathroom_basin', 'furniture', 'Bathroom basin', 45, 'floor', 2, 1),
  roomItem('bathroom_cabinet', 'furniture', 'Tall bathroom cabinet', 40, 'floor', 1, 1),
  roomItem('bathroom_mat', 'decor', 'Mint bath mat', 25, 'rug', 4, 2),

  // --- bedroom and study additions (baseline)
  roomItem('bedroom_nightstand', 'furniture', 'Cream nightstand', 35, 'floor', 1, 1),
  roomItem('study_desk', 'furniture', 'Small oak desk', 55, 'floor', 1, 1),
  roomItem('study_chair', 'furniture', 'Study chair', 20, 'floor', 1, 1),

  // --- kitchen additions (expanded selection)
  roomItem('kitchen_fridge_charcoal', 'furniture', 'Charcoal fridge', 140, 'floor', 2, 2),
  roomItem('kitchen_counter_olive', 'furniture', 'Olive counter', 50, 'floor', 2, 2),
  roomItem('kitchen_sink_olive', 'furniture', 'Olive sink unit', 80, 'floor', 2, 2),
  roomItem('kitchen_counter_wide', 'furniture', 'Wide cream counter', 85, 'floor', 4, 1),
  roomItem('kitchen_cupboard_olive', 'decor', 'Olive wall cupboard', 45, 'wall', 2, 2),
  roomItem('kitchen_cupboard_cream', 'decor', 'Cream wall cupboard', 40, 'wall', 2, 2),
  // The sit-down tables are the house's card tables: tap one to open Mini-games (#24).
  withGamesLaunch(roomItem('dining_table_oak', 'furniture', 'Oak dining table', 80, 'floor', 3, 2)),
  withGamesLaunch(
    roomItem('dining_table_rustic', 'furniture', 'Rustic dining table', 80, 'floor', 3, 2),
  ),
  withGamesLaunch(
    roomItem('dining_table_round', 'furniture', 'Round cream table', 65, 'floor', 2, 2),
  ),
  roomItem('dining_chair_oak', 'furniture', 'Oak dining chair', 25, 'floor', 1, 1),
  roomItem('dining_chair_cream', 'furniture', 'Cream dining chair', 30, 'floor', 1, 1),
  roomItem('dining_bench_oak', 'furniture', 'Oak dining bench', 45, 'floor', 2, 1),
  roomItem('counter_microwave', 'furniture', 'Microwave counter', 95, 'floor', 2, 2),
  roomItem('counter_blender', 'furniture', 'Blender counter', 85, 'floor', 2, 2),
  roomItem('counter_coffee', 'furniture', 'Coffee station', 100, 'floor', 2, 2),
  roomItem('water_cooler', 'furniture', 'Water cooler', 65, 'floor', 1, 1),
  roomItem('kitchen_steel_drawers', 'furniture', 'Steel utility drawers', 55, 'floor', 2, 1),
  roomItem('kitchen_tripod_lamp', 'decor', 'Dining tripod lamp', 35, 'floor', 1, 1),
  roomItem('kitchen_cookbook_hutch', 'furniture', 'Cookbook hutch', 95, 'floor', 3, 2),
  roomItem('kitchen_window_wide', 'decor', 'Wide kitchen window', 55, 'wall', 3, 2),

  // --- bedroom additions (expanded selection)
  roomItem('bed_double_blue', 'furniture', 'Blue double bed', 130, 'floor', 3, 3),
  roomItem('bed_double_olive', 'furniture', 'Olive double bed', 130, 'floor', 3, 3),
  roomItem('bed_single_grey', 'furniture', 'Grey single bed', 95, 'floor', 2, 3),
  roomItem('wardrobe_oak', 'furniture', 'Oak double wardrobe', 135, 'floor', 3, 2),
  roomItem('wardrobe_cream', 'furniture', 'Cream double wardrobe', 135, 'floor', 3, 2),
  roomItem('dresser_oak_three', 'furniture', 'Oak chest of drawers', 75, 'floor', 3, 1),
  roomItem('dresser_cream_wide', 'furniture', 'Wide cream dresser', 85, 'floor', 3, 2),
  roomItem('dressing_table_oak', 'furniture', 'Oak dressing table', 90, 'floor', 3, 2),
  roomItem('dressing_table_cream', 'furniture', 'Cream dressing table', 90, 'floor', 3, 2),
  roomItem('nightstand_oak', 'furniture', 'Oak nightstand', 35, 'floor', 1, 1),
  roomItem('nightstand_taupe', 'furniture', 'Taupe nightstand', 35, 'floor', 1, 1),
  roomItem('rug_bedroom_round', 'decor', 'Round cream bedroom rug', 45, 'rug', 4, 3),
  roomItem('vanity_stool', 'furniture', 'Vanity stool', 20, 'floor', 1, 1),
  roomItem('bedroom_bench_cream', 'furniture', 'Upholstered bed bench', 45, 'floor', 3, 1),
  roomItem('bedroom_fairy_lights', 'decor', 'Hanging fairy lights', 30, 'wall', 3, 2),
  roomItem('bedroom_vase_blue', 'decor', 'Blue flower vase', 20, 'floor', 1, 1),
  roomItem('mirror_oval_silver', 'decor', 'Oval silver mirror', 35, 'wall', 1, 3),
  roomItem('bedroom_twin_sconce', 'decor', 'Twin bedside sconce', 35, 'wall', 2, 2),
  roomItem('bedroom_window_grey', 'decor', 'Grey bedroom window', 55, 'wall', 3, 2),
  roomItem('rug_midnight_woven', 'decor', 'Midnight woven rug', 45, 'rug', 5, 3),

  // --- bathroom additions (expanded selection)
  roomItem('bathroom_cabinet_wide_taupe', 'furniture', 'Taupe bathroom drawers', 40, 'floor', 2, 1),
  roomItem('bathroom_cabinet_wide_oak', 'furniture', 'Oak bathroom drawers', 40, 'floor', 2, 1),
  roomItem('bathroom_cabinet_wide_cream', 'furniture', 'Cream bathroom drawers', 40, 'floor', 2, 1),
  roomItem('bathroom_cabinet_tall_oak', 'furniture', 'Oak tall cabinet', 40, 'floor', 1, 1),
  roomItem('bathroom_cabinet_tall_taupe', 'furniture', 'Taupe tall cabinet', 40, 'floor', 1, 1),
  roomItem('bathroom_mat_small_mint', 'decor', 'Small mint bath mat', 25, 'rug', 2, 1),
  roomItem('bathroom_mat_small_blue', 'decor', 'Small blue bath mat', 25, 'rug', 2, 1),
  roomItem('bathroom_mat_large_blue', 'decor', 'Large blue bath mat', 25, 'rug', 4, 2),
  roomItem('bathroom_mat_large_sage', 'decor', 'Large sage bath mat', 25, 'rug', 4, 2),
  roomItem('bathroom_mat_contour_mint', 'decor', 'Contoured mint bath mat', 25, 'rug', 2, 2),
  roomItem('bathroom_curtain_blue', 'decor', 'Blue shower curtain', 35, 'wall', 3, 3),
  roomItem('bathroom_curtain_pink', 'decor', 'Pink shower curtain', 35, 'wall', 3, 3),
  roomItem('bath_clawfoot_olive', 'furniture', 'Clawfoot bathtub', 100, 'floor', 3, 2),
  roomItem('shower_enclosed', 'furniture', 'Enclosed shower', 120, 'floor', 2, 2),
  roomItem('basin_pedestal', 'furniture', 'Pedestal basin', 45, 'floor', 2, 1),
  roomItem('toilet_vintage', 'furniture', 'Vintage bathroom toilet', 60, 'floor', 1, 2),
  roomItem('vanity_sink_oak', 'furniture', 'Oak sink vanity', 80, 'floor', 2, 2),
  roomItem('bathroom_towel_rail', 'decor', 'Wall towel rail', 25, 'wall', 1, 1),
  roomItem('mirror_bathroom_oval', 'decor', 'Vintage oval mirror', 30, 'wall', 1, 2),
  roomItem('bathroom_linen_locker', 'furniture', 'Slim linen locker', 40, 'floor', 1, 1),

  // --- study additions (expanded selection)
  roomItem('desk_writing_oak', 'furniture', 'Oak writing desk', 75, 'floor', 3, 2),
  roomItem('desk_writing_cream', 'furniture', 'Cream writing desk', 75, 'floor', 3, 2),
  roomItem('bookshelf_oak_wide', 'furniture', 'Wide oak bookshelf', 100, 'floor', 3, 2),
  roomItem('bookshelf_oak_low', 'furniture', 'Low oak bookshelf', 65, 'floor', 3, 1),
  roomItem('bookshelf_oak_narrow', 'furniture', 'Narrow oak bookshelf', 45, 'floor', 1, 1),
  roomItem('lamp_study_tall', 'decor', 'Cream reading lamp', 35, 'floor', 1, 1),
  roomItem('lamp_study_compact', 'decor', 'Compact reading lamp', 25, 'floor', 1, 1),
  roomItem('clock_study_wall', 'decor', 'Small study wall clock', 25, 'wall', 1, 1),
  roomItem('art_study_landscape', 'decor', 'Green landscape print', 30, 'wall', 2, 1),
  roomItem('mirror_study_tall', 'decor', 'Tall study mirror', 45, 'floor', 1, 1),
  roomItem('plant_study_round', 'decor', 'Round potted plant', 25, 'floor', 1, 1),
  roomItem('art_study_blue', 'decor', 'Blue sky picture', 35, 'wall', 3, 2),
  roomItem('study_computer_desk', 'furniture', 'Computer workstation', 100, 'floor', 2, 2),
  roomItem('study_executive_desk', 'furniture', 'Executive writing desk', 85, 'floor', 2, 2),
  roomItem('study_rolling_chair', 'furniture', 'Rolling office chair', 40, 'floor', 1, 1),
  roomItem('study_printer_cabinet', 'furniture', 'Printer cabinet', 75, 'floor', 2, 2),
  roomItem('study_filing_cabinet', 'furniture', 'Tall filing cabinet', 55, 'floor', 1, 1),
  roomItem('study_notice_board', 'decor', 'Magnetic notice board', 25, 'wall', 1, 1),
  roomItem('study_book_shelf', 'decor', 'Small wall bookshelf', 25, 'wall', 1, 1),
  roomItem('study_wall_notes', 'decor', 'Colourful wall notes', 25, 'wall', 1, 1),

  // --- living-decor additions (expanded selection)
  {
    ...roomItem('sofa_cozy_rose', 'furniture', 'Rose cosy sofa', 110, 'floor', 3, 2),
    facings: {
      90: preparedFacing('sofa_cozy_rose_90'),
      180: preparedFacing('sofa_cozy_rose_180'),
      270: preparedFacing('sofa_cozy_rose_270'),
    },
  },
  {
    ...roomItem('sofa_cozy_grey', 'furniture', 'Grey cosy sofa', 110, 'floor', 3, 2),
    facings: {
      90: preparedFacing('sofa_cozy_grey_90'),
      180: preparedFacing('sofa_cozy_grey_180'),
      270: preparedFacing('sofa_cozy_grey_270'),
    },
  },
  roomItem('armchair_cozy_cream', 'furniture', 'Cream cosy armchair', 65, 'floor', 2, 2),
  roomItem('armchair_cozy_grey', 'furniture', 'Grey cosy armchair', 65, 'floor', 2, 2),
  roomItem('coffee_table_cream', 'furniture', 'Cream coffee table', 40, 'floor', 2, 1),
  roomItem('rug_pattern_red', 'decor', 'Red patterned rug', 40, 'rug', 4, 2),
  roomItem('rug_striped_cream', 'decor', 'Cream striped rug', 40, 'rug', 2, 4),
  roomItem('rug_round_grey', 'decor', 'Round grey rug', 40, 'rug', 3, 2),
  roomItem('plant_monstera', 'decor', 'Potted monstera', 30, 'floor', 1, 1),
  roomItem('plant_fern', 'decor', 'Small potted fern', 25, 'floor', 1, 1),
  roomItem('mirror_oval_gold', 'decor', 'Oval gold mirror', 35, 'wall', 1, 3),
  roomItem('art_daisies', 'decor', 'Daisy wall picture', 30, 'wall', 2, 1),
  roomItem('cabinet_display_cream', 'furniture', 'Cream display cabinet', 65, 'floor', 3, 1),
  roomItem('sofa_reading_blue', 'furniture', 'Compact reading sofa', 70, 'floor', 2, 2),
  roomItem('table_round_steel', 'furniture', 'Round steel coffee table', 50, 'floor', 2, 2),
  roomItem('lamp_wide_shade', 'decor', 'Wide-shade floor lamp', 35, 'floor', 1, 1),
  roomItem('vase_rose', 'decor', 'Rose flower vase', 20, 'floor', 1, 1),
  roomItem('sconce_reading_single', 'decor', 'Small wall reading light', 25, 'wall', 1, 2),
  roomItem('stool_round_oak', 'furniture', 'Round oak stool', 20, 'floor', 1, 1),
  roomItem('mirror_square', 'decor', 'Square wall mirror', 25, 'wall', 1, 1),
];

for (const [key, name, price, w] of [
  ['tv', 'Walnut TV', 120, 2],
  ['record_player', 'Oak record player', 90, 2],
  ['piano', 'Little upright piano', 160, 3],
] as const)
  BASE_CATALOG.push(
    floorItem(key, 'furniture', name, price, objectArt.frames[key], w, 2, {
      spriteSheet: 'interactive_objects',
      interaction: { type: key === 'piano' ? 'play' : 'toggle' },
    }),
  );

const furnitureCapabilities = furnitureInteractions as unknown as Record<
  string,
  FurnitureInteraction
>;
export const CATALOG: CatalogEntry[] = BASE_CATALOG.map(withNativeViews).map((entry) =>
  isLightObject(entry.key)
    ? { ...entry, interaction: { type: 'toggle' } }
    : Object.hasOwn(furnitureCapabilities, entry.key)
      ? { ...entry, interaction: furnitureCapabilities[entry.key] }
      : entry,
);

export const CATALOG_BY_KEY: Record<string, CatalogEntry> = Object.fromEntries(
  CATALOG.map((c) => [c.key, c]),
);

export const entriesOfKind = (kind: Kind) => CATALOG.filter((c) => c.kind === kind);
