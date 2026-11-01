// SOURCE OF TRUTH for everything that can be bought or placed.
// After editing, run `npm run catalog:sync` and paste/run the generated SQL (see README).
// Sprites are pixel rectangles in public/assets/limezu/interiors.png (LimeZu free pack).

export type Placement = 'floor' | 'wall' | 'rug';
export type Kind = 'furniture' | 'decor' | 'wall' | 'floor' | 'food' | 'egg';
export type Rect = { x: number; y: number; w: number; h: number };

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
  sprite?: Rect; // source rect in the interiors sheet (also used as the shop icon)
  /** Given (already placed) to every new room, top-left tile. */
  starter?: { x: number; y: number };
  foodValue?: number; // fullness restored when fed to a pet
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

export const CATALOG: CatalogEntry[] = [
  // --- walls and floors (free, switch any time)
  theme('wall_default', 'wall', 'Terracotta wall'),
  theme('wall_yellow', 'wall', 'Sunny wall'),
  theme('wall_mint', 'wall', 'Mint wall'),
  theme('wall_wood', 'wall', 'Wood panel wall'),
  theme('floor_default', 'floor', 'Cream tiles'),
  theme('floor_brick', 'floor', 'Red brick'),
  theme('floor_teal', 'floor', 'Teal tiles'),
  theme('floor_grey', 'floor', 'Grey stone'),

  // --- starter pieces (free, already placed in a new room)
  floorItem('bed_basic', 'furniture', 'Cozy bed', 0, r(92, 16, 42, 33), 3, 2, {
    purchasable: false,
    starter: { x: 2, y: 4 },
  }),
  floorItem('sofa_basic', 'furniture', 'Little sofa', 0, r(17, 1156, 47, 28), 3, 2, {
    purchasable: false,
    starter: { x: 9, y: 5 },
  }),
  floorItem('table_basic', 'furniture', 'Small table', 0, r(12, 160, 40, 36), 3, 2, {
    purchasable: false,
    starter: { x: 6, y: 8 },
  }),
  floorItem('plant_basic', 'decor', 'Leafy plant', 0, r(167, 713, 18, 31), 1, 1, {
    purchasable: false,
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
];

export const CATALOG_BY_KEY: Record<string, CatalogEntry> = Object.fromEntries(
  CATALOG.map((c) => [c.key, c]),
);

export const entriesOfKind = (kind: Kind) => CATALOG.filter((c) => c.kind === kind);
