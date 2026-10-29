-- Placeholder seed so Phase 1 works. Phase 3's catalog:sync replaces the catalog rows
-- from src/game/catalog.ts. Safe to re-run.

insert into public.catalog (key, kind, name, price, purchasable, starter, starter_x, starter_y, food_value) values
  ('wall_default',  'wall',      'Plain wall',    0, true,  false, null, null, null),
  ('floor_default', 'floor',     'Plain floor',   0, true,  false, null, null, null),
  ('bed_basic',     'furniture', 'Cozy bed',      0, false, true,  2,    4,    null),
  ('sofa_basic',    'furniture', 'Little sofa',   0, false, true,  9,    5,    null),
  ('table_basic',   'furniture', 'Small table',   0, false, true,  6,    8,    null),
  ('plant_basic',   'decor',     'Leafy plant',   0, false, true,  13,   4,    null),
  ('food_berries',  'food',      'Berries',       5, true,  false, null, null, 25),
  ('egg_basic',     'egg',       'Forest egg',   50, true,  false, null, null, null)
on conflict (key) do update set
  kind = excluded.kind, name = excluded.name, price = excluded.price, purchasable = excluded.purchasable,
  starter = excluded.starter, starter_x = excluded.starter_x, starter_y = excluded.starter_y,
  food_value = excluded.food_value;

-- Pets come from inkBubi's CC0 sample (doe, fox, frog, owl, squirrel) plus colour variants
-- (docs/ASSETS.md). hatchable stays false until each species' sprite is wired up in Phase 5.
insert into public.pet_species (key, display_name, rarity, weight, hatchable) values
  ('fox',            'Fox',             'common',   20, false),
  ('squirrel',       'Squirrel',        'common',   20, false),
  ('frog',           'Frog',            'common',   15, false),
  ('doe',            'Doe',             'common',   15, false),
  ('owl',            'Owl',             'uncommon', 10, false),
  ('fox_snow',       'Snow fox',        'uncommon',  5, false),
  ('frog_blue',      'Blue frog',       'uncommon',  5, false),
  ('squirrel_grey',  'Grey squirrel',   'uncommon',  5, false),
  ('doe_golden',     'Golden doe',      'rare',      2, false),
  ('owl_midnight',   'Midnight owl',    'rare',      2, false),
  ('fox_shadow',     'Shadow fox',      'rare',      1, false)
on conflict (key) do update set
  display_name = excluded.display_name, rarity = excluded.rarity, weight = excluded.weight;
